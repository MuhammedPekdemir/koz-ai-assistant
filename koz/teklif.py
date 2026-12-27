"""Usta teklifi: POST /teklif-kontrol ve /teklif-karsilastir."""

import json
import re
from typing import Literal

import anthropic
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from . import ayarlar
from .ayarlar import (
    IS_FIYATLARI,
    KOK,
    MAKS_FOTO_BOYUTU,
    MAKS_PDF_BOYUTU,
    MAKS_TEKLIF_METNI,
    PAKET_SIRASI,
    TEKLIF_DOSYA_TURLERI,
)
from .fiyat import (
    ARALIK_PAYI,
    BIRIM_YAZISI,
    FIYAT_TEMELLERI,
    MAKS_ODEME_METNI,
    PAKET_ADLARI,
    VARSAYILAN_ODEME,
    beklenen_aralik,
    ek_tahmini,
    fiyatsiz_konular,
    gerekirse_mi,
    kapsam_konulari,
    kdv_haric,
    paket_birim_araligi,
    teklif_istegi_kontrolu,
    yuz_yuvarla,
)
from .havuz import HavuzOzeti, havuz_bilgisi
from .metin import (
    MAKS_KAPSAM,
    fiyat_cumlelerini_sil,
    ilk_harf_kucuk,
    kucuk_harf,
    noktali_virgulsuz,
    sayi_yazisi,
    tl_yazisi,
)
from .model import cikti_semasi, claude_cevabi, json_ayikla
from .sinir import model_siniri
from .yeni_is import Miktar

router = APIRouter()
# Karşılaştırma ayrı: ek bölümler kapalıyken adresi açılmaz (main.py)
karsilastirma_router = APIRouter()


TEKLIF_PROMPT_DOSYASI = KOK / "promptlar" / "teklif_prompt.md"

# Teklif okuma: işe göre kapsam anahtarları kullanıcı mesajında gider (bkz. /teklif-kontrol)
TEKLIF_SYSTEM_PROMPT = TEKLIF_PROMPT_DOSYASI.read_text(encoding="utf-8")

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
    # Ayrı fiyatlanan ek kalem mi. İşin kendi parçası olan maddede (iki kat boya gibi) False: aralığa eklenmesi gerekmez
    extra: bool = True


class TeklifKarari(BaseModel):
    """Karar sadece fiyat ve kapsama göre. Ödeme şartı karara girmez."""

    level: Literal["pahali", "normal", "supheli_ucuz", "belirsiz"]
    label: str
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
            text="Ölçü belli değil, fiyatı karşılaştıramadık. Ölçüyü teklife yazdır.",
        )
    if toplam > aralik[1] * (1 + ARALIK_PAYI):
        fark = round((toplam / aralik[1] - 1) * 100)
        return TeklifKarari(
            level="pahali", label="Pahalı", text=f"Beklediğimiz aralığın %{fark} üstünde. Fiyata dahil olanları tekrar sor."
        )
    if toplam < ekonomik[0] * (1 - ARALIK_PAYI):
        return TeklifKarari(level="supheli_ucuz", label="Şüpheli ucuz", text="Çok ucuz, kapsam veya malzeme eksik olabilir.")
    if paket != "ekonomik" and toplam < aralik[0] * (1 - ARALIK_PAYI):
        ad = PAKET_ADLARI[paket]
        return TeklifKarari(
            level="normal", label="Normal", text=f"Fiyat {ad} paketin altında. Malzemenin {ad} paket olduğunu yazılı iste."
        )
    return TeklifKarari(level="normal", label="Normal", text="Toplam beklediğimiz aralıkta.")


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
        uyarilar.append(f"Teklifte {sayi_yazisi(miktar)} {birim} yazıyor, senin verdiğin ölçü {sayi_yazisi(rapor_miktari)} {birim}. Kontrol et.")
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


ISCILIK_FIYATI_YOK = "Teklif sadece işçilik. Bu işte sadece işçilik fiyatı verimiz yok, fiyatı yorumlamıyoruz."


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
            key=k, name=ad, status=t.scope.get(k, "yazilmamis"), estimate=ek_tahmini(is_, k, miktar), optional=gerekirse_mi(is_, k),
            extra=k in is_["ek_kalemler"],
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
        birim_araligi = paket_birim_araligi(is_, pk, temel)
        return PaketKiyasi(
            package=pk,
            decision=(
                TeklifKarari(level="belirsiz", label="Fiyat yorumlanmadı", text=ISCILIK_FIYATI_YOK)
                if net and not birim_araligi else teklif_karari(net, aralik_, ekonomik, pk)
            ),
            range=aralik_,
            unit_range=birim_araligi,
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


# Ölçüler bu orandan fazla farklıysa küçük teklif büyüğe tamamlanır
OLCU_PAYI = 0.05


def malzeme_tahmini(is_: dict, paket: str, miktar: float | None) -> int | None:
    """Sadece işçilik teklifine eklenecek malzeme: malzeme dahil ve sadece işçilik fiyatlarının ortaları arasındaki fark."""
    dolu, iscilik = (paket_birim_araligi(is_, paket, t) for t in ("malzeme_dahil", "sadece_iscilik"))
    if not miktar or not dolu or not iscilik:
        return None
    return yuz_yuvarla((sum(dolu) - sum(iscilik)) / 2 * miktar)


def teklifleri_karsilastir(istek: KarsilastirmaIstegi) -> Karsilastirma:
    """Kapsam eşitleme: bir teklifte dahil olup diğerinde olmayan kalemin tahmini ortası eksik olanın toplamına eklenir.
    Ölçüsü küçük teklif en büyük ölçüye tamamlanır. Biri sadece işçilik, diğeri malzeme dahilse işçilik teklifine
    malzemenin tahmini eklenir, tahmin yoksa o teklif fiyat kıyasına girmez.
    Öneri: şüpheli ucuz olmayanlar arasında eşitlenmiş toplamı en düşük olan (sadece fiyat ve kapsam)."""
    if istek.is_turu not in IS_FIYATLARI:
        return fiyatsiz_teklifleri_karsilastir(istek)
    teklifler = istek.offers
    sonuclar = [teklifi_degerlendir(istek.is_turu, istek.paket, istek.miktar, istek.fiyat_temeli, t) for t in teklifler]
    durumlar = [{m.key: m.status for m in s.scope} for s in sonuclar]
    sira = range(len(sonuclar))
    is_ = IS_FIYATLARI[istek.is_turu]
    temeller = [t.price_basis or istek.fiyat_temeli for t in teklifler]
    olcu = max((s.quantity for s in sonuclar if s.quantity), default=None)

    sutunlar = []
    for i, s in enumerate(sonuclar):
        digerleri = [durumlar[j] for j in sira if j != i]
        ek, eklenen, sorulacak = 0, [], []
        kiyaslanir = bool(s.net_total)
        if s.net_total and s.quantity and (olcu - s.quantity) / olcu > OLCU_PAYI:
            fark = round(olcu - s.quantity, 2)
            orta = yuz_yuvarla(s.net_total / s.quantity * fark)
            ek += orta
            eklenen.append(f"{sayi_yazisi(fark)} {BIRIM_YAZISI[is_['birim']]} ölçü farkı (tahmini {tl_yazisi(orta)})")
        if temeller[i] == "sadece_iscilik" and "malzeme_dahil" in temeller:
            orta = malzeme_tahmini(is_, s.package, olcu)
            if orta:
                ek += orta
                eklenen.append(f"Malzeme (tahmini {tl_yazisi(orta)})")
            else:
                sorulacak.append("Malzeme")
                kiyaslanir = False
        for m in s.scope:
            if m.status == "dahil" or not any(d[m.key] == "dahil" for d in digerleri):
                continue
            # Gerekirse kalem eşitlenmiş toplama eklenmez, sorulacaklara düşer
            if m.optional:
                sorulacak.append(f"{m.name} (gerekirse)")
            elif tahmin := ek_tahmini(is_, m.key, olcu):
                orta = yuz_yuvarla(sum(tahmin) / 2)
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
            adjusted_total=yuz_yuvarla(s.net_total + ek) if kiyaslanir else None,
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
    kiyassiz = [i for i in sira if i not in toplamli]
    # Toplamı var ama kıyaslanamıyorsa sebep malzemenin eksik olmasıdır
    eksik_toplam = "malzeme dahil toplamı" if any(sutunlar[i].net_total for i in kiyassiz) else "toplamı"
    kiyassiz_adlari = " ve ".join(TEKLIF_HARFLERI[i] for i in kiyassiz)
    if len(toplamli) < 2:
        # Tek toplamla "daha ucuz" denemez
        return Karsilastirma(offers=sutunlar, recommendation=(
            f"Fiyat kıyası yapamadık. {kiyassiz_adlari} için {eksik_toplam} yazılı iste, sonra tekrar karşılaştır."
        ))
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
    if all(sutunlar[k].adjusted_total < sutunlar[j].adjusted_total for j in digerleri if j in toplamli):
        eslesti = any(sutun.added for sutun in sutunlar)
        sebepler.append("kapsam eşitlenince daha ucuz" if eslesti else "daha ucuz")
    gun = teklifler[k].duration_days
    if gun and all(teklifler[j].duration_days and gun < teklifler[j].duration_days for j in digerleri):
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
        oneri = "Fiyat ve kapsam denk. Garanti, ödeme şartı ve referanslara göre seç."
    # Fiyatı tahmin edilemeyen eksik kalem eşitlenmiş toplama girmez: "daha ucuz" gerekçesi bunu söylemeden yanıltır
    eksik = [kucuk_harf(m) for m in sutunlar[k].ask if not m.endswith("(gerekirse)")]
    if eksik:
        oneri += f" Ama {TEKLIF_HARFLERI[k]} teklifinde {' ve '.join(eksik)} dahil değil, fiyatını sor ve ekle."
    if kiyassiz:
        oneri += f" {kiyassiz_adlari} fiyat kıyasına girmedi, {eksik_toplam} yazılı iste."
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


@router.post("/teklif-kontrol", response_model=TeklifSonucu, dependencies=[Depends(model_siniri)])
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
    if ayarlar.EK_BOLUMLER_ACIK:
        temel = okuma.price_basis or fiyat_temeli
        sonuc.pool = havuz_bilgisi(is_turu, sonuc.package, temel, sonuc.quantity)
        if sonuc.report_package:
            sonuc.report_package.pool = havuz_bilgisi(is_turu, paket, temel, sonuc.quantity)
    return sonuc


@karsilastirma_router.post("/teklif-karsilastir", response_model=Karsilastirma)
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
