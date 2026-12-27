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

from koz import anlasma, ariza, ayarlar, ek_is, havuz, hesap, kayitli_is, teklif, yeni_is
from koz.ayarlar import ARAYUZ_DOSYASI, ARAYUZ_KLASORU


def ana_sayfa() -> FileResponse:
    return FileResponse(ARAYUZ_DOSYASI)


def uygulama_kur(ariza_acik: bool, ek_bolumler_acik: bool) -> FastAPI:
    """Kapalı bölümün uç adresi hiç eklenmez: gizli bir adres dışarıdan çağrılıp model parası harcayamaz."""
    uygulama = FastAPI(title="Koz")
    uygulama.add_api_route("/", ana_sayfa, include_in_schema=False)
    routerlar = [yeni_is.router, teklif.router]
    if ariza_acik:
        routerlar.append(ariza.router)
    if ek_bolumler_acik:
        routerlar += [b.router for b in (hesap, kayitli_is, anlasma, ek_is, havuz)] + [teklif.karsilastirma_router]
    for r in routerlar:
        uygulama.include_router(r)
    # React derlemesinin JS/CSS dosyaları (npm run build ile frontend/dist oluşur)
    uygulama.mount("/assets", StaticFiles(directory=ARAYUZ_KLASORU / "assets", check_dir=False), name="assets")
    return uygulama


app = uygulama_kur(ayarlar.ARIZA_ACIK, ayarlar.EK_BOLUMLER_ACIK)
