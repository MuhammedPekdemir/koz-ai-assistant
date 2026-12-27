"""Birim testleri: model ve veritabanı çağrılmaz, API'ye para harcanmaz.

Çalıştırma (proje kökünden):
    python -m pytest test/birim
"""

import os
import sys
from pathlib import Path

# main.py içe aktarılırken bu değişkenleri ister. Testler API'yi ve veritabanını çağırmaz,
# bu yüzden .env yoksa (örneğin CI'da) sahte değerler yeterli. .env varsa onun değerleri kullanılır.
os.environ.setdefault("ANTHROPIC_API_KEY", "test-anahtari")
os.environ.setdefault("DB_BAGLANTI", "test-baglantisi")

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

# Sitede kapalı bölümler de test edilir. Kapalı hâli test_kapsam.py denetler
from koz import ayarlar  # noqa: E402

ayarlar.ARIZA_ACIK = ayarlar.EK_BOLUMLER_ACIK = True

import pytest  # noqa: E402

from koz import sinir  # noqa: E402


@pytest.fixture(autouse=True)
def model_sinirini_sifirla():
    """Testler aynı adresten geldiği için kullanım sınırı her testte baştan başlar."""
    sinir.MODEL_IP_SAYACI.denemeler.clear()
    sinir.HARCAMA.toplam = 0.0
