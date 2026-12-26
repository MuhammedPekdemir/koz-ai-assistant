"""Teklif karşılaştırma, sadece işçilik teklifleri ve fiyat etiketi. Model ve veritabanı çağrılmaz."""

import pytest
from fastapi import HTTPException

from koz.anlasma import AnlasmaGirdisi, anlasma_ozeti_hazirla
from koz.ayarlar import IS_FIYATLARI
from koz.ek_is import EkIsKalemiOkuma, EkIsOkuma, ek_isi_degerlendir
from koz.fiyat import paket_birim_araligi
from koz.teklif import KarsilastirmaIstegi, TeklifOkuma, teklifi_degerlendir, teklifleri_karsilastir
from koz.yeni_is import Miktar, YeniIslemRaporu, paketleri_hesapla


def teklif(total=None, miktar=25, birim="m2", **alanlar) -> TeklifOkuma:
    temel = dict(
        is_offer=True, contractor=None, items=[], total=total, quantity=Miktar(value=miktar, unit=birim),
        price_basis="malzeme_dahil", vat="haric", materials=[], payment_terms=None, warranty_years=None,
        duration_days=None, scope={},
    )
    return TeklifOkuma(**(temel | alanlar))


def karsilastir(*teklifler, is_turu="laminat_parke", miktar=25):
    return teklifleri_karsilastir(
        KarsilastirmaIstegi(is_turu=is_turu, paket="ekonomik", miktar=miktar, offers=list(teklifler))
    )


def test_iscilik_teklifine_malzeme_tahmini_eklenir():
    k = karsilastir(teklif(5_000, price_basis="sadece_iscilik"), teklif(17_000))
    # Ekonomik laminat: (550 + 850 - 150 - 250) / 2 * 25 = 12.500
    assert k.offers[0].adjusted_total == 17_500
    assert k.offers[0].added == ["Malzeme (tahmini 12.500 TL)"]
    assert k.recommendation.startswith("B'yi seç")


def test_iki_iscilik_teklifi_oldugu_gibi_kiyaslanir():
    k = karsilastir(teklif(5_000, price_basis="sadece_iscilik"), teklif(6_000, price_basis="sadece_iscilik"))
    assert [o.adjusted_total for o in k.offers] == [5_000, 6_000]


def test_malzemesi_tahmin_edilemeyen_iscilik_teklifi_kiyasa_girmez():
    k = karsilastir(
        teklif(7_500, 5, "adet", price_basis="sadece_iscilik"), teklif(30_000, 5, "adet"), is_turu="ic_kapi", miktar=5,
    )
    assert k.offers[0].adjusted_total is None and "Malzeme" in k.offers[0].ask
    assert k.recommendation == (
        "Fiyat kıyası yapamadık. A için malzeme dahil toplamı yazılı iste, sonra tekrar karşılaştır."
    )


def test_kucuk_olculu_teklif_buyuk_olcuye_tamamlanir():
    k = karsilastir(teklif(14_000, 20), teklif(16_500, 25))
    assert k.offers[0].adjusted_total == 17_500
    assert k.recommendation.startswith("B'yi seç")


def test_kucuk_olcu_farki_yok_sayilir():
    assert karsilastir(teklif(16_000, 24.5), teklif(16_500, 25)).offers[0].added == []


def test_toplami_olmayan_rakibe_karsi_ucuz_denmez():
    k = karsilastir(teklif(17_000), teklif())
    assert "ucuz" not in k.recommendation
    assert "B için toplamı yazılı iste" in k.recommendation


def test_uc_tekliften_toplamsiz_olan_not_edilir():
    k = karsilastir(teklif(17_000), teklif(18_000), teklif())
    assert k.recommendation == "A'yı seç, çünkü daha ucuz. C fiyat kıyasına girmedi, toplamı yazılı iste."


def test_suresi_yazilmamis_rakibe_karsi_daha_kisa_denmez():
    assert "kısa" not in karsilastir(teklif(17_000, duration_days=5), teklif(17_000)).recommendation


def test_tamamen_denk_tekliflerde_biri_secilmez():
    assert karsilastir(teklif(17_000), teklif(17_000)).recommendation.startswith("Fiyat ve kapsam denk.")


@pytest.mark.parametrize("is_turu, miktar, birim", [("ic_kapi", 5, "adet"), ("mutfak_dolabi", 4, "m"), ("pvc_pencere", 6, "m2")])
def test_iscilik_fiyati_olmayan_iste_supheli_ucuz_denmez(is_turu, miktar, birim):
    s = teklifi_degerlendir(is_turu, "orta", miktar, "malzeme_dahil", teklif(7_500, miktar, birim, price_basis="sadece_iscilik"))
    assert (s.decision.level, s.decision.label) == ("belirsiz", "Fiyat yorumlanmadı")
    assert s.range is None and s.unit_range is None
    assert paket_birim_araligi(IS_FIYATLARI[is_turu], "orta", "sadece_iscilik") is None


def rapor(is_turu, temel="malzeme_dahil") -> YeniIslemRaporu:
    r = YeniIslemRaporu(
        job_type=is_turu, needs_more_info=False, questions=[], scope=None, quantity=Miktar(value=None, unit=None),
        price_basis=temel, work_steps=[], duration=None, assumptions=[], safety_warning=None,
    )
    paketleri_hesapla(r)
    return r


@pytest.mark.parametrize("is_turu, temel, etiket", [
    ("laminat_parke", "malzeme_dahil", "malzeme ve işçilik dahil"),
    ("laminat_parke", "sadece_iscilik", "sadece işçilik"),
    ("ic_kapi", "malzeme_dahil", "kapı fiyatı, montaj hariç"),
    ("ic_kapi", "sadece_iscilik", "kapı fiyatı, montaj hariç"),
])
def test_fiyat_etiketi_fiyatin_kapsamini_soyler(is_turu, temel, etiket):
    r = rapor(is_turu, temel)
    assert r.price_label == etiket
    assert r.price_note.endswith(IS_FIYATLARI[is_turu]["not"])
    assert ("sadece işçilik fiyatı yok" in r.price_note) == (is_turu == "ic_kapi" and temel == "sadece_iscilik")


def ozet(is_turu, ekler, temel="malzeme_dahil"):
    return "\n".join(anlasma_ozeti_hazirla(is_turu, "ekonomik", 5, ekler, temel, None, None, None).items)


def test_kapi_anlasmasinda_montaj_haricse_iscilik_dahil_yazilmaz():
    assert "Fiyata dahil: malzeme." in ozet("ic_kapi", [])
    assert "Fiyata dahil: işçilik, malzeme, montaj." in ozet("ic_kapi", ["montaj"])


def test_iscilik_anlasmasinda_malzemeyi_kimin_alacagi_yazilir():
    assert "Malzemeyi ev sahibi alacak." in ozet("laminat_parke", [], "sadece_iscilik")
    assert "Malzemeyi ev sahibi alacak." not in ozet("laminat_parke", [])


@pytest.mark.parametrize("anlasma_kdv, talep_kdv, uyari", [("haric", "dahil", True), ("haric", "haric", False), ("haric", "belirtilmemis", False)])
def test_ek_iste_kdv_durumu_farkliysa_yazilir(anlasma_kdv, talep_kdv, uyari):
    g = AnlasmaGirdisi(is_turu="laminat_parke", paket="ekonomik", miktar=25, toplam="17000", kdv=anlasma_kdv)
    kalem = EkIsKalemiOkuma(name="Süpürgelik", amount=3_000, quantity=None, unit=None, scope_key="supurgelik", in_scope="hayir")
    o = EkIsOkuma(is_extra_request=True, contractor=None, items=[kalem], total=None, vat=talep_kdv)
    s = ek_isi_degerlendir(g, 0, o, "Süpürgelik 3.000 TL", False)
    assert ("aynı KDV durumuyla" in s.total_text) == uyari


def test_havuza_iscilik_fiyati_olmayan_is_eklenmez():
    from datetime import date
    from unittest import mock

    from koz.ayarlar import HAVUZ
    from koz.havuz import HavuzKaydi, fiyat_havuzuna_ekle
    k = HavuzKaydi(is_turu="ic_kapi", paket="orta", miktar=5, fiyat_temeli="sadece_iscilik", toplam=7_500, kdv="haric",
                   ilce=HAVUZ["ilceler"][0], tarih=date.today(), kaynak="anlasma_ozeti")
    with mock.patch("koz.havuz.istemci_ip", return_value="test"), mock.patch("koz.havuz.havuza_kaydet") as kaydet, \
            pytest.raises(HTTPException) as h:
        fiyat_havuzuna_ekle(k, mock.Mock())
    assert h.value.status_code == 400
    kaydet.assert_not_called()
