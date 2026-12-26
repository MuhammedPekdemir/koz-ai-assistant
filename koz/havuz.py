"""Anonim fiyat havuzu (Fiyatlar_Kullanici): /fiyat-havuzu."""

import statistics
from datetime import date, timedelta
from typing import Literal

import pyodbc
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .ayarlar import HAVUZ, IS_FIYATLARI, ORNEK_HAVUZ
from .fiyat import (
    BIRIM_YAZISI,
    FIYAT_TEMELLERI,
    PAKET_ADLARI,
    ek_tahmini,
    kdv_haric,
    paket_birim_araligi,
    teklif_istegi_kontrolu,
    yuz_yuvarla,
)
from .hesap import HAVUZ_IP_SAYACI, istemci_ip
from .veritabani import baglan

router = APIRouter()


class HavuzOzeti(BaseModel):
    """Fiyat havuzunun özeti (GET /fiyat-havuzu, teklif kontrolünde bilgi olarak)."""

    # False: en az 5 kayıt yok, havuz fiyatı gösterilmez, tablodaki fiyat geçerli
    shown: bool
    # True: işte hiç gerçek kayıt yok, örnek veri kullanıldı (ekranda "Örnek veri" etiketi)
    sample: bool
    # Ortancaya giren kayıtlar: anlaşma özetleri tam, teklifler sadece kararı "normal" olanlar
    count: int
    count_agreements: int
    count_offers: int
    removed: int
    window_days: int | None
    region: str
    median_unit: int | None
    median_total: int | None
    unit: str
    text: str


# ---------------------------------------------------------------- Fiyat havuzu (Fiyatlar_Kullanici)

HAVUZ_KAYNAKLARI = ("teklif", "anlasma_ozeti")


class HavuzKaydi(BaseModel):
    """"Bu fiyatı havuza ekle" ile gelen kayıt. İsimsiz: kullanıcı, usta ya da telefon tutulmaz."""

    model_config = ConfigDict(extra="forbid")

    is_turu: str
    paket: Literal["ekonomik", "orta", "iyi"]
    miktar: float = Field(gt=0, le=10_000)
    fiyat_temeli: Literal["sadece_iscilik", "malzeme_dahil"]
    toplam: int = Field(gt=0, le=10_000_000)
    kdv: Literal["dahil", "haric", "belirtilmemis"]
    # Toplama dahil ek kalemler; birim fiyattan tahmini ortası düşülür
    ekler: list[str] = Field(default_factory=list, max_length=20)
    ilce: str
    tarih: date
    kaynak: Literal["teklif", "anlasma_ozeti"]
    # Teklifin kararı (teklif kaynağında zorunlu). Sadece "normal" teklifler ortancaya girer
    karar: Literal["pahali", "normal", "supheli_ucuz", "belirsiz"] | None = None

    @model_validator(mode="after")
    def teklifte_karar_zorunlu(self) -> "HavuzKaydi":
        if self.kaynak == "teklif" and self.karar is None:
            raise ValueError("Teklif kaydında karar zorunlu.")
        if self.kaynak == "anlasma_ozeti":
            self.karar = None
        return self


def havuz_birim_fiyati(is_: dict, kayit: dict) -> float:
    """KDV hariç, dahil ek kalemlerin tahmini ortası düşülmüş birim fiyat: paketin ek kalemsiz birim fiyatıyla kıyaslanır."""
    ek = sum(sum(t) / 2 for t in (ek_tahmini(is_, k, kayit["miktar"]) for k in kayit["ekler"]) if t)
    return (kdv_haric(kayit["toplam"], kayit["kdv"]) - ek) / kayit["miktar"]


def havuz_kayitlarini_oku(is_turu: str) -> list[dict]:
    """Bir işin son 12 aydaki gerçek kayıtları. Veritabanına ulaşılamazsa hata yükselir."""
    sinir = date.today() - timedelta(days=HAVUZ["en_eski_gun"])
    with baglan() as baglanti:
        satirlar = baglanti.execute(
            "SELECT Paket, Miktar, FiyatTemeli, Toplam, Kdv, Ekler, Tarih, Kaynak, Karar FROM Fiyatlar_Kullanici"
            " WHERE IsTuru = ? AND Tarih >= ?",
            is_turu, sinir,
        ).fetchall()
    return [
        {
            "paket": r.Paket, "miktar": float(r.Miktar), "fiyat_temeli": r.FiyatTemeli, "toplam": r.Toplam,
            "kdv": r.Kdv, "ekler": [e for e in r.Ekler.split(",") if e], "tarih": r.Tarih,
            "kaynak": r.Kaynak, "karar": r.Karar,
        }
        for r in satirlar
    ]


def havuza_kaydet(k: HavuzKaydi) -> bool:
    """Kaydı ekler. Aynı iş, paket, miktar, toplam ve tarihle kayıt varsa (ilçe farklı olsa da) eklemez, False döner.
    Tarayıcıdaki kontrolle aynı anahtar."""
    with baglan() as baglanti:
        if baglanti.execute(
            "SELECT 1 FROM Fiyatlar_Kullanici WHERE IsTuru = ? AND Paket = ? AND Miktar = ? AND Toplam = ? AND Tarih = ?",
            k.is_turu, k.paket, k.miktar, k.toplam, k.tarih,
        ).fetchone():
            return False
        baglanti.execute(
            "INSERT INTO Fiyatlar_Kullanici"
            " (IsTuru, Paket, Miktar, Birim, FiyatTemeli, Toplam, Kdv, Ekler, Ilce, Tarih, Kaynak, Karar)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            k.is_turu, k.paket, k.miktar, IS_FIYATLARI[k.is_turu]["birim"], k.fiyat_temeli, k.toplam,
            k.kdv, ",".join(k.ekler), k.ilce, k.tarih, k.kaynak, k.karar,
        )
    return True


def ornek_kayitlar(is_turu: str) -> list[dict]:
    bugun = date.today()
    return [{**k, "tarih": bugun - timedelta(days=k["gun_once"])} for k in ORNEK_HAVUZ if k["is_turu"] == is_turu]


def uc_degerleri_at(fiyatlar: list[tuple[float, str]]) -> list[tuple[float, str]]:
    """(birim fiyat, kaynak) listesi. IQR kuralı: Q1 − 1,5·IQR ile Q3 + 1,5·IQR dışındakiler atılır.
    4'ten az kayıtta çeyrek hesaplanmaz."""
    if len(fiyatlar) < 4:
        return fiyatlar
    q1, _, q3 = statistics.quantiles([f for f, _ in fiyatlar], n=4, method="inclusive")
    pay = 1.5 * (q3 - q1)
    return [(f, k) for f, k in fiyatlar if q1 - pay <= f <= q3 + pay]


def havuz_ozeti(is_turu: str, paket: str, fiyat_temeli: str, miktar: float | None, kayitlar: list[dict], ornek: bool) -> HavuzOzeti:
    """En az 5 kayıt (uç değerler atıldıktan sonra) varsa ortanca gösterilir. Önce son 90 güne bakılır,
    orada 5 kayıt yoksa son 12 aya. 12 aydan eski kayıt kullanılmaz. Anlaşma özetinden gelen kayıt tam sayılır,
    tekliften gelen sadece kararı "normal" ise (pahalı, şüpheli ucuz ve belirsiz teklif kaydedilir ama ortancaya girmez)."""
    is_ = IS_FIYATLARI[is_turu]
    birim = BIRIM_YAZISI[is_["birim"]]
    bolge, en_az = HAVUZ["bolge"], HAVUZ["en_az_kayit"]
    bugun = date.today()
    uygun = [
        k for k in kayitlar
        if k["paket"] == paket and k["fiyat_temeli"] == fiyat_temeli and (bugun - k["tarih"]).days <= HAVUZ["en_eski_gun"]
        and (k["kaynak"] == "anlasma_ozeti" or k["karar"] == "normal")
    ]
    for gun in (HAVUZ["taze_gun"], HAVUZ["en_eski_gun"]):
        fiyatlar = [(havuz_birim_fiyati(is_, k), k["kaynak"]) for k in uygun if (bugun - k["tarih"]).days <= gun]
        kalan = uc_degerleri_at(fiyatlar)
        if len(kalan) >= en_az:
            break
    adi = "Örnek fiyatlar" if ornek else "Gerçek fiyatlar"
    if len(kalan) < en_az:
        return HavuzOzeti(
            shown=False, sample=ornek, count=len(uygun), count_agreements=0, count_offers=0, removed=0, window_days=None, region=bolge,
            median_unit=None, median_total=None, unit=birim,
            text=f"{PAKET_ADLARI[paket]} paket için henüz yeterli {'örnek' if ornek else 'gerçek'} fiyat yok "
            f"({len(uygun)} kayıt, en az {en_az} gerekiyor). Tablodaki fiyat geçerli.",
        )
    ortanca = statistics.median(f for f, _ in kalan)
    anlasma = sum(k == "anlasma_ozeti" for _, k in kalan)
    pencere = "son 90 gün" if gun == HAVUZ["taze_gun"] else "son 12 ay"
    return HavuzOzeti(
        shown=True, sample=ornek, count=len(kalan), count_agreements=anlasma, count_offers=len(kalan) - anlasma,
        removed=len(fiyatlar) - len(kalan), window_days=gun, region=bolge,
        median_unit=int(round(ortanca, -1)),
        median_total=yuz_yuvarla(ortanca * miktar) if miktar else None,
        unit=birim,
        text=f"{adi}: {len(kalan)} kayıt ({anlasma} anlaşma, {len(kalan) - anlasma} teklif), {pencere}, {bolge}",
    )


def havuz_bilgisi(is_turu: str, paket: str, fiyat_temeli: str, miktar: float | None) -> HavuzOzeti | None:
    """İşte hiç gerçek kayıt yoksa örnek veri kullanılır. Veritabanına ulaşılamazsa None."""
    try:
        kayitlar = havuz_kayitlarini_oku(is_turu)
    except pyodbc.Error as hata:
        print("Fiyat havuzu okunamadı:", hata)
        return None
    # Örnek verisi olmayan işte (mutfak dolabı) "Örnek veri" etiketi çıkmaz, gerçek kayıt sayısı (0) yazılır
    ornekler = ornek_kayitlar(is_turu) if not kayitlar else []
    ornek = bool(ornekler)
    return havuz_ozeti(is_turu, paket, fiyat_temeli, miktar, ornekler if ornek else kayitlar, ornek)


@router.get("/fiyat-havuzu", response_model=HavuzOzeti)
def fiyat_havuzu(is_turu: str, paket: str, fiyat_temeli: str = "malzeme_dahil", miktar: float | None = None) -> HavuzOzeti:
    """Paketin havuz ortancası. İşte hiç gerçek kayıt yoksa örnek veri kullanılır. Veritabanına ulaşılamazsa
    boş metin döner, arayüz havuzu göstermez."""
    teklif_istegi_kontrolu(is_turu, paket)
    if fiyat_temeli not in FIYAT_TEMELLERI:
        fiyat_temeli = "malzeme_dahil"
    if miktar is not None and miktar <= 0:
        miktar = None
    return havuz_bilgisi(is_turu, paket, fiyat_temeli, miktar) or HavuzOzeti(
        shown=False, sample=False, count=0, count_agreements=0, count_offers=0, removed=0, window_days=None,
        region=HAVUZ["bolge"], median_unit=None, median_total=None, unit=BIRIM_YAZISI[IS_FIYATLARI[is_turu]["birim"]], text="",
    )


@router.get("/fiyat-havuzu/ilceler")
def havuz_ilceleri() -> list[str]:
    return HAVUZ["ilceler"]


@router.post("/fiyat-havuzu")
def fiyat_havuzuna_ekle(k: HavuzKaydi, istek: Request) -> dict:
    """İsimsiz fiyat kaydı. Birim fiyat paket aralığının alt sınırının yarısından az ya da üst sınırının iki katından
    fazlaysa yazım hatası sayılır, kaydedilmez. Aynı kayıt (iş, paket, miktar, toplam, tarih) ikinci kez açılmaz.
    Sahte kayıtla havuzu doldurmaya karşı bir IP'den günde en fazla 10 yeni kayıt açılır."""
    ip = istemci_ip(istek)
    if HAVUZ_IP_SAYACI.doldu(ip):
        raise HTTPException(429, "Bugün yeterince fiyat ekledin, teşekkürler. Yarın tekrar ekleyebilirsin.")
    teklif_istegi_kontrolu(k.is_turu, k.paket)
    is_ = IS_FIYATLARI[k.is_turu]
    if k.ilce not in HAVUZ["ilceler"]:
        raise HTTPException(400, "İlçe listede yok.")
    bugun = date.today()
    if not bugun - timedelta(days=HAVUZ["en_eski_gun"]) <= k.tarih <= bugun + timedelta(days=1):
        raise HTTPException(400, "Tarih son 12 ay içinde olmalı.")
    k.ekler = [e for e in dict.fromkeys(k.ekler) if e in is_["ek_kalemler"]]
    birim = paket_birim_araligi(is_, k.paket, k.fiyat_temeli)
    if not birim:
        raise HTTPException(400, "Bu işte sadece işçilik fiyatını havuza ekleyemiyoruz.")
    alt, ust = birim
    if not alt * 0.5 <= havuz_birim_fiyati(is_, k.model_dump()) <= ust * 2:
        raise HTTPException(400, "Bu fiyat beklenenden çok farklı, rakamı kontrol et.")
    try:
        eklendi = havuza_kaydet(k)
    except pyodbc.Error as hata:
        print("Fiyat havuza kaydedilemedi:", hata)
        raise HTTPException(503, "Fiyat şu an kaydedilemedi, biraz sonra tekrar dene.")
    if eklendi:
        HAVUZ_IP_SAYACI.ekle(ip)
    return {"ok": True, "duplicate": not eklendi, "message": "Havuza eklendi." if eklendi else "Bu fiyat zaten ekli."}
