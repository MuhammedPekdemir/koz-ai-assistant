"""Fiyat tablosundan (fiyatlar.json) aralık, KDV ve toplam hesapları. Yeni iş, teklif, anlaşma, ek iş ve havuz ortak kullanır."""

from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel

from .ayarlar import IS_FIYATLARI, KDV_ORANI, PAKET_SIRASI
from .metin import MAKS_KAPSAM, kapsam_kalemlerini_temizle


class ToplamKontrolu(BaseModel):
    """Girilen toplamın önerilen aralıkla kıyası. Sadece ekranda gösterilir, ustaya giden metne girmez."""

    # cok_dusuk / cok_yuksek: büyük olasılıkla yazım hatası (eksik ya da fazla sıfır), havuz düğmesi gizlenir
    level: Literal["cok_yuksek", "yuksek", "dusuk", "cok_dusuk", "normal"]
    text: str


PAKET_ADLARI = {"ekonomik": "Ekonomik", "orta": "Orta", "iyi": "İyi"}
BIRIM_YAZISI = {"m2": "m²", "adet": "adet", "m": "metre"}
FIYAT_TEMELLERI = ("sadece_iscilik", "malzeme_dahil")
KDV_DURUMLARI = ("dahil", "haric", "belirtilmemis")
# Toplam ya da teklif önerilen aralığın %15'ten fazla dışındaysa uyarılır
ARALIK_PAYI = 0.15

# Ödeme şartı yazılmamışsa anlaşma özetinde
VARSAYILAN_ODEME = "Belirtilmedi"
MAKS_ODEME_METNI = 150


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


def paket_birim_araligi(is_: dict, paket: str, fiyat_temeli: str) -> list[int] | None:
    """Paketin ek kalemsiz birim fiyat aralığı; fayansta iki satırın en düşüğü ve en yükseği.
    İşte sadece işçilik fiyatı yoksa (kapı, pencere, dolap) None: işçilik teklifi malzemeli fiyatla kıyaslanmaz."""
    fiyatlar = [s.get(fiyat_temeli) for s in is_["paketler"][paket]["satirlar"]]
    if not all(fiyatlar):
        return None
    return [min(f[0] for f in fiyatlar), max(f[1] for f in fiyatlar)]


def beklenen_aralik(is_: dict, paket: str, miktar: float | None, fiyat_temeli: str, dahil: list[str]) -> list[int] | None:
    """Paketin toplam aralığı ve dahil ek kalemlerin tahmini. Fayansta tek usta ve kurumsal satırların
    en düşüğü ile en yükseği alınır. Miktar ya da bu temelde fiyat yoksa karşılaştırma yapılamaz."""
    birim = paket_birim_araligi(is_, paket, fiyat_temeli)
    if not miktar or not birim:
        return None
    alt, ust = (x * miktar for x in birim)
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
        return ToplamKontrolu(level="yuksek", text=f"Bu toplam beklediğimiz aralığın %{fark} üstünde. Fiyata dahil olanları tekrar sor.")
    if toplam < alt * (1 - ARALIK_PAYI):
        return ToplamKontrolu(
            level="dusuk",
            text="Bu toplam aralığın altında. Malzeme ya da kapsam eksik olabilir, 'dahil değil' maddelerini kontrol et.",
        )
    return ToplamKontrolu(level="normal", text="Toplam beklediğimiz aralıkta.")


def fiyatsiz_konular(kalemler: list[str]) -> dict[str, str]:
    """Tablo dışı işin kapsam kalemleri: raporun scope_items sırasıyla k1, k2, ... anahtarları.
    Arayüz aynı sırayla aynı anahtarları üretir (boş kalem anahtarı kaydırmaz)."""
    konular = {}
    for i, k in enumerate(kalemler[:MAKS_KAPSAM], 1):
        ad = kapsam_kalemlerini_temizle([k])
        if ad:
            konular[f"k{i}"] = ad[0]
    return konular


def teklif_istegi_kontrolu(is_turu: str, paket: str) -> None:
    """Tablo dışı işte (diger) paket aranmaz."""
    if is_turu == "diger":
        return
    if is_turu not in IS_FIYATLARI:
        raise HTTPException(400, "Bu iş için teklif kontrolü yapılamıyor.")
    if paket not in PAKET_SIRASI:
        raise HTTPException(400, "Paket geçersiz.")
