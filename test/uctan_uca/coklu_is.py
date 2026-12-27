"""Bir mesajdaki birden fazla işi model doğru ayırıyor mu? Gerçek Claude API ile, istekler aynı anda gider.

Proje kökünden çalıştır:  python test\\uctan_uca\\coklu_is.py      (7 istek, yaklaşık 0,1 dolar)
Veritabanına kayıt açmaz (girişsiz istek).
"""
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
KOK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KOK))
os.chdir(KOK)

from fastapi.testclient import TestClient  # noqa: E402

from koz import ayarlar  # noqa: E402

ayarlar.ARIZA_ACIK = ayarlar.EK_BOLUMLER_ACIK = True  # sitede kapalı bölümler de denenir

from koz import sinir  # noqa: E402

sinir.HARCAMA.sinir = sinir.MODEL_IP_SAYACI.sinir = float("inf")  # ölçüm sitenin kullanım sınırına takılmasın

import main  # noqa: E402

# (mesaj, ilk raporun iş türü, diğer işlerin her birinde geçmesi gereken kelimeler)
ORNEKLER = [
    ("4 oda kapısını değiştirmek, salonun 60 m² duvarını boyatmak ve 25 m² laminat döşetmek istiyorum, eski parke sökülecek.",
     "ic_kapi", [["60", "boya"], ["25", "laminat", "sök"]]),
    ("Salonu boyatmak ve mutfak dolaplarını yeniletmek istiyorum. Salon 20 m², dolap 4 metre.", "boya", [["4 metre", "dolap"]]),
    ("Duşakabin taktırmak ve balkonu camla kapatmak istiyorum. Balkon camı 8 m².", "diger", [["balkon", "8"]]),
    # Arıza ve tadilat birlikte: rapor tadilat, arıza sırada
    ("Mutfaktaki musluk damlatıyor, bir de 15 m² yatak odasına laminat döşeteceğim.", "laminat_parke", [["musluk"]]),
    # Tek iş: adımlar ve aynı işin farklı odaları ayrılmaz
    ("Banyoda eski fayansları kırdırıp 20 m² yeni fayans döşetmek, molozu da attırmak istiyorum.", "fayans", []),
    ("İki yatak odasını ve koridoru boyatmak istiyorum, duvarlar toplam 110 m². Çatlaklar da tamir edilecek.", "boya", []),
    ("25 m² salona laminat parke döşetmek istiyorum.", "laminat_parke", []),
]


def dene(ornek):
    metin, is_turu, digerleri = ornek
    r = istemci.post("/yeni-islem", data={"aciklama": metin}).json()
    if "job_type" not in r:
        return [f"hata: {r}"], r
    sorunlar = []
    if r["job_type"] != is_turu:
        sorunlar.append(f"iş türü {r['job_type']}, beklenen {is_turu}")
    if r["needs_more_info"]:
        sorunlar.append(f"soru sordu: {r['questions']}")
    if len(r["other_jobs"]) != len(digerleri):
        sorunlar.append(f"{len(r['other_jobs'])} diğer iş, beklenen {len(digerleri)}")
    for cumle, kelimeler in zip(r["other_jobs"], digerleri):
        eksik = [k for k in kelimeler if k not in cumle.lower()]
        if eksik:
            sorunlar.append(f"{cumle!r} içinde yok: {eksik}")
    return sorunlar, r


istemci = TestClient(main.app)
with ThreadPoolExecutor(4) as havuz:
    sonuclar = list(havuz.map(dene, ORNEKLER))
for (metin, *_), (sorunlar, r) in zip(ORNEKLER, sonuclar):
    print(("GEÇTİ  " if not sorunlar else "KALDI  ") + metin)
    for d in r.get("other_jobs") or []:
        print("         +", d)
    for s in sorunlar:
        print("         !", s)
gecen = sum(not s for s, _ in sonuclar)
print(f"\n{gecen}/{len(ORNEKLER)} geçti")
sys.exit(gecen != len(ORNEKLER))
