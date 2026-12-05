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
