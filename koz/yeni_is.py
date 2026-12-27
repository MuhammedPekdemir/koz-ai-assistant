"""Yeni iş bölümü: POST /yeni-islem ve akışlı sürümü, paketler ve fiyat hesabı."""

import json
import re
from datetime import date
from typing import Literal

import anthropic
import pyodbc
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from . import ayarlar
from .ayarlar import FIYATLAR, FOTO_TURLERI, IS_FIYATLARI, KOK, MAKS_FOTO_BOYUTU, PAKET_SIRASI
from .fiyat import FIYAT_TEMELLERI, ek_tahmini
from .hesap import kullanici_bul
from .metin import fiyat_cumlelerini_sil, kapsam_kalemlerini_temizle, kucuk_harf, noktali_virgulsuz
from .model import (
    cikti_semasi,
    claude_akisi,
    claude_cevabi,
    ev_bilgisi_var,
    json_ayikla,
    profili_ekle,
    soru_turunu_ekle,
)
from .sinir import model_siniri
from .veritabani import baglan

router = APIRouter()


YENI_PROMPT_DOSYASI = KOK / "promptlar" / "yeni_islem_prompt.md"

YENI_FOTO_ACIKLAMASI = (
    "Kullanıcı sadece işin yapılacağı yerin fotoğrafını gönderdi. Fotoğraftan yapılacak işi anla; "
    "iş belli değilse ne yaptırmak istediğini sor."
)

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

# Kasım–Mart kış sayılır (mevsim notu için)
KIS_AYLARI = {11, 12, 1, 2, 3}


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
    # Miktarla çarpılmış tahmini tutar. Miktar yoksa ya da kalem başka birimle sayılıyorsa boş
    cost: list[int] | None = None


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
    # Aynı mesajda yazılan diğer işler, her biri tek başına istek olarak gönderilebilecek bir cümle. Rapor ilk işindir
    other_jobs: list[str] = []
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
    # Fiyatın neyi kapsadığı: vitrindeki kısa etiket ve paketlerin altındaki açıklama (backend doldurur)
    price_label: str | None = None
    price_note: str | None = None
    extra_questions: list[UstayaSoru] = []
    # Aşağıdakileri backend fiyatlar.json'dan doldurur; model yazmaz, yazdıysa silinir
    packages: list[Paket] = []
    extra_items: list[EkKalem] = []
    contractor_questions: list[UstayaSoru] = []
    surprise_margin: str | None = None
    season_note: str | None = None
    handover_checklist: list[str] = []
    # Giriş yapan kullanıcıda kaydın numarası (YeniIsler), girişsizde ya da kayıt başarısızsa boş
    record_id: int | None = None


ISCILIK_YOK_NOTU = "Bu iş için sadece işçilik fiyatı yok, malzemeli fiyat gösterildi. "


def satir_maliyeti(satir: dict, is_: dict, miktar: Miktar, istenen: str) -> Maliyet | None:
    """Bir paket satırının toplam fiyatı. Miktar yoksa ya da birim uymuyorsa sadece birim fiyat verilemez, boş döner."""
    if miktar.value is None or miktar.unit != is_["birim"]:
        return None
    temel, not_ = istenen, is_["not"]
    if satir.get(temel) is None:
        # Bu işte sadece işçilik fiyatı yok (örn. pencere montajla birlikte satılır)
        temel = "malzeme_dahil"
        not_ = ISCILIK_YOK_NOTU + not_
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


# Bir mesajdan en fazla bu kadar ek iş ayrılır
MAKS_DIGER_IS = 5
MAKS_DIGER_IS_METNI = 300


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
    digerleri = (fiyat_cumlelerini_sil(nv(" ".join(x.split()))) for x in rapor.other_jobs)
    rapor.other_jobs = [x[:MAKS_DIGER_IS_METNI] for x in dict.fromkeys(digerleri) if x][:MAKS_DIGER_IS]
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


def tekrarsiz_sorular(sabit: list[UstayaSoru], ozel: list[str]) -> list[UstayaSoru]:
    """Modelin özel sorusu tablodaki "... dahil mi?" sorusunu zaten kapsıyorsa tablodaki soru düşer.
    Kapsamak: sorunun bütün konu kelimeleri özel soruda da geçiyor (ekler farklı olabilir, ilk 5 harfe bakılır)."""
    genel = {"fiyata", "fiyat", "teklife", "teklif", "dahil"}

    def konular(soru: str) -> set[str]:
        return {k[:5] for k in kelimeler(soru) if len(k) >= 3 and k not in genel}

    ozel_konular = [konular(o) for o in ozel if "dahil" in kucuk_harf(o)]
    return [
        q for q in sabit
        if "dahil" not in kucuk_harf(q.question) or not any(konular(q.question) <= o for o in ozel_konular)
    ]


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
    iscilik_yok = istenen == "sadece_iscilik" and not all(
        s.get("sadece_iscilik") for p in is_["paketler"].values() for s in p["satirlar"]
    )
    rapor.price_label = (
        "sadece işçilik" if istenen == "sadece_iscilik" and not iscilik_yok
        else is_.get("fiyat_etiketi", "malzeme ve işçilik dahil")
    )
    rapor.price_note = (ISCILIK_YOK_NOTU if iscilik_yok else "") + is_["not"]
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
        EkKalem(
            key=k, name=is_["ek_kalemler"][k]["ad"], unit=is_["ek_kalemler"][k]["birim"], price=is_["ek_kalemler"][k]["fiyat"],
            cost=ek_tahmini(is_, k, rapor.quantity.value if rapor.quantity.unit == is_["birim"] else None),
        )
        for k in rapor.extras
    ]
    # İşe özel sorular, ardından her işte sorulan keşif ve garanti soruları
    is_sorulari = [UstayaSoru(question=q["soru"], if_no=q["hayirsa"]) for q in is_["ustaya_sor"]]
    rapor.contractor_questions = tekrarsiz_sorular(is_sorulari, ozel_sorular) + sabit_sorular
    rapor.questions_for_contractor = [q.question for q in rapor.contractor_questions] + ozel_sorular
    # "Dikkat et" modele bırakılmaz: işin elle hazırlanmış kazık listesi
    rapor.red_flags = list(is_["kazik_listesi"])
    # Sabit bilgiler: eski binada sürpriz payı yüksek, teslim listesi işe göre, mevsim notu aya göre
    pay = FIYATLAR["surpriz_payi"]
    rapor.surprise_margin = pay["eski_bina"] if bina_yasi == "25 yıldan eski" else pay["normal"]
    rapor.season_note = FIYATLAR["mevsim_notlari"][is_["mevsim_grubu"]]["kis" if ay in KIS_AYLARI else "yaz"]
    rapor.handover_checklist = list(is_["teslim_listesi"])


# yeni_islem_prompt.md 6. bölümdeki sıra. Akıştaki aşama işaretleri (quantity, extra_questions) bu sıraya dayanır
YENI_ISLEM_ALANLARI = [
    "job_type", "needs_more_info", "questions", "other_jobs", "job_name", "scope", "quantity", "price_basis",
    "recommended_package", "extras", "extras_evidence", "advice", "personal_note", "extra_questions", "scope_items",
    "work_steps", "duration", "assumptions", "safety_warning",
]
YENI_ISLEM_SEMASI = cikti_semasi(YeniIslemRaporu, YENI_ISLEM_ALANLARI)

# Yeni iş raporu orta eforla istenir: düşünme kısalır, çıktı ve bekleme azalır (varsayılan high)
RAPOR_EFORU = "medium"
# Bekleme ekranındaki adımlar. Akışta şemadaki alan yazılmaya başlayınca sonraki adıma geçilir (şema sırası prompt 6. bölüm)
RAPOR_ASAMALARI = {1: "İşi anlıyorum", 2: "Fiyatları çıkarıyorum", 3: "Soruları hazırlıyorum"}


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
                "packages", "extra_items", "contractor_questions", "price_date", "price_label", "price_note", "surprise_margin",
                "season_note", "handover_checklist", "record_id",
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


def is_basligi(rapor: YeniIslemRaporu) -> str:
    is_ = IS_FIYATLARI.get(rapor.job_type or "")
    return is_["ad"] if is_ else rapor.job_name or "Tadilat işi"


def rapor_sahibi(authorization: str | None) -> int | None:
    """Raporun kaydedileceği kullanıcı. Oturumu bitmişse 401. Veritabanına ulaşılamazsa rapor yine hazırlanır, kaydedilmez.
    Hesap bölümü kapalıyken kimse aranmaz, rapor kaydedilmez."""
    if not ayarlar.EK_BOLUMLER_ACIK:
        return None
    try:
        return kullanici_bul(authorization)
    except pyodbc.Error as e:
        print(f"!! Oturum okunamadı, rapor kaydedilmeyecek: {e}")
        return None


def raporu_kaydet(rapor: YeniIslemRaporu, aciklama: str, kullanici_id: int | None) -> None:
    """Giriş yapan kullanıcının raporu hesabına kaydedilir. Soru turu, arıza ve kapsam dışı cevap kaydedilmez.
    Kayıt başarısız olsa da kullanıcı raporunu alır."""
    if kullanici_id is None or rapor.needs_more_info or rapor.job_type in (None, "ariza", "kapsam_disi"):
        return
    try:
        with baglan() as baglanti:
            rapor.record_id = baglanti.execute(
                "INSERT INTO YeniIsler (KullaniciId, Aciklama, IsTuru, Baslik, Paket, Rapor)"
                " OUTPUT INSERTED.Id VALUES (?, ?, ?, ?, ?, ?)",
                kullanici_id, aciklama.strip(), rapor.job_type, is_basligi(rapor), rapor.recommended_package,
                rapor.model_dump_json(exclude={"record_id"}),
            ).fetchone()[0]
    except pyodbc.Error as e:
        rapor.record_id = None
        print(f"!! Yeni iş raporu kaydedilemedi: {e}")


@router.post("/yeni-islem", response_model=YeniIslemRaporu, dependencies=[Depends(model_siniri)])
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
    authorization: str | None = Header(None),
) -> YeniIslemRaporu:
    kullanici_id = rapor_sahibi(authorization)
    profil = dict(ustalik=ustalik, oturma=oturma, kat=kat, bina_yasi=bina_yasi, isinma=isinma)
    metin, foto_verisi, foto_turu = yeni_islem_hazirla(aciklama, foto, sorular, cevaplar, profil)
    try:
        cevap = claude_cevabi(metin, foto_verisi, foto_turu, YENI_SYSTEM_PROMPT, RAPOR_EFORU, YENI_ISLEM_SEMASI)
    except anthropic.AuthenticationError:
        raise HTTPException(500, "API anahtarı geçersiz. .env dosyasını kontrol et.")
    except anthropic.APIError as e:
        raise HTTPException(502, f"Claude API hatası: {e}")
    rapor = yeni_islem_raporu(cevap, bool(sorular), profil, " ".join([aciklama, *cevaplar]), foto_verisi is not None)
    raporu_kaydet(rapor, aciklama, kullanici_id)
    return rapor


@router.get("/is-bilgisi", response_model=YeniIslemRaporu)
def is_bilgisi(is_turu: str, miktar: float | None = None, fiyat_temeli: str = "malzeme_dahil") -> YeniIslemRaporu:
    """"Teklifim var" girişi raporsuz çalışır: fiyatın paketleri, kaynakları ve tarihi tablodan aynı biçimde gelir.
    Model çağrılmaz, kayıt açılmaz."""
    is_ = IS_FIYATLARI.get(is_turu)
    if is_ is None:
        raise HTTPException(404, "Bu iş fiyat tablosunda yok.")
    rapor = YeniIslemRaporu(
        job_type=is_turu, needs_more_info=False, questions=[], scope=None,
        quantity=Miktar(value=miktar if miktar and miktar > 0 else None, unit=is_["birim"]),
        price_basis=fiyat_temeli if fiyat_temeli in FIYAT_TEMELLERI else "malzeme_dahil",
        work_steps=[], duration=None, assumptions=[], safety_warning=None,
    )
    paketleri_hesapla(rapor)
    return rapor


def ndjson(veri: dict) -> str:
    return json.dumps(veri, ensure_ascii=False) + "\n"


@router.post("/yeni-islem/akis", dependencies=[Depends(model_siniri)])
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
    authorization: str | None = Header(None),
) -> StreamingResponse:
    """/yeni-islem ile aynı rapor, satır satır JSON akışıyla: önce bekleme ekranının adımları
    ({"asama": 1, "metin": "İşi anlıyorum"}), en sonda {"rapor": {...}} ya da {"hata": "...", "durum": 502}.
    Girdi hataları akış başlamadan normal 400, süresi dolmuş oturum 401 olarak döner."""
    kullanici_id = rapor_sahibi(authorization)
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
                    raporu_kaydet(rapor, aciklama, kullanici_id)
                    yield ndjson({"rapor": rapor.model_dump(mode="json")})
        except HTTPException as e:
            yield ndjson({"hata": e.detail, "durum": e.status_code})
        except anthropic.AuthenticationError:
            yield ndjson({"hata": "API anahtarı geçersiz. .env dosyasını kontrol et.", "durum": 500})
        except anthropic.APIError as e:
            yield ndjson({"hata": f"Claude API hatası: {e}", "durum": 502})

    # Ara sunucu (nginx vb.) akışı biriktirmesin
    return StreamingResponse(akis(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"})
