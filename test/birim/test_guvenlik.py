"""Giriş deneme sınırı, oturum süresi ve fiyat havuzu IP sınırı. Veritabanı sahte, API çağrılmaz.

main.py yolu conftest.py'den gelir."""

from datetime import date
from unittest import mock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import main
from koz.ayarlar import HAVUZ
from koz.hesap import (
    DenemeSayaci, GIRIS_EPOSTA_SAYACI, GIRIS_IP_SAYACI, HAVUZ_IP_SAYACI, OTURUM_SURESI_GUN, kullanici_bul, sifre_ozeti,
)

istemci = TestClient(main.app)


@pytest.fixture(autouse=True)
def sayaclari_sifirla():
    for s in (GIRIS_EPOSTA_SAYACI, GIRIS_IP_SAYACI, HAVUZ_IP_SAYACI):
        s.denemeler.clear()


def sahte_baglanti(satir=None):
    b = mock.MagicMock()
    b.__enter__.return_value = b
    b.execute.return_value.fetchone.return_value = satir
    return b


def test_sayac_pencere_dolunca_sifirlanir():
    s = DenemeSayaci(2, 10)
    with mock.patch("koz.hesap.time.monotonic", return_value=100):
        s.ekle("a"); s.ekle("a")
        assert s.doldu("a")
    with mock.patch("koz.hesap.time.monotonic", return_value=111):
        assert not s.doldu("a")


def test_besinci_hatali_denemeden_sonra_429():
    with mock.patch("koz.veritabani.pyodbc.connect", return_value=sahte_baglanti(None)):
        for _ in range(5):
            assert istemci.post("/giris", data={"eposta": "a@b.co", "sifre": "x"}).status_code == 401
        cevap = istemci.post("/giris", data={"eposta": "a@b.co", "sifre": "x"})
    assert cevap.status_code == 429
    assert "15 dakika" in cevap.json()["detail"]


def test_basarili_giris_eposta_sayacini_sifirlar():
    tuz = b"0" * 16
    satir = mock.Mock(Id=1, Ad="Ali", SifreTuz=tuz.hex(), SifreOzeti=sifre_ozeti("dogru-sifre", tuz))
    with mock.patch("koz.veritabani.pyodbc.connect", return_value=sahte_baglanti(satir)):
        for _ in range(4):
            istemci.post("/giris", data={"eposta": "a@b.co", "sifre": "yanlis"})
        assert istemci.post("/giris", data={"eposta": "a@b.co", "sifre": "dogru-sifre"}).status_code == 200
    assert not GIRIS_EPOSTA_SAYACI.doldu("a@b.co")


def test_oturum_sorgusu_sureyi_kontrol_eder():
    b = sahte_baglanti(None)
    with mock.patch("koz.veritabani.pyodbc.connect", return_value=b), pytest.raises(HTTPException) as h:
        kullanici_bul("Bearer abc")
    assert h.value.status_code == 401
    sql, *degerler = b.execute.call_args.args
    assert "DATEADD(DAY, -?" in sql and degerler[-1] == OTURUM_SURESI_GUN


def test_havuz_ip_sinirinda_429():
    for _ in range(10):
        HAVUZ_IP_SAYACI.ekle("testclient")
    cevap = istemci.post("/fiyat-havuzu", json={
        "is_turu": "laminat_parke", "paket": "ekonomik", "miktar": 20, "fiyat_temeli": "malzeme_dahil",
        "toplam": 14000, "kdv": "dahil", "ekler": [], "ilce": HAVUZ["ilceler"][0],
        "tarih": date.today().isoformat(), "kaynak": "anlasma_ozeti",
    })
    assert cevap.status_code == 429
