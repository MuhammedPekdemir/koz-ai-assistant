"""Fiyat hesabı, teklif kararı, anlaşma özeti, ek iş ve fiyat havuzu kurallarının birim testleri.

Beklenen değerler fiyatlar.json'daki laminat_parke tablosundan gelir:
ekonomik paket malzeme dahil 550–850 TL/m², sadece işçilik 150–250 TL/m², eski zemin sökümü 50–100 TL/m².
Tablo değişirse bu sabitleri güncelle.
"""

from datetime import date, timedelta

import pytest
from fastapi import HTTPException

from koz.anlasma import AnlasmaGirdisi, anlasma_girdisini_temizle, anlasma_ozeti_hazirla
from koz.ayarlar import FIYATLAR, HAVUZ, IS_FIYATLARI
from koz.ek_is import EkIsKalemiOkuma, EkIsOkuma, ek_isi_degerlendir, tutar_metinde_var
from koz.fiyat import beklenen_aralik, kapsam_konulari, kdv_haric, toplam_kontrolu, yuz_yuvarla
from koz.havuz import HavuzKaydi, havuz_birim_fiyati, havuz_ozeti, uc_degerleri_at
from koz.metin import fiyat_cumlelerini_sil, ilk_harf_kucuk, kucuk_harf, noktali_virgulsuz
from koz.teklif import (
    KarsilastirmaIstegi, TeklifKalemi, TeklifOkuma, rakamlar_metinde_var, teklif_karari, teklif_metnini_temizle,
    teklif_toplami, teklif_uyarilari, teklifi_degerlendir, teklifleri_karsilastir,
)
from koz.yeni_is import (
    Miktar, UstayaSoru, YeniIslemRaporu, paketleri_hesapla, satir_maliyeti, tekrarsiz_sorular,
)

LAMINAT_EKO = (550, 850)
LAMINAT_EKO_ISCILIK = (150, 250)
SOKUM = (50, 100)


# ---------------------------------------------------------------- yardımcılar

def teklif(**alanlar) -> TeklifOkuma:
    temel = dict(
        is_offer=True, contractor=None, items=[], total=None, quantity=Miktar(value=None, unit=None),
        price_basis=None, vat="belirtilmemis", materials=[], payment_terms=None, warranty_years=None,
        duration_days=None, scope={},
    )
    return TeklifOkuma(**(temel | alanlar))


def yeni_rapor(**alanlar) -> YeniIslemRaporu:
    temel = dict(
        job_type="laminat_parke", needs_more_info=False, questions=[], scope=None,
        quantity=Miktar(value=20, unit="m2"), price_basis="malzeme_dahil", work_steps=[], duration=None,
        assumptions=[], safety_warning=None,
    )
    return YeniIslemRaporu(**(temel | alanlar))


def ek_kalem(**alanlar) -> EkIsKalemiOkuma:
    temel = dict(name="Ek iş", amount=None, quantity=None, unit=None, scope_key=None, in_scope="belirsiz")
    return EkIsKalemiOkuma(**(temel | alanlar))


# ---------------------------------------------------------------- metin temizliği

def test_fiyat_gecen_cumle_silinir():
    metin = "Laminat iyi bir seçim. Yaklaşık 5.000 TL tutar. Süpürgelik de değişmeli."
    assert fiyat_cumlelerini_sil(metin) == "Laminat iyi bir seçim. Süpürgelik de değişmeli."


@pytest.mark.parametrize("cumle", ["Bu iş 5 bin lira.", "Fiyatı 3000₺ civarı.", "Toplam 12.000 tl olur."])
def test_sadece_fiyat_varsa_hicbir_sey_kalmaz(cumle):
    assert fiyat_cumlelerini_sil(cumle) is None


def test_tl_harfleri_kelime_icinde_fiyat_sayilmaz():
    assert fiyat_cumlelerini_sil("Kartal'da ATLAS marka ürün var.") == "Kartal'da ATLAS marka ürün var."


def test_noktali_virgul_virgule_cevrilir():
    assert noktali_virgulsuz("Önce zemin; sonra laminat;") == "Önce zemin, sonra laminat"


def test_turkce_kucuk_harf():
    assert kucuk_harf("İŞÇİLİK IŞIK") == "işçilik ışık"


@pytest.mark.parametrize("girdi, beklenen", [
    ("Standart şilte", "standart şilte"),
    ("AC3 laminat", "AC3 laminat"),
    ("Amerikan kapı", "Amerikan kapı"),
])
def test_ilk_harf_kucuk(girdi, beklenen):
    assert ilk_harf_kucuk(girdi) == beklenen


# ---------------------------------------------------------------- sayılar

def test_kdv_dahil_tutar_kdv_harice_cevrilir():
    assert kdv_haric(12_000, "dahil") == 10_000
    assert kdv_haric(12_000, "haric") == 12_000
    assert kdv_haric(12_000, "belirtilmemis") == 12_000


def test_yuz_yuvarla_yarimi_yukari_yuvarlar():
    assert yuz_yuvarla(1_850) == 1_900
    assert yuz_yuvarla(1_849) == 1_800


# ---------------------------------------------------------------- paket ve aralık hesabı

def test_paket_toplam_fiyati_miktarla_carpilir():
    is_ = IS_FIYATLARI["laminat_parke"]
    satir = is_["paketler"]["ekonomik"]["satirlar"][0]
    m = satir_maliyeti(satir, is_, Miktar(value=20, unit="m2"), "malzeme_dahil")
    assert (m.min, m.max) == (LAMINAT_EKO[0] * 20, LAMINAT_EKO[1] * 20)


def test_birim_uymazsa_toplam_hesaplanmaz():
    is_ = IS_FIYATLARI["laminat_parke"]
    satir = is_["paketler"]["ekonomik"]["satirlar"][0]
    assert satir_maliyeti(satir, is_, Miktar(value=3, unit="adet"), "malzeme_dahil") is None
    assert satir_maliyeti(satir, is_, Miktar(value=None, unit=None), "malzeme_dahil") is None


def test_beklenen_araliga_dahil_ek_kalem_eklenir():
    is_ = IS_FIYATLARI["laminat_parke"]
    aralik = beklenen_aralik(is_, "ekonomik", 20, "malzeme_dahil", ["eski_zemin_sokumu"])
    assert aralik == [(LAMINAT_EKO[0] + SOKUM[0]) * 20, (LAMINAT_EKO[1] + SOKUM[1]) * 20]


def test_miktar_yoksa_aralik_yok():
    is_ = IS_FIYATLARI["laminat_parke"]
    assert beklenen_aralik(is_, "ekonomik", None, "malzeme_dahil", []) is None


def test_fiyati_olmayan_ek_kalem_araliga_eklenmez():
    is_ = IS_FIYATLARI["laminat_parke"]
    # esik_profil tabloda fiyatsız
    assert beklenen_aralik(is_, "ekonomik", 20, "malzeme_dahil", ["esik_profil"]) == [
        LAMINAT_EKO[0] * 20, LAMINAT_EKO[1] * 20,
    ]


# ---------------------------------------------------------------- yeni iş raporu: model seçimleri düzeltilir

def test_gecersiz_paket_tablodaki_onerilenle_degisir():
    r = yeni_rapor(recommended_package="lux")
    paketleri_hesapla(r, ay=6)
    assert r.recommended_package == IS_FIYATLARI["laminat_parke"]["onerilen_paket"]
    assert [p.key for p in r.packages] == ["ekonomik", "orta", "iyi"]
    assert r.in_price_table is True


def test_uydurma_ek_kalem_atilir():
    r = yeni_rapor(extras=["eski_zemin_sokumu", "uydurma_kalem", "eski_zemin_sokumu"])
    paketleri_hesapla(r, ay=6)
    assert r.extras == ["eski_zemin_sokumu"]
    assert [e.key for e in r.extra_items] == ["eski_zemin_sokumu"]


def test_ek_kalemin_tutari_miktarla_hesaplanir():
    r = yeni_rapor(extras=["eski_zemin_sokumu"], quantity=Miktar(value=20, unit="m2"))
    paketleri_hesapla(r, ay=6)
    assert r.extra_items[0].cost == [SOKUM[0] * 20, SOKUM[1] * 20]
    # Miktar yoksa sadece birim fiyat kalır
    r = yeni_rapor(extras=["eski_zemin_sokumu"], quantity=Miktar(value=None, unit=None))
    paketleri_hesapla(r, ay=6)
    assert r.extra_items[0].cost is None
    assert r.extra_items[0].price == list(SOKUM)


def test_ozel_soru_tablodaki_soruyu_kapsiyorsa_bir_kez_sorulur():
    tablo = [UstayaSoru(question=q["soru"], if_no=q["hayirsa"]) for q in IS_FIYATLARI["laminat_parke"]["ustaya_sor"]]
    kalan = [q.question for q in tekrarsiz_sorular(tablo, ["Süpürgelik ve geçiş profilleri teklife dahil mi?"])]
    assert "Süpürgelik fiyata dahil mi?" not in kalan
    assert len(kalan) == len(tablo) - 1
    # Konusu kısmen aynı ya da "dahil mi" sormayan özel soru tablodakini düşürmez
    assert len(tekrarsiz_sorular(tablo, ["Eski parke sökülünce zemin kontrol edilecek mi?", "Süpürgelik ne renk olacak?"])) == len(tablo)
    assert len(tekrarsiz_sorular(tablo, [])) == len(tablo)


def test_modelin_yazdigi_fiyat_ve_noktali_virgul_temizlenir():
    r = yeni_rapor(
        advice="8 mm laminat yeterli. Bu da 10.000 TL eder.",
        extra_questions=[
            UstayaSoru(question="Süpürgelik dahil mi; değil mi?", if_no="Ayrıca fiyat iste."),
            UstayaSoru(question="Toplam 5000 TL mi?", if_no="Sor."),
        ],
    )
    paketleri_hesapla(r, ay=6)
    assert r.advice == "8 mm laminat yeterli."
    # Fiyat geçen soru atılır, noktalı virgül virgül olur
    assert [q.question for q in r.extra_questions] == ["Süpürgelik dahil mi, değil mi?"]


def test_mevsim_notu_ve_surpriz_payi_tablodan():
    kis, yaz = yeni_rapor(), yeni_rapor()
    paketleri_hesapla(kis, bina_yasi="25 yıldan eski", ay=1)
    paketleri_hesapla(yaz, ay=7)
    grup = IS_FIYATLARI["laminat_parke"]["mevsim_grubu"]
    assert kis.season_note == FIYATLAR["mevsim_notlari"][grup]["kis"]
    assert yaz.season_note == FIYATLAR["mevsim_notlari"][grup]["yaz"]
    assert kis.surprise_margin == FIYATLAR["surpriz_payi"]["eski_bina"]
    assert yaz.surprise_margin == FIYATLAR["surpriz_payi"]["normal"]


def test_tablo_disi_iste_paket_ve_fiyat_yok():
    r = yeni_rapor(job_type="diger", job_name="Duşakabin değişimi", scope_items=["Sökme", "Montaj"])
    paketleri_hesapla(r, ay=6)
    assert r.in_price_table is False
    assert r.packages == [] and r.cost is None
    assert r.scope_items == ["Sökme", "Montaj"]
    assert r.red_flags == list(FIYATLAR["genel_kazik_listesi"])


# ---------------------------------------------------------------- toplam kontrolü ve teklif kararı

@pytest.mark.parametrize("toplam, seviye", [
    (5_000, "cok_dusuk"),    # alt sınırın yarısından az: eksik sıfır
    (9_000, "dusuk"),        # alt sınırın %15'ten fazla altı
    (15_000, "normal"),
    (19_000, "yuksek"),      # üst sınırın %15'ten fazla üstü
    (40_000, "cok_yuksek"),  # üst sınırın iki katından fazla: fazla sıfır
])
def test_toplam_kontrolu(toplam, seviye):
    assert toplam_kontrolu(toplam, [11_000, 16_000]).level == seviye


def test_toplam_ya_da_aralik_yoksa_kontrol_yok():
    assert toplam_kontrolu(None, [1, 2]) is None
    assert toplam_kontrolu(1_000, None) is None


@pytest.mark.parametrize("toplam, paket, seviye", [
    (None, "orta", "belirsiz"),
    (20_000, "orta", "pahali"),
    (5_000, "orta", "supheli_ucuz"),
    (14_000, "orta", "normal"),
    (10_000, "ekonomik", "normal"),
])
def test_teklif_karari(toplam, paket, seviye):
    assert teklif_karari(toplam, [12_000, 16_000], [10_000, 13_000], paket).level == seviye


def test_paketin_altindaki_fiyat_malzemeyi_sordurur():
    k = teklif_karari(9_500, [12_000, 16_000], [9_000, 13_000], "orta")
    assert k.level == "normal" and "Orta paket" in k.text


def test_teklif_kdv_dahilse_kdv_haric_karsiligiyla_kiyaslanir():
    # 20 m² ekonomik laminat: 11.000–17.000 TL (KDV hariç). 20.400 KDV dahil = 17.000 KDV hariç, aralıkta
    t = teklif(total=20_400, vat="dahil", quantity=Miktar(value=20, unit="m2"))
    s = teklifi_degerlendir("laminat_parke", "ekonomik", None, "malzeme_dahil", t)
    assert s.net_total == 17_000
    assert s.decision.level == "normal"


def test_karsilastirmada_fiyatsiz_eksik_kalem_oneride_yazilir():
    # Süpürgelik metreyle fiyatlanır, m² işte tahmin edilemez: B ucuz kalır ama eksik kalem öneride söylenir
    m = Miktar(value=25, unit="m2")
    a = teklif(total=17_000, quantity=m, scope={"supurgelik": "dahil"})
    b = teklif(total=16_000, quantity=m, scope={"supurgelik": "haric"})
    k = teklifleri_karsilastir(KarsilastirmaIstegi(is_turu="laminat_parke", paket="ekonomik", miktar=25, offers=[a, b]))
    assert k.offers[1].ask == ["Süpürgelik"]
    assert k.recommendation.startswith("B'yi seç")
    assert "B teklifinde süpürgelik dahil değil" in k.recommendation


def test_teklif_toplami_yoksa_kalemlerden_hesaplanir():
    kalem = lambda tutar: TeklifKalemi(name="x", quantity=None, unit=None, unit_price=None, total=tutar)
    assert teklif_toplami(teklif(items=[kalem(1_000), kalem(2_500)])) == 3_500
    # Bir kalemin tutarı yoksa toplam uydurulmaz
    assert teklif_toplami(teklif(items=[kalem(1_000), kalem(None)])) is None


def test_teklifte_yazilmayan_kapsam_yazilmamis_olur():
    konular = kapsam_konulari(IS_FIYATLARI["laminat_parke"])
    t = teklif(scope={"eski_zemin_sokumu": "dahil", "uydurma": "dahil"}, materials=[], materials_package="iyi")
    teklif_metnini_temizle(t, konular)
    assert set(t.scope) == set(konular)
    assert t.scope["eski_zemin_sokumu"] == "dahil"
    assert t.scope["supurgelik"] == "yazilmamis"
    # Malzeme yazılmamışsa paket tahmini de atılır
    assert t.materials_package is None


def test_garanti_ve_kdv_uyarilari():
    t = teklif(warranty_years=0.5, vat="haric")
    u = teklif_uyarilari(t, "malzeme_dahil", "malzeme_dahil", 20, 20, "m²")
    assert any("1 yıldan kısa" in x for x in u)
    assert any("KDV hariç" in x for x in u)


def test_teklif_ile_rapor_miktari_farkliysa_uyarilir():
    u = teklif_uyarilari(teklif(warranty_years=2, vat="dahil", materials=["x"]), "malzeme_dahil", "malzeme_dahil", 30, 20, "m²")
    assert u == ["Teklifte 30 m² yazıyor, senin verdiğin ölçü 20 m². Kontrol et."]


# ---------------------------------------------------------------- model rakam uydurmasın

@pytest.mark.parametrize("sart, metin, sonuc", [
    ("Kapora %30, kalanı iş bitince", "Kaporası %30, gerisi bitince.", True),
    ("Kapora %40", "Kaporası %30.", False),
    ("5.000 TL peşin", "5000 peşin alırım", True),
])
def test_odeme_sartindaki_rakamlar_metinde_olmali(sart, metin, sonuc):
    assert rakamlar_metinde_var(sart, metin) is sonuc


@pytest.mark.parametrize("tutar, metin, sonuc", [
    (18_000, "Ek iş için 18.000 lazım", True),
    (18_000, "18 000 olur", True),
    (18_000, "18 bin verirsen yaparım", True),
    (2_500, "2,5 bin yeter", True),
    (18_000, "1800 olur", False),
    (18_000, "118000 olur", False),
])
def test_ek_is_tutari_mesajda_olmali(tutar, metin, sonuc):
    assert tutar_metinde_var(tutar, metin) is sonuc


# ---------------------------------------------------------------- anlaşma özeti

def test_fiyatli_iste_anlasma_ozeti():
    o = anlasma_ozeti_hazirla(
        "laminat_parke", "ekonomik", 20, ["eski_zemin_sokumu"], "malzeme_dahil",
        date(2026, 12, 1), date(2026, 12, 3), 15_000, usta_adi="Ali Usta", odeme="Kapora %30",
    )
    assert o.items[0] == "İş: Laminat parke, 20 m²."
    assert "eski zemin sökümü" in o.items[2]
    assert any(m.startswith("Fiyata dahil değil") for m in o.items)
    assert "Başlangıç: 01.12.2026, bitiş: 03.12.2026." in o.items
    assert "Ödeme: Kapora %30." in o.items
    assert o.total_check.level == "normal"
    assert o.parties == "Taraflar: Ali Usta"
    assert o.text.startswith(o.title) and "0. Taraflar" in o.text


def test_bos_alanlar_cizgi_olarak_kalir():
    o = anlasma_ozeti_hazirla("laminat_parke", "orta", None, [], "malzeme_dahil", None, None, None)
    assert "Başlangıç: ____, bitiş: ____." in o.items
    assert "Anlaşılan toplam: ____." in o.items
    assert "Ödeme: Belirtilmedi." in o.items
    assert o.total_check is None and o.parties is None


def test_tablo_disi_iste_toplam_kontrolu_yapilmaz():
    o = anlasma_ozeti_hazirla(
        "diger", "", 1, [], "malzeme_dahil", None, None, 25_000,
        kapsam=["Eski kabinin sökümü", "Montaj"], is_adi="Duşakabin değişimi", birim="adet",
    )
    assert o.total_check is None
    assert o.items[0] == "İş: Duşakabin değişimi, 1 adet."


def test_anlasma_girdisi_temizlenir():
    g = anlasma_girdisini_temizle(AnlasmaGirdisi(
        is_turu="laminat_parke", paket="orta", telefon="0532 abc 111 22 33", kdv="bilinmiyor",
        fiyat_temeli="yanlis", miktar=-5, odeme="Kapora %30; kalanı sonra",
    ))
    assert g.telefon == "0532 111 22 33"
    assert g.kdv == "belirtilmemis" and g.fiyat_temeli == "malzeme_dahil"
    assert g.miktar is None
    assert g.odeme == "Kapora %30, kalanı sonra"


@pytest.mark.parametrize("alanlar", [
    dict(is_turu="yok_boyle_is", paket="orta"),
    dict(is_turu="laminat_parke", paket="lux"),
    dict(is_turu="laminat_parke", paket="orta", toplam="15.000"),
    dict(is_turu="laminat_parke", paket="orta", baslangic="2026-12-05", bitis="2026-12-01"),
])
def test_gecersiz_anlasma_girdisi_400_doner(alanlar):
    with pytest.raises(HTTPException) as hata:
        anlasma_girdisini_temizle(AnlasmaGirdisi(**alanlar))
    assert hata.value.status_code == 400


# ---------------------------------------------------------------- ek iş kontrolü

def anlasma(**alanlar) -> AnlasmaGirdisi:
    temel = dict(is_turu="laminat_parke", paket="ekonomik", miktar=20, ekler=["eski_zemin_sokumu"], toplam="15000")
    return AnlasmaGirdisi(**(temel | alanlar))


def test_anlasmada_olan_is_icin_ek_ucret_istenmez():
    o = EkIsOkuma(is_extra_request=True, contractor=None, total=None, vat="belirtilmemis", items=[
        ek_kalem(name="Eski parke sökümü", amount=1_500, scope_key="eski_zemin_sokumu"),
    ])
    s = ek_isi_degerlendir(anlasma(), 0, o, "Söküm için 1500 lazım", False)
    assert s.items[0].status == "evet"
    assert s.items[0].price.level == "gereksiz"
    assert s.new_total == 15_000
    assert "ek ücret ödemeyeceğim" in s.reply


def test_ek_is_yeni_toplama_eklenir():
    o = EkIsOkuma(is_extra_request=True, contractor="Ali", total=None, vat="dahil", items=[
        ek_kalem(name="Süpürgelik", amount=3_000, quantity=20, unit="m", scope_key="supurgelik"),
    ])
    s = ek_isi_degerlendir(anlasma(), 2_000, o, "Süpürgelik 3.000 TL", False)
    assert s.items[0].status == "hayir"
    assert s.request_total == 3_000
    assert s.new_total == 15_000 + 2_000 + 3_000
    assert s.reply.startswith("Merhaba Ali,")


def test_mesajda_gecmeyen_tutar_kullanilmaz():
    o = EkIsOkuma(is_extra_request=True, contractor=None, total=None, vat="belirtilmemis", items=[
        ek_kalem(name="Süpürgelik", amount=9_999, scope_key="supurgelik"),
    ])
    s = ek_isi_degerlendir(anlasma(), 0, o, "Süpürgelik de yapalım", False)
    assert s.items[0].amount is None
    assert s.new_total is None
    assert any("Tutarı yazılmayan kalem" in u for u in s.warnings)


def test_dosyadan_okunan_tutar_kabul_edilir():
    o = EkIsOkuma(is_extra_request=True, contractor=None, total=None, vat="belirtilmemis", items=[
        ek_kalem(name="Süpürgelik", amount=3_000, scope_key="supurgelik"),
    ])
    s = ek_isi_degerlendir(anlasma(), 0, o, "", True)
    assert s.items[0].amount == 3_000


def test_karsiligi_olmayan_kalem_model_evet_dese_de_belirsiz():
    o = EkIsOkuma(is_extra_request=True, contractor=None, total=None, vat="belirtilmemis", items=[
        ek_kalem(name="Boya", amount=2_000, scope_key=None, in_scope="evet"),
    ])
    s = ek_isi_degerlendir(anlasma(), 0, o, "Boya 2000", False)
    assert s.items[0].status == "belirsiz"


# ---------------------------------------------------------------- fiyat havuzu

def havuz_kaydi(birim_fiyat: float, gun_once: int = 10, **alanlar) -> dict:
    temel = dict(
        paket="ekonomik", miktar=10.0, fiyat_temeli="malzeme_dahil", toplam=int(birim_fiyat * 10), kdv="haric",
        ekler=[], tarih=date.today() - timedelta(days=gun_once), kaynak="anlasma_ozeti", karar=None,
    )
    return temel | alanlar


def test_uc_degerler_atilir():
    fiyatlar = [(v, "anlasma_ozeti") for v in (600, 620, 640, 660, 680, 5_000)]
    assert 5_000 not in [f for f, _ in uc_degerleri_at(fiyatlar)]


def test_dortten_az_kayitta_uc_deger_atilmaz():
    fiyatlar = [(600, "a"), (620, "a"), (5_000, "a")]
    assert uc_degerleri_at(fiyatlar) == fiyatlar


def test_bes_kayittan_az_ortanca_gosterilmez():
    kayitlar = [havuz_kaydi(v) for v in (600, 620, 640, 660)]
    o = havuz_ozeti("laminat_parke", "ekonomik", "malzeme_dahil", 20, kayitlar, ornek=False)
    assert o.shown is False and o.median_unit is None


def test_havuz_ortancasi():
    kayitlar = [havuz_kaydi(v) for v in (600, 620, 640, 660, 680)]
    o = havuz_ozeti("laminat_parke", "ekonomik", "malzeme_dahil", 20, kayitlar, ornek=False)
    assert o.shown is True
    assert o.median_unit == 640
    assert o.median_total == 12_800
    assert o.window_days == HAVUZ["taze_gun"]


def test_normal_olmayan_teklif_ve_eski_kayit_ortancaya_girmez():
    kayitlar = [havuz_kaydi(v) for v in (600, 620, 640, 660)] + [
        havuz_kaydi(700, kaynak="teklif", karar="pahali"),
        havuz_kaydi(700, gun_once=400),
    ]
    o = havuz_ozeti("laminat_parke", "ekonomik", "malzeme_dahil", 20, kayitlar, ornek=False)
    assert o.shown is False


def test_90_gunde_yetmezse_12_aya_bakilir():
    kayitlar = [havuz_kaydi(v, gun_once=200) for v in (600, 620, 640, 660, 680)]
    o = havuz_ozeti("laminat_parke", "ekonomik", "malzeme_dahil", None, kayitlar, ornek=False)
    assert o.shown is True and o.window_days == HAVUZ["en_eski_gun"]


def test_havuz_birim_fiyatindan_kdv_ve_ek_kalem_dusulur():
    is_ = IS_FIYATLARI["laminat_parke"]
    # 10 m², KDV dahil 9.000 = 7.500 hariç, söküm tahmini ortası 10 × 75 = 750, birim fiyat (7.500 − 750) / 10
    kayit = havuz_kaydi(0, toplam=9_000, kdv="dahil", ekler=["eski_zemin_sokumu"])
    assert havuz_birim_fiyati(is_, kayit) == pytest.approx(675)


def test_teklif_kaynakli_havuz_kaydinda_karar_zorunlu():
    with pytest.raises(ValueError):
        HavuzKaydi(
            is_turu="laminat_parke", paket="ekonomik", miktar=10, fiyat_temeli="malzeme_dahil", toplam=7_000,
            kdv="haric", ilce="Kadıköy", tarih=date.today(), kaynak="teklif",
        )
