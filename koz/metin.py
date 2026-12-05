"""Kullanıcıya dönük metinleri temizleyen ve biçimlendiren yardımcılar."""

import re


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


# Malzeme adı cümle içinde küçük harfle başlar; özel addan gelen sıfatlar büyük kalır
BUYUK_KALAN = ("Amerikan",)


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
