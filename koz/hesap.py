"""Hesap: kayıt, giriş, oturum, profil, geçmiş, deneme sınırları."""

import hashlib
import hmac
import json
import re
import secrets
import threading
import time

import pyodbc
from fastapi import APIRouter, Form, HTTPException, Header, Request

from .ayarlar import FOTO_ACIKLAMASI
from .veritabani import baglan

router = APIRouter()


# Geçmiş listesine ve rapor sayısına kapsam dışı cevaplar girmez
GECMIS_KOSULU = "SoruSoruldu = 0 AND ISNULL(Kategori, '') <> 'kapsam_disi'"


def kullanici_metni(aciklama: str) -> str:
    """Eski kayıtlarda sadece fotoğraflı analizin açıklaması model cümlesiyle tutuluyordu; kullanıcıya boş gösterilir."""
    return "" if aciklama == FOTO_ACIKLAMASI else aciklama


def sifre_ozeti(sifre: str, tuz: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", sifre.encode(), tuz, 200_000).hex()


def anahtar_ozeti(anahtar: str) -> str:
    # Veritabanında anahtarın kendisi değil özeti tutulur
    return hashlib.sha256(anahtar.encode()).hexdigest()


class DenemeSayaci:
    """Bir anahtarın (e-posta, IP) son `pencere` saniyedeki deneme sayısı. Bellekte tutulur,
    sunucu yeniden başlayınca sıfırlanır. Tek süreçli kurulum için yeterli."""

    def __init__(self, sinir: int, pencere: int):
        self.sinir, self.pencere = sinir, pencere
        self.denemeler: dict[str, list[float]] = {}
        self.kilit = threading.Lock()

    def _guncel(self, anahtar: str, simdi: float) -> list[float]:
        kalan = [t for t in self.denemeler.get(anahtar, []) if simdi - t < self.pencere]
        if kalan:
            self.denemeler[anahtar] = kalan
        else:
            self.denemeler.pop(anahtar, None)
        return kalan

    def doldu(self, anahtar: str) -> bool:
        with self.kilit:
            return len(self._guncel(anahtar, time.monotonic())) >= self.sinir

    def ekle(self, anahtar: str) -> None:
        with self.kilit:
            simdi = time.monotonic()
            # Süresi geçen anahtarlar (IP adresleri) bellekte kalmasın
            self.denemeler = {k: v for k, v in self.denemeler.items() if simdi - v[-1] < self.pencere}
            self.denemeler[anahtar] = self._guncel(anahtar, simdi) + [simdi]

    def sifirla(self, anahtar: str) -> None:
        with self.kilit:
            self.denemeler.pop(anahtar, None)


# Hatalı giriş sınırı: bir e-postaya 15 dakikada 5, bir IP'den 15 dakikada 20 hatalı deneme
GIRIS_EPOSTA_SAYACI = DenemeSayaci(5, 15 * 60)
GIRIS_IP_SAYACI = DenemeSayaci(20, 15 * 60)
# Oturum anahtarı açıldıktan bu kadar gün sonra geçersiz olur, tekrar giriş gerekir
OTURUM_SURESI_GUN = 30
# Fiyat havuzu: bir IP'den günde en fazla 10 yeni kayıt
HAVUZ_IP_SAYACI = DenemeSayaci(10, 24 * 60 * 60)


def istemci_ip(istek: Request) -> str:
    return istek.client.host if istek.client else "bilinmiyor"


def oturum_ac(baglanti: pyodbc.Connection, kullanici_id: int) -> str:
    anahtar = secrets.token_urlsafe(32)
    # Süresi dolmuş anahtarlar giriş sırasında temizlenir
    baglanti.execute(
        "DELETE FROM Oturumlar WHERE OlusturmaZamani < DATEADD(DAY, -?, SYSUTCDATETIME())", OTURUM_SURESI_GUN
    )
    baglanti.execute(
        "INSERT INTO Oturumlar (AnahtarOzeti, KullaniciId) VALUES (?, ?)", anahtar_ozeti(anahtar), kullanici_id
    )
    return anahtar


def kullanici_bul(authorization: str | None) -> int | None:
    """Authorization başlığındaki anahtarın sahibi. Başlık yoksa None, anahtar geçersizse 401."""
    if not authorization:
        return None
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Geçersiz oturum. Tekrar giriş yap.")
    with baglan() as baglanti:
        satir = baglanti.execute(
            "SELECT KullaniciId FROM Oturumlar WHERE AnahtarOzeti = ?"
            " AND OlusturmaZamani >= DATEADD(DAY, -?, SYSUTCDATETIME())",
            anahtar_ozeti(authorization[7:]), OTURUM_SURESI_GUN,
        ).fetchone()
    if satir is None:
        raise HTTPException(401, "Oturumun sona ermiş. Tekrar giriş yap.")
    return satir.KullaniciId


def giris_gerekli(authorization: str | None) -> int:
    kullanici_id = kullanici_bul(authorization)
    if kullanici_id is None:
        raise HTTPException(401, "Bunun için giriş yapmalısın.")
    return kullanici_id


@router.post("/kayit")
def kayit(ad: str = Form(...), eposta: str = Form(...), sifre: str = Form(...)) -> dict:
    ad, eposta = ad.strip(), eposta.strip().lower()
    if not ad:
        raise HTTPException(400, "Adını yaz.")
    if len(ad) > 100:
        raise HTTPException(400, "Adın en fazla 100 karakter olabilir.")
    if len(eposta) > 200 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", eposta):
        raise HTTPException(400, "Geçerli bir e-posta yaz.")
    if len(sifre) < 8:
        raise HTTPException(400, "Şifre en az 8 karakter olmalı.")
    tuz = secrets.token_bytes(16)
    with baglan() as baglanti:
        if baglanti.execute("SELECT 1 FROM Kullanicilar WHERE Eposta = ?", eposta).fetchone():
            raise HTTPException(400, "Bu e-postayla zaten bir hesap var.")
        kullanici_id = baglanti.execute(
            "INSERT INTO Kullanicilar (Ad, Eposta, SifreTuz, SifreOzeti) OUTPUT INSERTED.Id VALUES (?, ?, ?, ?)",
            ad, eposta, tuz.hex(), sifre_ozeti(sifre, tuz),
        ).fetchone()[0]
        anahtar = oturum_ac(baglanti, kullanici_id)
    return {"token": anahtar, "ad": ad, "eposta": eposta}


@router.post("/giris")
def giris(istek: Request, eposta: str = Form(...), sifre: str = Form(...)) -> dict:
    eposta = eposta.strip().lower()
    ip = istemci_ip(istek)
    if GIRIS_EPOSTA_SAYACI.doldu(eposta) or GIRIS_IP_SAYACI.doldu(ip):
        raise HTTPException(429, "Çok fazla hatalı deneme yapıldı. 15 dakika sonra tekrar dene.")
    with baglan() as baglanti:
        satir = baglanti.execute(
            "SELECT Id, Ad, SifreTuz, SifreOzeti FROM Kullanicilar WHERE Eposta = ?", eposta
        ).fetchone()
        if satir is None or not hmac.compare_digest(
            sifre_ozeti(sifre, bytes.fromhex(satir.SifreTuz)), satir.SifreOzeti
        ):
            GIRIS_EPOSTA_SAYACI.ekle(eposta)
            GIRIS_IP_SAYACI.ekle(ip)
            raise HTTPException(401, "E-posta ya da şifre yanlış.")
        anahtar = oturum_ac(baglanti, satir.Id)
    GIRIS_EPOSTA_SAYACI.sifirla(eposta)
    return {"token": anahtar, "ad": satir.Ad, "eposta": eposta}


@router.post("/cikis")
def cikis(authorization: str | None = Header(None)) -> dict:
    giris_gerekli(authorization)
    with baglan() as baglanti:
        baglanti.execute("DELETE FROM Oturumlar WHERE AnahtarOzeti = ?", anahtar_ozeti(authorization[7:]))
    return {"tamam": True}


@router.get("/profil")
def profil(authorization: str | None = Header(None)) -> dict:
    kullanici_id = giris_gerekli(authorization)
    with baglan() as baglanti:
        satir = baglanti.execute(
            "SELECT Ad, Eposta, Yas, Sehir, OlusturmaZamani,"
            f" (SELECT COUNT(*) FROM Analizler WHERE KullaniciId = Kullanicilar.Id AND {GECMIS_KOSULU}) AS RaporSayisi"
            " FROM Kullanicilar WHERE Id = ?", kullanici_id,
        ).fetchone()
    return {
        "ad": satir.Ad,
        "eposta": satir.Eposta,
        "yas": satir.Yas,
        "sehir": satir.Sehir,
        "uyelik": satir.OlusturmaZamani.isoformat() + "Z",
        "rapor_sayisi": satir.RaporSayisi,
    }


@router.post("/profil")
def profil_guncelle(
    ad: str = Form(...),
    eposta: str = Form(...),
    yas: str = Form(""),
    sehir: str = Form(""),
    authorization: str | None = Header(None),
) -> dict:
    """Ad, e-posta, yaş ve şehri günceller. Yaş ve şehir boş gönderilirse silinir."""
    kullanici_id = giris_gerekli(authorization)
    ad, eposta, sehir = ad.strip(), eposta.strip().lower(), sehir.strip()
    if not ad:
        raise HTTPException(400, "Adını yaz.")
    if len(ad) > 100 or len(sehir) > 100:
        raise HTTPException(400, "En fazla 100 karakter yazabilirsin.")
    if len(eposta) > 200 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", eposta):
        raise HTTPException(400, "Geçerli bir e-posta yaz.")
    yas_sayi = None
    if yas.strip():
        if not yas.strip().isdigit() or not 13 <= int(yas) <= 120:
            raise HTTPException(400, "Yaşını 13 ile 120 arasında bir sayı olarak yaz.")
        yas_sayi = int(yas)
    with baglan() as baglanti:
        if baglanti.execute(
            "SELECT 1 FROM Kullanicilar WHERE Eposta = ? AND Id <> ?", eposta, kullanici_id
        ).fetchone():
            raise HTTPException(400, "Bu e-postayla başka bir hesap var.")
        baglanti.execute(
            "UPDATE Kullanicilar SET Ad = ?, Eposta = ?, Yas = ?, Sehir = ? WHERE Id = ?",
            ad, eposta, yas_sayi, sehir or None, kullanici_id,
        )
    return {"ad": ad, "eposta": eposta, "yas": yas_sayi, "sehir": sehir or None}


@router.post("/profil/sifre")
def sifre_degistir(
    eski: str = Form(...), yeni: str = Form(...), authorization: str | None = Header(None)
) -> dict:
    kullanici_id = giris_gerekli(authorization)
    if len(yeni) < 8:
        raise HTTPException(400, "Yeni şifre en az 8 karakter olmalı.")
    with baglan() as baglanti:
        satir = baglanti.execute(
            "SELECT SifreTuz, SifreOzeti FROM Kullanicilar WHERE Id = ?", kullanici_id
        ).fetchone()
        if not hmac.compare_digest(sifre_ozeti(eski, bytes.fromhex(satir.SifreTuz)), satir.SifreOzeti):
            raise HTTPException(400, "Şu anki şifren yanlış.")
        tuz = secrets.token_bytes(16)
        baglanti.execute(
            "UPDATE Kullanicilar SET SifreTuz = ?, SifreOzeti = ? WHERE Id = ?",
            tuz.hex(), sifre_ozeti(yeni, tuz), kullanici_id,
        )
    return {"tamam": True}


@router.post("/profil/sil")
def hesap_sil(sifre: str = Form(...), authorization: str | None = Header(None)) -> dict:
    """Hesabı ve ona bağlı her şeyi (oturumlar, raporlar, yeni işler, anlaşmalar) kalıcı siler. Şifre tekrar istenir.
    Fiyat havuzundaki kayıtlar isimsizdir, kullanıcıya bağlı olmadığı için kalır."""
    kullanici_id = giris_gerekli(authorization)
    with baglan() as baglanti:
        satir = baglanti.execute("SELECT SifreTuz, SifreOzeti FROM Kullanicilar WHERE Id = ?", kullanici_id).fetchone()
        if not hmac.compare_digest(sifre_ozeti(sifre, bytes.fromhex(satir.SifreTuz)), satir.SifreOzeti):
            raise HTTPException(400, "Şifren yanlış, hesap silinmedi.")
        # Tek işlem: biri başarısız olursa hiçbiri silinmez
        for tablo in ("Oturumlar", "Anlasmalar", "YeniIsler", "Analizler"):
            baglanti.execute(f"DELETE FROM {tablo} WHERE KullaniciId = ?", kullanici_id)
        baglanti.execute("DELETE FROM Kullanicilar WHERE Id = ?", kullanici_id)
    return {"silindi": True}


@router.get("/gecmis")
def gecmis(authorization: str | None = Header(None)) -> list[dict]:
    """Giriş yapan kişinin arıza raporlarının özeti, yeniden eskiye.
    Soru turunda kalan kayıtlar ve kapsam dışı cevaplar listelenmez; sayısı /profil'deki rapor_sayisi ile aynıdır."""
    kullanici_id = giris_gerekli(authorization)
    with baglan() as baglanti:
        satirlar = baglanti.execute(
            "SELECT Id, OlusturmaZamani, Aciklama, Kategori, Acil, Oneri, Rapor"
            f" FROM Analizler WHERE {GECMIS_KOSULU} AND KullaniciId = ? ORDER BY Id DESC", kullanici_id,
        ).fetchall()
    return [
        {
            "id": s.Id,
            "zaman": s.OlusturmaZamani.isoformat() + "Z",
            "problem": json.loads(s.Rapor).get("problem") or kullanici_metni(s.Aciklama)[:80] or "Fotoğraflı rapor",
            "kategori": s.Kategori,
            "acil": bool(s.Acil),
            "oneri": s.Oneri,
        }
        for s in satirlar
    ]


@router.get("/gecmis/{kayit_id}")
def gecmis_rapor(kayit_id: int, authorization: str | None = Header(None)) -> dict:
    """Kayıtlı bir raporun tamamı. Eski kayıtlarda yeni alanlar olmayabilir, bu yüzden şemaya sokulmaz."""
    kullanici_id = giris_gerekli(authorization)
    with baglan() as baglanti:
        # Başkasının raporu da "bulunamadı" döner
        satir = baglanti.execute(
            "SELECT Aciklama, Rapor FROM Analizler WHERE Id = ? AND KullaniciId = ?", kayit_id, kullanici_id
        ).fetchone()
    if satir is None:
        raise HTTPException(404, "Rapor bulunamadı.")
    return {"aciklama": kullanici_metni(satir.Aciklama), "rapor": json.loads(satir.Rapor)}
