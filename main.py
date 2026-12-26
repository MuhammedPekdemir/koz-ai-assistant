"""Koz backend'i (uygulamanın kurulduğu yer, bölümler koz/ paketinde): arıza açıklamasını (ve isteğe bağlı fotoğrafı) alıp Claude ile analiz eder.
Arıza raporundaki parça ve alet fiyatını malzeme_fiyatlari.json'dan hesaplar.
Yeni işlem bölümünde kullanıcının yaptırmak istediği işi anlatır, fiyatı fiyatlar.json'dan hesaplar.

Çalıştırma:
    uvicorn main:app --reload
Arayüz:
    http://127.0.0.1:8000
Deneme sayfası:
    http://127.0.0.1:8000/docs

Soru turu: Model soru sorarsa (needs_more_info: true) istemci aynı açıklama ve fotoğrafı,
modelin sorularını (sorular) ve kullanıcının cevaplarını (cevaplar) aynı sırayla tekrar gönderir.
Bu ikinci istekte model soru sormaz, analizi yapar. /yeni-islem de aynı soru turunu kullanır.

Her başarılı analiz MSSQL'deki Analizler tablosuna kaydedilir (bkz. veritabani/veritabani.sql).
Geçmiş raporlar: GET /gecmis (tüm raporların özeti, kapsam dışı cevaplar hariç), GET /gecmis/{id} (raporun tamamı).

Giriş: POST /kayit ve POST /giris bir anahtar (token) döndürür. İstemci bunu her istekte
"Authorization: Bearer <token>" başlığıyla gönderir. Giriş yapan kişinin analizleri ona bağlanır;
Yeni iş raporları YeniIsler tablosuna kaydedilir (GET /yeni-isler). /gecmis, /yeni-isler ve /profil girişsiz çalışmaz ve sadece o kişinin raporlarını gösterir.
"""

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from koz import anlasma, ariza, ek_is, havuz, hesap, kayitli_is, teklif, yeni_is
from koz.ayarlar import ARAYUZ_DOSYASI, ARAYUZ_KLASORU

app = FastAPI(title="Koz")

app.include_router(hesap.router)


@app.get("/", include_in_schema=False)
def ana_sayfa() -> FileResponse:
    return FileResponse(ARAYUZ_DOSYASI)


for bolum in (ariza, yeni_is, kayitli_is, anlasma, teklif, ek_is, havuz):
    app.include_router(bolum.router)

# React derlemesinin JS/CSS dosyaları (npm run build ile frontend/dist oluşur)
app.mount("/assets", StaticFiles(directory=ARAYUZ_KLASORU / "assets", check_dir=False), name="assets")
