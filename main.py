"""Koz backend'i: arıza açıklamasını (ve isteğe bağlı fotoğrafı) alıp Claude ile analiz eder.
Arıza raporundaki parça ve alet fiyatını malzeme_fiyatlari.json'dan hesaplar.
Yeni işlem bölümünde kullanıcının yaptırmak istediği işi anlatır, fiyatı fiyatlar.json'dan hesaplar.

Çalıştırma:
    uvicorn main:app --reload
Arayüz:
    http://127.0.0.1:8000
Deneme sayfası:
    http://127.0.0.1:8000/docs

Soru turu: Model soru sorarsa (needs_more_info: true) istemci aynı açıklama ve fotoğrafı,
modelin sorularını (sorular) ve kullanıcının cevaplarını (cevaplar) aynı sırayla tekrar gönderir.
Bu ikinci istekte model soru sormaz, analizi yapar. /yeni-islem de aynı soru turunu kullanır.

Her başarılı analiz MSSQL'deki Analizler tablosuna kaydedilir (bkz. veritabani/veritabani.sql).
Geçmiş raporlar: GET /gecmis (tüm raporların özeti, kapsam dışı cevaplar hariç), GET /gecmis/{id} (raporun tamamı).

Giriş: POST /kayit ve POST /giris bir anahtar (token) döndürür. İstemci bunu her istekte
"Authorization: Bearer <token>" başlığıyla gönderir. Giriş yapan kişinin analizleri ona bağlanır;
/gecmis ve /profil girişsiz çalışmaz ve sadece o kişinin raporlarını gösterir.
"""

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import statistics
import threading
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

import anthropic
import pyodbc
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

MODEL = "claude-sonnet-5-5"
PROMPT_DOSYASI = Path(__file__).parent / "promptlar" / "ariza_prompt.md"
YENI_PROMPT_DOSYASI = Path(__file__).parent / "promptlar" / "yeni_islem_prompt.md"
TEKLIF_PROMPT_DOSYASI = Path(__file__).parent / "promptlar" / "teklif_prompt.md"
FIYAT_DOSYASI = Path(__file__).parent / "fiyatlar" / "fiyatlar.json"
MALZEME_FIYAT_DOSYASI = Path(__file__).parent / "fiyatlar" / "malzeme_fiyatlari.json"
ORNEK_HAVUZ_DOSYASI = Path(__file__).parent / "fiyatlar" / "ornek_havuz.json"
ARAYUZ_KLASORU = Path(__file__).parent / "frontend" / "dist"
ARAYUZ_DOSYASI = ARAYUZ_KLASORU / "index.html"
FOTO_TURLERI = {"image/jpeg", "image/png", "image/webp"}
MAKS_FOTO_BOYUTU = 5 * 1024 * 1024
# Ustanın teklifi fotoğraf, PDF ya da yapıştırılmış yazı olabilir
TEKLIF_DOSYA_TURLERI = FOTO_TURLERI | {"application/pdf"}
MAKS_PDF_BOYUTU = 10 * 1024 * 1024
MAKS_TEKLIF_METNI = 10_000
# Sadece fotoğraf gönderilince modele giden cümleler; kullanıcıya gösterilmez, veritabanına yazılmaz
FOTO_ACIKLAMASI = "Fotoğraftaki arızayı analiz et."
YENI_FOTO_ACIKLAMASI = (
    "Kullanıcı sadece işin yapılacağı yerin fotoğrafını gönderdi. Fotoğraftan yapılacak işi anla; "
    "iş belli değilse ne yaptırmak istediğini sor."
)
# Geçmiş listesine ve rapor sayısına kapsam dışı cevaplar girmez
GECMIS_KOSULU = "SoruSoruldu = 0 AND ISNULL(Kategori, '') <> 'kapsam_disi'"

load_dotenv(Path(__file__).parent / ".env")
if not os.environ.get("ANTHROPIC_API_KEY"):
    raise RuntimeError("API anahtarı bulunamadı. .env dosyasında ANTHROPIC_API_KEY=... satırı olmalı.")
DB_BAGLANTI = os.environ.get("DB_BAGLANTI")
if not DB_BAGLANTI:
    raise RuntimeError("Veritabanı bağlantısı bulunamadı. .env dosyasında DB_BAGLANTI=... satırı olmalı.")

MALZEME_FIYATLARI = json.loads(MALZEME_FIYAT_DOSYASI.read_text(encoding="utf-8"))
# Model price_key olarak sadece tablodaki anahtarları kullanabilsin diye anahtarlar prompt'un sonuna eklenir
MALZEME_ANAHTARLARI = "\n".join(
    f"- `{k}`: {v['ad']}" for k, v in MALZEME_FIYATLARI.items() if not k.startswith("_")
)
SYSTEM_PROMPT = (
    PROMPT_DOSYASI.read_text(encoding="utf-8")
    + "\n\n## Fiyat tablosu anahtarları (`price_key` için)\n\n" + MALZEME_ANAHTARLARI
)
FIYATLAR = json.loads(FIYAT_DOSYASI.read_text(encoding="utf-8"))
# Fiyat tablosundaki işler (_aciklama, _tarih ve genel_kazik_listesi iş değildir)
IS_FIYATLARI = {k: v for k, v in FIYATLAR.items() if isinstance(v, dict) and "paketler" in v}
PAKET_SIRASI = ("ekonomik", "orta", "iyi")
# Model extras alanında sadece tablodaki ek kalem anahtarlarını kullanabilsin diye iş iş prompt'un sonuna eklenir
EK_KALEM_ANAHTARLARI = "\n".join(
    f"- `{is_anahtari}`: " + ", ".join(f"`{k}` ({e['ad']})" for k, e in is_["ek_kalemler"].items())
    for is_anahtari, is_ in IS_FIYATLARI.items()
)
# advice önerilen paketin malzemesiyle çelişmesin diye her paketin malzemesi de prompt'a eklenir (fiyat eklenmez)
PAKET_MALZEMELERI = "\n".join(
    f"- `{is_anahtari}`:\n"
    + "\n".join(f"  - `{pk}` = {is_['paketler'][pk]['tanim']} ({', '.join(is_['paketler'][pk]['malzeme'])})" for pk in PAKET_SIRASI)
    for is_anahtari, is_ in IS_FIYATLARI.items()
)
YENI_SYSTEM_PROMPT = (
    YENI_PROMPT_DOSYASI.read_text(encoding="utf-8")
    + "\n\n## Ek kalem anahtarları (`extras` için)\n\n" + EK_KALEM_ANAHTARLARI
    + "\n\n## Paket malzemeleri (`recommended_package` ve `advice` için)\n\n" + PAKET_MALZEMELERI
)
# Teklif okuma: işe göre kapsam anahtarları kullanıcı mesajında gider (bkz. /teklif-kontrol)
TEKLIF_SYSTEM_PROMPT = TEKLIF_PROMPT_DOSYASI.read_text(encoding="utf-8")
# Kasım–Mart kış sayılır (mevsim notu için)
KIS_AYLARI = {11, 12, 1, 2, 3}
# Fiyat tablosu KDV hariç; KDV dahil tutarlar karşılaştırmada KDV hariçe çevrilir
KDV_ORANI = FIYATLAR["kdv_orani"]
HAVUZ = FIYATLAR["fiyat_havuzu"]
# Bir işte hiç gerçek kayıt yokken "Örnek veri" etiketiyle gösterilen kayıtlar
ORNEK_HAVUZ = json.loads(ORNEK_HAVUZ_DOSYASI.read_text(encoding="utf-8"))["kayitlar"]
client = anthropic.Anthropic()  # ANTHROPIC_API_KEY ortam değişkeninden okunur
app = FastAPI(title="Koz")


class Malzeme(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item: str
    price_key: str | None
    quantity: int = Field(ge=1)


class MaliyetKalemi(BaseModel):
    item: str
    quantity: int
    kind: Literal["parca", "alet"]
    min: int
    max: int


class ArizaMaliyeti(BaseModel):
    """Backend'in malzeme fiyat tablosundan hesapladığı maliyet. Model bu alanı doldurmaz."""

    lines: list[MaliyetKalemi]
    parts_min: int
    parts_max: int
    tools_min: int
    tools_max: int
    unpriced: list[str]
    note: str
    price_date: str


class ArizaRaporu(BaseModel):
    """CLAUDE.md'deki çıktı şeması. Bu şemaya uymayan cevap kullanıcıya gösterilmez."""

    model_config = ConfigDict(extra="forbid")

    category: Literal["su_tesisati", "nem_kuf", "beyaz_esya", "elektrik", "gaz", "kapsam_disi"] | None
    emergency: bool
    needs_more_info: bool
    questions: list[str] = Field(max_length=3)
    problem: str | None
    possible_causes: list[str]
    confidence: Literal["dusuk", "orta", "yuksek"] | None
    risk_level: Literal["dusuk", "orta", "yuksek", "acil"] | None
    risk_reason: str | None
    difficulty: int | None = Field(ge=0, le=100)
    parts_and_tools: list[Malzeme]
    steps: list[str]
    # Model yazmaz (structured outputs şemasında yok), backend doldurur
    estimated_cost: ArizaMaliyeti | None = None
    recommendation: Literal["kendin_yap", "usta_onerilir", "usta_gerekli", "acil_profesyonel"] | None
    safety_warning: str | None


class Miktar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: float | None = Field(gt=0)
    # m: tül metre (mutfak dolabı, alt ve üst dolap birlikte)
    unit: Literal["m2", "adet", "m"] | None


class MalzemeSecenegi(BaseModel):
    model_config = ConfigDict(extra="forbid")

    option: str
    notes: str


class Maliyet(BaseModel):
    """Backend'in fiyat tablosundan hesapladığı maliyet. Model bu alanı doldurmaz."""

    min: int
    max: int
    unit_price: list[int]
    unit: str
    price_basis: Literal["sadece_iscilik", "malzeme_dahil"]
    note: str
    price_date: str


class FiyatKaynagi(BaseModel):
    name: str
    url: str
    date: str
    value: str


class PaketSatiri(BaseModel):
    """Bir paketin bir fiyat satırı. Fayansta tek usta ve kurumsal firma ayrı satırdır."""

    who: Literal["tek_usta", "kurumsal"] | None
    # Miktar belli olmasa da birim fiyat gösterilir
    unit_price: list[int]
    unit: str
    cost: Maliyet | None
    source_count: int
    # Kaynaklar örtüşmüyor, aralık daraltılmadı (ekranda "aralık geniş")
    wide: bool = False
    # Kaynakların bir kısmı açılamadı ya da doğrulanamadı, kalan kaynak az (ekranda "kaynak sınırlı")
    limited: bool = False
    sources: list[FiyatKaynagi]


class Paket(BaseModel):
    """Ekonomik / Orta / İyi paketlerinden biri. Tamamı fiyatlar.json'dan gelir."""

    key: Literal["ekonomik", "orta", "iyi"]
    title: str
    for_whom: str
    materials: list[str]
    # Bir önceki pakete göre fark (ekonomikte yok)
    difference: str | None
    rows: list[PaketSatiri]


class EkKalem(BaseModel):
    key: str
    name: str
    unit: str
    price: list[int] | None


class UstayaSoru(BaseModel):
    question: str
    if_no: str


class EkKalemDayanagi(BaseModel):
    """Bir ek kalemin dayanağı: kullanıcının sözünden kısa alıntı ya da "fotograf"."""

    key: str
    quote: str


class YeniIslemRaporu(BaseModel):
    """yeni_islem_prompt.md'deki çıktı şeması. cost alanını backend doldurur."""

    model_config = ConfigDict(extra="forbid")

    job_type: Literal[
        "boya", "laminat_parke", "fayans", "ic_kapi", "cam_balkon", "pvc_pencere", "mutfak_dolabi",
        "diger", "ariza", "kapsam_disi",
    ] | None
    # Backend fiyat tablosuna göre belirler
    in_price_table: bool = False
    needs_more_info: bool
    questions: list[str] = Field(max_length=3)
    # Sadece tablo dışı işte (diger): kısa iş adı ve teklif kontrolünde dahil/hariç diye bakılacak kapsam kalemleri
    job_name: str | None = None
    scope: str | None
    quantity: Miktar
    price_basis: Literal["sadece_iscilik", "malzeme_dahil"] | None
    # Arayüzde gösterilmediği için prompt'tan çıkarıldı, eski cevaplar için kaldı
    material_options: list[MalzemeSecenegi] = []
    technical_details: list[str] = []
    work_steps: list[str]
    questions_for_contractor: list[str] = []
    red_flags: list[str] = []
    duration: str | None
    cost: Maliyet | None = None
    assumptions: list[str]
    safety_warning: str | None
    scope_items: list[str] = []
    # Modelin seçtikleri; backend geçersiz olanları düzeltir (paketleri_hesapla)
    recommended_package: str | None = None
    advice: str | None = None
    extras: list[str] = []
    # Her ek kalemin dayanağı: kullanıcının sözünden kısa alıntı ya da "fotograf". Dayanağı tutmayan kalem atılır
    # Liste, sözlük değil: structured outputs anahtarı belli olmayan sözlüğü boş {} ile sınırlıyor
    extras_evidence: list[EkKalemDayanagi] = []
    personal_note: str | None = None
    # Fiyat tablosunun tarihi; miktar olmasa da gösterilir (backend doldurur)
    price_date: str | None = None
    extra_questions: list[UstayaSoru] = []
    # Aşağıdakileri backend fiyatlar.json'dan doldurur; model yazmaz, yazdıysa silinir
    packages: list[Paket] = []
    extra_items: list[EkKalem] = []
    contractor_questions: list[UstayaSoru] = []
    surprise_margin: str | None = None
    season_note: str | None = None
    handover_checklist: list[str] = []


def satir_maliyeti(satir: dict, is_: dict, miktar: Miktar, istenen: str) -> Maliyet | None:
    """Bir paket satırının toplam fiyatı. Miktar yoksa ya da birim uymuyorsa sadece birim fiyat verilemez, boş döner."""
    if miktar.value is None or miktar.unit != is_["birim"]:
        return None
    temel, not_ = istenen, is_["not"]
    if satir.get(temel) is None:
        # Bu işte sadece işçilik fiyatı yok (örn. pencere montajla birlikte satılır)
        temel = "malzeme_dahil"
        not_ = "Bu iş için sadece işçilik fiyatı yok, malzeme dahil fiyat gösterildi. " + not_
    alt, ust = satir[temel]
    return Maliyet(
        # En yakın 100 TL'ye yuvarlanır
        min=int(round(alt * miktar.value, -2)),
        max=int(round(ust * miktar.value, -2)),
        unit_price=[alt, ust],
        unit=is_["birim"],
        price_basis=temel,
        note=not_,
        price_date=fiyat_tarihi(is_),
    )


def fiyat_tarihi(is_: dict) -> str:
    """Sonradan eklenen işin kendi tarama tarihi olabilir (mutfak dolabı), yoksa tablonun tarihi."""
    return is_.get("tarih", FIYATLAR["_tarih"])


# "TL", "₺" ya da "lira" geçen cümle fiyat sayılır (örn. "yaklaşık 5.000 TL", "5 bin lira")
FIYAT_IFADESI = re.compile(r"₺|(?<![^\W\d_])TL\b|\blira", re.IGNORECASE)


def fiyat_cumlelerini_sil(metin: str | None) -> str | None:
    """Model rakam yazmamalı; serbest metinde fiyat geçen cümle silinir. Geriye bir şey kalmazsa None döner."""
    if not metin:
        return metin
    cumleler = re.split(r"(?<=[.!?])\s+", metin.strip())
    kalan = " ".join(c for c in cumleler if not FIYAT_IFADESI.search(c)).strip()
    return kalan or None


def noktali_virgulsuz(metin: str | None) -> str | None:
    """Metinlerde noktalı virgül istenmiyor: model yine de yazdıysa "; " virgüle çevrilir."""
    if not metin:
        return metin
    return re.sub(r"\s*;\s*", ", ", metin).strip(" ,")


# Tablo dışı işte kapsam kalemi sayısı ve uzunluğu (teklif kontrolü ve anlaşma özeti bunları geri gönderir)
MAKS_KAPSAM = 8
MAKS_KAPSAM_ADI = 80


def kapsam_kalemlerini_temizle(kalemler: list[str]) -> list[str]:
    temiz = []
    for k in kalemler:
        k = fiyat_cumlelerini_sil(noktali_virgulsuz(" ".join(str(k).split())))
        if k and k not in temiz:
            temiz.append(k.rstrip(".")[:MAKS_KAPSAM_ADI])
    return temiz[:MAKS_KAPSAM]


def serbest_metni_temizle(rapor: YeniIslemRaporu) -> None:
    """Serbest metinde fiyat cümlesi ve noktalı virgül kalmaz. Sorusu ya da hayırsa kısmı boş kalan madde atılır.
    TL kontrolü advice, personal_note, özel sorular, iş adı ve kapsam kalemlerinde yapılır."""
    nv = noktali_virgulsuz
    rapor.advice = fiyat_cumlelerini_sil(nv(rapor.advice))
    rapor.personal_note = fiyat_cumlelerini_sil(nv(rapor.personal_note))
    rapor.job_name = (fiyat_cumlelerini_sil(nv(rapor.job_name)) or "")[:40] or None
    rapor.scope, rapor.duration, rapor.safety_warning = nv(rapor.scope), nv(rapor.duration), nv(rapor.safety_warning)
    rapor.work_steps = [nv(x) for x in rapor.work_steps if x]
    rapor.assumptions = [nv(x) for x in rapor.assumptions if x]
    rapor.questions = [nv(x) for x in rapor.questions if x]
    rapor.technical_details = [nv(x) for x in rapor.technical_details if x]
    for m in rapor.material_options:
        m.option, m.notes = nv(m.option) or "", nv(m.notes) or ""
    rapor.scope_items = kapsam_kalemlerini_temizle(rapor.scope_items)
    temiz = []
    for q in rapor.extra_questions:
        soru, hayirsa = fiyat_cumlelerini_sil(nv(q.question)), fiyat_cumlelerini_sil(nv(q.if_no))
        if soru and hayirsa:
            temiz.append(UstayaSoru(question=soru, if_no=hayirsa))
    rapor.extra_questions = temiz


def paketleri_hesapla(rapor: YeniIslemRaporu, bina_yasi: str = "", ay: int | None = None) -> None:
    """Fiyatı, paketleri, ek kalemleri, ustaya sor maddelerini ve kazık listesini model değil tablo belirler.

    Paket değiştirmek yeni model çağrısı gerektirmesin diye üç paketin fiyatı birden hesaplanır.
    Önerilen paketi ve ek kalemleri model seçer; geçersiz seçim düzeltilir, uydurma anahtar atılır.
    cost ve questions_for_contractor eski arayüz için doldurulur.
    Sabit bilgiler (sürpriz payı, ödeme, mevsim, teslim listesi) de tablodan gelir; ay verilmezse bugünün ayı alınır.
    """
    is_ = IS_FIYATLARI.get(rapor.job_type or "")
    ay = ay or date.today().month
    rapor.in_price_table = is_ is not None
    rapor.cost = None
    rapor.price_date = fiyat_tarihi(is_) if is_ is not None else None
    rapor.packages, rapor.extra_items, rapor.contractor_questions = [], [], []
    rapor.surprise_margin, rapor.season_note = None, None
    rapor.handover_checklist = []
    sabit_sorular = [UstayaSoru(question=q["soru"], if_no=q["hayirsa"]) for q in FIYATLAR["sabit_ustaya_sor"]]
    # Serbest metinde fiyat geçen cümle silinir; "Senin durumuna özel" sorular en fazla 2 tane
    serbest_metni_temizle(rapor)
    rapor.extra_questions = rapor.extra_questions[:2]
    ozel_sorular = [q.question for q in rapor.extra_questions]
    if is_ is None:
        rapor.recommended_package, rapor.extras = None, []
        rapor.questions_for_contractor = ozel_sorular
        rapor.red_flags = []
        # Fiyatı olmayan tadilat işinde de sabit genel liste ve sabit sorular gösterilir.
        # İş adı ve kapsam kalemleri sadece burada kalır (teklif kontrolü ve anlaşma özeti için)
        if rapor.job_type != "diger":
            rapor.job_name, rapor.scope_items = None, []
        if rapor.job_type == "diger":
            rapor.red_flags = list(FIYATLAR["genel_kazik_listesi"])
            rapor.contractor_questions = sabit_sorular
            rapor.questions_for_contractor = ozel_sorular + [q.question for q in sabit_sorular]
        return
    rapor.job_name, rapor.scope_items = None, []
    istenen = rapor.price_basis or "malzeme_dahil"
    for anahtar in PAKET_SIRASI:
        p = is_["paketler"][anahtar]
        rapor.packages.append(Paket(
            key=anahtar,
            title=p["tanim"],
            for_whom=p["kime"],
            materials=p["malzeme"],
            difference=p.get("fark"),
            rows=[
                PaketSatiri(
                    who=s["kim_yapar"],
                    unit_price=s[istenen] or s["malzeme_dahil"],
                    unit=is_["birim"],
                    cost=satir_maliyeti(s, is_, rapor.quantity, istenen),
                    source_count=s["kaynak_sayisi"],
                    wide=s.get("aralik_genis", False),
                    limited=s.get("kaynak_sinirli", False),
                    sources=[FiyatKaynagi(name=k["ad"], url=k["url"], date=k["tarih"], value=k["deger"]) for k in s["kaynaklar"]],
                )
                for s in p["satirlar"]
            ],
        ))
    if rapor.recommended_package not in PAKET_SIRASI:
        rapor.recommended_package = is_["onerilen_paket"]
    onerilen = next(p for p in rapor.packages if p.key == rapor.recommended_package)
    rapor.cost = onerilen.rows[0].cost
    # Sadece modelin metinde ya da fotoğrafta gördüğü ek kalemler gösterilir; tabloda olmayan anahtar atılır
    rapor.extras = [k for k in dict.fromkeys(rapor.extras) if k in is_["ek_kalemler"]]
    rapor.extra_items = [
        EkKalem(key=k, name=is_["ek_kalemler"][k]["ad"], unit=is_["ek_kalemler"][k]["birim"], price=is_["ek_kalemler"][k]["fiyat"])
        for k in rapor.extras
    ]
    # İşe özel sorular, ardından her işte sorulan keşif ve garanti soruları
    rapor.contractor_questions = [UstayaSoru(question=q["soru"], if_no=q["hayirsa"]) for q in is_["ustaya_sor"]] + sabit_sorular
    rapor.questions_for_contractor = [q.question for q in rapor.contractor_questions] + ozel_sorular
    # "Dikkat et" modele bırakılmaz: işin elle hazırlanmış kazık listesi
    rapor.red_flags = list(is_["kazik_listesi"])
    # Sabit bilgiler: eski binada sürpriz payı yüksek, teslim listesi işe göre, mevsim notu aya göre
    pay = FIYATLAR["surpriz_payi"]
    rapor.surprise_margin = pay["eski_bina"] if bina_yasi == "25 yıldan eski" else pay["normal"]
    rapor.season_note = FIYATLAR["mevsim_notlari"][is_["mevsim_grubu"]]["kis" if ay in KIS_AYLARI else "yaz"]
    rapor.handover_checklist = list(is_["teslim_listesi"])


class ToplamKontrolu(BaseModel):
    """Girilen toplamın önerilen aralıkla kıyası. Sadece ekranda gösterilir, ustaya giden metne girmez."""

    # cok_dusuk / cok_yuksek: büyük olasılıkla yazım hatası (eksik ya da fazla sıfır), havuz düğmesi gizlenir
    level: Literal["cok_yuksek", "yuksek", "dusuk", "cok_dusuk", "normal"]
    text: str


class AnlasmaOzeti(BaseModel):
    """Ustaya gönderilecek anlaşma özeti. Şablonla, fiyatlar.json'dan ve kullanıcının girdiklerinden üretilir; model yazmaz."""

    title: str
    # Usta adı ya da telefon yazıldıysa "Taraflar" maddesi (metinde 0. madde), yazılmadıysa yok
    parties: str | None
    items: list[str]
    # Ödeme maddesi: teklifte ustanın yazdığı ya da kullanıcının düzenlediği metin, olduğu gibi. Boşsa "Belirtilmedi"
    payment: str
    total_check: ToplamKontrolu | None
    # WhatsApp'a gidecek metin
    text: str


PAKET_ADLARI = {"ekonomik": "Ekonomik", "orta": "Orta", "iyi": "İyi"}
BIRIM_YAZISI = {"m2": "m²", "adet": "adet", "m": "metre"}
FIYAT_TEMELLERI = ("sadece_iscilik", "malzeme_dahil")
KDV_DURUMLARI = ("dahil", "haric", "belirtilmemis")
# Toplam ya da teklif önerilen aralığın %15'ten fazla dışındaysa uyarılır
ARALIK_PAYI = 0.15
# Malzeme adı cümle içinde küçük harfle başlar; özel addan gelen sıfatlar büyük kalır
BUYUK_KALAN = ("Amerikan",)
# Ödeme şartı yazılmamışsa anlaşma özetinde
VARSAYILAN_ODEME = "Belirtilmedi"
MAKS_ODEME_METNI = 150


def tl_yazisi(n: int) -> str:
    return f"{n:,}".replace(",", ".") + " TL"


def kucuk_harf(metin: str) -> str:
    """Türkçe küçük harf: Python'un lower()'ı "İ" harfini noktalı "i̇" yapar."""
    return metin.replace("İ", "i").replace("I", "ı").lower()


def ilk_harf_kucuk(metin: str) -> str:
    """"Standart şilte" -> "standart şilte". "AC3 laminat" gibi kısaltmayla ve özel adla başlayan değişmez."""
    ilk = metin.split(" ", 1)[0]
    if ilk.startswith(BUYUK_KALAN) or (len(ilk) > 1 and not ilk[1:].islower()):
        return metin
    return kucuk_harf(metin[0]) + metin[1:]


def sayi_yazisi(n: float) -> str:
    return f"{n:g}".replace(".", ",")


def kdv_haric(tutar: int, kdv: str) -> int:
    """KDV dahil tutarın KDV hariç karşılığı (fiyat tablosu KDV hariç). Hariç ya da belirtilmemişse olduğu gibi."""
    return int(round(tutar / (1 + KDV_ORANI / 100))) if kdv == "dahil" else tutar


def yuz_yuvarla(x: float) -> int:
    """En yakın 100 TL, yarım yukarı (round() 1.850'yi 1.800 yapar)."""
    return int(x / 100 + 0.5) * 100


def gerekirse_mi(is_: dict, anahtar: str) -> bool:
    """Sadece yerinde görülürse gereken kalem (şap, çatlak tamiri, vinç vb.)."""
    return bool(is_["ek_kalemler"].get(anahtar, {}).get("gerekirse"))


def kapsam_konulari(is_: dict) -> dict[str, str]:
    """Teklifte dahil/hariç diye bakılan konular: ek kalemler ve ustaya sor maddelerinden gelen kapsam_ek."""
    return {k: e["ad"] for k, e in is_["ek_kalemler"].items()} | is_.get("kapsam_ek", {})


def ek_tahmini(is_: dict, anahtar: str, miktar: float | None) -> list[int] | None:
    """Ek kalemin tahmini fiyatı. İşin biriminde fiyatı varsa miktarla çarpılır, iş başına fiyat olduğu gibi alınır.
    Fiyatı olmayan, metre ya da adetle sayılan (miktarı bilinmeyen) kalemde None döner."""
    e = is_["ek_kalemler"].get(anahtar)
    if not e or not e["fiyat"]:
        return None
    alt, ust = e["fiyat"]
    if e["birim"] == "is":
        return [alt, ust]
    if e["birim"] == is_["birim"] and miktar:
        return [int(round(alt * miktar, -2)), int(round(ust * miktar, -2))]
    return None


def paket_birim_araligi(is_: dict, paket: str, fiyat_temeli: str) -> list[int]:
    """Paketin ek kalemsiz birim fiyat aralığı; fayansta iki satırın en düşüğü ve en yükseği."""
    fiyatlar = [s.get(fiyat_temeli) or s["malzeme_dahil"] for s in is_["paketler"][paket]["satirlar"]]
    return [min(f[0] for f in fiyatlar), max(f[1] for f in fiyatlar)]


def beklenen_aralik(is_: dict, paket: str, miktar: float | None, fiyat_temeli: str, dahil: list[str]) -> list[int] | None:
    """Paketin toplam aralığı ve dahil ek kalemlerin tahmini. Fayansta tek usta ve kurumsal satırların
    en düşüğü ile en yükseği alınır. Miktar yoksa karşılaştırma yapılamaz."""
    if not miktar:
        return None
    alt, ust = (x * miktar for x in paket_birim_araligi(is_, paket, fiyat_temeli))
    for k in dahil:
        tahmin = ek_tahmini(is_, k, miktar)
        if tahmin:
            alt, ust = alt + tahmin[0], ust + tahmin[1]
    return [int(round(alt, -2)), int(round(ust, -2))]


def toplam_kontrolu(toplam: int | None, aralik: list[int] | None) -> ToplamKontrolu | None:
    """toplam KDV hariç karşılıktır. Aralık altının yarısından az ya da üstünün iki katından fazlası yazım hatası sayılır."""
    if not toplam or not aralik:
        return None
    alt, ust = aralik
    if toplam < alt * 0.5:
        return ToplamKontrolu(level="cok_dusuk", text="Bu toplam beklenenden çok düşük. Rakamı kontrol et, bir sıfır eksik olabilir.")
    if toplam > ust * 2:
        return ToplamKontrolu(level="cok_yuksek", text="Bu toplam beklenenden çok yüksek. Rakamı kontrol et, fazladan bir sıfır olabilir.")
    if toplam > ust * (1 + ARALIK_PAYI):
        fark = round((toplam / ust - 1) * 100)
        return ToplamKontrolu(level="yuksek", text=f"Bu toplam önerdiğimiz aralığın %{fark} üstünde. Fiyata dahil olanları tekrar sor.")
    if toplam < alt * (1 - ARALIK_PAYI):
        return ToplamKontrolu(
            level="dusuk",
            text="Bu toplam aralığın altında. Malzeme ya da kapsam eksik olabilir, 'dahil değil' maddelerini kontrol et.",
        )
    return ToplamKontrolu(level="normal", text="Toplam önerdiğimiz aralıkta.")


def fiyatsiz_konular(kalemler: list[str]) -> dict[str, str]:
    """Tablo dışı işin kapsam kalemleri: raporun scope_items sırasıyla k1, k2, ... anahtarları.
    Arayüz aynı sırayla aynı anahtarları üretir (boş kalem anahtarı kaydırmaz)."""
    konular = {}
    for i, k in enumerate(kalemler[:MAKS_KAPSAM], 1):
        ad = kapsam_kalemlerini_temizle([k])
        if ad:
            konular[f"k{i}"] = ad[0]
    return konular


def anlasma_ozeti_hazirla(
    is_turu: str, paket: str, miktar: float | None, ekler: list[str], fiyat_temeli: str,
    baslangic: date | None, bitis: date | None, toplam: int | None,
    kullanici_adi: str = "", usta_adi: str = "", telefon: str = "",
    netlesecek: list[str] | None = None, garanti_yil: float | None = None, kdv: str = "belirtilmemis",
    kapsam: list[str] | None = None, is_adi: str = "", birim: str | None = None, odeme: str = "",
) -> AnlasmaOzeti:
    """Rapordaki (ya da kontrol edilen teklifteki) iş, paket ve ek kalemlerden 10 maddelik özet.
    Boş bırakılan tarih ve toplam "____" olarak kalır. Teklifte yazılmamış konular "netleşecek" maddesine girer.
    Tablo dışı işte (diger) paket yok: kapsam kalemleri rapordan gelir, toplam kontrolü yapılmaz.
    Ödeme maddesine ustanın teklifteki şartı ya da kullanıcının yazdığı metin olduğu gibi girer, boşsa "Belirtilmedi"."""
    fiyatli = is_turu in IS_FIYATLARI
    if fiyatli:
        is_ = IS_FIYATLARI[is_turu]
        konular = kapsam_konulari(is_)
        ad, birim_yazisi = is_["ad"], BIRIM_YAZISI[is_["birim"]]
    else:
        konular = fiyatsiz_konular(kapsam or [])
        ad, birim_yazisi = is_adi or "Tadilat işi", BIRIM_YAZISI.get(birim or "")
    secili = [k for k in dict.fromkeys(ekler) if k in konular]
    belirsiz = [k for k in dict.fromkeys(netlesecek or []) if k in konular and k not in secili]
    # Fiyatlı işte dahil olmayan ek kalemler, tablo dışı işte teklifte hariç yazılmış kapsam kalemleri
    haric_adlari = {k: e["ad"] for k, e in is_["ek_kalemler"].items()} if fiyatli else konular
    haric = [kucuk_harf(a) for k, a in haric_adlari.items() if k not in secili and k not in belirsiz]
    bos = "____"

    # Tablo KDV hariç: KDV dahil toplam KDV hariç karşılığıyla kıyaslanır. Tablo dışı işte kıyas yok
    kontrol = (
        toplam_kontrolu(toplam and kdv_haric(toplam, kdv), beklenen_aralik(is_, paket, miktar, fiyat_temeli, secili))
        if fiyatli else None
    )
    odeme = odeme or VARSAYILAN_ODEME

    dahil = ["işçilik"] + (["malzeme"] if fiyat_temeli != "sadece_iscilik" else []) + [kucuk_harf(konular[k]) for k in secili]
    malzeme = (
        f"Paket: {PAKET_ADLARI[paket]}, {', '.join(ilk_harf_kucuk(m) for m in is_['paketler'][paket]['malzeme'])}. "
        "Marka ve model yazılı belirtilecek."
        if fiyatli else "Malzeme: marka ve model yazılı belirtilecek."
    )
    maddeler = [
        f"İş: {ad}, " + (f"{sayi_yazisi(miktar)} {birim_yazisi}." if miktar and birim_yazisi else "miktar keşifte belirlenecek."),
        malzeme,
        "Fiyata dahil: " + ", ".join(dahil) + ".",
    ]
    if haric:
        maddeler.append("Fiyata dahil değil, gerekirse ayrıca yazılı fiyat verilecek: " + ", ".join(haric) + ".")
    if belirsiz:
        maddeler.append("Teklifte yazılmayan, anlaşmadan önce yazılı netleşecek: " + ", ".join(kucuk_harf(konular[k]) for k in belirsiz) + ".")
    maddeler += [
        f"Başlangıç: {baslangic.strftime('%d.%m.%Y') if baslangic else bos}, bitiş: {bitis.strftime('%d.%m.%Y') if bitis else bos}.",
        f"Anlaşılan toplam: {tl_yazisi(toplam) if toplam else bos}"
        + (f" (KDV {'dahil' if kdv == 'dahil' else 'hariç'})." if toplam and kdv in ("dahil", "haric") else "."),
        # Kullanıcının yazdığı şart olduğu gibi girer, sadece sonunda nokta yoksa eklenir
        f"Ödeme: {odeme if odeme.endswith(('.', '!', '?')) else odeme + '.'}",
        "Ek iş ve malzeme değişikliği sadece yazılı onayla yapılır.",
        # Teklifte 1 yıldan uzun garanti yazıyorsa o süre yazılır
        f"İşçilik garantisi {sayi_yazisi(garanti_yil)} yıl, yazılı olarak verilir." if garanti_yil and garanti_yil > 1
        else "İşçilik garantisi en az 1 yıl, yazılı olarak verilir.",
        "Malzeme ve işçilik için fiş ya da fatura verilir.",
    ]
    karsi_taraf = ", ".join(x for x in (usta_adi, telefon) if x)
    taraflar = None
    if karsi_taraf:
        taraflar = f"Taraflar: {kullanici_adi} – {karsi_taraf}" if kullanici_adi else f"Taraflar: {karsi_taraf}"
    baslik = f"Anlaşma özeti: {ad}"
    satirlar = ([f"0. {taraflar}"] if taraflar else []) + [f"{i}. {m}" for i, m in enumerate(maddeler, 1)]
    return AnlasmaOzeti(
        title=baslik,
        parties=taraflar,
        items=maddeler,
        payment=odeme,
        total_check=kontrol,
        text=baslik + "\n\n" + "\n".join(satirlar),
    )


def ariza_maliyeti_hesapla(rapor: ArizaRaporu) -> ArizaMaliyeti | None:
    """Parça fiyatını model değil tablo belirler. Tabloda olmayan parçalar unpriced listesine girer."""
    if not rapor.parts_and_tools:
        return None
    kalemler, fiyatsiz = [], []
    for m in rapor.parts_and_tools:
        fiyat = MALZEME_FIYATLARI.get(m.price_key or "")
        if m.price_key is None or m.price_key.startswith("_") or fiyat is None:
            fiyatsiz.append(m.item)
            continue
        alt, ust = fiyat["fiyat"]
        kalemler.append(MaliyetKalemi(
            item=m.item, quantity=m.quantity, kind=fiyat["tur"], min=alt * m.quantity, max=ust * m.quantity,
        ))
    if not kalemler:
        return None
    parcalar = [k for k in kalemler if k.kind == "parca"]
    aletler = [k for k in kalemler if k.kind == "alet"]
    return ArizaMaliyeti(
        lines=kalemler,
        parts_min=sum(k.min for k in parcalar),
        parts_max=sum(k.max for k in parcalar),
        tools_min=sum(k.min for k in aletler),
        tools_max=sum(k.max for k in aletler),
        unpriced=fiyatsiz,
        note="Yaklaşık perakende fiyatlardır (İstanbul, KDV dahil). Aletler evde varsa ayrıca alınmaz.",
        price_date=MALZEME_FIYATLARI["_tarih"],
    )


def kullanici_metni(aciklama: str) -> str:
    """Eski kayıtlarda sadece fotoğraflı analizin açıklaması model cümlesiyle tutuluyordu; kullanıcıya boş gösterilir."""
    return "" if aciklama == FOTO_ACIKLAMASI else aciklama


def json_ayikla(metin: str) -> dict:
    temiz = metin.strip()
    # Model JSON'u ```json ... ``` içine koyarsa çıkar
    if temiz.startswith("```"):
        temiz = temiz.split("\n", 1)[1].rsplit("```", 1)[0]
    return json.loads(temiz)


def soru_turunu_ekle(aciklama: str, sorular: list[str], cevaplar: list[str], son_cumle: str) -> str:
    satirlar = [f"Soru: {s.strip()}\nCevap: {c.strip()}" for s, c in zip(sorular, cevaplar)]
    return (
        aciklama + "\n\nSorduğun sorular ve kullanıcının cevapları:\n" + "\n".join(satirlar)
        + "\n\nSoru turu tamamlandı. Tekrar soru sorma, " + son_cumle
    )


# Hesabım'daki ustalık ve ev bilgileri (tarayıcıda tutulur, istekle gelir). Sadece bilinen seçenekler kabul edilir.
PROFIL_SECENEKLERI = {
    "ustalik": ("Ev işlerinde ustalığı", ["Hiç anlamam", "Biraz elim yatkın", "İyi anlarım", "Ustayım"]),
    "oturma": ("Oturma", ["Kiracı", "Ev sahibi"]),
    "kat": ("Kat", ["Ara kat", "En üst kat", "Zemin kat", "Müstakil"]),
    "bina_yasi": ("Binanın yaşı", ["10 yıldan yeni", "10–25 yıl", "25 yıldan eski", "Bilmiyorum"]),
    "isinma": ("Isınma", ["Kombi", "Kalorifer", "Klima", "Soba"]),
}


def profili_ekle(aciklama: str, **profil: str) -> str:
    """Seçilmiş profil bilgilerini modele giden metnin sonuna ekler; hiçbiri yoksa metin değişmez."""
    satirlar = [
        f"- {baslik}: {profil[alan]}"
        for alan, (baslik, secenekler) in PROFIL_SECENEKLERI.items()
        if profil.get(alan) in secenekler
    ]
    if not satirlar:
        return aciklama
    return aciklama + "\n\nKullanıcı bilgisi (Hesabım'dan):\n" + "\n".join(satirlar)


def ev_bilgisi_var(**ev: str) -> bool:
    """Hesabım'daki ev sorularından (oturma, kat, bina yaşı, ısınma) en az biri geçerli seçilmiş mi?"""
    return any(ev.get(alan) in PROFIL_SECENEKLERI[alan][1] for alan in ev)


def _baslik_ve_varsayilani_sil(sema):
    if isinstance(sema, dict):
        return {k: _baslik_ve_varsayilani_sil(v) for k, v in sema.items() if k not in ("title", "default")}
    if isinstance(sema, list):
        return [_baslik_ve_varsayilani_sil(v) for v in sema]
    return sema


def cikti_semasi(model_sinifi: type[BaseModel], alanlar: list[str] | None = None, degisen: dict | None = None) -> dict:
    """Structured outputs için modelin yazdığı alanların JSON şeması.
    alanlar: sadece bu alanlar, bu sırayla (backend'in doldurduğu alanlar modele verilmez).
    degisen: alan şemasını değiştirir (örn. isteğe göre değişen kapsam anahtarları).
    Tüm alanlar zorunlu: isteğe bağlı alan sınırına (24) takılmaz, alan sırası da korunur."""
    sema = _baslik_ve_varsayilani_sil(model_sinifi.model_json_schema())
    ozellikler = sema["properties"]
    if alanlar is not None:
        ozellikler = {a: ozellikler[a] for a in alanlar}
    ozellikler.update(degisen or {})
    sema["properties"] = ozellikler
    sema["required"] = list(ozellikler)
    # Çıkarılan alanların alt tanımları (paketler, maliyet) şemada kalmasın, karmaşıklık sınırını şişirir
    tanimlar, kullanilan, bekleyen = sema.pop("$defs", {}), {}, [ozellikler]
    while bekleyen:
        metin = json.dumps(bekleyen.pop())
        for ad, tanim in tanimlar.items():
            if ad not in kullanilan and f'"#/$defs/{ad}"' in metin:
                kullanilan[ad] = tanim
                bekleyen.append(tanim)
    if kullanilan:
        sema["$defs"] = kullanilan
    # Desteklenmeyen kısıtlar (ge, le, max_length) açıklamaya taşınır, pydantic yine doğrular
    return anthropic.transform_schema(sema)


def istek_parametreleri(
    aciklama: str, foto: bytes | None, foto_turu: str | None, system_prompt: str, efor: str | None,
    sema: dict | None = None,
) -> dict:
    icerik = aciklama
    if foto is not None:
        icerik = [
            {
                # PDF (teklif) document bloğuyla, fotoğraf image bloğuyla gider
                "type": "document" if foto_turu == "application/pdf" else "image",
                "source": {"type": "base64", "media_type": foto_turu, "data": base64.standard_b64encode(foto).decode()},
            },
            {"type": "text", "text": aciklama},
        ]
    parametreler = dict(
        model=MODEL,
        max_tokens=16000,
        # System prompt her istekte aynı, önbelleğe alınır (soru turu ve art arda gelen isteklerde ucuzlar)
        system=[{"type": "text", "text": system_prompt, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": icerik}],
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    cikti = {}
    if efor:
        cikti["effort"] = efor
    if sema:
        cikti["format"] = {"type": "json_schema", "schema": sema}
    if cikti:
        parametreler["output_config"] = cikti
    return parametreler


def claude_cevabi(
    aciklama: str, foto: bytes | None, foto_turu: str | None, system_prompt: str = SYSTEM_PROMPT,
    efor: str | None = None, sema: dict | None = None,
) -> str:
    response = client.beta.messages.create(**istek_parametreleri(aciklama, foto, foto_turu, system_prompt, efor, sema))
    if response.stop_reason == "refusal":
        raise HTTPException(502, "Model yanıt vermeyi reddetti.")
    return "".join(b.text for b in response.content if b.type == "text")


# Structured outputs şemaları: model sadece bu alanları, bu sırayla yazar
ARIZA_SEMASI = cikti_semasi(ArizaRaporu, [a for a in ArizaRaporu.model_fields if a != "estimated_cost"])
# yeni_islem_prompt.md 6. bölümdeki sıra. Akıştaki aşama işaretleri (quantity, extra_questions) bu sıraya dayanır
YENI_ISLEM_ALANLARI = [
    "job_type", "needs_more_info", "questions", "job_name", "scope", "quantity", "price_basis",
    "recommended_package", "extras", "extras_evidence", "advice", "personal_note", "extra_questions", "scope_items",
    "work_steps", "duration", "assumptions", "safety_warning",
]
YENI_ISLEM_SEMASI = cikti_semasi(YeniIslemRaporu, YENI_ISLEM_ALANLARI)

# Yeni iş raporu orta eforla istenir: düşünme kısalır, çıktı ve bekleme azalır (varsayılan high)
RAPOR_EFORU = "medium"
# Bekleme ekranındaki adımlar. Akışta şemadaki alan yazılmaya başlayınca sonraki adıma geçilir (şema sırası prompt 6. bölüm)
RAPOR_ASAMALARI = {1: "İşi anlıyorum", 2: "Fiyatları çıkarıyorum", 3: "Soruları hazırlıyorum"}
ASAMA_ISARETLERI = (('"quantity"', 2), ('"extra_questions"', 3))


def claude_akisi(
    aciklama: str, foto: bytes | None, foto_turu: str | None, system_prompt: str, efor: str | None = None,
    sema: dict | None = None,
):
    """Akışlı çağrı. Model yazdıkça (asama, None), en sonda (None, metin) verir."""
    asama = 1
    biriken = ""
    with client.beta.messages.stream(**istek_parametreleri(aciklama, foto, foto_turu, system_prompt, efor, sema)) as akis:
        for olay in akis:
            if olay.type != "content_block_delta" or olay.delta.type != "text_delta":
                continue
            biriken += olay.delta.text
            for isaret, no in ASAMA_ISARETLERI:
                if no > asama and isaret in biriken:
                    asama = no
                    yield asama, None
        son = akis.get_final_message()
    if son.stop_reason == "refusal":
        raise HTTPException(502, "Model yanıt vermeyi reddetti.")
    yield None, "".join(b.text for b in son.content if b.type == "text")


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
    with pyodbc.connect(DB_BAGLANTI) as baglanti:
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


def kaydet(
    aciklama: str, foto_var: bool, sorular: list[str], cevaplar: list[str], rapor: ArizaRaporu,
    kullanici_id: int | None,
) -> None:
    soru_cevaplar = None
    if sorular:
        soru_cevaplar = json.dumps(
            [{"soru": s, "cevap": c} for s, c in zip(sorular, cevaplar)], ensure_ascii=False
        )
    with pyodbc.connect(DB_BAGLANTI) as baglanti:
        baglanti.execute(
            "INSERT INTO Analizler"
            " (Aciklama, FotoVar, SoruCevaplar, Kategori, Acil, SoruSoruldu, Oneri, Zorluk, Rapor, KullaniciId)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            aciklama, foto_var, soru_cevaplar, rapor.category, rapor.emergency, rapor.needs_more_info,
            rapor.recommendation, rapor.difficulty, rapor.model_dump_json(), kullanici_id,
        )


@app.post("/kayit")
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
    with pyodbc.connect(DB_BAGLANTI) as baglanti:
        if baglanti.execute("SELECT 1 FROM Kullanicilar WHERE Eposta = ?", eposta).fetchone():
            raise HTTPException(400, "Bu e-postayla zaten bir hesap var.")
        kullanici_id = baglanti.execute(
            "INSERT INTO Kullanicilar (Ad, Eposta, SifreTuz, SifreOzeti) OUTPUT INSERTED.Id VALUES (?, ?, ?, ?)",
            ad, eposta, tuz.hex(), sifre_ozeti(sifre, tuz),
        ).fetchone()[0]
        anahtar = oturum_ac(baglanti, kullanici_id)
    return {"token": anahtar, "ad": ad, "eposta": eposta}


@app.post("/giris")
def giris(istek: Request, eposta: str = Form(...), sifre: str = Form(...)) -> dict:
    eposta = eposta.strip().lower()
    ip = istemci_ip(istek)
    if GIRIS_EPOSTA_SAYACI.doldu(eposta) or GIRIS_IP_SAYACI.doldu(ip):
        raise HTTPException(429, "Çok fazla hatalı deneme yapıldı. 15 dakika sonra tekrar dene.")
    with pyodbc.connect(DB_BAGLANTI) as baglanti:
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


@app.post("/cikis")
def cikis(authorization: str | None = Header(None)) -> dict:
    giris_gerekli(authorization)
    with pyodbc.connect(DB_BAGLANTI) as baglanti:
        baglanti.execute("DELETE FROM Oturumlar WHERE AnahtarOzeti = ?", anahtar_ozeti(authorization[7:]))
    return {"tamam": True}


@app.get("/profil")
def profil(authorization: str | None = Header(None)) -> dict:
    kullanici_id = giris_gerekli(authorization)
    with pyodbc.connect(DB_BAGLANTI) as baglanti:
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


@app.post("/profil")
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
    with pyodbc.connect(DB_BAGLANTI) as baglanti:
        if baglanti.execute(
            "SELECT 1 FROM Kullanicilar WHERE Eposta = ? AND Id <> ?", eposta, kullanici_id
        ).fetchone():
            raise HTTPException(400, "Bu e-postayla başka bir hesap var.")
        baglanti.execute(
            "UPDATE Kullanicilar SET Ad = ?, Eposta = ?, Yas = ?, Sehir = ? WHERE Id = ?",
            ad, eposta, yas_sayi, sehir or None, kullanici_id,
        )
    return {"ad": ad, "eposta": eposta, "yas": yas_sayi, "sehir": sehir or None}


@app.post("/profil/sifre")
def sifre_degistir(
    eski: str = Form(...), yeni: str = Form(...), authorization: str | None = Header(None)
) -> dict:
    kullanici_id = giris_gerekli(authorization)
    if len(yeni) < 8:
        raise HTTPException(400, "Yeni şifre en az 8 karakter olmalı.")
    with pyodbc.connect(DB_BAGLANTI) as baglanti:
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


@app.get("/gecmis")
def gecmis(authorization: str | None = Header(None)) -> list[dict]:
    """Giriş yapan kişinin arıza raporlarının özeti, yeniden eskiye.
    Soru turunda kalan kayıtlar ve kapsam dışı cevaplar listelenmez; sayısı /profil'deki rapor_sayisi ile aynıdır."""
    kullanici_id = giris_gerekli(authorization)
    with pyodbc.connect(DB_BAGLANTI) as baglanti:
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


@app.get("/gecmis/{kayit_id}")
def gecmis_rapor(kayit_id: int, authorization: str | None = Header(None)) -> dict:
    """Kayıtlı bir raporun tamamı. Eski kayıtlarda yeni alanlar olmayabilir, bu yüzden şemaya sokulmaz."""
    kullanici_id = giris_gerekli(authorization)
    with pyodbc.connect(DB_BAGLANTI) as baglanti:
        # Başkasının raporu da "bulunamadı" döner
        satir = baglanti.execute(
            "SELECT Aciklama, Rapor FROM Analizler WHERE Id = ? AND KullaniciId = ?", kayit_id, kullanici_id
        ).fetchone()
    if satir is None:
        raise HTTPException(404, "Rapor bulunamadı.")
    return {"aciklama": kullanici_metni(satir.Aciklama), "rapor": json.loads(satir.Rapor)}


@app.get("/", include_in_schema=False)
def ana_sayfa() -> FileResponse:
    return FileResponse(ARAYUZ_DOSYASI)


@app.post("/analiz", response_model=ArizaRaporu)
def analiz(
    aciklama: str = Form(""),
    foto: UploadFile | None = File(None),
    sorular: list[str] = Form([]),
    cevaplar: list[str] = Form([]),
    ustalik: str = Form(""),
    oturma: str = Form(""),
    kat: str = Form(""),
    bina_yasi: str = Form(""),
    isinma: str = Form(""),
    authorization: str | None = Header(None),
) -> ArizaRaporu:
    # Girişsiz de analiz yapılabilir; giriş varsa rapor o kişiye kaydedilir
    kullanici_id = kullanici_bul(authorization)
    aciklama = aciklama.strip()
    if len(sorular) != len(cevaplar):
        raise HTTPException(400, "Her sorunun bir cevabı olmalı.")
    if len(sorular) > 3:
        raise HTTPException(400, "En fazla 3 soru cevaplanabilir.")
    soru_turu_yapildi = bool(sorular)
    foto_verisi = None
    if foto is not None and foto.filename:
        if foto.content_type not in FOTO_TURLERI:
            raise HTTPException(400, "Fotoğraf jpg, png veya webp olmalı.")
        foto_verisi = foto.file.read()
        if len(foto_verisi) > MAKS_FOTO_BOYUTU:
            raise HTTPException(400, "Fotoğraf 5 MB'tan büyük olamaz.")
    if not aciklama and foto_verisi is None:
        raise HTTPException(400, "Arızayı yaz ya da fotoğraf ekle.")
    # Veritabanına kullanıcının yazdığı kaydedilir (sadece fotoğraf gönderildiyse boş)
    kullanici_aciklamasi = aciklama
    # Açıklama yazılmazsa sadece fotoğrafa bakılır
    aciklama = aciklama or FOTO_ACIKLAMASI
    if soru_turu_yapildi:
        aciklama = soru_turunu_ekle(aciklama, sorular, cevaplar, "eldeki bilgiyle analizi yap.")
    aciklama = profili_ekle(
        aciklama, ustalik=ustalik, oturma=oturma, kat=kat, bina_yasi=bina_yasi, isinma=isinma
    )

    try:
        metin = claude_cevabi(aciklama, foto_verisi, foto.content_type if foto_verisi else None, sema=ARIZA_SEMASI)
    except anthropic.AuthenticationError:
        raise HTTPException(500, "API anahtarı geçersiz. .env dosyasını kontrol et.")
    except anthropic.APIError as e:
        raise HTTPException(502, f"Claude API hatası: {e}")

    try:
        rapor = ArizaRaporu.model_validate(json_ayikla(metin))
    except (json.JSONDecodeError, ValidationError):
        raise HTTPException(502, "Model şemaya uygun bir cevap döndürmedi.")
    # Prompt kuralı: en fazla bir soru turu
    if soru_turu_yapildi and rapor.needs_more_info:
        raise HTTPException(502, "Model soru turundan sonra tekrar soru sordu.")
    rapor.estimated_cost = ariza_maliyeti_hesapla(rapor)
    try:
        kaydet(kullanici_aciklamasi, foto_verisi is not None, sorular, cevaplar, rapor, kullanici_id)
    except pyodbc.Error as e:
        # Kayıt başarısız olsa da kullanıcı raporunu alır
        print(f"!! Veritabanına kaydedilemedi: {e}")
    return rapor


def yeni_islem_hazirla(
    aciklama: str, foto: UploadFile | None, sorular: list[str], cevaplar: list[str], profil: dict[str, str]
) -> tuple[str, bytes | None, str | None]:
    """/yeni-islem ve /yeni-islem/akis için ortak doğrulama. Modele gidecek metin, fotoğraf ve türü döner."""
    aciklama = aciklama.strip()
    if len(sorular) != len(cevaplar):
        raise HTTPException(400, "Her sorunun bir cevabı olmalı.")
    if len(sorular) > 3:
        raise HTTPException(400, "En fazla 3 soru cevaplanabilir.")
    # Fotoğraf isteğe bağlı: işin yapılacağı yer (ölçü fotoğraftan alınmaz, prompt 3a)
    foto_verisi = None
    if foto is not None and foto.filename:
        if foto.content_type not in FOTO_TURLERI:
            raise HTTPException(400, "Fotoğraf jpg, png veya webp olmalı.")
        foto_verisi = foto.file.read()
        if len(foto_verisi) > MAKS_FOTO_BOYUTU:
            raise HTTPException(400, "Fotoğraf 5 MB'tan büyük olamaz.")
    if not aciklama and foto_verisi is None:
        raise HTTPException(400, "Yaptırmak istediğin işi yaz ya da fotoğraf ekle.")
    # Sadece fotoğraf gönderildiyse model işi fotoğraftan anlar, belli değilse sorar
    aciklama = aciklama or YENI_FOTO_ACIKLAMASI
    if sorular:
        aciklama = soru_turunu_ekle(aciklama, sorular, cevaplar, "eldeki bilgiyle raporu çıkar.")
    aciklama = profili_ekle(aciklama, **profil)
    return aciklama, foto_verisi, foto.content_type if foto_verisi else None


def kelimeler(metin: str) -> list[str]:
    return re.findall(r"\w+", kucuk_harf(metin))


def dayanak_tutuyor(alinti: str, ipuclari: list[str], kullanici_metni: str, foto_var: bool) -> bool:
    """Ek kalemin dayanağı kullanıcının yazdığında geçiyor mu.

    Alıntı iki şartı sağlamalı: her anlamlı kelimesi kullanıcının metninde geçmeli (ekler farklı olabilir,
    "söktürüp" / "sökülecek", bu yüzden ilk 4 harf metindeki bir kelimenin başında aranır) ve kalemin
    fiyatlar.json'daki ipuçlarından birini içermeli. Böylece "banyo" alıntısıyla su yalıtımı eklenemez."""
    if kucuk_harf(alinti.strip()) == "fotograf":
        return foto_var
    anlamli = [k for k in kelimeler(alinti) if len(k) >= 3]
    metin = kelimeler(kullanici_metni)
    if not anlamli or not all(any(m.startswith(k[:4]) for m in metin) for k in anlamli):
        return False
    return any(k.startswith(kucuk_harf(i)) for k in kelimeler(alinti) for i in ipuclari)


def ekleri_dogrula(rapor: YeniIslemRaporu, kullanici_metni: str, foto_var: bool) -> None:
    """Model kullanıcının yazmadığı ek kalemi (örnek: banyoda su yalıtımı) "nasılsa gerekir" diye ekleyebiliyor.
    Prompt yetmediği için dayanağı kullanıcının metninde ya da fotoğrafta bulunmayan kalem atılır."""
    is_ = IS_FIYATLARI.get(rapor.job_type or "")
    if is_ is None:
        return
    dayanaklar = {d.key: d.quote for d in rapor.extras_evidence}
    rapor.extras = [
        k for k in rapor.extras
        if k in is_["ek_kalemler"] and dayanak_tutuyor(
            dayanaklar.get(k, ""), is_["ek_kalemler"][k].get("ipuclari", []), kullanici_metni, foto_var
        )
    ]
    rapor.extras_evidence = [d for d in rapor.extras_evidence if d.key in rapor.extras]


def yeni_islem_raporu(
    metin: str, soru_turu_yapildi: bool, profil: dict[str, str], kullanici_metni: str = "", foto_var: bool = False
) -> YeniIslemRaporu:
    """Modelin cevabını doğrular, fiyatı ve tablodan gelen alanları doldurur."""
    try:
        veri = json_ayikla(metin)
        # Fiyatı ve tablodan gelen alanları model yazmaz; yazmışsa da yok sayılır, backend doldurur
        if isinstance(veri, dict):
            veri["cost"] = None
            for alan in (
                "packages", "extra_items", "contractor_questions", "price_date", "surprise_margin",
                "season_note", "handover_checklist",
            ):
                veri.pop(alan, None)
        rapor = YeniIslemRaporu.model_validate(veri)
    except (json.JSONDecodeError, ValidationError):
        raise HTTPException(502, "Model şemaya uygun bir cevap döndürmedi.")
    if soru_turu_yapildi and rapor.needs_more_info:
        raise HTTPException(502, "Model soru turundan sonra tekrar soru sordu.")
    # Ev bilgisi yoksa kişisel not gösterilmez (model yine de yazdıysa atılır)
    ev = {k: v for k, v in profil.items() if k != "ustalik"}
    if not ev_bilgisi_var(**ev):
        rapor.personal_note = None
    ekleri_dogrula(rapor, kullanici_metni, foto_var)
    # in_price_table, fiyat, paketler ve listeler modele bırakılmaz, tablodan belirlenir
    paketleri_hesapla(rapor, bina_yasi=profil.get("bina_yasi", ""))
    return rapor


@app.post("/yeni-islem", response_model=YeniIslemRaporu)
def yeni_islem(
    aciklama: str = Form(""),
    foto: UploadFile | None = File(None),
    sorular: list[str] = Form([]),
    cevaplar: list[str] = Form([]),
    ustalik: str = Form(""),
    oturma: str = Form(""),
    kat: str = Form(""),
    bina_yasi: str = Form(""),
    isinma: str = Form(""),
) -> YeniIslemRaporu:
    profil = dict(ustalik=ustalik, oturma=oturma, kat=kat, bina_yasi=bina_yasi, isinma=isinma)
    metin, foto_verisi, foto_turu = yeni_islem_hazirla(aciklama, foto, sorular, cevaplar, profil)
    try:
        cevap = claude_cevabi(metin, foto_verisi, foto_turu, YENI_SYSTEM_PROMPT, RAPOR_EFORU, YENI_ISLEM_SEMASI)
    except anthropic.AuthenticationError:
        raise HTTPException(500, "API anahtarı geçersiz. .env dosyasını kontrol et.")
    except anthropic.APIError as e:
        raise HTTPException(502, f"Claude API hatası: {e}")
    return yeni_islem_raporu(cevap, bool(sorular), profil, " ".join([aciklama, *cevaplar]), foto_verisi is not None)


def ndjson(veri: dict) -> str:
    return json.dumps(veri, ensure_ascii=False) + "\n"


@app.post("/yeni-islem/akis")
def yeni_islem_akisi(
    aciklama: str = Form(""),
    foto: UploadFile | None = File(None),
    sorular: list[str] = Form([]),
    cevaplar: list[str] = Form([]),
    ustalik: str = Form(""),
    oturma: str = Form(""),
    kat: str = Form(""),
    bina_yasi: str = Form(""),
    isinma: str = Form(""),
) -> StreamingResponse:
    """/yeni-islem ile aynı rapor, satır satır JSON akışıyla: önce bekleme ekranının adımları
    ({"asama": 1, "metin": "İşi anlıyorum"}), en sonda {"rapor": {...}} ya da {"hata": "...", "durum": 502}.
    Girdi hataları akış başlamadan normal 400 olarak döner."""
    profil = dict(ustalik=ustalik, oturma=oturma, kat=kat, bina_yasi=bina_yasi, isinma=isinma)
    metin, foto_verisi, foto_turu = yeni_islem_hazirla(aciklama, foto, sorular, cevaplar, profil)

    def akis():
        yield ndjson({"asama": 1, "metin": RAPOR_ASAMALARI[1]})
        try:
            for asama, cevap in claude_akisi(
                metin, foto_verisi, foto_turu, YENI_SYSTEM_PROMPT, RAPOR_EFORU, YENI_ISLEM_SEMASI
            ):
                if asama:
                    yield ndjson({"asama": asama, "metin": RAPOR_ASAMALARI[asama]})
                else:
                    rapor = yeni_islem_raporu(
                        cevap, bool(sorular), profil, " ".join([aciklama, *cevaplar]), foto_verisi is not None
                    )
                    yield ndjson({"rapor": rapor.model_dump(mode="json")})
        except HTTPException as e:
            yield ndjson({"hata": e.detail, "durum": e.status_code})
        except anthropic.AuthenticationError:
            yield ndjson({"hata": "API anahtarı geçersiz. .env dosyasını kontrol et.", "durum": 500})
        except anthropic.APIError as e:
            yield ndjson({"hata": f"Claude API hatası: {e}", "durum": 502})

    # Ara sunucu (nginx vb.) akışı biriktirmesin
    return StreamingResponse(akis(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"})


def tarih_oku(metin: str, ad: str) -> date | None:
    if not metin:
        return None
    try:
        return date.fromisoformat(metin)
    except ValueError:
        raise HTTPException(400, f"{ad} tarihi geçersiz.")


class AnlasmaGirdisi(BaseModel):
    """Anlaşma özetinin alanları. /anlasma-ozeti formdan, kayıtlı anlaşma ve ek iş kontrolü JSON olarak aynı alanları kullanır."""

    model_config = ConfigDict(extra="ignore")

    is_turu: str
    paket: str = ""
    miktar: float | None = None
    ekler: list[str] = Field(default=[], max_length=30)
    fiyat_temeli: str = "malzeme_dahil"
    baslangic: str = ""
    bitis: str = ""
    toplam: str = ""
    kullanici_adi: str = ""
    usta_adi: str = ""
    telefon: str = ""
    netlesecek: list[str] = Field(default=[], max_length=30)
    garanti_yil: float | None = None
    kdv: str = "belirtilmemis"
    kapsam: list[str] = Field(default=[], max_length=MAKS_KAPSAM)
    is_adi: str = ""
    birim: str = ""
    # Ödeme şartı: teklif kontrolünden ustanın yazdığı şart gelir, kullanıcı serbest metin olarak değiştirebilir
    odeme: str = ""


def anlasma_girdisini_temizle(g: AnlasmaGirdisi) -> AnlasmaGirdisi:
    """Geçersiz iş, paket, tarih ve tutar 400 döner. Diğer alanlar sınırlanır, temizlenmiş kopya döner."""
    g = g.model_copy(deep=True)
    if g.is_turu == "diger":
        g.paket = ""
        g.is_adi = (fiyat_cumlelerini_sil(noktali_virgulsuz(" ".join(g.is_adi.split()))) or "")[:40]
        g.birim = g.birim if g.birim in BIRIM_YAZISI else ""
    elif g.is_turu not in IS_FIYATLARI:
        raise HTTPException(400, "Bu iş için anlaşma özeti hazırlanamıyor.")
    elif g.paket not in PAKET_SIRASI:
        raise HTTPException(400, "Paket geçersiz.")
    bas, bit = tarih_oku(g.baslangic, "Başlangıç"), tarih_oku(g.bitis, "Bitiş")
    if bas and bit and bit < bas:
        raise HTTPException(400, "Bitiş tarihi başlangıçtan önce olamaz.")
    # Arayüz toplamı düz rakam olarak gönderir (ekrandaki binlik ayraç gönderilmez)
    g.toplam = g.toplam.strip()
    if g.toplam and not g.toplam.isdigit():
        raise HTTPException(400, "Toplam tutar sadece rakam olmalı.")
    if g.toplam and not 0 < int(g.toplam) <= 100_000_000:
        raise HTTPException(400, "Toplam tutar geçersiz.")
    if g.miktar is not None and g.miktar <= 0:
        g.miktar = None
    if g.fiyat_temeli not in FIYAT_TEMELLERI:
        g.fiyat_temeli = "malzeme_dahil"
    # Taraflar maddesi: isteğe bağlı alanlar, telefonda sadece rakam, boşluk, +, -, parantez kalır
    g.usta_adi = " ".join(g.usta_adi.split())[:80]
    g.telefon = " ".join(re.sub(r"[^\d\s()+-]", "", g.telefon).split())[:20]
    g.kullanici_adi = " ".join(g.kullanici_adi.split())[:80]
    if g.garanti_yil is not None and not 0 < g.garanti_yil <= 30:
        g.garanti_yil = None
    if g.kdv not in KDV_DURUMLARI:
        g.kdv = "belirtilmemis"
    # Ödeme şartı kullanıcının yazdığı gibi kalır: sadece baştaki ve sondaki boşluk alınır, noktalı virgül virgül olur
    g.odeme = (noktali_virgulsuz(g.odeme.strip()) or "")[:MAKS_ODEME_METNI]
    return g


def girdiden_ozet(g: AnlasmaGirdisi) -> AnlasmaOzeti:
    """Temizlenmiş girdiden anlaşma özeti."""
    return anlasma_ozeti_hazirla(
        g.is_turu, g.paket, g.miktar, g.ekler, g.fiyat_temeli,
        tarih_oku(g.baslangic, "Başlangıç"), tarih_oku(g.bitis, "Bitiş"), int(g.toplam) if g.toplam else None,
        kullanici_adi=g.kullanici_adi, usta_adi=g.usta_adi, telefon=g.telefon,
        netlesecek=g.netlesecek, garanti_yil=g.garanti_yil, kdv=g.kdv,
        kapsam=g.kapsam, is_adi=g.is_adi, birim=g.birim or None, odeme=g.odeme,
    )


@app.post("/anlasma-ozeti", response_model=AnlasmaOzeti)
def anlasma_ozeti(
    is_turu: str = Form(...),
    paket: str = Form(""),
    miktar: float | None = Form(None),
    ekler: list[str] = Form([]),
    fiyat_temeli: str = Form("malzeme_dahil"),
    baslangic: str = Form(""),
    bitis: str = Form(""),
    toplam: str = Form(""),
    kullanici_adi: str = Form(""),
    usta_adi: str = Form(""),
    telefon: str = Form(""),
    netlesecek: list[str] = Form([]),
    garanti_yil: float | None = Form(None),
    kdv: str = Form("belirtilmemis"),
    kapsam: list[str] = Form([]),
    is_adi: str = Form(""),
    birim: str = Form(""),
    odeme: str = Form(""),
) -> AnlasmaOzeti:
    """Rapordan ya da kontrol edilen tekliften anlaşma özeti. Model çağrılmaz; kullanıcı ekranda alanları değiştirdikçe tekrar istenir.
    Teklif kontrolünden gelince ekler teklifte dahil olanlar, netlesecek teklifte yazılmamış olanlardır.
    Tablo dışı işte (diger) paket gönderilmez: kapsam raporun kapsam kalemleri, is_adi raporun iş adı, birim raporun miktar birimidir."""
    try:
        g = AnlasmaGirdisi(
            is_turu=is_turu, paket=paket, miktar=miktar, ekler=ekler, fiyat_temeli=fiyat_temeli,
            baslangic=baslangic, bitis=bitis, toplam=toplam, kullanici_adi=kullanici_adi, usta_adi=usta_adi,
            telefon=telefon, netlesecek=netlesecek, garanti_yil=garanti_yil, kdv=kdv, kapsam=kapsam,
            is_adi=is_adi, birim=birim, odeme=odeme,
        )
    except ValidationError:
        raise HTTPException(400, "Anlaşma bilgileri geçersiz.")
    return girdiden_ozet(anlasma_girdisini_temizle(g))


# ---------- Teklif kontrolü: model teklifi okur, karar ve kontroller tablodan ----------

class TeklifKalemi(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    quantity: float | None
    unit: str | None
    unit_price: float | None
    total: float | None


class TeklifOkuma(BaseModel):
    """teklif_prompt.md'deki çıktı şeması. Model sadece teklifte yazanı okur; karar, kapsam eşitleme ve uyarılar backend'de."""

    model_config = ConfigDict(extra="forbid")

    is_offer: bool
    contractor: str | None
    items: list[TeklifKalemi]
    total: float | None
    quantity: Miktar
    price_basis: Literal["sadece_iscilik", "malzeme_dahil"] | None
    vat: Literal["dahil", "haric", "belirtilmemis"]
    materials: list[str]
    # Teklifteki ana malzemenin denk geldiği paket (mesajdaki paket malzemelerine göre). Malzeme yoksa ya da belli değilse None
    materials_package: Literal["ekonomik", "orta", "iyi"] | None = None
    # Teklifte yazan ödeme şartı, düz metin, yazıldığı gibi ("%30 kapora, kalanı iş bitince"). Yazılmamışsa None. Yorumlanmaz
    payment_terms: str | None
    warranty_years: float | None
    duration_days: int | None
    # Kullanıcı mesajındaki kapsam anahtarları: dahil / hariç / teklifte hiç geçmiyor
    scope: dict[str, Literal["dahil", "haric", "yazilmamis"]]


class KapsamMaddesi(BaseModel):
    key: str
    name: str
    status: Literal["dahil", "haric", "yazilmamis"]
    # Fiyatı tablodan tahmin edilebilen kalemde tahmini aralık
    estimate: list[int] | None
    # Sadece yerinde görülürse gereken kalem: tahmini gösterilir, eşitlenmiş toplama eklenmez
    optional: bool


class TeklifKarari(BaseModel):
    """Karar sadece fiyat ve kapsama göre. Ödeme şartı karara girmez."""

    level: Literal["pahali", "normal", "supheli_ucuz", "belirsiz"]
    label: str
    text: str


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


class PaketKiyasi(BaseModel):
    """Teklifin rapordaki paketle fiyat kıyası. Teklifteki malzeme başka pakete denk gelince "Önerdiğimiz paketle kıyasla" ile gösterilir."""

    package: str
    decision: TeklifKarari
    range: list[int] | None
    unit_range: list[int] | None
    pool: HavuzOzeti | None = None


class TeklifSonucu(BaseModel):
    """Bir teklifin kontrolü. offer, karşılaştırma için istemcide tutulur ve /teklif-karsilastir'a geri gönderilir."""

    offer: TeklifOkuma
    decision: TeklifKarari
    total: int | None
    vat: Literal["dahil", "haric", "belirtilmemis"]
    # Karar ve eşitlemede kullanılan KDV hariç karşılık (KDV dahilse toplam / 1,20, değilse toplamın kendisi)
    net_total: int | None
    # Seçili paketin ve teklifte dahil olan ek kalemlerin tahmini toplamı
    range: list[int] | None
    # Aralığa eklenen ek kalemler ("Eski zemin sökümü dahil")
    range_extras: list[str]
    quantity: float | None
    # Teklifin birim fiyatı: dahil ek kalemlerin tahmini çıkarılmış, KDV hariç. Paketin ek kalemsiz birim aralığıyla kıyaslanır
    unit_price: int | None
    unit_range: list[int] | None
    scope: list[KapsamMaddesi]
    warnings: list[str]
    warranty: str
    duration: str | None
    # Aynı iş, paket ve fiyat temeli için havuz özeti. Sadece bilgi, karara girmez. Veritabanına ulaşılamazsa None
    pool: HavuzOzeti | None = None
    # False: tablo dışı iş (diger). Fiyat yorumlanmaz, aralık ve tahmin yok, garanti, KDV ve süre uyarıları çalışır
    priced: bool = True
    # Kararın verildiği paket: teklifteki malzeme başka pakete denk geliyorsa o paket, değilse rapordaki paket
    package: str | None = None
    # Paket malzemeye göre değiştiyse: "Teklifte MDF lake kapak var, İyi paketle kıyasladık."
    package_note: str | None = None
    # Paket değiştiyse rapordaki paketle kıyas (karar, aralık, birim aralığı, havuz)
    report_package: PaketKiyasi | None = None
    # Ustanın teklifte yazdığı ödeme şartı (düz metin), yazılmamışsa None. Ekranda ve anlaşma özetinde "Belirtilmedi"
    payment_terms: str | None = None


class KarsilastirmaIstegi(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_turu: str
    # Tablo dışı işte (diger) paket yok, kapsam raporun kapsam kalemleri, birim raporun miktar birimi
    paket: str = ""
    miktar: float | None = None
    fiyat_temeli: str = "malzeme_dahil"
    kapsam: list[str] = Field(default=[], max_length=MAKS_KAPSAM)
    birim: str | None = None
    offers: list[TeklifOkuma] = Field(min_length=2, max_length=3)


class KarsilastirmaSutunu(BaseModel):
    name: str
    contractor: str | None
    total: int | None
    vat: Literal["dahil", "haric", "belirtilmemis"]
    net_total: int | None
    # KDV hariç toplam + diğer tekliflerde dahil olup bunda olmayan kalemlerin tahmini
    adjusted_total: int | None
    added: list[str]
    # Diğerlerinde dahil olup bunda olmayan, fiyatı tahmin edilemeyen ya da gerekirse olan kalemler
    ask: list[str]
    duration: str | None
    payment: str
    warranty: str
    decision: TeklifKarari
    # Teklifteki ana malzeme ve kıyaslandığı paket (tablodaki "Malzeme" satırı)
    material: str | None = None
    package: str | None = None


class Karsilastirma(BaseModel):
    offers: list[KarsilastirmaSutunu]
    recommendation: str | None
    # False: tablo dışı iş, kapsam eşitlenmez, öneri sadece ödeme ve garanti şartlarıyla
    priced: bool = True


TEKLIF_HARFLERI = "ABC"
HARF_EKI = {"A": "A'yı", "B": "B'yi", "C": "C'yi"}


def teklif_metnini_temizle(t: TeklifOkuma, konular: dict[str, str], fiyatli: bool = True) -> None:
    """Serbest metinde fiyat cümlesi ve noktalı virgül kalmaz; kapsamda sadece bu işin anahtarları kalır."""
    nv = noktali_virgulsuz
    t.contractor = (fiyat_cumlelerini_sil(nv(t.contractor)) or "")[:80] or None
    t.payment_terms = (nv(" ".join((t.payment_terms or "").split())) or "")[:MAKS_ODEME_METNI].rstrip(".") or None
    t.materials = [m for m in (fiyat_cumlelerini_sil(nv(x)) for x in t.materials) if m]
    for k in t.items:
        k.name = fiyat_cumlelerini_sil(nv(k.name)) or "Kalem"
    t.scope = {k: t.scope.get(k, "yazilmamis") for k in konular}
    # Malzeme yazılmamışsa paket tahmini de yok. Tablo dışı işte paket yok
    if not t.materials or not fiyatli:
        t.materials_package = None


def teklif_toplami(t: TeklifOkuma) -> int | None:
    """Teklifteki toplam; yazılmamışsa ve her kalemin tutarı varsa kalemlerin toplamı."""
    if t.total and t.total > 0:
        return int(round(t.total))
    tutarlar = [k.total for k in t.items]
    if tutarlar and all(x and x > 0 for x in tutarlar):
        return int(round(sum(tutarlar)))
    return None


def teklif_karari(toplam: int | None, aralik: list[int] | None, ekonomik: list[int] | None, paket: str) -> TeklifKarari:
    """Fiyat boyutu. Pahalı: seçili paketin üst sınırının %15'ten fazla üstü. Şüpheli ucuz: Ekonomik paketin alt sınırının
    %15'ten fazla altı. toplam KDV hariç karşılıktır."""
    if not toplam:
        return TeklifKarari(
            level="belirsiz", label="Toplam yok", text="Teklifte toplam tutar yok. Ustadan toplamı yazılı iste."
        )
    if not aralik or not ekonomik:
        return TeklifKarari(
            level="belirsiz", label="Miktar yok",
            text="Teklifte ve raporda miktar yok, fiyatı karşılaştıramadık. Ölçüyü teklife yazdır.",
        )
    if toplam > aralik[1] * (1 + ARALIK_PAYI):
        fark = round((toplam / aralik[1] - 1) * 100)
        return TeklifKarari(
            level="pahali", label="Pahalı", text=f"Önerdiğimiz aralığın %{fark} üstünde. Fiyata dahil olanları tekrar sor."
        )
    if toplam < ekonomik[0] * (1 - ARALIK_PAYI):
        return TeklifKarari(level="supheli_ucuz", label="Şüpheli ucuz", text="Çok ucuz, kapsam veya malzeme eksik olabilir.")
    if paket != "ekonomik" and toplam < aralik[0] * (1 - ARALIK_PAYI):
        ad = PAKET_ADLARI[paket]
        return TeklifKarari(
            level="normal", label="Normal", text=f"Fiyat {ad} paketin altında. Malzemenin {ad} paket olduğunu yazılı iste."
        )
    return TeklifKarari(level="normal", label="Normal", text="Toplam önerdiğimiz aralıkta.")


def teklif_uyarilari(
    t: TeklifOkuma, temel: str, fiyat_temeli: str,
    miktar: float | None, rapor_miktari: float | None, birim: str | None,
) -> list[str]:
    """Garanti, KDV, malzeme ve miktar uyarıları. Fiyatlı ve tablo dışı işte aynıdır. Ödeme şartı uyarı üretmez."""
    uyarilar = []
    if not t.warranty_years:
        uyarilar.append("Garanti yazılmamış. En az 1 yıl yazılı işçilik garantisi iste.")
    elif t.warranty_years < 1:
        uyarilar.append("Garanti 1 yıldan kısa. En az 1 yıl yazılı işçilik garantisi iste.")
    if t.vat == "haric":
        uyarilar.append("Fiyat KDV hariç yazılmış. Fatura istersen toplama %20 KDV eklenir.")
    elif t.vat == "belirtilmemis":
        uyarilar.append("KDV dahil mi yazılmamış, sor.")
    if temel == "sadece_iscilik" and fiyat_temeli == "malzeme_dahil":
        uyarilar.append("Teklif sadece işçilik. Malzemeyi ayrıca alacaksın, onu da hesaba kat.")
    elif temel == "malzeme_dahil" and not t.materials:
        uyarilar.append("Malzemenin markası ve modeli yazılmamış, yazılı iste.")
    if birim and rapor_miktari and miktar and abs(miktar - rapor_miktari) / rapor_miktari > 0.1:
        uyarilar.append(f"Teklifte {sayi_yazisi(miktar)} {birim}, raporda {sayi_yazisi(rapor_miktari)} {birim} yazıyor. Ölçüyü kontrol et.")
    return uyarilar


FIYATSIZ_NOT = "Bu iş için fiyat verimiz yok, fiyatı yorumlamıyoruz."


def fiyatsiz_teklifi_degerlendir(
    konular: dict[str, str], rapor_miktari: float | None, rapor_birimi: str | None, fiyat_temeli: str, t: TeklifOkuma
) -> TeklifSonucu:
    """Tablo dışı işte teklif: fiyat kararı "belirsiz" ("Fiyat yorumlanmadı"). Kapsam kalemleri raporun iş adımlarından
    gelir, tahmini tutarları yoktur. Teklifte raporun biriminde miktar varsa o, yoksa rapordaki miktar alınır."""
    birim_ayni = bool(rapor_birimi) and t.quantity.unit == rapor_birimi
    miktar = t.quantity.value if t.quantity.value and birim_ayni else rapor_miktari
    temel = t.price_basis or fiyat_temeli
    kapsam = [
        KapsamMaddesi(key=k, name=ad, status=t.scope.get(k, "yazilmamis"), estimate=None, optional=False)
        for k, ad in konular.items()
    ]
    toplam = teklif_toplami(t)
    karar = TeklifKarari(level="belirsiz", label="Fiyat yorumlanmadı", text=FIYATSIZ_NOT)
    uyarilar = ([] if toplam else ["Teklifte toplam tutar yok. Ustadan toplamı yazılı iste."]) + teklif_uyarilari(
        t, temel, fiyat_temeli, miktar, rapor_miktari, BIRIM_YAZISI.get(rapor_birimi or "") if birim_ayni else None
    )
    return TeklifSonucu(
        offer=t,
        decision=karar,
        total=toplam,
        vat=t.vat,
        net_total=kdv_haric(toplam, t.vat) if toplam else None,
        range=None,
        range_extras=[],
        quantity=miktar,
        unit_price=None,
        unit_range=None,
        scope=kapsam,
        warnings=uyarilar,
        warranty=f"{sayi_yazisi(t.warranty_years)} yıl" if t.warranty_years else "Yazılmamış",
        duration=f"{t.duration_days} gün" if t.duration_days else None,
        priced=False,
        payment_terms=t.payment_terms,
    )


def malzeme_paketi(t: TeklifOkuma, paket: str) -> str:
    """Kıyaslanacak paket: teklifte malzeme yazılıysa ve model bir pakete denk getirdiyse o paket, değilse rapordaki paket."""
    return t.materials_package if t.materials and t.materials_package in PAKET_SIRASI else paket


def teklifi_degerlendir(is_turu: str, paket: str, rapor_miktari: float | None, fiyat_temeli: str, t: TeklifOkuma) -> TeklifSonucu:
    """Kapsam eşitleme, karar ve garanti kontrolü. Teklifte işin biriminde miktar varsa o, yoksa rapordaki miktar alınır.
    Fiyat, teklifteki malzemenin denk geldiği paketle kıyaslanır. Rapordaki paket farklıysa onunla kıyas da döner."""
    is_ = IS_FIYATLARI[is_turu]
    birim = BIRIM_YAZISI[is_["birim"]]
    miktar = t.quantity.value if t.quantity.value and t.quantity.unit == is_["birim"] else rapor_miktari
    temel = t.price_basis or fiyat_temeli
    kapsam = [
        KapsamMaddesi(
            key=k, name=ad, status=t.scope.get(k, "yazilmamis"), estimate=ek_tahmini(is_, k, miktar), optional=gerekirse_mi(is_, k)
        )
        for k, ad in kapsam_konulari(is_).items()
    ]
    # Karar teklifin yazdığı kapsamla verilir: dahil olan ek kalemler beklenen aralığa eklenir
    dahil = [m.key for m in kapsam if m.status == "dahil"]
    toplam = teklif_toplami(t)
    # Tablo KDV hariç: KDV dahil teklif KDV hariç karşılığıyla kıyaslanır
    net = kdv_haric(toplam, t.vat) if toplam else None
    ekonomik = beklenen_aralik(is_, "ekonomik", miktar, temel, dahil)

    def kiyasla(pk: str) -> PaketKiyasi:
        aralik_ = beklenen_aralik(is_, pk, miktar, temel, dahil)
        return PaketKiyasi(
            package=pk,
            decision=teklif_karari(net, aralik_, ekonomik, pk),
            range=aralik_,
            unit_range=paket_birim_araligi(is_, pk, temel),
        )

    kiyas_paketi = malzeme_paketi(t, paket)
    kiyas = kiyasla(kiyas_paketi)
    aralik, karar = kiyas.range, kiyas.decision
    # Birim fiyat ek kalemsiz paketle kıyaslanır: teklifte dahil ve fiyatı tahmin edilebilen ek kalemlerin ortası çıkarılır
    aralik_ekleri = [m for m in kapsam if m.status == "dahil" and m.estimate]
    birim_fiyat = None
    if net and miktar:
        birim_fiyat = int(round((net - sum(sum(m.estimate) / 2 for m in aralik_ekleri)) / miktar, -1))

    uyarilar = teklif_uyarilari(t, temel, fiyat_temeli, miktar, rapor_miktari, birim)

    return TeklifSonucu(
        offer=t,
        decision=karar,
        total=toplam,
        vat=t.vat,
        net_total=net,
        range=aralik,
        range_extras=[m.name for m in aralik_ekleri] if aralik else [],
        quantity=miktar,
        unit_price=birim_fiyat if birim_fiyat and birim_fiyat > 0 else None,
        unit_range=kiyas.unit_range,
        scope=kapsam,
        warnings=uyarilar,
        warranty=f"{sayi_yazisi(t.warranty_years)} yıl" if t.warranty_years else "Yazılmamış",
        duration=f"{t.duration_days} gün" if t.duration_days else None,
        package=kiyas_paketi,
        package_note=(
            f"Teklifte {ilk_harf_kucuk(t.materials[0])} var, {PAKET_ADLARI[kiyas_paketi]} paketle kıyasladık."
            if kiyas_paketi != paket else None
        ),
        report_package=kiyasla(paket) if kiyas_paketi != paket else None,
        payment_terms=t.payment_terms,
    )


def rakamlar_metinde_var(sart: str, metin: str) -> bool:
    """Ödeme şartındaki her sayı teklif yazısında geçiyor mu? (model rakam uydurmasın; binlik ayraç yok sayılır)"""
    sade = lambda x: re.sub(r"(?<=\d)[.\s,](?=\d{3}\b)", "", x)
    yazi = sade(metin)
    return all(re.search(rf"(?<!\d){n}(?!\d)", yazi) for n in re.findall(r"\d+", sade(sart)))


def odeme_yazisi(t: TeklifOkuma) -> str:
    """Karşılaştırmadaki Ödeme satırı: ustanın yazdığı şart olduğu gibi, yazılmamışsa "Belirtilmedi"."""
    return t.payment_terms or VARSAYILAN_ODEME


def teklifleri_karsilastir(istek: KarsilastirmaIstegi) -> Karsilastirma:
    """Kapsam eşitleme: bir teklifte dahil olup diğerinde olmayan kalemin tahmini ortası eksik olanın toplamına eklenir.
    Öneri: şüpheli ucuz olmayanlar arasında eşitlenmiş toplamı en düşük olan (sadece fiyat ve kapsam)."""
    if istek.is_turu not in IS_FIYATLARI:
        return fiyatsiz_teklifleri_karsilastir(istek)
    teklifler = istek.offers
    sonuclar = [teklifi_degerlendir(istek.is_turu, istek.paket, istek.miktar, istek.fiyat_temeli, t) for t in teklifler]
    durumlar = [{m.key: m.status for m in s.scope} for s in sonuclar]
    sira = range(len(sonuclar))

    sutunlar = []
    for i, s in enumerate(sonuclar):
        digerleri = [durumlar[j] for j in sira if j != i]
        ek, eklenen, sorulacak = 0, [], []
        for m in s.scope:
            if m.status == "dahil" or not any(d[m.key] == "dahil" for d in digerleri):
                continue
            # Gerekirse kalem eşitlenmiş toplama eklenmez, sorulacaklara düşer
            if m.optional:
                sorulacak.append(f"{m.name} (gerekirse)")
            elif m.estimate:
                orta = yuz_yuvarla(sum(m.estimate) / 2)
                ek += orta
                eklenen.append(f"{m.name} (tahmini {tl_yazisi(orta)})")
            else:
                sorulacak.append(m.name)
        sutunlar.append(KarsilastirmaSutunu(
            name=TEKLIF_HARFLERI[i],
            contractor=teklifler[i].contractor,
            total=s.total,
            vat=s.vat,
            net_total=s.net_total,
            # KDV durumları farklı olabilir: hepsi KDV hariç karşılıkla eşitlenir
            adjusted_total=yuz_yuvarla(s.net_total + ek) if s.net_total else None,
            added=eklenen,
            ask=sorulacak,
            duration=s.duration,
            payment=odeme_yazisi(teklifler[i]),
            warranty=s.warranty,
            decision=s.decision,
            material=teklifler[i].materials[0] if teklifler[i].materials else None,
            package=s.package,
        ))

    toplamli = [i for i in sira if sutunlar[i].adjusted_total]
    adaylar = [i for i in toplamli if sonuclar[i].decision.level != "supheli_ucuz"] or toplamli
    if not adaylar:
        return Karsilastirma(offers=sutunlar, recommendation=None)
    k = min(adaylar, key=lambda i: sutunlar[i].adjusted_total)
    digerleri = [j for j in sira if j != k]

    # Gerekçe: kazananın diğerlerinden iyi olduğu ilk iki nokta
    sebepler = []
    fazla = [m for m in sonuclar[k].scope if m.status == "dahil" and any(durumlar[j][m.key] != "dahil" for j in digerleri)]
    if fazla:
        sebepler.append(f"{kucuk_harf(fazla[0].name)} dahil")
    garanti = teklifler[k].warranty_years or 0
    if garanti >= 1 and all(garanti > (teklifler[j].warranty_years or 0) for j in digerleri):
        sebepler.append("garanti daha uzun")
    if all(sutunlar[k].adjusted_total < (sutunlar[j].adjusted_total or float("inf")) for j in digerleri):
        eslesti = any(sutun.added for sutun in sutunlar)
        sebepler.append("kapsam eşitlenince daha ucuz" if eslesti else "daha ucuz")
    gun = teklifler[k].duration_days
    if gun and all(gun < (teklifler[j].duration_days or float("inf")) for j in digerleri):
        sebepler.append("daha kısa sürede bitiyor")
    # Şüpheli ucuz teklif ayrı cümlede: gerekçelerle " ve " ile bağlanınca sonraki gerekçe o teklife aitmiş gibi okunuyordu
    ucuzlar = [TEKLIF_HARFLERI[j] for j in digerleri if sonuclar[j].decision.level == "supheli_ucuz"]
    ucuz_notu = f"{' ve '.join(ucuzlar)} çok ucuz, kapsam eksik olabilir" if ucuzlar else ""
    harf = HARF_EKI[TEKLIF_HARFLERI[k]]
    if sebepler:
        oneri = f"{harf} seç, çünkü {' ve '.join(sebepler[:2])}." + (f" {ucuz_notu}." if ucuz_notu else "")
    elif ucuz_notu:
        oneri = f"{harf} seç, çünkü {ucuz_notu}."
    else:
        oneri = f"{harf} seç, fiyatı ve kapsamı en dengeli teklif bu."
    return Karsilastirma(offers=sutunlar, recommendation=oneri + malzeme_farki_notu(sutunlar))


def malzeme_farki_notu(sutunlar: list[KarsilastirmaSutunu]) -> str:
    """Teklifler farklı paketlere denk geliyorsa: " Fiyat farkının bir kısmı malzemeden: A MDF lake kapak (iyi paket), B membran kapak (orta paket)." """
    if len({c.package for c in sutunlar}) < 2:
        return ""
    parcalar = [f"{c.name} {ilk_harf_kucuk(c.material) if c.material else 'malzeme yazılmamış'} ({ilk_harf_kucuk(PAKET_ADLARI[c.package])} paket)" for c in sutunlar]
    return " Fiyat farkının bir kısmı malzemeden: " + ", ".join(parcalar) + "."


FIYAT_KIYASI_YOK = "Fiyat kıyası yapılmadı."


def fiyatsiz_teklifleri_karsilastir(istek: KarsilastirmaIstegi) -> Karsilastirma:
    """Tablo dışı iş: kapsam eşitlenmez, fiyat kıyaslanmaz, teklifler sadece yan yana. Öneri sadece kapsama göre:
    daha çok kalemi dahil olan. Kapsam denkse öneri verilmez."""
    teklifler = istek.offers
    konular = fiyatsiz_konular(istek.kapsam)
    sonuclar = [fiyatsiz_teklifi_degerlendir(konular, istek.miktar, istek.birim, istek.fiyat_temeli, t) for t in teklifler]
    sira = range(len(sonuclar))
    sutunlar = [
        KarsilastirmaSutunu(
            name=TEKLIF_HARFLERI[i],
            contractor=teklifler[i].contractor,
            total=s.total,
            vat=s.vat,
            net_total=s.net_total,
            adjusted_total=None,
            added=[],
            ask=[],
            duration=s.duration,
            payment=odeme_yazisi(teklifler[i]),
            warranty=s.warranty,
            decision=s.decision,
            material=teklifler[i].materials[0] if teklifler[i].materials else None,
        )
        for i, s in enumerate(sonuclar)
    ]
    dahil = [sum(m.status == "dahil" for m in s.scope) for s in sonuclar]
    k = max(sira, key=lambda i: dahil[i])
    digerleri = [j for j in sira if j != k]
    if not all(dahil[k] > dahil[j] for j in digerleri):
        return Karsilastirma(
            offers=sutunlar, priced=False,
            recommendation=f"Kapsam denk. {FIYAT_KIYASI_YOK} Fiyatı ve kapsamı sen karşılaştır.",
        )
    harf = HARF_EKI[TEKLIF_HARFLERI[k]]
    return Karsilastirma(
        offers=sutunlar, priced=False, recommendation=f"{harf} seç, çünkü daha çok kalem dahil. {FIYAT_KIYASI_YOK}",
    )


def teklif_istegi_kontrolu(is_turu: str, paket: str) -> None:
    """Tablo dışı işte (diger) paket aranmaz."""
    if is_turu == "diger":
        return
    if is_turu not in IS_FIYATLARI:
        raise HTTPException(400, "Bu iş için teklif kontrolü yapılamıyor.")
    if paket not in PAKET_SIRASI:
        raise HTTPException(400, "Paket geçersiz.")


@app.post("/teklif-kontrol", response_model=TeklifSonucu)
def teklif_kontrol(
    is_turu: str = Form(...),
    paket: str = Form(""),
    miktar: float | None = Form(None),
    fiyat_temeli: str = Form("malzeme_dahil"),
    metin: str = Form(""),
    dosya: UploadFile | None = File(None),
    kapsam: list[str] = Form([]),
    is_adi: str = Form(""),
    birim: str = Form(""),
) -> TeklifSonucu:
    """Ustanın teklifini (fotoğraf, PDF ya da yazı) okur ve rapordaki seçili paketle karşılaştırır.
    Model sadece teklifi okuyup yapılandırır; karar, kapsam ve garanti kontrolü tablodan yapılır.
    Tablo dışı işte (diger) paket yok: kapsam raporun kapsam kalemleri, fiyat yorumlanmaz."""
    teklif_istegi_kontrolu(is_turu, paket)
    fiyatli = is_turu in IS_FIYATLARI
    if len(kapsam) > MAKS_KAPSAM:
        raise HTTPException(400, "Kapsam kalemi en fazla 8 olabilir.")
    birim = birim if birim in BIRIM_YAZISI else ""
    if fiyat_temeli not in FIYAT_TEMELLERI:
        fiyat_temeli = "malzeme_dahil"
    if miktar is not None and miktar <= 0:
        miktar = None
    metin = metin.strip()
    if len(metin) > MAKS_TEKLIF_METNI:
        raise HTTPException(400, "Teklif yazısı çok uzun.")
    veri, tur = None, None
    if dosya is not None and dosya.filename:
        if dosya.content_type not in TEKLIF_DOSYA_TURLERI:
            raise HTTPException(400, "Teklif jpg, png, webp ya da PDF olmalı.")
        veri, tur = dosya.file.read(), dosya.content_type
        if tur == "application/pdf" and len(veri) > MAKS_PDF_BOYUTU:
            raise HTTPException(400, "PDF 10 MB'tan büyük olamaz.")
        if tur != "application/pdf" and len(veri) > MAKS_FOTO_BOYUTU:
            raise HTTPException(400, "Fotoğraf 5 MB'tan büyük olamaz.")
    if not metin and veri is None:
        raise HTTPException(400, "Teklifin fotoğrafını, PDF'ini ya da yazısını ekle.")

    if fiyatli:
        is_ = IS_FIYATLARI[is_turu]
        konular, is_adi, birim_kodu = kapsam_konulari(is_), is_["ad"], is_["birim"]
        paketler = "\n".join(
            f"- `{pk}` = {is_['paketler'][pk]['tanim']} ({', '.join(is_['paketler'][pk]['malzeme'])})" for pk in PAKET_SIRASI
        )
    else:
        konular = fiyatsiz_konular(kapsam)
        is_adi = (fiyat_cumlelerini_sil(noktali_virgulsuz(" ".join(is_adi.split()))) or "")[:40] or "Tadilat işi"
        birim_kodu = birim or "belli değil"
        paketler = "(yok, `materials_package` için null yaz)"
    mesaj = (
        f"İş: {is_adi} (birim: {birim_kodu})\n\nKapsam anahtarları (`scope` için):\n"
        + ("\n".join(f"- `{k}`: {ad}" for k, ad in konular.items()) or "(yok, `scope` için {} yaz)")
        + "\n\nPaketler (`materials_package` için):\n" + paketler
        + ("\n\nTeklif yazısı:\n<teklif>\n" + metin + "\n</teklif>" if metin else "")
        + ("\n\nTeklif ekteki dosyada." if veri is not None else "")
    )
    # scope sadece bu işin kapsam anahtarlarını içerir (şema işe göre değişir)
    kapsam_semasi = {
        "type": "object",
        "properties": {k: {"type": "string", "enum": ["dahil", "haric", "yazilmamis"]} for k in konular},
        "required": list(konular),
        "additionalProperties": False,
    }
    try:
        cevap = claude_cevabi(
            mesaj, veri, tur, TEKLIF_SYSTEM_PROMPT, sema=cikti_semasi(TeklifOkuma, degisen={"scope": kapsam_semasi})
        )
    except anthropic.AuthenticationError:
        raise HTTPException(500, "API anahtarı geçersiz. .env dosyasını kontrol et.")
    except anthropic.APIError as e:
        raise HTTPException(502, f"Claude API hatası: {e}")
    try:
        okuma = TeklifOkuma.model_validate(json_ayikla(cevap))
    except (json.JSONDecodeError, ValidationError):
        raise HTTPException(502, "Model şemaya uygun bir cevap döndürmedi.")
    if not okuma.is_offer:
        raise HTTPException(400, "Bu bir teklif gibi görünmüyor. Ustanın teklifini ekle.")
    teklif_metnini_temizle(okuma, konular, fiyatli)
    # Yazıyla gelen teklifte, ödeme şartında yazıda geçmeyen bir sayı varsa şart kullanılmaz (model rakam uydurmasın)
    if okuma.payment_terms and veri is None and not rakamlar_metinde_var(okuma.payment_terms, metin):
        okuma.payment_terms = None
    if not fiyatli:
        return fiyatsiz_teklifi_degerlendir(konular, miktar, birim or None, fiyat_temeli, okuma)
    sonuc = teklifi_degerlendir(is_turu, paket, miktar, fiyat_temeli, okuma)
    # Havuz ortancası sadece bilgi: kıyaslanan paket, teklifin fiyat temeli ve miktarıyla, kararı değiştirmez
    temel = okuma.price_basis or fiyat_temeli
    sonuc.pool = havuz_bilgisi(is_turu, sonuc.package, temel, sonuc.quantity)
    if sonuc.report_package:
        sonuc.report_package.pool = havuz_bilgisi(is_turu, paket, temel, sonuc.quantity)
    return sonuc


@app.post("/teklif-karsilastir", response_model=Karsilastirma)
def teklif_karsilastir(istek: KarsilastirmaIstegi) -> Karsilastirma:
    """2–3 teklifi kapsamı eşitleyip yan yana koyar. Model çağrılmaz; teklifler /teklif-kontrol'ün okuduğu haliyle gelir."""
    teklif_istegi_kontrolu(istek.is_turu, istek.paket)
    if istek.fiyat_temeli not in FIYAT_TEMELLERI:
        istek.fiyat_temeli = "malzeme_dahil"
    if istek.miktar is not None and istek.miktar <= 0:
        istek.miktar = None
    if istek.birim not in BIRIM_YAZISI:
        istek.birim = None
    fiyatli = istek.is_turu in IS_FIYATLARI
    konular = kapsam_konulari(IS_FIYATLARI[istek.is_turu]) if fiyatli else fiyatsiz_konular(istek.kapsam)
    for t in istek.offers:
        teklif_metnini_temizle(t, konular, fiyatli)
    return teklifleri_karsilastir(istek)


# ---------------------------------------------------------------- Kayıtlı anlaşmalar (Anlasmalar)
# Giriş yapan kullanıcının anlaşması veritabanında, girişsiz kullanıcınınki tarayıcıda (kozAnlasmalar) tutulur.
# Ek iş kontrolü ikisinde de aynı çalışır: istemci anlaşmanın girdisini ve önceki ek işlerin toplamını gönderir.

class EkIsKaydi(BaseModel):
    """Kullanıcının kabul edip anlaşmaya eklediği ek iş."""

    model_config = ConfigDict(extra="forbid")

    ad: str = Field(min_length=1, max_length=120)
    tutar: int = Field(gt=0, le=100_000_000)
    tarih: date


class KayitliAnlasma(BaseModel):
    id: int
    zaman: str
    baslik: str
    toplam: int | None
    girdi: AnlasmaGirdisi
    ek_isler: list[EkIsKaydi]


MAKS_EK_IS = 30


def anlasma_satiri(r) -> KayitliAnlasma:
    return KayitliAnlasma(
        id=r.Id, zaman=r.OlusturmaZamani.isoformat(), baslik=r.Baslik, toplam=r.Toplam,
        girdi=AnlasmaGirdisi.model_validate_json(r.Girdi), ek_isler=json.loads(r.EkIsler),
    )


@app.get("/anlasmalar", response_model=list[KayitliAnlasma])
def anlasmalar(authorization: str | None = Header(None)) -> list[KayitliAnlasma]:
    kullanici_id = giris_gerekli(authorization)
    with pyodbc.connect(DB_BAGLANTI) as baglanti:
        satirlar = baglanti.execute(
            "SELECT Id, OlusturmaZamani, Baslik, Toplam, Girdi, EkIsler FROM Anlasmalar"
            " WHERE KullaniciId = ? ORDER BY Id DESC",
            kullanici_id,
        ).fetchall()
    return [anlasma_satiri(r) for r in satirlar]


@app.post("/anlasmalar", response_model=KayitliAnlasma)
def anlasma_kaydet(girdi: AnlasmaGirdisi, authorization: str | None = Header(None)) -> KayitliAnlasma:
    """Anlaşma özetindeki alanları kaydeder. Başlık ve toplam özetten gelir."""
    kullanici_id = giris_gerekli(authorization)
    g = anlasma_girdisini_temizle(girdi)
    ozet = girdiden_ozet(g)
    with pyodbc.connect(DB_BAGLANTI) as baglanti:
        satir = baglanti.execute(
            "INSERT INTO Anlasmalar (KullaniciId, IsTuru, Baslik, Toplam, Girdi)"
            " OUTPUT INSERTED.Id, INSERTED.OlusturmaZamani, INSERTED.Baslik, INSERTED.Toplam, INSERTED.Girdi, INSERTED.EkIsler"
            " VALUES (?, ?, ?, ?, ?)",
            kullanici_id, g.is_turu, ozet.title, int(g.toplam) if g.toplam else None, g.model_dump_json(),
        ).fetchone()
    return anlasma_satiri(satir)


@app.post("/anlasmalar/{anlasma_id}/ek-isler", response_model=KayitliAnlasma)
def ek_isleri_ekle(anlasma_id: int, ekler: list[EkIsKaydi], authorization: str | None = Header(None)) -> KayitliAnlasma:
    """Kabul edilen ek işleri anlaşmaya ekler. Güncel toplam = anlaşma toplamı + ek işler."""
    kullanici_id = giris_gerekli(authorization)
    if not ekler:
        raise HTTPException(400, "Eklenecek ek iş yok.")
    with pyodbc.connect(DB_BAGLANTI) as baglanti:
        satir = baglanti.execute(
            "SELECT Id, OlusturmaZamani, Baslik, Toplam, Girdi, EkIsler FROM Anlasmalar WHERE Id = ? AND KullaniciId = ?",
            anlasma_id, kullanici_id,
        ).fetchone()
        if satir is None:
            raise HTTPException(404, "Anlaşma bulunamadı.")
        kayit = anlasma_satiri(satir)
        hepsi = kayit.ek_isler + [EkIsKaydi(ad=noktali_virgulsuz(e.ad) or "Ek iş", tutar=e.tutar, tarih=e.tarih) for e in ekler]
        if len(hepsi) > MAKS_EK_IS:
            raise HTTPException(400, "Bir anlaşmaya en fazla 30 ek iş eklenebilir.")
        metin = json.dumps([e.model_dump(mode="json") for e in hepsi], ensure_ascii=False)
        baglanti.execute("UPDATE Anlasmalar SET EkIsler = ? WHERE Id = ?", metin, anlasma_id)
    kayit.ek_isler = hepsi
    return kayit


@app.delete("/anlasmalar/{anlasma_id}")
def anlasma_sil(anlasma_id: int, authorization: str | None = Header(None)) -> dict:
    kullanici_id = giris_gerekli(authorization)
    with pyodbc.connect(DB_BAGLANTI) as baglanti:
        silinen = baglanti.execute("DELETE FROM Anlasmalar WHERE Id = ? AND KullaniciId = ?", anlasma_id, kullanici_id).rowcount
    if not silinen:
        raise HTTPException(404, "Anlaşma bulunamadı.")
    return {"silindi": True}


# ---------------------------------------------------------------- Ek iş kontrolü: model talebi okur, karar tablodan

class EkIsKalemiOkuma(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    amount: float | None
    quantity: float | None
    unit: Literal["m2", "m", "adet"] | None
    # Mesajdaki kapsam anahtarlarından biri, ana_is, miktar_artisi ya da null
    scope_key: str | None
    # Sadece scope_key null iken kullanılır
    in_scope: Literal["evet", "hayir", "belirsiz"]


class EkIsOkuma(BaseModel):
    """ek_is_prompt.md'deki çıktı şeması. Model sadece talepte yazanı okur ve anlaşma maddesiyle eşleştirir."""

    model_config = ConfigDict(extra="forbid")

    is_extra_request: bool
    contractor: str | None
    items: list[EkIsKalemiOkuma] = Field(max_length=10)
    total: float | None
    vat: Literal["dahil", "haric", "belirtilmemis"]


class FiyatYorumu(BaseModel):
    # yok: fiyat yorumlanmadı. gereksiz: kalem anlaşmada var
    level: Literal["normal", "yuksek", "dusuk", "yok", "gereksiz"]
    text: str
    range: list[int] | None


class EkIsKalemi(BaseModel):
    name: str
    amount: int | None
    status: Literal["evet", "hayir", "belirsiz"]
    # Eşleştiği anlaşma maddesi ("Fiyata dahil: tavan boyası" gibi)
    scope_text: str
    price: FiyatYorumu


class EkIsSonucu(BaseModel):
    items: list[EkIsKalemi]
    contractor: str | None
    agreement_total: int | None
    previous_extras: int
    # Bu talepte anlaşmada olmayan ya da belirsiz, tutarı yazılı kalemlerin toplamı
    request_total: int | None
    # Kabul edilirse yeni toplam. Anlaşma toplamı yoksa None
    new_total: int | None
    total_text: str
    warnings: list[str]
    # WhatsApp'a gidecek yanıt taslağı (şablon, model yazmaz)
    reply: str


EK_IS_PROMPT_DOSYASI = Path(__file__).parent / "promptlar" / "ek_is_prompt.md"
EK_IS_SYSTEM_PROMPT = EK_IS_PROMPT_DOSYASI.read_text(encoding="utf-8")
EK_IS_SEMASI = cikti_semasi(EkIsOkuma)
YAZILI_ONAY_UYARISI = "Ek işi yazılı onay vermeden başlatma. Tutarı ve kapsamı ustadan WhatsApp'tan yazılı al."
FIYAT_YORUMLANMADI = "Fiyat yorumlanmadı."
BIRIM_ESI = {"mt": "m"}


def anlasma_kapsami(g: AnlasmaGirdisi) -> dict[str, tuple[str, str]]:
    """Anlaşmadaki her konu: anahtar → (ad, durum). durum: dahil, haric (fiyata dahil değil), belirsiz (netleşecek ya da yazılmamış)."""
    if g.is_turu in IS_FIYATLARI:
        is_ = IS_FIYATLARI[g.is_turu]
        konular = kapsam_konulari(is_)
        ek_kalemler = set(is_["ek_kalemler"])
    else:
        konular = fiyatsiz_konular(g.kapsam)
        ek_kalemler = set(konular)
    sonuc = {}
    for k, ad in konular.items():
        if k in g.ekler:
            durum = "dahil"
        elif k in g.netlesecek or k not in ek_kalemler:
            durum = "belirsiz"
        else:
            durum = "haric"
        sonuc[k] = (ad, durum)
    return sonuc


def tutar_metinde_var(tutar: float, metin: str) -> bool:
    """Yazıyla gelen talepte modelin okuduğu tutar mesajda geçiyor mu? (18000, 18.000, 18 000, 18,000, 18 bin, 18bin)"""
    n = int(round(tutar))
    sade = re.sub(r"(?<=\d)[.\s,](?=\d{3}\b)", "", metin)
    if re.search(rf"(?<![\d]){n}(?![\d])", sade):
        return True
    if n % 1000 == 0 or n % 500 == 0:
        bin_ = re.escape(sayi_yazisi(n / 1000)).replace(",", "[,.]")
        return bool(re.search(rf"(?<![\d,.]){bin_}\s*bin", metin, re.IGNORECASE))
    return False


def ek_is_araligi(g: AnlasmaGirdisi, anahtar: str | None, k: EkIsKalemiOkuma) -> list[int] | None:
    """Ek işin tablodaki tahmini aralığı. Sadece fiyat tablosundaki işlerde, fiyatı olan ek kalemde ya da miktar artışında."""
    if g.is_turu not in IS_FIYATLARI or not anahtar:
        return None
    is_ = IS_FIYATLARI[g.is_turu]
    if anahtar == "miktar_artisi":
        if not k.quantity or k.unit != is_["birim"] or g.paket not in PAKET_SIRASI:
            return None
        alt, ust = paket_birim_araligi(is_, g.paket, g.fiyat_temeli)
        return [int(round(alt * k.quantity, -2)), int(round(ust * k.quantity, -2))]
    e = is_["ek_kalemler"].get(anahtar)
    if not e or not e["fiyat"]:
        return None
    alt, ust = e["fiyat"]
    if e["birim"] == "is":
        return [alt, ust]
    if k.quantity and k.unit == BIRIM_ESI.get(e["birim"], e["birim"]):
        return [int(round(alt * k.quantity, -2)), int(round(ust * k.quantity, -2))]
    return ek_tahmini(is_, anahtar, g.miktar)


def fiyat_yorumu(durum: str, aralik: list[int] | None, tutar: int | None, vat: str) -> FiyatYorumu:
    if durum == "evet":
        return FiyatYorumu(level="gereksiz", text="Bu iş anlaşmada var, ek ücret gerekmez.", range=None)
    if not aralik:
        return FiyatYorumu(level="yok", text=FIYAT_YORUMLANMADI, range=None)
    alt, ust = aralik
    aralik_yazisi = f"{tl_yazisi(alt)} – {tl_yazisi(ust)}"
    if not tutar:
        return FiyatYorumu(level="yok", text=f"Usta tutar yazmamış. Bizim tahminimiz {aralik_yazisi}.", range=aralik)
    net = kdv_haric(tutar, vat)
    if net > ust * (1 + ARALIK_PAYI):
        fark = round((net / ust - 1) * 100)
        return FiyatYorumu(level="yuksek", text=f"Tutar tahminimizin %{fark} üstünde ({aralik_yazisi}).", range=aralik)
    if net < alt * (1 - ARALIK_PAYI):
        return FiyatYorumu(level="dusuk", text=f"Tutar tahminimizin altında ({aralik_yazisi}). Neyin dahil olduğunu sor.", range=aralik)
    return FiyatYorumu(level="normal", text=f"Tutar tahminimizle uyumlu ({aralik_yazisi}).", range=aralik)


DURUM_YAZISI = {"dahil": "Anlaşmada fiyata dahil", "haric": "Anlaşmada fiyata dahil değil", "belirsiz": "Anlaşmada net yazılmamış"}


def ek_isi_degerlendir(g: AnlasmaGirdisi, onceki: int, o: EkIsOkuma, metin: str, dosya_var: bool) -> EkIsSonucu:
    kapsam = anlasma_kapsami(g)
    nv = noktali_virgulsuz
    kalemler: list[EkIsKalemi] = []
    tutarsiz = []
    for k in o.items:
        ad = (fiyat_cumlelerini_sil(nv(" ".join(k.name.split()))) or "Ek iş")[:120]
        tutar = int(round(k.amount)) if k.amount and k.amount > 0 else None
        # Yazıyla gelen talepte mesajda geçmeyen tutar kullanılmaz (model rakam uydurmasın)
        if tutar and not dosya_var and not tutar_metinde_var(tutar, metin):
            tutar = None
        if k.scope_key in kapsam:
            ad_, d = kapsam[k.scope_key]
            durum = {"dahil": "evet", "haric": "hayir", "belirsiz": "belirsiz"}[d]
            madde = f"{DURUM_YAZISI[d]}: {kucuk_harf(ad_)}"
        elif k.scope_key == "ana_is":
            durum, madde = "evet", "Anlaşmadaki ana işin parçası"
        elif k.scope_key == "miktar_artisi":
            durum, madde = "hayir", "Anlaşmadaki miktarın üstünde"
        else:
            # Anlaşmada karşılığı bulunamayan kalem: model "evet" dese de belirsiz sayılır
            durum = "hayir" if k.in_scope == "hayir" else "belirsiz"
            madde = "Anlaşmada yok" if durum == "hayir" else "Anlaşmada net yazılmamış"
        anahtar = k.scope_key if durum != "evet" else None
        kalemler.append(EkIsKalemi(
            name=ad, amount=tutar, status=durum, scope_text=madde,
            price=fiyat_yorumu(durum, ek_is_araligi(g, anahtar, k), tutar, o.vat),
        ))
        if durum != "evet" and not tutar:
            tutarsiz.append(ad)

    # Tek kalemde kalem tutarı yoksa talebin toplamı kalemin tutarıdır
    talep_toplami_yazili = int(round(o.total)) if o.total and o.total > 0 else None
    if talep_toplami_yazili and not dosya_var and not tutar_metinde_var(talep_toplami_yazili, metin):
        talep_toplami_yazili = None
    ucretli = [k for k in kalemler if k.status != "evet"]
    if len(ucretli) == 1 and ucretli[0].amount is None and talep_toplami_yazili:
        ucretli[0].amount = talep_toplami_yazili
        tutarsiz = [a for a in tutarsiz if a != ucretli[0].name]
        aralik = ucretli[0].price.range
        if aralik:
            ucretli[0].price = fiyat_yorumu(ucretli[0].status, aralik, ucretli[0].amount, o.vat)
    tutarlar = [k.amount for k in ucretli if k.amount]
    talep = sum(tutarlar) if tutarlar else None
    anlasma = int(g.toplam) if g.toplam else None

    if not ucretli:
        yeni, toplam_yazisi = (anlasma + onceki if anlasma else None), "Bu talepteki işler anlaşmada var, toplam değişmez."
    elif anlasma is None:
        yeni, toplam_yazisi = None, "Anlaşmada toplam yazılmamış, yeni toplam hesaplanamadı."
    elif talep is None:
        yeni, toplam_yazisi = None, "Usta tutar yazmamış, yeni toplam hesaplanamadı."
    else:
        yeni = anlasma + onceki + talep
        parcalar = [f"Anlaşma {tl_yazisi(anlasma)}"]
        if onceki:
            parcalar.append(f"önceki ek işler {tl_yazisi(onceki)}")
        parcalar.append(f"bu talep {tl_yazisi(talep)}")
        toplam_yazisi = ", ".join(parcalar) + f". Kabul edersen yeni toplam {tl_yazisi(yeni)}."
        if tutarsiz:
            toplam_yazisi += " Tutarı yazılmayan kalemler hariç."

    uyarilar = [YAZILI_ONAY_UYARISI]
    if tutarsiz:
        uyarilar.append("Tutarı yazılmayan kalem var: " + ", ".join(tutarsiz) + ". Tutarı yazılı iste.")
    if ucretli and o.vat == "belirtilmemis":
        uyarilar.append("KDV dahil mi yazılmamış, sor.")
    if any(k.status == "evet" for k in kalemler):
        uyarilar.append("Anlaşmada olan iş için ek ücret ödeme. Anlaşma özetini ustaya hatırlat.")

    usta = (fiyat_cumlelerini_sil(nv(o.contractor)) or "")[:80] if o.contractor else ""
    return EkIsSonucu(
        items=kalemler,
        contractor=usta or None,
        agreement_total=anlasma,
        previous_extras=onceki,
        request_total=talep,
        new_total=yeni,
        total_text=toplam_yazisi,
        warnings=uyarilar,
        reply=ek_is_yaniti(kalemler, usta or g.usta_adi),
    )


def ek_is_yaniti(kalemler: list[EkIsKalemi], usta: str) -> str:
    """Ustaya kısa, kibar yanıt. Sadece şablon: rakamlar ustanın yazdığı tutarlardır."""
    satirlar = [f"Merhaba {usta}," if usta else "Merhaba,", "Ek iş mesajını aldım."]
    for k in kalemler:
        if k.status == "evet":
            satirlar.append(f"- {k.name}: anlaşmamızda var, bunun için ek ücret ödemeyeceğim.")
        elif not k.amount:
            satirlar.append(f"- {k.name}: tutarı ve kapsamı yazılı iletir misin?")
        elif k.price.level == "yuksek":
            satirlar.append(f"- {k.name}: {tl_yazisi(k.amount)} yazmışsın, bana yüksek geldi. Tekrar bakabilir misin?")
        elif k.status == "belirsiz":
            satirlar.append(f"- {k.name}: anlaşmada net yazılmamış. {tl_yazisi(k.amount)} için neyin dahil olduğunu yazılı netleştirelim.")
        else:
            satirlar.append(f"- {k.name}: {tl_yazisi(k.amount)} yazmışsın. Kararımı yazılı ileteceğim.")
    satirlar.append("Ek işler yazılı onayım olmadan başlamasın. Teşekkürler.")
    return "\n".join(satirlar)


@app.post("/ek-is-kontrol", response_model=EkIsSonucu)
def ek_is_kontrol(
    anlasma: str = Form(...),
    onceki_ek_toplam: int = Form(0),
    metin: str = Form(""),
    dosya: UploadFile | None = File(None),
) -> EkIsSonucu:
    """İş başladıktan sonra ustanın istediği ek ücreti anlaşmayla karşılaştırır.
    anlasma: kayıtlı anlaşmanın girdisi (JSON). onceki_ek_toplam: daha önce kabul edilip eklenmiş ek işlerin toplamı.
    Model sadece talebi okur ve kalemleri anlaşma maddeleriyle eşleştirir. Fiyat yorumu, toplam ve yanıt tablodan ve şablondan."""
    try:
        g = anlasma_girdisini_temizle(AnlasmaGirdisi.model_validate_json(anlasma))
    except ValidationError:
        raise HTTPException(400, "Anlaşma bilgileri geçersiz.")
    if not 0 <= onceki_ek_toplam <= 100_000_000:
        raise HTTPException(400, "Önceki ek iş toplamı geçersiz.")
    metin = metin.strip()
    if len(metin) > MAKS_TEKLIF_METNI:
        raise HTTPException(400, "Mesaj çok uzun.")
    veri, tur = None, None
    if dosya is not None and dosya.filename:
        if dosya.content_type not in TEKLIF_DOSYA_TURLERI:
            raise HTTPException(400, "Dosya jpg, png, webp ya da PDF olmalı.")
        veri, tur = dosya.file.read(), dosya.content_type
        if tur == "application/pdf" and len(veri) > MAKS_PDF_BOYUTU:
            raise HTTPException(400, "PDF 10 MB'tan büyük olamaz.")
        if tur != "application/pdf" and len(veri) > MAKS_FOTO_BOYUTU:
            raise HTTPException(400, "Fotoğraf 5 MB'tan büyük olamaz.")
    if not metin and veri is None:
        raise HTTPException(400, "Ustanın mesajını yapıştır ya da fotoğrafını, PDF'ini ekle.")

    ozet = girdiden_ozet(g)
    kapsam = anlasma_kapsami(g)
    gruplar = {"dahil": [], "haric": [], "belirsiz": []}
    for k, (ad, d) in kapsam.items():
        gruplar[d].append(f"- `{k}`: {ad}")
    liste = lambda x: "\n".join(x) or "(yok)"
    # Modele sadece kapsam maddeleri gider (tarih, toplam ve ödeme maddeleri ustanın tutarıyla karışmasın)
    kapsam_maddeleri = []
    for m in ozet.items:
        if m.startswith("Başlangıç"):
            break
        kapsam_maddeleri.append(m)
    mesaj = (
        "Anlaşmanın kapsam maddeleri:\n<anlasma>\n" + "\n".join(f"- {m}" for m in kapsam_maddeleri) + "\n</anlasma>"
        + "\n\nKapsam anahtarları (`scope_key` için):\n"
        + "Fiyata dahil:\n" + liste(gruplar["dahil"])
        + "\nFiyata dahil değil:\n" + liste(gruplar["haric"])
        + "\nNet yazılmamış:\n" + liste(gruplar["belirsiz"])
        + f"\n\nAna iş: {ozet.items[0].removeprefix('İş: ')}"
        + ("\n\nUstanın ek iş mesajı:\n<mesaj>\n" + metin + "\n</mesaj>" if metin else "")
        + ("\n\nUstanın ek iş talebi ekteki dosyada." if veri is not None else "")
    )
    try:
        cevap = claude_cevabi(mesaj, veri, tur, EK_IS_SYSTEM_PROMPT, sema=EK_IS_SEMASI)
    except anthropic.AuthenticationError:
        raise HTTPException(500, "API anahtarı geçersiz. .env dosyasını kontrol et.")
    except anthropic.APIError as e:
        raise HTTPException(502, f"Claude API hatası: {e}")
    try:
        okuma = EkIsOkuma.model_validate(json_ayikla(cevap))
    except (json.JSONDecodeError, ValidationError):
        raise HTTPException(502, "Model şemaya uygun bir cevap döndürmedi.")
    if not okuma.is_extra_request or not okuma.items:
        raise HTTPException(400, "Bu mesajda ek iş talebi bulamadık. Ustanın ek iş mesajını ekle.")
    return ek_isi_degerlendir(g, onceki_ek_toplam, okuma, metin, veri is not None)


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
    with pyodbc.connect(DB_BAGLANTI) as baglanti:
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
    with pyodbc.connect(DB_BAGLANTI) as baglanti:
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


@app.get("/fiyat-havuzu", response_model=HavuzOzeti)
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


@app.get("/fiyat-havuzu/ilceler")
def havuz_ilceleri() -> list[str]:
    return HAVUZ["ilceler"]


@app.post("/fiyat-havuzu")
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
    alt, ust = paket_birim_araligi(is_, k.paket, k.fiyat_temeli)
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


# React derlemesinin JS/CSS dosyaları (npm run build ile frontend/dist oluşur)
app.mount("/assets", StaticFiles(directory=ARAYUZ_KLASORU / "assets", check_dir=False), name="assets")
