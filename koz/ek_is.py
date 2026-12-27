"""Ek iş kontrolü: POST /ek-is-kontrol."""

import json
import re
from typing import Literal

import anthropic
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .anlasma import AnlasmaGirdisi, anlasma_girdisini_temizle, girdiden_ozet
from .ayarlar import (
    IS_FIYATLARI,
    KOK,
    MAKS_FOTO_BOYUTU,
    MAKS_PDF_BOYUTU,
    MAKS_TEKLIF_METNI,
    PAKET_SIRASI,
    TEKLIF_DOSYA_TURLERI,
)
from .fiyat import ARALIK_PAYI, ek_tahmini, fiyatsiz_konular, kapsam_konulari, kdv_haric, paket_birim_araligi
from .metin import fiyat_cumlelerini_sil, kucuk_harf, noktali_virgulsuz, sayi_yazisi, tl_yazisi
from .model import cikti_semasi, claude_cevabi, json_ayikla
from .sinir import model_siniri

router = APIRouter()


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


EK_IS_PROMPT_DOSYASI = KOK / "promptlar" / "ek_is_prompt.md"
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
        birim = paket_birim_araligi(is_, g.paket, g.fiyat_temeli)
        if not birim:
            return None
        alt, ust = birim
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
        if {g.kdv, o.vat} == {"dahil", "haric"}:
            toplam_yazisi += (
                f" Anlaşma KDV {'dahil' if g.kdv == 'dahil' else 'hariç'}, bu talep KDV {'dahil' if o.vat == 'dahil' else 'hariç'}."
                " Toplamı aynı KDV durumuyla yazılı iste."
            )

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


@router.post("/ek-is-kontrol", response_model=EkIsSonucu, dependencies=[Depends(model_siniri)])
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
