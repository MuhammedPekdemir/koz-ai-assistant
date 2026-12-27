"""İlk sürümün kapsamı: teklif kontrolü ve tadilat planı açık, diğer bölümlerin uç adresi yok."""

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import main
from koz import ayarlar, teklif, yeni_is
from koz.fiyat import kapsam_konulari

KOK = Path(__file__).resolve().parents[2]


def yollar(uygulama) -> set[str]:
    return set(uygulama.openapi()["paths"])


def test_kapaliyken_sadece_iki_akisin_uclari_var():
    assert yollar(main.uygulama_kur(False, False)) == {"/yeni-islem", "/yeni-islem/akis", "/is-bilgisi", "/teklif-kontrol"}


@pytest.mark.parametrize("yol", ["/analiz", "/ek-is-kontrol", "/teklif-karsilastir", "/anlasma-ozeti", "/fiyat-havuzu", "/kayit", "/giris"])
def test_kapali_adres_cagrilamaz(yol):
    assert TestClient(main.uygulama_kur(False, False)).post(yol).status_code == 404


def test_acilinca_butun_bolumler_geri_gelir():
    assert {"/analiz", "/giris", "/anlasmalar", "/ek-is-kontrol", "/teklif-karsilastir", "/fiyat-havuzu"} <= yollar(main.uygulama_kur(True, True))


@pytest.mark.parametrize("ad", ["ARIZA_ACIK", "EK_BOLUMLER_ACIK"])
def test_arayuz_ve_sunucu_ayari_ayni(ad):
    # conftest ayarları testler için açar, bu yüzden değer dosyadan okunur
    py = re.search(rf"^{ad} = (True|False)$", (KOK / "koz/ayarlar.py").read_text(encoding="utf-8"), re.M).group(1)
    js = re.search(rf"^export const {ad} = (true|false);$", (KOK / "frontend/src/ayarlar.js").read_text(encoding="utf-8"), re.M).group(1)
    assert py.lower() == js


def test_kapaliyken_veritabanina_gidilmez(monkeypatch):
    def cagrilmamali(*_a, **_k):
        raise AssertionError("veritabanına gidildi")

    monkeypatch.setattr(ayarlar, "EK_BOLUMLER_ACIK", False)
    monkeypatch.setattr(yeni_is, "kullanici_bul", cagrilmamali)
    monkeypatch.setattr(teklif, "havuz_bilgisi", cagrilmamali)
    # Tarayıcıda kalmış eski oturum anahtarı raporu engellemez
    assert yeni_is.rapor_sahibi("Bearer eski-anahtar") is None
    cevap = (
        '{"is_offer":true,"contractor":null,"items":[],"total":50000,"quantity":{"value":200,"unit":"m2"},'
        '"price_basis":"malzeme_dahil","vat":"haric","materials":["Silikonlu boya"],"materials_package":"orta",'
        '"payment_terms":null,"warranty_years":null,"duration_days":null,"scope":{"iki_kat":"dahil","astar":"yazilmamis"}}'
    )
    monkeypatch.setattr(teklif, "claude_cevabi", lambda *_a, **_k: cevap)
    sonuc = TestClient(main.uygulama_kur(False, False)).post(
        "/teklif-kontrol", data={"is_turu": "boya", "paket": "orta", "metin": "Silikonlu boya 2 kat, 200 m2, 50.000 TL"}
    )
    assert sonuc.status_code == 200
    durum = {m["key"]: m["status"] for m in sonuc.json()["scope"]}
    assert (durum["iki_kat"], durum["astar"]) == ("dahil", "yazilmamis")
    # İki kat boya işin kendi parçası, ayrı fiyatlanan ek kalem değil
    ek = {m["key"]: m["extra"] for m in sonuc.json()["scope"]}
    assert (ek["iki_kat"], ek["tavan"]) == (False, True)


def test_astar_ve_iki_kat_ayri_sorulur():
    konular = kapsam_konulari(ayarlar.IS_FIYATLARI["boya"])
    assert konular["astar"] == "Astar" and konular["iki_kat"] == "İki kat boya"
