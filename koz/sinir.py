"""Model kullanım sınırları: bir bağlantının günlük istek sayısı ve sitenin günlük toplam model masrafı.

Sayaçlar bellekte, sunucu yeniden başlayınca sıfırlanır. Asıl güvence olarak Claude Console'da aylık harcama sınırı da konur."""

import ipaddress
import threading
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request

from .ayarlar import GUNLUK_MODEL_BUTCESI
from .hesap import DenemeSayaci, istemci_ip

# Mobil operatörlerde birçok kişi aynı IP'den çıkar, bu yüzden sınır tek kişinin ihtiyacından yüksek
MODEL_IP_SINIRI = 15
MODEL_IP_SAYACI = DenemeSayaci(MODEL_IP_SINIRI, 24 * 60 * 60)

# Dolar / 1 milyon token, claude-sonnet-5-5 (platform.claude.com fiyat sayfası, 27.12.2026). MODEL değişirse güncellenir
MODEL_FIYATI = {"input_tokens": 2.0, "output_tokens": 10.0, "cache_read_input_tokens": 0.10, "cache_creation_input_tokens": 2.50}
# Yedek modele düşen istek daha pahalı modelde çalışabilir, masraf yüksek sayılır
YEDEK_MODEL_KATI = 4
# Çağrı bitmeden ayrılan pay: aynı anda gelen istekler ve yarıda kesilen akış da sayılsın
TAHMINI_CAGRI = 0.02

TURKIYE = timezone(timedelta(hours=3))


class GunlukHarcama:
    """Bugünkü toplam model masrafı (dolar). Türkiye saatiyle gece yarısı sıfırlanır."""

    def __init__(self, sinir: float):
        self.sinir = sinir
        self.gun = None
        self.toplam = 0.0
        self.kilit = threading.Lock()

    def _gunu_yenile(self) -> None:
        bugun = datetime.now(TURKIYE).date()
        if bugun != self.gun:
            self.gun, self.toplam = bugun, 0.0

    def ayir(self) -> None:
        """Model çağrılmadan önce tahmini payı ekler. Bütçe dolduysa 429."""
        with self.kilit:
            self._gunu_yenile()
            if self.toplam + TAHMINI_CAGRI > self.sinir:
                raise HTTPException(429, "Bugünkü ücretsiz kullanım doldu. Yarın tekrar dene.")
            self.toplam += TAHMINI_CAGRI

    def duzelt(self, gercek: float) -> None:
        """Çağrı bitince tahmini payın yerine gerçek masrafı yazar. Başarısız çağrıda gercek=0."""
        with self.kilit:
            self._gunu_yenile()
            self.toplam = max(0.0, self.toplam + gercek - TAHMINI_CAGRI)


HARCAMA = GunlukHarcama(GUNLUK_MODEL_BUTCESI)


def cagri_maliyeti(kullanim, yedek_model: bool = False) -> float:
    tutar = sum((getattr(kullanim, alan, 0) or 0) * fiyat for alan, fiyat in MODEL_FIYATI.items()) / 1_000_000
    return tutar * (YEDEK_MODEL_KATI if yedek_model else 1)


def ip_grubu(ip: str) -> str:
    """IPv6'da bir ev bağlantısı milyonlarca adres kullanabilir, ilk 64 bit tek bağlantı sayılır."""
    try:
        adres = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if adres.version == 6 and adres.ipv4_mapped is None:
        return str(ipaddress.ip_network((adres, 64), strict=False))
    return ip


def model_siniri(istek: Request) -> None:
    """Modeli çağıran her uca bağımlılık olarak eklenir (Depends). Toplam bütçeyi model.py denetler."""
    ip = ip_grubu(istemci_ip(istek))
    if MODEL_IP_SAYACI.doldu(ip):
        raise HTTPException(429, "Bugün bu bağlantıdan çok fazla istek geldi. Yarın tekrar dene.")
    MODEL_IP_SAYACI.ekle(ip)
