"""Model kullanım sınırları: bağlantı başına günlük istek ve sitenin günlük bütçesi. Model sahte, para harcanmaz."""

from types import SimpleNamespace
from unittest import mock

import anthropic
import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import main
from koz import model, sinir
from koz.hesap import DenemeSayaci
from koz.sinir import HARCAMA, MODEL_IP_SAYACI, MODEL_IP_SINIRI, TAHMINI_CAGRI, GunlukHarcama, cagri_maliyeti, ip_grubu

TEKLIF = {"is_turu": "boya", "paket": "orta", "metin": "Silikonlu boya, 200 m2, 50.000 TL"}
KULLANIM = SimpleNamespace(input_tokens=1000, output_tokens=1000, cache_read_input_tokens=0, cache_creation_input_tokens=None)


def api_hatasi():
    return anthropic.APIConnectionError(request=httpx.Request("POST", "http://ornek.test"))


@pytest.mark.parametrize("yol", ["/yeni-islem", "/yeni-islem/akis", "/teklif-kontrol", "/ek-is-kontrol", "/analiz"])
def test_modeli_cagiran_her_uc_sinirli(yol):
    for _ in range(MODEL_IP_SINIRI):
        MODEL_IP_SAYACI.ekle("testclient")
    zorunlu = {"/ek-is-kontrol": {"anlasma": "{}"}, "/teklif-kontrol": TEKLIF}.get(yol, {"aciklama": "Boya"})
    cevap = TestClient(main.uygulama_kur(True, True)).post(yol, data=zorunlu)
    assert cevap.status_code == 429
    assert "Yarın tekrar dene" in cevap.json()["detail"]


def test_baska_baglanti_etkilenmez():
    for _ in range(MODEL_IP_SINIRI):
        MODEL_IP_SAYACI.ekle("1.2.3.4")
    assert MODEL_IP_SAYACI.doldu("1.2.3.4") and not MODEL_IP_SAYACI.doldu("1.2.3.5")


def test_butce_dolunca_model_cagrilmaz():
    HARCAMA.toplam, HARCAMA.gun = HARCAMA.sinir, sinir.datetime.now(sinir.TURKIYE).date()
    with mock.patch.object(model.client.beta.messages, "create") as cagri:
        cevap = TestClient(main.app).post("/teklif-kontrol", data=TEKLIF)
    assert cevap.status_code == 429 and "ücretsiz kullanım doldu" in cevap.json()["detail"]
    cagri.assert_not_called()


def test_butce_dolunca_akis_hatayi_yazar():
    HARCAMA.toplam, HARCAMA.gun = HARCAMA.sinir, sinir.datetime.now(sinir.TURKIYE).date()
    with mock.patch.object(model.client.beta.messages, "stream") as cagri:
        cevap = TestClient(main.app).post("/yeni-islem/akis", data={"aciklama": "Salon boyanacak"})
    assert '"durum": 429' in cevap.text
    cagri.assert_not_called()


def test_gercek_masraf_yazilir_basarisiz_cagri_sayilmaz():
    yanit = SimpleNamespace(usage=KULLANIM, model=model.MODEL, stop_reason="end_turn", content=[SimpleNamespace(type="text", text="{}")])
    with mock.patch.object(model.client.beta.messages, "create", return_value=yanit):
        model.claude_cevabi("a", None, None, "s")
    assert HARCAMA.toplam == pytest.approx(0.012)
    with mock.patch.object(model.client.beta.messages, "create", side_effect=api_hatasi()), pytest.raises(anthropic.APIError):
        model.claude_cevabi("a", None, None, "s")
    assert HARCAMA.toplam == pytest.approx(0.012)


def test_yarida_kesilen_akis_tahmini_payla_sayilir():
    akis = mock.MagicMock()
    olay = SimpleNamespace(type="content_block_delta", delta=SimpleNamespace(type="text_delta", text='"quantity"'))
    akis.__enter__.return_value.__iter__.return_value = iter([olay])
    with mock.patch.object(model.client.beta.messages, "stream", return_value=akis):
        uretec = model.claude_akisi("a", None, None, "s")
        next(uretec)
        uretec.close()
    assert HARCAMA.toplam == pytest.approx(TAHMINI_CAGRI)


def test_yedek_model_daha_pahali_sayilir():
    assert cagri_maliyeti(KULLANIM, True) == pytest.approx(4 * cagri_maliyeti(KULLANIM))


def test_butce_ertesi_gun_sifirlanir():
    h = GunlukHarcama(0.03)
    h.ayir()
    with pytest.raises(HTTPException):
        h.ayir()
    h.gun = None  # gün değişti
    h.ayir()
    assert h.toplam == pytest.approx(TAHMINI_CAGRI)


def test_suresi_gecen_ip_bellekten_silinir():
    s = DenemeSayaci(5, 10)
    with mock.patch("koz.hesap.time.monotonic", return_value=100):
        s.ekle("1.1.1.1")
    with mock.patch("koz.hesap.time.monotonic", return_value=111):
        s.ekle("2.2.2.2")
    assert set(s.denemeler) == {"2.2.2.2"}


def test_ipv6_ev_baglantisi_tek_sayilir():
    assert ip_grubu("2001:db8:1:2::5") == ip_grubu("2001:db8:1:2:aaaa::9") != ip_grubu("2001:db8:1:3::5")
    assert ip_grubu("85.1.2.3") == "85.1.2.3" and ip_grubu("testclient") == "testclient"
