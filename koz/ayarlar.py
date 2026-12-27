"""Ortak ayarlar: dosya yolları, .env, fiyat tabloları ve sabitler."""

import json
import os
from pathlib import Path

from dotenv import load_dotenv

# Proje kökü (main.py, .env, fiyatlar/, promptlar/ ve frontend/ burada)
KOK = Path(__file__).resolve().parent.parent
FIYAT_DOSYASI = KOK / "fiyatlar" / "fiyatlar.json"
MALZEME_FIYAT_DOSYASI = KOK / "fiyatlar" / "malzeme_fiyatlari.json"
ORNEK_HAVUZ_DOSYASI = KOK / "fiyatlar" / "ornek_havuz.json"
ARAYUZ_KLASORU = KOK / "frontend" / "dist"
ARAYUZ_DOSYASI = ARAYUZ_KLASORU / "index.html"
FOTO_TURLERI = {"image/jpeg", "image/png", "image/webp"}
MAKS_FOTO_BOYUTU = 5 * 1024 * 1024
# Ustanın teklifi fotoğraf, PDF ya da yapıştırılmış yazı olabilir
TEKLIF_DOSYA_TURLERI = FOTO_TURLERI | {"application/pdf"}
MAKS_PDF_BOYUTU = 10 * 1024 * 1024
MAKS_TEKLIF_METNI = 10_000
# Sadece fotoğraf gönderilince modele giden cümleler; kullanıcıya gösterilmez, veritabanına yazılmaz
FOTO_ACIKLAMASI = "Fotoğraftaki arızayı analiz et."

# İlk sürüm iki akış: teklif kontrolü ve tadilat planı. Kapalı bölümlerin kodu ve testleri durur, uç adresleri açılmaz.
# Ek bölümler: hesap, geçmiş, teklif karşılaştırma, anlaşma, teslim, ek iş ve fiyat havuzu.
# Arayüzdeki karşılıkları frontend/src/ayarlar.js, ikisi aynı olmalı (test/birim/test_kapsam.py denetler)
ARIZA_ACIK = False
EK_BOLUMLER_ACIK = False

load_dotenv(KOK / ".env")
if not os.environ.get("ANTHROPIC_API_KEY"):
    raise RuntimeError("API anahtarı bulunamadı. .env dosyasında ANTHROPIC_API_KEY=... satırı olmalı.")
DB_BAGLANTI = os.environ.get("DB_BAGLANTI")
if not DB_BAGLANTI:
    raise RuntimeError("Veritabanı bağlantısı bulunamadı. .env dosyasında DB_BAGLANTI=... satırı olmalı.")

# Sitenin bir günde modele harcayabileceği en fazla tutar (dolar). Dolunca istekler ertesi güne kadar reddedilir
GUNLUK_MODEL_BUTCESI = float(os.environ.get("GUNLUK_MODEL_BUTCESI") or 1)

MALZEME_FIYATLARI = json.loads(MALZEME_FIYAT_DOSYASI.read_text(encoding="utf-8"))
FIYATLAR = json.loads(FIYAT_DOSYASI.read_text(encoding="utf-8"))
# Fiyat tablosundaki işler (_aciklama, _tarih ve genel_kazik_listesi iş değildir)
IS_FIYATLARI = {k: v for k, v in FIYATLAR.items() if isinstance(v, dict) and "paketler" in v}
PAKET_SIRASI = ("ekonomik", "orta", "iyi")

# Fiyat tablosu KDV hariç; KDV dahil tutarlar karşılaştırmada KDV hariçe çevrilir
KDV_ORANI = FIYATLAR["kdv_orani"]
HAVUZ = FIYATLAR["fiyat_havuzu"]
# Bir işte hiç gerçek kayıt yokken "Örnek veri" etiketiyle gösterilen kayıtlar
ORNEK_HAVUZ = json.loads(ORNEK_HAVUZ_DOSYASI.read_text(encoding="utf-8"))["kayitlar"]
