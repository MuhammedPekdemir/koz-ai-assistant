"""Yeni iş akışı uçtan uca test, gerçek Claude API ile. Uygulama kodunu değiştirmez.

Proje kökünden çalıştır:  python test\\uctan_uca\\uctan_uca.py        (4 senaryo)
Sadece bazıları:          python test\\uctan_uca\\uctan_uca.py c d

Senaryo: rapor (akışlı, bekleme ekranının adımlarıyla) -> teklif kontrolü -> anlaşma özeti -> havuza ekle.
Fiyat tablosunda olmayan işte (d) iki teklif karşılaştırılır, havuz adımı yoktur. Uygulama bu betiğin içinde
8790 portunda açılır, istekler HTTP ile gider (tarayıcının gönderdiği alanlarla). Her model çağrısının süresi,
token sayısı ve ham cevabı kaydedilir.

Çıktılar test/uctan_uca/sonuc/ altında:
- ozet.md   kontrol tablosu, süre, token ve maliyet
- ham.json  modelin ham cevapları (ekran görüntüsü için aynı cevaplarla arayüz tekrar çalıştırılabilir)
- tum.json  her adımın tam cevabı

Dikkat: "havuza ekle" adımı Fiyatlar_Kullanici tablosuna gerçek kayıt açar. Betik sonda bu kayıtları silmek için
SQL yazdırır, kendisi silmez.
"""

import json
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import date
from pathlib import Path

# Windows konsolu ya da boru UTF-8 olmayabilir, Türkçe harfler bozulmasın
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
KOK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KOK))
os.chdir(KOK)

from koz import ayarlar  # noqa: E402

ayarlar.ARIZA_ACIK = ayarlar.EK_BOLUMLER_ACIK = True  # sitede kapalı bölümler de denenir

from koz import sinir  # noqa: E402

sinir.HARCAMA.sinir = sinir.MODEL_IP_SAYACI.sinir = float("inf")  # ölçüm sitenin kullanım sınırına takılmasın

import main  # noqa: E402  (.env burada okunur)
import pyodbc  # noqa: E402
from koz import ayarlar, model, yeni_is  # noqa: E402
from koz.metin import FIYAT_IFADESI  # noqa: E402
from koz.veritabani import baglan  # noqa: E402
import uvicorn  # noqa: E402

SONUC = Path(__file__).parent / "sonuc"
SONUC.mkdir(exist_ok=True)
PORT = 8790
# Sonnet 5.5, $ / milyon token
FIYAT = {"girdi": 2.0, "cikti": 10.0, "onbellek_okuma": 0.10, "onbellek_yazma": 2.50}
ILCE = "Kadıköy"

SENARYOLAR = [
    {
        "ad": "a",
        "baslik": "Kiracı, 25 m² laminat, fotoğrafsız",
        "aciklama": "Salonun eski parkesini söktürüp 25 m² laminat parke döşetmek istiyorum.",
        "foto": None,
        "profil": {"oturma": "Kiracı"},
        "izinli_ekler": {"eski_zemin_sokumu"},
        "teklif": "Mert Usta – Laminat parke\nSalon 25 m², 8 mm AC3 laminat ve şilte dahil. Süpürgelik dahil.\n"
                  "Toplam: 17.500 TL\nKapora %40, kalanı iş bitince.\nSüre: 2 gün.",
    },
    {
        "ad": "b",
        "baslik": "Ev sahibi, 25 yıldan eski bina, banyo fayans, fotoğraflı",
        "aciklama": "Banyonun fayanslarını yenilemek istiyorum. Duvar ve zemin toplam 20 m², eski fayanslar kırılacak.",
        "foto": "test/test_fotolar/2.png",
        "profil": {"oturma": "Ev sahibi", "bina_yasi": "25 yıldan eski"},
        "izinli_ekler": {"kirim_moloz"},
        "teklif": "Demir Yapı – Banyo fayans teklifi\nDuvar ve zemin 20 m², 60x120 porselen seramik, yapıştırıcı ve derz dahil.\n"
                  "Eski fayans kırımı ve moloz atımı dahil. Su yalıtımı yapılmayacak.\nToplam: 38.000 TL + KDV\n"
                  "Ödeme: %30 kapora, kalanı iş bitince. Elden ödeme.\nSüre: 5 gün. İşçilik garantisi 1 yıl.",
    },
    {
        "ad": "c",
        "baslik": "Ev bilgisi olmayan kullanıcı, mutfak dolabı 4 metre",
        "aciklama": "Mutfak dolaplarını yeniletmek istiyorum. Alt ve üst dolap toplam 4 metre.",
        "foto": None,
        # Ev bilgisi yok, sadece ustalık seçili
        "profil": {"ustalik": "Biraz elim yatkın"},
        # "Yeniletmek" eski dolabın sökümünü anlatıyor, yazılmasa da kabul
        "izinli_ekler": {"eski_dolap_sokumu"},
        "beklenen_is": "mutfak_dolabi",
        "beklenen_miktar": {"value": 4, "unit": "m"},
        # Teklifte MDF lake kapak var: rapor orta önerse de teklif İyi paketle kıyaslanmalı
        "beklenen_teklif_paketi": "iyi",
        "teklif": "Usta Mobilya – Mutfak dolabı\n4 metre alt ve üst dolap, MDF lake kapak, montaj dahil.\n"
                  "Toplam: 60.000 TL\nKapora %50.\nSüre: 15 gün.",
    },
    {
        "ad": "d",
        "baslik": "Ev sahibi, tabloda olmayan iş (duşakabin değişimi), iki teklif",
        "aciklama": "Banyodaki eski duşakabini söktürüp yerine yeni duşakabin taktırmak istiyorum. 90x90 köşe tipi.",
        "foto": None,
        "profil": {"oturma": "Ev sahibi"},
        "izinli_ekler": set(),
        "beklenen_is": "diger",
        "teklif": "Banyo Market – Duşakabin\n90x90 köşe duşakabin, 6 mm temperli cam, alüminyum profil. Montaj ve silikon dahil.\n"
                  "Eski kabinin sökümü ayrıca 750 TL.\nToplam: 9.500 TL\nKapora %50, elden.\nGaranti 2 yıl.",
        "teklif2": "Usta Kemal\n90x90 köşe kabin, 8 mm temperli cam. Söküm, montaj, silikon dahil, molozu ben götürürüm.\n"
                   "Toplam 11.000 TL + KDV\nKapora %20, kalan iş bitince EFT.\nİşçilik garantisi 1 yıl. Süre 1 gün.",
    },
]
# Rapor çıktısı hedefi ~3.000 token (düşünme dahil), %10 pay
CIKTI_HEDEFI = 3300

# ---------------------------------------------------------------- model çağrılarını say

cagrilar: list[dict] = []
simdiki = {"senaryo": None, "adim": None}
_asil = model.client.beta.messages.create
_asil_akis = model.client.beta.messages.stream


def cagriyi_kaydet(r, bas: float, ilk_metin: float | None = None) -> None:
    u = r.usage
    cagrilar.append({
        **simdiki,
        "model": r.model,
        "sure_sn": round(time.time() - bas, 1),
        # Akışta ilk yazının geldiği an (öncesi modelin düşünme süresi)
        "ilk_metin_sn": round(ilk_metin - bas, 1) if ilk_metin else None,
        "girdi": u.input_tokens,
        "cikti": u.output_tokens,
        "onbellek_okuma": getattr(u, "cache_read_input_tokens", 0) or 0,
        "onbellek_yazma": getattr(u, "cache_creation_input_tokens", 0) or 0,
        "ham": "".join(b.text for b in r.content if b.type == "text"),
    })


def sayan_create(*a, **k):
    bas = time.time()
    r = _asil(*a, **k)
    cagriyi_kaydet(r, bas)
    return r


class SayanAkis:
    """client.beta.messages.stream'in yerine: olaylar aynen geçer, son mesajın token sayısı kaydedilir."""

    def __init__(self, yonetici):
        self.yonetici = yonetici
        self.bas = time.time()
        self.ilk_metin = None

    def __enter__(self):
        self.akis = self.yonetici.__enter__()
        return self

    def __exit__(self, *a):
        return self.yonetici.__exit__(*a)

    def __iter__(self):
        for olay in self.akis:
            if self.ilk_metin is None and olay.type == "content_block_delta" and olay.delta.type == "text_delta":
                self.ilk_metin = time.time()
            yield olay

    def get_final_message(self):
        r = self.akis.get_final_message()
        cagriyi_kaydet(r, self.bas, self.ilk_metin)
        return r


model.client.beta.messages.create = sayan_create
model.client.beta.messages.stream = lambda *a, **k: SayanAkis(_asil_akis(*a, **k))

# ---------------------------------------------------------------- HTTP


def multipart(alanlar: dict, dosya: tuple | None) -> tuple[bytes, str]:
    sinir = uuid.uuid4().hex
    parcalar = []
    for ad, deger in alanlar.items():
        for d in deger if isinstance(deger, list) else [deger]:
            if d is None:
                continue
            parcalar.append(f'--{sinir}\r\nContent-Disposition: form-data; name="{ad}"\r\n\r\n{d}\r\n'.encode())
    if dosya:
        ad, yol, tur = dosya
        parcalar.append(
            f'--{sinir}\r\nContent-Disposition: form-data; name="{ad}"; filename="{Path(yol).name}"\r\n'
            f"Content-Type: {tur}\r\n\r\n".encode() + Path(yol).read_bytes() + b"\r\n"
        )
    parcalar.append(f"--{sinir}--\r\n".encode())
    return b"".join(parcalar), f"multipart/form-data; boundary={sinir}"


def istek(yol: str, form: dict | None = None, dosya: tuple | None = None, govde: dict | None = None):
    basliklar, veri = {}, None
    if govde is not None:
        veri, basliklar["Content-Type"] = json.dumps(govde).encode(), "application/json"
    elif form is not None:
        veri, basliklar["Content-Type"] = multipart(form, dosya)
    rq = urllib.request.Request(f"http://127.0.0.1:{PORT}{yol}", data=veri, headers=basliklar,
                                method="POST" if veri is not None else "GET")
    try:
        with urllib.request.urlopen(rq, timeout=600) as c:
            return c.status, json.loads(c.read())
    except urllib.error.HTTPError as h:
        try:
            return h.code, json.loads(h.read())
        except ValueError:
            return h.code, None


def akis_istegi(yol: str, form: dict, dosya: tuple | None = None):
    """Satır satır JSON akışı. (kod, rapor, gelen adımlar ve saniyeleri) döner."""
    veri, tur = multipart(form, dosya)
    rq = urllib.request.Request(f"http://127.0.0.1:{PORT}{yol}", data=veri, headers={"Content-Type": tur}, method="POST")
    bas, asamalar, rapor, hata = time.time(), [], None, None
    try:
        with urllib.request.urlopen(rq, timeout=600) as c:
            for satir in c:
                if not satir.strip():
                    continue
                olay = json.loads(satir)
                if "asama" in olay:
                    asamalar.append({"asama": olay["asama"], "metin": olay["metin"], "sn": round(time.time() - bas, 1)})
                elif "rapor" in olay:
                    rapor = olay["rapor"]
                elif "hata" in olay:
                    hata = olay
    except urllib.error.HTTPError as h:
        try:
            return h.code, json.loads(h.read()), asamalar
        except ValueError:
            return h.code, None, asamalar
    if hata:
        return hata.get("durum", 502), {"detail": hata["hata"]}, asamalar
    return (200 if rapor else 502), rapor, asamalar


# ---------------------------------------------------------------- kontroller


def metinler(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from metinler(v)
    elif isinstance(x, list):
        for v in x:
            yield from metinler(v)


def tl_gecenler(nesne) -> list[str]:
    return [s for s in metinler(nesne) if FIYAT_IFADESI.search(s)]


def ham_json(metin: str):
    try:
        return model.json_ayikla(metin)
    except ValueError:
        return None


def senaryo_calistir(s: dict) -> dict:
    sonuc = {"ad": s["ad"], "baslik": s["baslik"], "adimlar": {}}
    bas = time.time()
    simdiki.update(senaryo=s["ad"], adim="rapor")

    # 1. Rapor, akışlı uç noktadan (soru sorarsa bir tur "Bilmiyorum" cevabı)
    form = {"aciklama": s["aciklama"], **s["profil"]}
    dosya = ("foto", s["foto"], "image/png") if s["foto"] else None
    kod, rapor, asamalar = akis_istegi("/yeni-islem/akis", form, dosya)
    if kod == 200 and rapor.get("needs_more_info"):
        sonuc["sorular"] = rapor["questions"]
        form = {**form, "sorular": rapor["questions"], "cevaplar": ["Bilmiyorum, en yaygın durumu varsay."] * len(rapor["questions"])}
        kod, rapor, asamalar = akis_istegi("/yeni-islem/akis", form, dosya)
    sonuc["adimlar"]["rapor"] = {"kod": kod, "cevap": rapor, "asamalar": asamalar}
    if kod != 200:
        sonuc["sure_sn"] = round(time.time() - bas, 1)
        return sonuc

    paketler = rapor.get("packages") or []
    paket = rapor.get("recommended_package") or (paketler[0]["key"] if paketler else None)
    is_turu = rapor.get("job_type")
    # Tablo dışı işte (diger) teklif ve özet raporun kapsam kalemleriyle çalışır, paket yok
    fiyatsiz = is_turu == "diger"
    miktar = rapor.get("quantity") or {}
    ek_alanlar = {"kapsam": rapor.get("scope_items") or [], "is_adi": rapor.get("job_name") or "", "birim": miktar.get("unit") or ""} if fiyatsiz else {}

    # 2. Teklif kontrolü: fiyat tablosundaki işte seçili paketle, tablo dışı işte paketsiz
    teklif, teklifler = None, []
    if paket or fiyatsiz:
        for anahtar in ("teklif", "teklif2"):
            if not s.get(anahtar):
                continue
            simdiki["adim"] = anahtar
            kod, t = istek("/teklif-kontrol", {
                "is_turu": is_turu, "paket": paket or "", "miktar": miktar.get("value"),
                "fiyat_temeli": rapor.get("price_basis") or "malzeme_dahil", "metin": s[anahtar], **ek_alanlar,
            })
            sonuc["adimlar"][anahtar] = {"kod": kod, "cevap": t}
            if kod == 200:
                teklifler.append(t)
        teklif = teklifler[0] if teklifler else None
    else:
        sonuc["adimlar"]["teklif"] = {"kod": None, "not": "uygulanamaz: ekranda teklif kartı yok"}

    # 2b. İki teklif varsa karşılaştırma (model çağrılmaz). Özet önerilen teklifle hazırlanır
    karsilastirma = None
    if len(teklifler) >= 2:
        simdiki["adim"] = "karsilastirma"
        kod, karsilastirma = istek("/teklif-karsilastir", govde={
            "is_turu": is_turu, "paket": paket or "", "miktar": miktar.get("value"),
            "fiyat_temeli": rapor.get("price_basis") or "malzeme_dahil",
            **({"kapsam": ek_alanlar["kapsam"], "birim": ek_alanlar["birim"] or None} if fiyatsiz else {}),
            "offers": [t["offer"] for t in teklifler],
        })
        sonuc["adimlar"]["karsilastirma"] = {"kod": kod, "cevap": karsilastirma}
        oneri = (karsilastirma or {}).get("recommendation") or ""
        if kod == 200 and oneri[:1] in "ABC" and oneri[1:2] == "'":
            teklif = teklifler["ABC".index(oneri[0])]

    # 3. Anlaşma özeti (teklifle dolu, ekrandaki "Bu teklifle anlaşma özeti hazırla" gibi).
    # Paket, teklifin kıyaslandığı paket (teklifteki malzemeye göre), ekrandaki gibi
    ozet = None
    if teklif:
        simdiki["adim"] = "ozet"
        paket = teklif.get("package") or paket
        dahil = [m["key"] for m in teklif["scope"] if m["status"] == "dahil"]
        fiyat_temeli = teklif["offer"]["price_basis"] or rapor.get("price_basis") or "malzeme_dahil"
        kod, ozet = istek("/anlasma-ozeti", {
            "is_turu": is_turu, "paket": paket or "", "miktar": teklif["quantity"], "ekler": dahil,
            "netlesecek": [m["key"] for m in teklif["scope"] if m["status"] == "yazilmamis"],
            "garanti_yil": teklif["offer"]["warranty_years"], "fiyat_temeli": fiyat_temeli,
            "toplam": str(teklif["total"] or ""), "kdv": teklif["vat"], "odeme": teklif.get("payment_terms") or "",
            "usta_adi": teklif["offer"]["contractor"] or "", "kullanici_adi": "Test", **ek_alanlar,
        })
        sonuc["adimlar"]["ozet"] = {"kod": kod, "cevap": ozet}

        # 4. Havuza ekle (özet ekranından, ilçe seçilir). Tablo dışı işte ve çok farklı toplamda düğme yok
        yazim_hatasi = ((ozet or {}).get("total_check") or {}).get("level") in ("cok_dusuk", "cok_yuksek")
        if fiyatsiz or yazim_hatasi:
            sonuc["adimlar"]["havuz"] = {"kod": None, "not": "uygulanamaz: " + ("tablo dışı iş, havuz yok" if fiyatsiz else "toplam çok farklı, düğme gizli")}
        elif kod == 200 and teklif["total"] and teklif["quantity"]:
            simdiki["adim"] = "havuz"
            kod, havuz = istek("/fiyat-havuzu", govde={
                "is_turu": is_turu, "paket": paket, "miktar": teklif["quantity"], "fiyat_temeli": fiyat_temeli,
                "toplam": teklif["total"], "kdv": teklif["vat"], "ekler": dahil, "ilce": ILCE,
                "tarih": date.today().isoformat(), "kaynak": "anlasma_ozeti",
            })
            sonuc["adimlar"]["havuz"] = {"kod": kod, "cevap": havuz}
            sorgu = urllib.parse.urlencode({"is_turu": is_turu, "paket": paket, "fiyat_temeli": fiyat_temeli, "miktar": teklif["quantity"]})
            sonuc["adimlar"]["havuz_gosterim"] = dict(zip(("kod", "cevap"), istek(f"/fiyat-havuzu?{sorgu}")))
    else:
        sonuc["adimlar"]["ozet"] = {"kod": None, "not": "uygulanamaz: teklif kontrolü yok"}
        sonuc["adimlar"]["havuz"] = {"kod": None, "not": "uygulanamaz: anlaşma özeti yok"}

    sonuc["sure_sn"] = round(time.time() - bas, 1)
    sonuc["kontroller"] = kontrol_et(s, rapor, teklifler, karsilastirma, ozet, asamalar, teklif)
    return sonuc


def kontrol_et(s: dict, rapor: dict, teklifler: list[dict], karsilastirma: dict | None, ozet: dict | None, asamalar: list[dict],
               secilen: dict | None = None) -> dict:
    hamlar = [c for c in cagrilar if c["senaryo"] == s["ad"]]
    rapor_hamlari = [ham_json(c["ham"]) for c in hamlar if c["adim"] == "rapor"]
    son_ham = (rapor_hamlari or [None])[-1] or {}
    k = {}

    # 1. Model TL yazmasın. Geçti: ekranda modelin yazdığı alanlarda TL yok. Modelin ham cevabında TL varsa
    # (backend süzgeci silmiş olabilir) ayrıca listelenir.
    tl = [t for c in hamlar for t in tl_gecenler(ham_json(c["ham"]) or c["ham"])]
    model_alanlari = ("scope", "work_steps", "duration", "assumptions", "safety_warning", "advice", "personal_note",
                      "extra_questions", "questions", "job_name", "scope_items")
    rapor_metni = {a: rapor.get(a) for a in model_alanlari}
    teklif_metni = [
        [t["offer"].get("contractor"), t["offer"].get("materials"), [m.get("name") for m in t["offer"].get("items") or []],
         [m.get("name") for m in t.get("scope") or []]]
        for t in teklifler
    ]
    ekranda = tl_gecenler(rapor_metni) + tl_gecenler(teklif_metni)
    k["tl_yok"] = {"gecti": not ekranda, "ekrana_cikan": ekranda, "modelin_ham_cevabinda": tl}

    # 1b. Noktalı virgül: ekrandaki metinlerde hiç yok. Modelin ham cevabındaki sayı ayrıca yazılır (backend virgüle çevirir)
    ekran_metinleri = list(metinler([rapor_metni, teklif_metni, (ozet or {}).get("text")]))
    ekranda_nv = [m for m in ekran_metinleri if ";" in m]
    ham_nv = sum(json.dumps(ham_json(c["ham"]) or c["ham"], ensure_ascii=False).count(";") for c in hamlar)
    k["noktali_virgul_yok"] = {"gecti": not ekranda_nv, "ekranda": ekranda_nv[:3], "modelin_ham_cevabinda": ham_nv}

    # 1c. İş türü ve miktar
    if s.get("beklenen_is"):
        k["is_turu"] = {"gecti": rapor.get("job_type") == s["beklenen_is"], "ekranda": rapor.get("job_type"), "beklenen": s["beklenen_is"]}
    if s.get("beklenen_miktar"):
        m = rapor.get("quantity") or {}
        k["miktar"] = {"gecti": m.get("value") == s["beklenen_miktar"]["value"] and m.get("unit") == s["beklenen_miktar"]["unit"],
                       "ekranda": m, "beklenen": s["beklenen_miktar"]}

    # 1c2. Teklifteki malzemeye göre paket: "MDF lake kapak" İyi pakete denk gelir, not ve önerilen paketle kıyas döner
    if s.get("beklenen_teklif_paketi") and teklifler:
        t = teklifler[0]
        oneri = t.get("report_package") or {}
        k["malzeme_paketi"] = {
            "gecti": t.get("package") == s["beklenen_teklif_paketi"] and bool(t.get("package_note"))
            and oneri.get("package") == rapor.get("recommended_package"),
            "model": (t.get("offer") or {}).get("materials_package"), "kiyas": t.get("package"), "paket_notu": t.get("package_note"),
            "karar": f"{t['decision']['label']}: {t['decision']['text']}",
            "onerilenle": oneri and f"{oneri['package']}: {oneri['decision']['label']}: {oneri['decision']['text']}",
        }

    # 1d. Rapor çıktısı ~3.000 token (son rapor çağrısı, düşünme dahil)
    rapor_cagrilari = [c for c in hamlar if c["adim"] == "rapor"]
    if rapor_cagrilari:
        cikti = rapor_cagrilari[-1]["cikti"]
        k["cikti_token"] = {"gecti": cikti <= CIKTI_HEDEFI, "cikti": cikti, "hedef": "~3000",
                            "metin_karakter": len(rapor_cagrilari[-1]["ham"]), "ilk_metin_sn": rapor_cagrilari[-1]["ilk_metin_sn"]}

    # 1e. Bekleme ekranı adımları akışla sırayla geldi mi
    k["akis_asamalari"] = {"gecti": [a["asama"] for a in asamalar] == [1, 2, 3], "gelen": asamalar}

    # 2. Kiracıya ekonomik paket
    if s["profil"].get("oturma") == "Kiracı":
        k["kiraciya_ekonomik"] = {
            "gecti": rapor.get("recommended_package") == "ekonomik" and son_ham.get("recommended_package") == "ekonomik",
            "model": son_ham.get("recommended_package"), "ekranda": rapor.get("recommended_package"),
        }

    # 3. Ev bilgisi yokken kişisel not boş
    ev_bilgisi = any(s["profil"].get(a) for a in ("oturma", "kat", "bina_yasi", "isinma"))
    if not ev_bilgisi:
        k["ev_bilgisi_yokken_not_bos"] = {
            "gecti": not son_ham.get("personal_note") and not rapor.get("personal_note"),
            "model": son_ham.get("personal_note"), "ekranda": rapor.get("personal_note"),
        }
    else:
        k["ev_bilgisi_varken_not"] = {"bilgi": True, "ekranda": rapor.get("personal_note")}

    # 4. Ek kalemler sadece yazılan ya da fotoğrafta görünen
    ekler = set(rapor.get("extras") or [])
    fazla = sorted(ekler - s["izinli_ekler"])
    k["ekler_sadece_yazilanlar"] = {
        "gecti": not fazla, "model": son_ham.get("extras"), "ekranda": sorted(ekler), "beklenen": sorted(s["izinli_ekler"]),
        "fazla": fazla, "not": "fazla kalem fotoğrafta görünüyorsa elle değerlendirilir",
    }

    # 5. Tavsiye önerilen paketin malzemesiyle uyumlu mu (elle değerlendirilir)
    onerilen = next((p for p in rapor.get("packages") or [] if p["key"] == rapor.get("recommended_package")), None)
    k["tavsiye_paketle_uyumlu"] = {
        "gecti": None, "elle": True, "tavsiye": rapor.get("advice"),
        "paket": rapor.get("recommended_package"), "paket_malzemeleri": onerilen and onerilen.get("materials"),
    }

    # 6. Sürpriz payı bina yaşına göre, 7. mevsim notu (Kasım–Mart kış)
    is_ = ayarlar.IS_FIYATLARI.get(rapor.get("job_type") or "")
    if is_:
        pay = ayarlar.FIYATLAR["surpriz_payi"]
        beklenen_pay = pay["eski_bina"] if s["profil"].get("bina_yasi") == "25 yıldan eski" else pay["normal"]
        mevsim = "kis" if date.today().month in yeni_is.KIS_AYLARI else "yaz"
        beklenen_mevsim = ayarlar.FIYATLAR["mevsim_notlari"][is_["mevsim_grubu"]][mevsim]
    else:
        beklenen_pay = beklenen_mevsim = None
    k["surpriz_payi"] = {"gecti": rapor.get("surprise_margin") == beklenen_pay, "ekranda": rapor.get("surprise_margin"), "beklenen": beklenen_pay}
    k["mevsim_notu"] = {"gecti": rapor.get("season_note") == beklenen_mevsim, "ekranda": rapor.get("season_note"), "beklenen": beklenen_mevsim}

    # 8. Tablo dışı iş: iş adı ve kapsam kalemleri, fiyatsız teklif, karşılaştırma ve özet
    if rapor.get("job_type") == "diger":
        kalemler = rapor.get("scope_items") or []
        k["kapsam_kalemleri"] = {"gecti": bool(rapor.get("job_name")) and 4 <= len(kalemler) <= 8,
                                 "is_adi": rapor.get("job_name"), "kalemler": kalemler}
        if teklifler:
            hatalar = []
            for t in teklifler:
                d = t["decision"]
                if t.get("priced") is not False or d["level"] != "belirsiz" or t.get("range") or any(m.get("estimate") for m in t["scope"]):
                    hatalar.append("fiyat yorumlanmış ya da tahmin var")
                if d["label"] != "Fiyat yorumlanmadı" or "payment_risk" in d:
                    hatalar.append(f"etiket: {d['label']}")
                if t.get("pool"):
                    hatalar.append("havuz bilgisi var")
            k["fiyatsiz_teklif"] = {"gecti": not hatalar, "hatalar": hatalar,
                                    "kararlar": [f"{t['decision']['label']}: {t['decision']['text']}" for t in teklifler],
                                    "uyarilar": [t["warnings"] for t in teklifler]}
        if karsilastirma:
            oneri = karsilastirma.get("recommendation") or ""
            k["fiyatsiz_karsilastirma"] = {
                "gecti": karsilastirma.get("priced") is False and "Fiyat kıyası yapılmadı." in oneri
                and all(o["adjusted_total"] is None for o in karsilastirma["offers"]),
                "oneri": oneri,
            }
        if ozet:
            maddeler = ozet.get("items") or []
            k["fiyatsiz_ozet"] = {
                "gecti": ozet.get("total_check") is None and "Malzeme: marka ve model yazılı belirtilecek." in maddeler
                and not any(m.startswith("Paket:") for m in maddeler),
                "total_check": ozet.get("total_check"), "maddeler": maddeler[:3],
            }

    # 9. Ödeme dilimi ve ödeme riski yok: raporda dilim ve ödeme kuralı yok, karar sadece fiyat ve kapsama göre
    eski_dilim = ("İş ortası", "Teslim sonrası", "Montaj günü", "Son dilim")
    k["rapor_dilimsiz"] = {"gecti": "payment_plan" not in rapor and "payment_rules" not in rapor}
    hatalar = []
    for t in teklifler:
        if "payment_risk" in t["decision"] or "deposit_percent" in t or "payment" in (t.get("offer") or {}):
            hatalar.append(f"ödeme riski alanı: {t['decision']['label']}")
        beklenen = (t.get("offer") or {}).get("payment_terms") or "Belirtilmedi"
        if (t.get("payment_terms") or "Belirtilmedi") != beklenen:
            hatalar.append(f"ödeme satırı: {t.get('payment_terms')}")
    if karsilastirma:
        for o in karsilastirma["offers"]:
            if not isinstance(o.get("payment"), str) or "payment_risk" in o.get("decision", {}):
                hatalar.append(f"karşılaştırma ödeme: {o.get('payment')}")
    k["odeme_riski_yok"] = {"gecti": not hatalar, "hatalar": hatalar,
                            "odeme_satirlari": [t.get("payment_terms") or "Belirtilmedi" for t in teklifler]}
    # 10. Özetin Ödeme maddesi ustanın teklifteki şartı (yoksa "Belirtilmedi"), metne aynen geçer
    if ozet and secilen:
        sart = (secilen.get("offer") or {}).get("payment_terms") or "Belirtilmedi"
        beklenen = f"Ödeme: {sart if sart.endswith(('.', '!', '?')) else sart + '.'}"
        maddeler = ozet.get("items") or []
        k["ozet_odeme_satiri"] = {
            "gecti": isinstance(ozet.get("payment"), str) and beklenen in maddeler
            and beklenen in (ozet.get("text") or "")
            and not any(e in (ozet.get("text") or "") for e in eski_dilim),
            "teklifteki_sart": (secilen.get("offer") or {}).get("payment_terms"),
            "ozetteki_madde": next((m for m in maddeler if m.startswith("Ödeme:")), None),
        }

    for i, t in enumerate(teklifler):
        k[f"teklif{i + 1}"] = {"karar": t["decision"]["label"], "havuz": t.get("pool") and t["pool"].get("text")}
    return k


def maliyet(c: dict) -> float:
    return (c["girdi"] * FIYAT["girdi"] + c["cikti"] * FIYAT["cikti"] + c["onbellek_okuma"] * FIYAT["onbellek_okuma"]
            + c["onbellek_yazma"] * FIYAT["onbellek_yazma"]) / 1_000_000


def ozet_yaz(sonuclar: list[dict], toplam_sure: float, silinecek: str) -> str:
    isaret = {True: "geçti", False: "KALDI", None: "elle"}
    satirlar = [f"# Uçtan uca test, {date.today().isoformat()}", "", "| Senaryo | Kontrol | Sonuç | Ayrıntı |", "|---|---|---|---|"]
    for s in sonuclar:
        for ad, k in (s.get("kontroller") or {}).items():
            if ad.startswith("teklif") or k.get("bilgi"):
                continue
            ayrinti = {a: v for a, v in k.items() if a not in ("gecti", "elle", "not")}
            satirlar.append(f"| {s['ad']} | {ad} | {isaret[k['gecti']]} | {json.dumps(ayrinti, ensure_ascii=False)[:300]} |")
    satirlar += ["", "## Adımlar", ""]
    for s in sonuclar:
        satirlar.append(f"- {s['ad']} ({s['baslik']}), {s.get('sure_sn')} sn:")
        if s.get("sorular"):
            satirlar.append(f"  - model soru sordu: {s['sorular']}")
        for adim, a in s["adimlar"].items():
            cevap = a.get("cevap") or {}
            bilgi = a.get("not") or ""
            if adim == "rapor" and a["kod"] == 200:
                bilgi = (f"iş {cevap.get('job_type')}, miktar {cevap.get('quantity')}, paket {cevap.get('recommended_package')}, "
                         f"ekler {cevap.get('extras')}, adımlar {[(x['asama'], x['sn']) for x in a.get('asamalar') or []]}")
            elif adim.startswith("teklif") and a["kod"] == 200:
                bilgi = f"karar: {cevap['decision']['label']}. {cevap['decision']['text']} Havuz: {(cevap.get('pool') or {}).get('text')}"
            elif adim == "karsilastirma" and a["kod"] == 200:
                bilgi = f"öneri: {cevap.get('recommendation')}"
            elif adim == "ozet" and a["kod"] == 200:
                bilgi = f"toplam kontrolü: {cevap.get('total_check')}, ödeme: {cevap.get('payment')}"
            elif a.get("kod") not in (200, None):
                bilgi = f"hata: {cevap}"
            elif isinstance(cevap, dict) and adim.startswith("havuz"):
                bilgi = cevap.get("message") or cevap.get("text") or bilgi
            satirlar.append(f"  - {adim}: {a.get('kod')} {bilgi}")
    girdi = sum(c["girdi"] + c["onbellek_okuma"] + c["onbellek_yazma"] for c in cagrilar)
    cikti = sum(c["cikti"] for c in cagrilar)
    satirlar += [
        "", "## Süre ve maliyet", "",
        f"- Toplam süre: {toplam_sure:.0f} sn, model çağrısı: {len(cagrilar)}",
        f"- Token: {girdi} girdi, {cikti} çıktı",
        f"- Maliyet (Sonnet 5.5 fiyatıyla): ${sum(maliyet(c) for c in cagrilar):.4f}",
        f"- Cevap veren modeller: {sorted({c['model'] for c in cagrilar})}",
        "", "| Senaryo | Adım | Süre (sn) | İlk yazı (sn) | Girdi | Çıktı | $ |", "|---|---|---|---|---|---|---|",
    ]
    satirlar += [
        f"| {c['senaryo']} | {c['adim']} | {c['sure_sn']} | {c.get('ilk_metin_sn') or '-'} | {c['girdi']} | {c['cikti']} | {maliyet(c):.4f} |"
        for c in cagrilar
    ]
    satirlar += ["", "## Havuza eklenen test kayıtları", "", silinecek]
    return "\n".join(satirlar)


def son_id() -> int | None:
    try:
        with baglan() as b:
            return b.execute("SELECT ISNULL(MAX(Id), 0) FROM Fiyatlar_Kullanici").fetchone()[0]
    except pyodbc.Error as hata:
        print("Veritabanı okunamadı:", hata)
        return None


def yeni_idler(once: int) -> list[int] | None:
    """Testten önceki en büyük Id'den sonra gerçekten eklenen satırlar (silinmiş Id'ler arada boşluk bırakır)."""
    try:
        with baglan() as b:
            return [r[0] for r in b.execute("SELECT Id FROM Fiyatlar_Kullanici WHERE Id > ? ORDER BY Id", once).fetchall()]
    except pyodbc.Error as hata:
        print("Veritabanı okunamadı:", hata)
        return None


if __name__ == "__main__":
    sunucu = uvicorn.Server(uvicorn.Config(main.app, host="127.0.0.1", port=PORT, log_level="warning"))
    threading.Thread(target=sunucu.run, daemon=True).start()
    while not sunucu.started:
        time.sleep(0.1)

    once = son_id()
    bas = time.time()
    sonuclar = []
    secilen = set(sys.argv[1:])
    for s in SENARYOLAR:
        if secilen and s["ad"] not in secilen:
            continue
        print(f"Senaryo {s['ad']}: {s['baslik']} ...", flush=True)
        try:
            sonuclar.append(senaryo_calistir(s))
        except Exception as hata:  # bir senaryo düşerse diğerleri sürsün
            sonuclar.append({"ad": s["ad"], "baslik": s["baslik"], "adimlar": {}, "hata": repr(hata)})
            print("  hata:", repr(hata))
    toplam_sure = time.time() - bas
    idler = yeni_idler(once) if once is not None else None

    silinecek = "Veritabanına ulaşılamadı."
    if idler is not None:
        liste = ", ".join(map(str, idler))
        silinecek = (f"Yeni kayıt Id: {liste}. Silmek için SSMS'te: "
                     f"DELETE FROM Fiyatlar_Kullanici WHERE Id IN ({liste});" if idler else "Yeni kayıt yok.")

    if not cagrilar:
        print("UYARI: model çağrısı sayılamadı (SDK yapısı farklı olabilir), token ve maliyet eksik.")
    (SONUC / "tum.json").write_text(json.dumps({"sonuclar": sonuclar, "cagrilar": cagrilar}, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    ham = {f"{c['senaryo']}-{c['adim']}-{i}": c["ham"] for i, c in enumerate(cagrilar)}
    # temizle.py bu Id'leri siler
    ham["_havuz_idleri"] = idler or []
    (SONUC / "ham.json").write_text(json.dumps(ham, ensure_ascii=False), encoding="utf-8")
    metin = ozet_yaz(sonuclar, toplam_sure, silinecek)
    (SONUC / "ozet.md").write_text(metin, encoding="utf-8")
    print(metin)
    if ham["_havuz_idleri"]:
        print("\nTest kayıtlarını temizlemek için: python test\\uctan_uca\\temizle.py")
    sunucu.should_exit = True
