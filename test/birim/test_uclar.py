"""Uç adresleri, geliştirme proxy'si ve fiyat tablosunun tutarlılığı. Model sahte, API ve veritabanı çağrılmaz."""

import json
import re
from unittest import mock

import pytest
from fastapi.testclient import TestClient

import main
from koz.ayarlar import IS_FIYATLARI, KDV_ORANI, KOK
from koz.teklif import TeklifOkuma, teklifi_degerlendir
from koz.yeni_is import Miktar

istemci = TestClient(main.app)


def rapor_cevabi(**alanlar) -> str:
    temel = dict(
        job_type="laminat_parke", needs_more_info=False, questions=[], job_name=None, scope="Salon parkesi",
        quantity={"value": 25, "unit": "m2"}, price_basis="malzeme_dahil", work_steps=["Zemin hazırlanır."],
        duration="1–2 gün", assumptions=[], safety_warning=None, recommended_package="ekonomik", advice=None,
        extras=[], extras_evidence=[], personal_note=None, extra_questions=[],
    )
    return json.dumps(temel | alanlar, ensure_ascii=False)


def teklif_cevabi(**alanlar) -> dict:
    temel = dict(
        is_offer=True, contractor=None, items=[], total=17_500, quantity={"value": 25, "unit": "m2"},
        price_basis="malzeme_dahil", vat="belirtilmemis", materials=[], payment_terms=None, warranty_years=None,
        duration_days=None, scope={},
    )
    return temel | alanlar


# ---------------------------------------------------------------- /yeni-islem

def yeni_islem(cevap: str, **form):
    with mock.patch("koz.yeni_is.claude_cevabi", return_value=cevap) as cagri:
        return istemci.post("/yeni-islem", data={"aciklama": "Salona 25 m² laminat döşetmek istiyorum."} | form), cagri


def test_bos_istek_modele_gitmez():
    y, cagri = yeni_islem(rapor_cevabi(), aciklama="  ")
    assert y.status_code == 400
    cagri.assert_not_called()


def test_rapor_fiyati_tablodan_gelir():
    y, _ = yeni_islem(rapor_cevabi(cost={"min": 1, "max": 2}, quantity={"value": 20, "unit": "m2"}))
    assert y.status_code == 200
    satir = IS_FIYATLARI["laminat_parke"]["paketler"]["ekonomik"]["satirlar"][0]["malzeme_dahil"]
    maliyet = y.json()["packages"][0]["rows"][0]["cost"]
    assert [maliyet["min"], maliyet["max"]] == [x * 20 for x in satir]


def test_kullanicinin_yazmadigi_ek_kalem_atilir():
    y, _ = yeni_islem(rapor_cevabi(
        extras=["eski_zemin_sokumu"], extras_evidence=[{"key": "eski_zemin_sokumu", "quote": "eski parke sökülecek"}],
    ))
    assert y.json()["extra_items"] == []


def test_ikinci_soru_turu_hata_doner():
    y, _ = yeni_islem(rapor_cevabi(needs_more_info=True, questions=["Kaç m²?"]), sorular=["Kaç m²?"], cevaplar=["25"])
    assert y.status_code == 502


def test_bozuk_model_cevabi_gosterilmez():
    y, _ = yeni_islem("bu json değil")
    assert y.status_code == 502


def test_akis_once_asama_sonra_rapor_verir():
    parcalar = iter([(2, None), (3, None), (None, rapor_cevabi())])
    with mock.patch("koz.yeni_is.claude_akisi", return_value=parcalar):
        y = istemci.post("/yeni-islem/akis", data={"aciklama": "25 m² laminat"})
    satirlar = [json.loads(s) for s in y.text.splitlines()]
    assert [s["asama"] for s in satirlar[:-1]] == [1, 2, 3]
    assert satirlar[-1]["rapor"]["job_type"] == "laminat_parke"


# ---------------------------------------------------------------- /teklif-kontrol

def teklif_kontrol(cevap: dict, **form):
    veri = {"is_turu": "laminat_parke", "paket": "ekonomik", "miktar": "25", "metin": "25 m² laminat, toplam 17.500 TL"}
    with mock.patch("koz.teklif.claude_cevabi", return_value=json.dumps(cevap)), \
            mock.patch("koz.teklif.havuz_bilgisi", return_value=None):
        return istemci.post("/teklif-kontrol", data=veri | form)


def test_teklif_kontrol_karar_verir():
    y = teklif_kontrol(teklif_cevabi())
    assert y.status_code == 200
    assert y.json()["decision"]["level"] == "normal"


def test_teklif_olmayan_metin_reddedilir():
    assert teklif_kontrol(teklif_cevabi(is_offer=False)).status_code == 400


def test_metinde_gecmeyen_odeme_sarti_kullanilmaz():
    y = teklif_kontrol(teklif_cevabi(payment_terms="Kapora %40"))
    assert y.json()["offer"]["payment_terms"] is None


def test_montaj_dahil_kapi_teklifi_haksiz_yere_pahali_cikmaz():
    # Tablodaki kapı fiyatı montajsız. Montaj dahil teklifte montaj payı da aralığa eklenmeli
    is_ = IS_FIYATLARI["ic_kapi"]
    kapi_ust = is_["paketler"]["ekonomik"]["satirlar"][0]["malzeme_dahil"][1]
    montaj_ust = is_["ek_kalemler"]["montaj"]["fiyat"][1]
    ortak = teklif_cevabi(total=(kapi_ust + montaj_ust) * 5, quantity=Miktar(value=5, unit="adet"))

    def karar(kapsam):
        t = TeklifOkuma(**(ortak | {"scope": kapsam}))
        return teklifi_degerlendir("ic_kapi", "ekonomik", 5, "malzeme_dahil", t).decision.level

    assert karar({"montaj": "dahil"}) == "normal"
    assert karar({"montaj": "haric"}) == "pahali"


# ---------------------------------------------------------------- "Teklifim var" girişi: rapor olmadan teklif

TABLO_ISLERI = [k for k, v in IS_FIYATLARI.items() if isinstance(v, dict) and "paketler" in v]


@pytest.mark.parametrize("is_", TABLO_ISLERI)
def test_raporsuz_teklif_tablodaki_her_iste_kontrol_edilir(is_):
    birim = IS_FIYATLARI[is_]["birim"]
    y = teklif_kontrol(teklif_cevabi(quantity={"value": 10, "unit": birim}), is_turu=is_, paket="orta", miktar=10)
    assert y.status_code == 200
    assert y.json()["priced"] and y.json()["range"]


@pytest.mark.parametrize("is_", TABLO_ISLERI)
def test_is_bilgisi_modelsiz_kaynak_verir(is_):
    with mock.patch("koz.yeni_is.claude_cevabi") as cagri:
        y = istemci.get("/is-bilgisi", params={"is_turu": is_, "miktar": 10})
    cagri.assert_not_called()
    assert y.status_code == 200
    r = y.json()
    assert r["price_date"]
    assert [p["key"] for p in r["packages"]] == ["ekonomik", "orta", "iyi"]
    assert all(s["sources"] and s["cost"] for p in r["packages"] for s in p["rows"])


@pytest.mark.parametrize("is_", ["diger", "kdv_orani"])
def test_is_bilgisi_tabloda_olmayan_ise_fiyat_vermez(is_):
    assert istemci.get("/is-bilgisi", params={"is_turu": is_}).status_code == 404


def test_ana_sayfadaki_ornek_teklif_tabloyla_ayni():
    """Örnek elle yazılmaz: tablo değişince bu test düşer, ornek-teklif.json yeniden hesaplanır."""
    o = json.loads((KOK / "frontend/src/ornek-teklif.json").read_text(encoding="utf-8"))
    s = teklif_kontrol(o["teklif"], is_turu=o["is_turu"], paket="orta", metin="Kapora %40, kalanı iş bitince").json()
    assert (s["range"], s["decision"]["level"], s["decision"]["label"], s["decision"]["text"]) == (
        o["beklenen"], o["seviye"], o["karar"], o["yazi"])


def test_arayuzdeki_kdv_orani_ayni():
    js = (KOK / "frontend/src/kdv.js").read_text(encoding="utf-8")
    assert int(re.search(r"KDV_ORANI = (\d+)", js).group(1)) == KDV_ORANI


# ---------------------------------------------------------------- geliştirme proxy'si

def test_vite_proxy_butun_uclari_kapsar():
    """npm run dev'de listede olmayan uç backend'e gitmez ve ekran hata verir."""
    ayar = (KOK / "frontend" / "vite.config.js").read_text(encoding="utf-8")
    liste = set(re.findall(r'"(/[a-z-]+)"', re.search(r"const uclar = \[(.*?)\]", ayar, re.S).group(1)))
    haric = {"openapi.json", "docs", "redoc", "assets", ""}
    uclar = {"/" + yol.split("/")[1] for yol in main.app.openapi()["paths"] if yol.split("/")[1] not in haric}
    assert uclar - liste == set()


# ---------------------------------------------------------------- fiyat tablosu

EKLER = [(i, k, e) for i, is_ in IS_FIYATLARI.items() for k, e in is_["ek_kalemler"].items()]
SATIRLAR = [(i, p, s) for i, is_ in IS_FIYATLARI.items() for p, pk in is_["paketler"].items() for s in pk["satirlar"]]


def kaynak_tam(k: dict) -> bool:
    return bool(k["ad"]) and k["url"].startswith("https://") and bool(re.match(r"\d{4}-\d{2}", k["tarih"]))


@pytest.mark.parametrize("is_, anahtar, e", EKLER, ids=[f"{i}-{k}" for i, k, _ in EKLER])
def test_fiyatli_ek_kalemin_kaynagi_var(is_, anahtar, e):
    if e["fiyat"] is None:
        assert e["kaynak"] is None
    else:
        assert 0 < e["fiyat"][0] <= e["fiyat"][1]
        assert kaynak_tam(e["kaynak"])


@pytest.mark.parametrize("is_, paket, s", SATIRLAR, ids=[f"{i}-{p}-{s['kim_yapar']}" for i, p, s in SATIRLAR])
def test_paket_satirinin_kaynagi_var(is_, paket, s):
    for temel in ("malzeme_dahil", "sadece_iscilik"):
        if s.get(temel):
            assert 0 < s[temel][0] <= s[temel][1]
    assert 1 <= s["kaynak_sayisi"] <= len(s["kaynaklar"])
    assert all(kaynak_tam(k) for k in s["kaynaklar"])
