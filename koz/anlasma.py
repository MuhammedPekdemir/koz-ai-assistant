"""Anlaşma özeti ve kayıtlı anlaşmalar: POST /anlasma-ozeti, /anlasmalar."""

import json
import re
from datetime import date
from typing import Literal

from fastapi import APIRouter, Form, HTTPException, Header
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .ayarlar import IS_FIYATLARI, PAKET_SIRASI
from .fiyat import (
    BIRIM_YAZISI,
    FIYAT_TEMELLERI,
    KDV_DURUMLARI,
    MAKS_ODEME_METNI,
    PAKET_ADLARI,
    ToplamKontrolu,
    VARSAYILAN_ODEME,
    beklenen_aralik,
    fiyatsiz_konular,
    kapsam_konulari,
    kdv_haric,
    toplam_kontrolu,
)
from .hesap import giris_gerekli
from .metin import (
    MAKS_KAPSAM,
    fiyat_cumlelerini_sil,
    ilk_harf_kucuk,
    kucuk_harf,
    noktali_virgulsuz,
    sayi_yazisi,
    tl_yazisi,
)
from .veritabani import baglan

router = APIRouter()


class AnlasmaOzeti(BaseModel):
    """Ustaya gönderilecek anlaşma özeti. Şablonla, fiyatlar.json'dan ve kullanıcının girdiklerinden üretilir; model yazmaz."""

    title: str
    # Usta adı ya da telefon yazıldıysa "Taraflar" maddesi (metinde 0. madde), yazılmadıysa yok
    parties: str | None
    items: list[str]
    # Ödeme maddesi: teklifte ustanın yazdığı ya da kullanıcının düzenlediği metin, olduğu gibi. Boşsa "Belirtilmedi"
    payment: str
    total_check: ToplamKontrolu | None
    # WhatsApp'a gidecek metin
    text: str


def anlasma_ozeti_hazirla(
    is_turu: str, paket: str, miktar: float | None, ekler: list[str], fiyat_temeli: str,
    baslangic: date | None, bitis: date | None, toplam: int | None,
    kullanici_adi: str = "", usta_adi: str = "", telefon: str = "",
    netlesecek: list[str] | None = None, garanti_yil: float | None = None, kdv: str = "belirtilmemis",
    kapsam: list[str] | None = None, is_adi: str = "", birim: str | None = None, odeme: str = "",
) -> AnlasmaOzeti:
    """Rapordaki (ya da kontrol edilen teklifteki) iş, paket ve ek kalemlerden 10 maddelik özet.
    Boş bırakılan tarih ve toplam "____" olarak kalır. Teklifte yazılmamış konular "netleşecek" maddesine girer.
    Tablo dışı işte (diger) paket yok: kapsam kalemleri rapordan gelir, toplam kontrolü yapılmaz.
    Ödeme maddesine ustanın teklifteki şartı ya da kullanıcının yazdığı metin olduğu gibi girer, boşsa "Belirtilmedi"."""
    fiyatli = is_turu in IS_FIYATLARI
    if fiyatli:
        is_ = IS_FIYATLARI[is_turu]
        konular = kapsam_konulari(is_)
        ad, birim_yazisi = is_["ad"], BIRIM_YAZISI[is_["birim"]]
    else:
        konular = fiyatsiz_konular(kapsam or [])
        ad, birim_yazisi = is_adi or "Tadilat işi", BIRIM_YAZISI.get(birim or "")
    secili = [k for k in dict.fromkeys(ekler) if k in konular]
    belirsiz = [k for k in dict.fromkeys(netlesecek or []) if k in konular and k not in secili]
    # Fiyatlı işte dahil olmayan ek kalemler, tablo dışı işte teklifte hariç yazılmış kapsam kalemleri
    haric_adlari = {k: e["ad"] for k, e in is_["ek_kalemler"].items()} if fiyatli else konular
    haric = [kucuk_harf(a) for k, a in haric_adlari.items() if k not in secili and k not in belirsiz and not (k == "montaj" and fiyat_temeli == "sadece_iscilik")]
    bos = "____"

    # Tablo KDV hariç: KDV dahil toplam KDV hariç karşılığıyla kıyaslanır. Tablo dışı işte kıyas yok
    kontrol = (
        toplam_kontrolu(toplam and kdv_haric(toplam, kdv), beklenen_aralik(is_, paket, miktar, fiyat_temeli, secili))
        if fiyatli else None
    )
    odeme = odeme or VARSAYILAN_ODEME

    # İç kapıda tablo fiyatı kapının kendisidir: montaj dahil değilse "işçilik dahil" yazılmaz
    iscilik = fiyat_temeli == "sadece_iscilik"
    montaj_ayri = fiyatli and "montaj" in is_["ek_kalemler"] and "montaj" not in secili and not iscilik
    dahil = ([] if montaj_ayri else ["işçilik"]) + (["malzeme"] if fiyat_temeli != "sadece_iscilik" else []) + [kucuk_harf(konular[k]) for k in secili]
    malzeme = (
        f"Paket: {PAKET_ADLARI[paket]}, {', '.join(ilk_harf_kucuk(m) for m in is_['paketler'][paket]['malzeme'])}. "
        "Marka ve model yazılı belirtilecek."
        if fiyatli else "Malzeme: marka ve model yazılı belirtilecek."
    )
    if iscilik:
        malzeme += " Malzemeyi ev sahibi alacak."
    maddeler = [
        f"İş: {ad}, " + (f"{sayi_yazisi(miktar)} {birim_yazisi}." if miktar and birim_yazisi else "miktar keşifte belirlenecek."),
        malzeme,
        "Fiyata dahil: " + ", ".join(dahil) + ".",
    ]
    if haric:
        maddeler.append("Fiyata dahil değil, gerekirse ayrıca yazılı fiyat verilecek: " + ", ".join(haric) + ".")
    if belirsiz:
        maddeler.append("Teklifte yazılmayan, anlaşmadan önce yazılı netleşecek: " + ", ".join(kucuk_harf(konular[k]) for k in belirsiz) + ".")
    maddeler += [
        f"Başlangıç: {baslangic.strftime('%d.%m.%Y') if baslangic else bos}, bitiş: {bitis.strftime('%d.%m.%Y') if bitis else bos}.",
        f"Anlaşılan toplam: {tl_yazisi(toplam) if toplam else bos}"
        + (f" (KDV {'dahil' if kdv == 'dahil' else 'hariç'})." if toplam and kdv in ("dahil", "haric") else "."),
        # Kullanıcının yazdığı şart olduğu gibi girer, sadece sonunda nokta yoksa eklenir
        f"Ödeme: {odeme if odeme.endswith(('.', '!', '?')) else odeme + '.'}",
        "Ek iş ve malzeme değişikliği sadece yazılı onayla yapılır.",
        # Teklifte 1 yıldan uzun garanti yazıyorsa o süre yazılır
        f"İşçilik garantisi {sayi_yazisi(garanti_yil)} yıl, yazılı olarak verilir." if garanti_yil and garanti_yil > 1
        else "İşçilik garantisi en az 1 yıl, yazılı olarak verilir.",
        "Malzeme ve işçilik için fiş ya da fatura verilir.",
    ]
    karsi_taraf = ", ".join(x for x in (usta_adi, telefon) if x)
    taraflar = None
    if karsi_taraf:
        taraflar = f"Taraflar: {kullanici_adi} – {karsi_taraf}" if kullanici_adi else f"Taraflar: {karsi_taraf}"
    baslik = f"Anlaşma özeti: {ad}"
    satirlar = ([f"0. {taraflar}"] if taraflar else []) + [f"{i}. {m}" for i, m in enumerate(maddeler, 1)]
    return AnlasmaOzeti(
        title=baslik,
        parties=taraflar,
        items=maddeler,
        payment=odeme,
        total_check=kontrol,
        text=baslik + "\n\n" + "\n".join(satirlar),
    )


def tarih_oku(metin: str, ad: str) -> date | None:
    if not metin:
        return None
    try:
        return date.fromisoformat(metin)
    except ValueError:
        raise HTTPException(400, f"{ad} tarihi geçersiz.")


class AnlasmaGirdisi(BaseModel):
    """Anlaşma özetinin alanları. /anlasma-ozeti formdan, kayıtlı anlaşma ve ek iş kontrolü JSON olarak aynı alanları kullanır."""

    model_config = ConfigDict(extra="ignore")

    is_turu: str
    paket: str = ""
    miktar: float | None = None
    ekler: list[str] = Field(default=[], max_length=30)
    fiyat_temeli: str = "malzeme_dahil"
    baslangic: str = ""
    bitis: str = ""
    toplam: str = ""
    kullanici_adi: str = ""
    usta_adi: str = ""
    telefon: str = ""
    netlesecek: list[str] = Field(default=[], max_length=30)
    garanti_yil: float | None = None
    kdv: str = "belirtilmemis"
    kapsam: list[str] = Field(default=[], max_length=MAKS_KAPSAM)
    is_adi: str = ""
    birim: str = ""
    # Ödeme şartı: teklif kontrolünden ustanın yazdığı şart gelir, kullanıcı serbest metin olarak değiştirebilir
    odeme: str = ""


def anlasma_girdisini_temizle(g: AnlasmaGirdisi) -> AnlasmaGirdisi:
    """Geçersiz iş, paket, tarih ve tutar 400 döner. Diğer alanlar sınırlanır, temizlenmiş kopya döner."""
    g = g.model_copy(deep=True)
    if g.is_turu == "diger":
        g.paket = ""
        g.is_adi = (fiyat_cumlelerini_sil(noktali_virgulsuz(" ".join(g.is_adi.split()))) or "")[:40]
        g.birim = g.birim if g.birim in BIRIM_YAZISI else ""
    elif g.is_turu not in IS_FIYATLARI:
        raise HTTPException(400, "Bu iş için anlaşma özeti hazırlanamıyor.")
    elif g.paket not in PAKET_SIRASI:
        raise HTTPException(400, "Paket geçersiz.")
    bas, bit = tarih_oku(g.baslangic, "Başlangıç"), tarih_oku(g.bitis, "Bitiş")
    if bas and bit and bit < bas:
        raise HTTPException(400, "Bitiş tarihi başlangıçtan önce olamaz.")
    # Arayüz toplamı düz rakam olarak gönderir (ekrandaki binlik ayraç gönderilmez)
    g.toplam = g.toplam.strip()
    if g.toplam and not g.toplam.isdigit():
        raise HTTPException(400, "Toplam tutar sadece rakam olmalı.")
    if g.toplam and not 0 < int(g.toplam) <= 100_000_000:
        raise HTTPException(400, "Toplam tutar geçersiz.")
    if g.miktar is not None and g.miktar <= 0:
        g.miktar = None
    if g.fiyat_temeli not in FIYAT_TEMELLERI:
        g.fiyat_temeli = "malzeme_dahil"
    # Taraflar maddesi: isteğe bağlı alanlar, telefonda sadece rakam, boşluk, +, -, parantez kalır
    g.usta_adi = " ".join(g.usta_adi.split())[:80]
    g.telefon = " ".join(re.sub(r"[^\d\s()+-]", "", g.telefon).split())[:20]
    g.kullanici_adi = " ".join(g.kullanici_adi.split())[:80]
    if g.garanti_yil is not None and not 0 < g.garanti_yil <= 30:
        g.garanti_yil = None
    if g.kdv not in KDV_DURUMLARI:
        g.kdv = "belirtilmemis"
    # Ödeme şartı kullanıcının yazdığı gibi kalır: sadece baştaki ve sondaki boşluk alınır, noktalı virgül virgül olur
    g.odeme = (noktali_virgulsuz(g.odeme.strip()) or "")[:MAKS_ODEME_METNI]
    return g


def girdiden_ozet(g: AnlasmaGirdisi) -> AnlasmaOzeti:
    """Temizlenmiş girdiden anlaşma özeti."""
    return anlasma_ozeti_hazirla(
        g.is_turu, g.paket, g.miktar, g.ekler, g.fiyat_temeli,
        tarih_oku(g.baslangic, "Başlangıç"), tarih_oku(g.bitis, "Bitiş"), int(g.toplam) if g.toplam else None,
        kullanici_adi=g.kullanici_adi, usta_adi=g.usta_adi, telefon=g.telefon,
        netlesecek=g.netlesecek, garanti_yil=g.garanti_yil, kdv=g.kdv,
        kapsam=g.kapsam, is_adi=g.is_adi, birim=g.birim or None, odeme=g.odeme,
    )


@router.post("/anlasma-ozeti", response_model=AnlasmaOzeti)
def anlasma_ozeti(
    is_turu: str = Form(...),
    paket: str = Form(""),
    miktar: float | None = Form(None),
    ekler: list[str] = Form([]),
    fiyat_temeli: str = Form("malzeme_dahil"),
    baslangic: str = Form(""),
    bitis: str = Form(""),
    toplam: str = Form(""),
    kullanici_adi: str = Form(""),
    usta_adi: str = Form(""),
    telefon: str = Form(""),
    netlesecek: list[str] = Form([]),
    garanti_yil: float | None = Form(None),
    kdv: str = Form("belirtilmemis"),
    kapsam: list[str] = Form([]),
    is_adi: str = Form(""),
    birim: str = Form(""),
    odeme: str = Form(""),
) -> AnlasmaOzeti:
    """Rapordan ya da kontrol edilen tekliften anlaşma özeti. Model çağrılmaz; kullanıcı ekranda alanları değiştirdikçe tekrar istenir.
    Teklif kontrolünden gelince ekler teklifte dahil olanlar, netlesecek teklifte yazılmamış olanlardır.
    Tablo dışı işte (diger) paket gönderilmez: kapsam raporun kapsam kalemleri, is_adi raporun iş adı, birim raporun miktar birimidir."""
    try:
        g = AnlasmaGirdisi(
            is_turu=is_turu, paket=paket, miktar=miktar, ekler=ekler, fiyat_temeli=fiyat_temeli,
            baslangic=baslangic, bitis=bitis, toplam=toplam, kullanici_adi=kullanici_adi, usta_adi=usta_adi,
            telefon=telefon, netlesecek=netlesecek, garanti_yil=garanti_yil, kdv=kdv, kapsam=kapsam,
            is_adi=is_adi, birim=birim, odeme=odeme,
        )
    except ValidationError:
        raise HTTPException(400, "Anlaşma bilgileri geçersiz.")
    return girdiden_ozet(anlasma_girdisini_temizle(g))


# ---------------------------------------------------------------- Kayıtlı anlaşmalar (Anlasmalar)
# Giriş yapan kullanıcının anlaşması veritabanında, girişsiz kullanıcınınki tarayıcıda (kozAnlasmalar) tutulur.
# Ek iş kontrolü ikisinde de aynı çalışır: istemci anlaşmanın girdisini ve önceki ek işlerin toplamını gönderir.

class EkIsKaydi(BaseModel):
    """Kullanıcının kabul edip anlaşmaya eklediği ek iş."""

    model_config = ConfigDict(extra="forbid")

    ad: str = Field(min_length=1, max_length=120)
    tutar: int = Field(gt=0, le=100_000_000)
    tarih: date


class TeslimDurumu(BaseModel):
    """İş bitince yapılan kontrolün son hali. Maddeler anahtarla tutulur, işaretlenmeyen madde iki listede de yoktur."""

    model_config = ConfigDict(extra="forbid")

    tamam: list[str] = Field(default=[], max_length=80)
    eksik: list[str] = Field(default=[], max_length=80)
    aciklama: str = Field(default="", max_length=500)


class KayitliAnlasma(BaseModel):
    id: int
    zaman: str
    baslik: str
    toplam: int | None
    girdi: AnlasmaGirdisi
    ek_isler: list[EkIsKaydi]
    # Teslim kontrolü hiç yapılmadıysa boş
    teslim: TeslimDurumu | None = None


MAKS_EK_IS = 30
ANLASMA_ALANLARI = "Id, OlusturmaZamani, Baslik, Toplam, Girdi, EkIsler, Teslim"


def anlasma_satiri(r) -> KayitliAnlasma:
    return KayitliAnlasma(
        id=r.Id, zaman=r.OlusturmaZamani.isoformat(), baslik=r.Baslik, toplam=r.Toplam,
        girdi=AnlasmaGirdisi.model_validate_json(r.Girdi), ek_isler=json.loads(r.EkIsler),
        teslim=TeslimDurumu.model_validate_json(r.Teslim) if r.Teslim else None,
    )


# ---------------------------------------------------------------- Teslim kontrolü
# İş bitince, son ödemeden önce. Maddeler teslim listesinden, anlaşmada dahil olanlardan ve kabul edilen ek işlerden gelir

class TeslimMaddesi(BaseModel):
    key: str
    group: Literal["is", "anlasma", "belge"]
    text: str


class TeslimIstegi(BaseModel):
    model_config = ConfigDict(extra="forbid")

    girdi: AnlasmaGirdisi
    ek_isler: list[EkIsKaydi] = Field(default=[], max_length=MAKS_EK_IS)
    teslim: TeslimDurumu = TeslimDurumu()


class TeslimSonucu(BaseModel):
    items: list[TeslimMaddesi]
    # eksik: en az bir eksik var. bekliyor: bakılmamış madde var. hazir: hepsi tamam
    level: Literal["eksik", "bekliyor", "hazir"]
    text: str
    # Anlaşma toplamı ve kabul edilen ek işler. Anlaşmada toplam yazılmadıysa boş
    total: int | None
    payment: str
    # Eksik varsa ustaya gönderilecek mesaj
    message: str | None


def teslim_maddeleri(g: AnlasmaGirdisi, ek_isler: list[EkIsKaydi]) -> list[TeslimMaddesi]:
    if g.is_turu in IS_FIYATLARI:
        is_ = IS_FIYATLARI[g.is_turu]
        isler, konular = is_["teslim_listesi"], kapsam_konulari(is_)
    else:
        isler, konular = [], fiyatsiz_konular(g.kapsam)
    maddeler = [TeslimMaddesi(key=f"is{i}", group="is", text=m) for i, m in enumerate(isler, 1)]
    maddeler += [
        TeslimMaddesi(key=f"dahil_{k}", group="anlasma", text=f"{konular[k]} yapılmış olsun.")
        for k in dict.fromkeys(g.ekler) if k in konular
    ]
    maddeler += [
        TeslimMaddesi(key=f"ek{i}", group="anlasma", text=f"Ek iş: {e.ad} ({tl_yazisi(e.tutar)}) yapılmış olsun.")
        for i, e in enumerate(ek_isler, 1)
    ]
    maddeler.append(TeslimMaddesi(key="temizlik", group="anlasma", text="Moloz ve atıklar götürülmüş, alan temiz bırakılmış olsun."))
    # Garanti maddesi bazı işlerin kendi listesinde var
    if not any("garanti" in kucuk_harf(m) for m in isler):
        maddeler.append(TeslimMaddesi(key="garanti", group="belge", text="İşçilik garantisini yazılı al."))
    maddeler.append(TeslimMaddesi(key="fatura", group="belge", text="Malzeme ve işçilik için fiş ya da faturayı al."))
    return maddeler


def teslimi_degerlendir(g: AnlasmaGirdisi, ek_isler: list[EkIsKaydi], d: TeslimDurumu) -> TeslimSonucu:
    maddeler = teslim_maddeleri(g, ek_isler)
    eksikler = [m for m in maddeler if m.key in d.eksik]
    bakilmayan = [m for m in maddeler if m.key not in d.eksik and m.key not in d.tamam]
    toplam = int(g.toplam) + sum(e.tutar for e in ek_isler) if g.toplam else None
    mesaj = None
    if eksikler:
        duzey, yazi = "eksik", f"{len(eksikler)} eksik var. Eksikler tamamlanmadan son ödemeyi yapma, ustaya yazılı ilet."
        satirlar = [f"Merhaba {g.usta_adi}," if g.usta_adi else "Merhaba,", "İşi kontrol ettim, şu maddelerde eksik var:"]
        satirlar += [f"- {m.text}" for m in eksikler]
        aciklama = noktali_virgulsuz(" ".join(d.aciklama.split()))
        if aciklama:
            satirlar.append(f"Not: {aciklama}")
        satirlar.append("Bunlar tamamlanınca son ödemeyi yapacağım. Ne zaman gelebilirsin?")
        mesaj = "\n".join(satirlar)
    elif bakilmayan:
        duzey, yazi = "bekliyor", f"{len(bakilmayan)} maddeye daha bakmadın. Hepsine bakmadan son ödemeyi yapma."
    else:
        duzey, yazi = "hazir", "Bütün maddeler tamam. Son ödemeyi yapabilirsin, ödemeyi de yazılı belgele."
    return TeslimSonucu(
        items=maddeler, level=duzey, text=yazi, total=toplam, payment=g.odeme or VARSAYILAN_ODEME, message=mesaj,
    )


@router.post("/teslim-kontrol", response_model=TeslimSonucu)
def teslim_kontrol(istek: TeslimIstegi) -> TeslimSonucu:
    """Teslim maddeleri, sonuç ve eksikler için ustaya mesaj. Model çağrılmaz, girişsiz de çalışır."""
    return teslimi_degerlendir(anlasma_girdisini_temizle(istek.girdi), istek.ek_isler, istek.teslim)


@router.get("/anlasmalar", response_model=list[KayitliAnlasma])
def anlasmalar(authorization: str | None = Header(None)) -> list[KayitliAnlasma]:
    kullanici_id = giris_gerekli(authorization)
    with baglan() as baglanti:
        satirlar = baglanti.execute(
            f"SELECT {ANLASMA_ALANLARI} FROM Anlasmalar"
            " WHERE KullaniciId = ? ORDER BY Id DESC",
            kullanici_id,
        ).fetchall()
    return [anlasma_satiri(r) for r in satirlar]


@router.post("/anlasmalar", response_model=KayitliAnlasma)
def anlasma_kaydet(girdi: AnlasmaGirdisi, authorization: str | None = Header(None)) -> KayitliAnlasma:
    """Anlaşma özetindeki alanları kaydeder. Başlık ve toplam özetten gelir."""
    kullanici_id = giris_gerekli(authorization)
    g = anlasma_girdisini_temizle(girdi)
    ozet = girdiden_ozet(g)
    with baglan() as baglanti:
        satir = baglanti.execute(
            "INSERT INTO Anlasmalar (KullaniciId, IsTuru, Baslik, Toplam, Girdi)"
            " OUTPUT INSERTED.Id, INSERTED.OlusturmaZamani, INSERTED.Baslik, INSERTED.Toplam, INSERTED.Girdi,"
            " INSERTED.EkIsler, INSERTED.Teslim"
            " VALUES (?, ?, ?, ?, ?)",
            kullanici_id, g.is_turu, ozet.title, int(g.toplam) if g.toplam else None, g.model_dump_json(),
        ).fetchone()
    return anlasma_satiri(satir)


@router.post("/anlasmalar/{anlasma_id}/ek-isler", response_model=KayitliAnlasma)
def ek_isleri_ekle(anlasma_id: int, ekler: list[EkIsKaydi], authorization: str | None = Header(None)) -> KayitliAnlasma:
    """Kabul edilen ek işleri anlaşmaya ekler. Güncel toplam = anlaşma toplamı + ek işler."""
    kullanici_id = giris_gerekli(authorization)
    if not ekler:
        raise HTTPException(400, "Eklenecek ek iş yok.")
    with baglan() as baglanti:
        satir = baglanti.execute(
            f"SELECT {ANLASMA_ALANLARI} FROM Anlasmalar WHERE Id = ? AND KullaniciId = ?",
            anlasma_id, kullanici_id,
        ).fetchone()
        if satir is None:
            raise HTTPException(404, "Anlaşma bulunamadı.")
        kayit = anlasma_satiri(satir)
        hepsi = kayit.ek_isler + [EkIsKaydi(ad=noktali_virgulsuz(e.ad) or "Ek iş", tutar=e.tutar, tarih=e.tarih) for e in ekler]
        if len(hepsi) > MAKS_EK_IS:
            raise HTTPException(400, "Bir anlaşmaya en fazla 30 ek iş eklenebilir.")
        metin = json.dumps([e.model_dump(mode="json") for e in hepsi], ensure_ascii=False)
        baglanti.execute("UPDATE Anlasmalar SET EkIsler = ? WHERE Id = ?", metin, anlasma_id)
    kayit.ek_isler = hepsi
    return kayit


@router.put("/anlasmalar/{anlasma_id}/teslim")
def teslimi_kaydet(anlasma_id: int, teslim: TeslimDurumu, authorization: str | None = Header(None)) -> dict:
    """Teslim kontrolünün son halini saklar. Her işarette yeniden yazılır."""
    kullanici_id = giris_gerekli(authorization)
    with baglan() as baglanti:
        degisen = baglanti.execute(
            "UPDATE Anlasmalar SET Teslim = ? WHERE Id = ? AND KullaniciId = ?",
            teslim.model_dump_json(), anlasma_id, kullanici_id,
        ).rowcount
    if not degisen:
        raise HTTPException(404, "Anlaşma bulunamadı.")
    return {"tamam": True}


@router.delete("/anlasmalar/{anlasma_id}")
def anlasma_sil(anlasma_id: int, authorization: str | None = Header(None)) -> dict:
    kullanici_id = giris_gerekli(authorization)
    with baglan() as baglanti:
        silinen = baglanti.execute("DELETE FROM Anlasmalar WHERE Id = ? AND KullaniciId = ?", anlasma_id, kullanici_id).rowcount
    if not silinen:
        raise HTTPException(404, "Anlaşma bulunamadı.")
    return {"silindi": True}
