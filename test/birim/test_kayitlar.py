"""Çoklu iş, kayıtlı yeni işler, teslim kontrolü ve hesap silme. Veritabanı ve model sahte."""

import json
from datetime import datetime
from unittest import mock

import pyodbc
import pytest
from fastapi.testclient import TestClient

import main
from koz.anlasma import AnlasmaGirdisi, EkIsKaydi, TeslimDurumu, teslim_maddeleri, teslimi_degerlendir
from koz.ayarlar import IS_FIYATLARI
from koz.hesap import sifre_ozeti
from koz.kayitli_is import paket_toplami
from koz.yeni_is import MAKS_DIGER_IS, YENI_SYSTEM_PROMPT
from test_uclar import rapor_cevabi

istemci = TestClient(main.app)
GIRIS = {"Authorization": "Bearer anahtar"}
TUZ = b"0" * 16


class SahteBaglanti:
    """Çalışan SQL'leri kaydeder. cevaplar: SQL'in içinde geçen parça → satır, satır listesi ya da değişen satır sayısı."""

    def __init__(self, **cevaplar):
        self.sql, self.cevaplar = [], cevaplar

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, *degerler):
        self.sql.append((sql, degerler))
        c = next((v for k, v in self.cevaplar.items() if k in sql), None)
        if isinstance(c, Exception):
            raise c
        imlec = mock.Mock(rowcount=c if isinstance(c, int) else 0)
        imlec.fetchone.return_value = c
        imlec.fetchall.return_value = c if isinstance(c, list) else []
        return imlec

    def calisan(self, parca):
        return [(s, d) for s, d in self.sql if parca in s]


@pytest.fixture
def db(request):
    oturum = mock.Mock(KullaniciId=7)
    b = SahteBaglanti(Oturumlar=oturum, INSERT=[42])
    with mock.patch("koz.veritabani.pyodbc.connect", return_value=b):
        yield b


def rapor_iste(cevap, **kw):
    with mock.patch("koz.yeni_is.claude_cevabi", return_value=cevap):
        return istemci.post("/yeni-islem", data={"aciklama": "Salona 25 m² laminat"}, **kw)


# ---------------------------------------------------------------- çoklu iş

def test_diger_isler_temizlenir_ve_sinirlanir():
    isler = ["Salonu boyatmak istiyorum; 20 m².", "Salonu boyatmak istiyorum; 20 m².", "  "] + [f"İş {i}" for i in range(9)]
    d = rapor_iste(rapor_cevabi(other_jobs=isler)).json()["other_jobs"]
    assert d[0] == "Salonu boyatmak istiyorum, 20 m²."
    assert len(d) == len(set(d)) == MAKS_DIGER_IS


def test_soru_turunda_da_diger_isler_gelir():
    y = rapor_iste(rapor_cevabi(needs_more_info=True, questions=["Kaç kapı var?"], other_jobs=["Salonu boyatmak istiyorum."]))
    assert y.json()["other_jobs"] == ["Salonu boyatmak istiyorum."]


def test_prompt_diger_isleri_anlatir():
    assert "`other_jobs`" in YENI_SYSTEM_PROMPT


# ---------------------------------------------------------------- yeni iş kaydı

def test_girisli_rapor_kaydedilir(db):
    y = rapor_iste(rapor_cevabi(), headers=GIRIS)
    assert y.json()["record_id"] == 42
    [(_, degerler)] = db.calisan("INSERT INTO YeniIsler")
    assert degerler[:5] == (7, "Salona 25 m² laminat", "laminat_parke", IS_FIYATLARI["laminat_parke"]["ad"], "ekonomik")
    assert "record_id" not in json.loads(degerler[5])


def test_akista_da_kaydedilir(db):
    with mock.patch("koz.yeni_is.claude_akisi", return_value=iter([(None, rapor_cevabi())])):
        y = istemci.post("/yeni-islem/akis", data={"aciklama": "25 m² laminat"}, headers=GIRIS)
    assert json.loads(y.text.splitlines()[-1])["rapor"]["record_id"] == 42


def test_girissiz_rapor_veritabanina_gitmez(db):
    assert rapor_iste(rapor_cevabi()).json()["record_id"] is None
    assert db.sql == []


@pytest.mark.parametrize("alanlar", [{"needs_more_info": True, "questions": ["Kaç m²?"]}, {"job_type": "ariza"}, {"job_type": "kapsam_disi"}])
def test_rapor_olmayan_cevap_kaydedilmez(db, alanlar):
    assert rapor_iste(rapor_cevabi(**alanlar), headers=GIRIS).status_code == 200
    assert db.calisan("INSERT") == []


def test_kayit_basarisizsa_rapor_yine_gelir(db):
    db.cevaplar["INSERT"] = pyodbc.Error("tablo yok")
    y = rapor_iste(rapor_cevabi(), headers=GIRIS)
    assert y.status_code == 200 and y.json()["record_id"] is None and y.json()["packages"]


def test_veritabani_kapaliyken_rapor_yine_gelir():
    with mock.patch("koz.veritabani.pyodbc.connect", side_effect=pyodbc.Error("kapalı")):
        assert rapor_iste(rapor_cevabi(), headers=GIRIS).status_code == 200


def test_suresi_dolmus_oturum_modele_gitmeden_401(db):
    db.cevaplar["Oturumlar"] = None
    with mock.patch("koz.yeni_is.claude_akisi") as cagri:
        assert istemci.post("/yeni-islem/akis", data={"aciklama": "laminat"}, headers=GIRIS).status_code == 401
    cagri.assert_not_called()


@pytest.mark.parametrize("yontem, yol", [("get", "/yeni-isler"), ("get", "/yeni-isler/1"), ("put", "/yeni-isler/1"), ("delete", "/yeni-isler/1")])
def test_kayitli_isler_giris_ister(yontem, yol):
    ek = {"json": {}} if yontem == "put" else {}
    assert getattr(istemci, yontem)(yol, **ek).status_code == 401


def test_liste_secili_paketin_fiyatini_gosterir(db):
    rapor = rapor_iste(rapor_cevabi(quantity={"value": 20, "unit": "m2"})).json()
    db.cevaplar["FROM YeniIsler"] = [mock.Mock(
        Id=3, OlusturmaZamani=datetime(2026, 12, 22), Baslik="Laminat parke", Paket="iyi", Rapor=json.dumps(rapor), Teklifler="[{}]",
    )]
    [satir] = istemci.get("/yeni-isler", headers=GIRIS).json()
    iyi = IS_FIYATLARI["laminat_parke"]["paketler"]["iyi"]["satirlar"][0]["malzeme_dahil"]
    assert satir["aralik"] == [x * 20 for x in iyi]
    assert satir["teklif_sayisi"] == 1 and satir["zaman"].endswith("Z")
    assert paket_toplami({"packages": []}, None) is None


def test_baskasinin_kaydi_bulunamaz(db):
    assert istemci.get("/yeni-isler/9", headers=GIRIS).status_code == 404
    assert istemci.put("/yeni-isler/9", json={"paket": "orta", "teklifler": []}, headers=GIRIS).status_code == 404
    assert istemci.delete("/yeni-isler/9", headers=GIRIS).status_code == 404
    # Her sorgu kullanıcıyla sınırlı
    assert all("KullaniciId = ?" in s and d[-1] == 7 for s, d in db.calisan("YeniIsler"))


def test_kontrol_edilen_teklif_oldugu_gibi_saklanir(db):
    from test_uclar import teklif_cevabi, teklif_kontrol
    teklif = teklif_kontrol(teklif_cevabi()).json()
    db.cevaplar["UPDATE YeniIsler"] = 1
    y = istemci.put("/yeni-isler/3", json={"paket": "orta", "teklifler": [teklif]}, headers=GIRIS)
    assert y.status_code == 200
    [(_, degerler)] = db.calisan("UPDATE YeniIsler")
    assert degerler[0] == "orta" and json.loads(degerler[1]) == [teklif]
    assert istemci.put("/yeni-isler/3", json={"teklifler": [teklif] * 4}, headers=GIRIS).status_code == 422


# ---------------------------------------------------------------- teslim kontrolü

PARKE = AnlasmaGirdisi(is_turu="laminat_parke", paket="ekonomik", miktar=25, ekler=["supurgelik"], toplam="17000", usta_adi="Ali", odeme="Kalanı iş bitince")
EK = [EkIsKaydi(ad="Kapı altı kesimi", tutar=1_500, tarih="2026-12-20")]


def test_teslim_maddeleri_anlasmadan_ve_ek_islerden_gelir():
    metin = "\n".join(m.text for m in teslim_maddeleri(PARKE, EK))
    assert IS_FIYATLARI["laminat_parke"]["teslim_listesi"][0] in metin
    assert "Süpürgelik" in metin and "Ek iş: Kapı altı kesimi (1.500 TL)" in metin
    assert "Eski zemin" not in metin


@pytest.mark.parametrize("is_turu", IS_FIYATLARI)
def test_teslim_anahtarlari_tekil_garanti_bir_kez(is_turu):
    maddeler = teslim_maddeleri(AnlasmaGirdisi(is_turu=is_turu, paket="orta", ekler=list(IS_FIYATLARI[is_turu]["ek_kalemler"])), EK)
    assert len({m.key for m in maddeler}) == len(maddeler)
    assert sum("garanti" in m.text.lower() for m in maddeler) == 1


def test_teslim_tablo_disi_iste_kapsamdan_gelir():
    g = AnlasmaGirdisi(is_turu="diger", is_adi="Duşakabin", kapsam=["Eski kabinin sökümü", "Silikon"], ekler=["k2"])
    metin = [m.text for m in teslim_maddeleri(g, [])]
    assert "Silikon yapılmış olsun." in metin and not any("sökümü" in m for m in metin)


def test_teslim_sonucu():
    anahtarlar = [m.key for m in teslim_maddeleri(PARKE, EK)]
    bos = teslimi_degerlendir(PARKE, EK, TeslimDurumu())
    assert (bos.level, bos.total, bos.message) == ("bekliyor", 18_500, None)
    eksik = teslimi_degerlendir(PARKE, EK, TeslimDurumu(tamam=anahtarlar[1:], eksik=anahtarlar[:1], aciklama="Cam önü; köşe"))
    assert eksik.level == "eksik"
    assert eksik.message.startswith("Merhaba Ali,") and "Not: Cam önü, köşe" in eksik.message
    assert teslimi_degerlendir(PARKE, EK, TeslimDurumu(tamam=anahtarlar)).level == "hazir"


def test_teslim_ucu_girissiz_calisir_ve_gecersiz_isi_reddeder():
    assert istemci.post("/teslim-kontrol", json={"girdi": PARKE.model_dump()}).status_code == 200
    assert istemci.post("/teslim-kontrol", json={"girdi": {"is_turu": "uydurma"}}).status_code == 400


def test_teslim_sadece_sahibinin_anlasmasina_yazilir(db):
    assert istemci.put("/anlasmalar/5/teslim", json={"tamam": ["is1"]}, headers=GIRIS).status_code == 404
    db.cevaplar["UPDATE Anlasmalar"] = 1
    assert istemci.put("/anlasmalar/5/teslim", json={"tamam": ["is1"]}, headers=GIRIS).status_code == 200
    assert all(d[-1] == 7 for _, d in db.calisan("UPDATE Anlasmalar"))


# ---------------------------------------------------------------- hesap silme

def test_hesap_yanlis_sifreyle_silinmez(db):
    db.cevaplar["SELECT SifreTuz"] = mock.Mock(SifreTuz=TUZ.hex(), SifreOzeti=sifre_ozeti("dogru-sifre", TUZ))
    assert istemci.post("/profil/sil", data={"sifre": "yanlis"}, headers=GIRIS).status_code == 400
    assert db.calisan("DELETE") == []


def test_hesap_silinince_bagli_kayitlar_da_silinir(db):
    db.cevaplar["SELECT SifreTuz"] = mock.Mock(SifreTuz=TUZ.hex(), SifreOzeti=sifre_ozeti("dogru-sifre", TUZ))
    assert istemci.post("/profil/sil", data={"sifre": "dogru-sifre"}, headers=GIRIS).status_code == 200
    silinen = [s.split("FROM ")[1].split()[0] for s, _ in db.calisan("DELETE")]
    assert silinen == ["Oturumlar", "Anlasmalar", "YeniIsler", "Analizler", "Kullanicilar"]
    assert all(d == (7,) for _, d in db.calisan("DELETE"))
    # Kullanıcıya bağlı yeni bir tablo eklenirse silme listesine de girmeli
    from koz.ayarlar import KOK
    sema = (KOK / "veritabani" / "veritabani.sql").read_text(encoding="utf-8")
    bagli = {t.split("(")[0].strip() for t in sema.split("CREATE TABLE ")[1:] if "REFERENCES Kullanicilar" in t}
    assert bagli == set(silinen) - {"Kullanicilar"}


def test_hesap_silme_giris_ister():
    assert istemci.post("/profil/sil", data={"sifre": "x"}).status_code == 401
