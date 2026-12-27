import { useEffect, useRef, useState } from "react";
import { git, useOturum } from "../App.jsx";
import { istek } from "../api.js";
import { ARIZA_ACIK } from "../ayarlar.js";
import { taslagiSil } from "../dogrudanTeklif.js";
import { arizaSatiri, isSatiri } from "../gecmis.js";
import { isleriSil } from "../isler.js";
import Sayfa from "../bilesenler/Sayfa.jsx";
import { EV_SORULARI, SEVIYELER, profilAnahtari, profiliOku } from "../profil.js";

// Kayıtlı raporların kartı. onSil verilirse satırda "Sil" çıkar, silmeden önce onay sorulur
function Raporlar({ baslik, bos, raporlar, hata, onSil }) {
  const [hepsi, setHepsi] = useState(false);
  const [silinecek, setSilinecek] = useState(null);

  let icerik;
  if (hata) icerik = <p className="hata">{hata}</p>;
  else if (!raporlar) icerik = <p className="aciklama">Yükleniyor...</p>;
  else if (raporlar.length === 0) icerik = <p className="aciklama">{bos}</p>;
  else {
    icerik = (
      <ul className="satirlar">
        {(hepsi ? raporlar : raporlar.slice(0, 3)).map((r) => (
          <li key={r.anahtar}>
            <div className="satir-kap">
              <button type="button" className="satir" onClick={() => git(r.yol)}>
                <strong>{r.baslik}</strong>
                <span>{r.not}</span>
              </button>
              {onSil && (
                <button type="button" className="metin-dugme kirmizi" aria-label={`${r.baslik} raporunu sil`} onClick={() => setSilinecek(r.id)}>
                  Sil
                </button>
              )}
            </div>
            {onSil && silinecek === r.id && (
              <div className="gonder-onay" role="alert">
                <p>Bu rapor ve teklifleri silinsin mi? Geri alınamaz.</p>
                <div className="dugmeler">
                  <button type="button" className="dugme-dolu" onClick={() => { setSilinecek(null); onSil(r.id); }}>Evet, sil</button>
                  <button type="button" className="metin-dugme" onClick={() => setSilinecek(null)}>Vazgeç</button>
                </div>
              </div>
            )}
          </li>
        ))}
      </ul>
    );
  }

  return (
    <section className="kart">
      <h2 className="bolum-baslik">{baslik}</h2>
      {icerik}
      {raporlar?.length > 3 && (
        <button type="button" className="metin-dugme" onClick={() => setHepsi(!hepsi)}>
          {hepsi ? "Daha az göster" : `Tümünü gör (${raporlar.length})`}
        </button>
      )}
    </section>
  );
}

// Bilgilerin kartındaki alanlar: [profildeki ad, etiket, input türü, otomatik doldurma]
const BILGILER = [
  ["ad", "Ad", "text", "name"],
  ["eposta", "E-posta", "email", "email"],
  ["yas", "Yaş", "number", "off"],
  ["sehir", "Şehir", "text", "address-level2"],
];

// Tek bir bilgi satırı: "Düzenle"ye basınca satır yerinde forma dönüşür
function BilgiSatiri({ alan, etiket, tur, otomatik, profil, kaydet }) {
  const deger = profil?.[alan];
  const [acik, setAcik] = useState(false);
  const [yeni, setYeni] = useState("");
  const [hata, setHata] = useState("");
  const [bekliyor, setBekliyor] = useState(false);

  const ac = () => {
    setYeni(deger ?? "");
    setHata("");
    setAcik(true);
  };

  const gonder = async (e) => {
    e.preventDefault();
    setBekliyor(true);
    setHata("");
    try {
      await kaydet(alan, yeni);
      setAcik(false);
    } catch (e) {
      setHata(e.message);
    } finally {
      setBekliyor(false);
    }
  };

  if (!acik) {
    return (
      <li className="satir-kap">
        <span className="satir">
          <span>{etiket}</span>
          {deger != null && deger !== "" ? <strong>{deger}</strong> : <span>İsteğe bağlı</span>}
        </span>
        <button type="button" className="metin-dugme" onClick={ac} disabled={!profil}>
          {deger != null && deger !== "" ? "Düzenle" : "Ekle"}
        </button>
      </li>
    );
  }

  const zorunlu = alan === "ad" || alan === "eposta";
  return (
    <li>
      <form className="belge-formu bilgi-duzenle" onSubmit={gonder}>
        <div className="alan">
          <label htmlFor={`bilgi-${alan}`}>{etiket}</label>
          <input
            id={`bilgi-${alan}`}
            type={tur}
            value={yeni}
            onChange={(e) => setYeni(e.target.value)}
            onKeyDown={(e) => e.key === "Escape" && setAcik(false)}
            required={zorunlu}
            min={tur === "number" ? 13 : undefined}
            max={tur === "number" ? 120 : undefined}
            maxLength={tur === "number" ? undefined : 100}
            autoComplete={otomatik}
            autoFocus
          />
        </div>
        {hata && <p className="hata" role="alert">{hata}</p>}
        <div className="dugmeler">
          <button type="submit" className="dugme-dolu" disabled={bekliyor}>{bekliyor ? "Kaydediliyor..." : "Kaydet"}</button>
          {!zorunlu && deger != null && deger !== "" && (
            <button type="button" className="metin-dugme kirmizi" disabled={bekliyor} onClick={() => setYeni("")}>Temizle</button>
          )}
          <button type="button" className="metin-dugme" onClick={() => setAcik(false)}>Vazgeç</button>
        </div>
      </form>
    </li>
  );
}

function SifreFormu({ kapat }) {
  const [eski, setEski] = useState("");
  const [yeni, setYeni] = useState("");
  const [yeni2, setYeni2] = useState("");
  const [not, setNot] = useState(null);
  const [bekliyor, setBekliyor] = useState(false);

  const gonder = async (e) => {
    e.preventDefault();
    if (yeni !== yeni2) {
      setNot({ hata: true, metin: "Yeni şifreler aynı değil." });
      return;
    }
    setBekliyor(true);
    try {
      await istek("/profil/sifre", { method: "POST", form: { eski, yeni } });
      setEski("");
      setYeni("");
      setYeni2("");
      setNot({ hata: false, metin: "Şifren değişti." });
    } catch (e) {
      setNot({ hata: true, metin: e.message });
    } finally {
      setBekliyor(false);
    }
  };

  return (
    <form className="belge-formu sifre-formu" onSubmit={gonder}>
      <h3>Şifreyi değiştir</h3>
      <div className="alanlar">
        <div className="alan">
          <label htmlFor="eski-sifre">Şu anki şifren</label>
          <input id="eski-sifre" type="password" value={eski} onChange={(e) => setEski(e.target.value)} required autoComplete="current-password" />
        </div>
        <div className="alan">
          <label htmlFor="yeni-sifre">Yeni şifre</label>
          <input id="yeni-sifre" type="password" value={yeni} onChange={(e) => setYeni(e.target.value)} required minLength={8} autoComplete="new-password" />
        </div>
        <div className="alan">
          <label htmlFor="yeni-sifre2">Yeni şifre (tekrar)</label>
          <input id="yeni-sifre2" type="password" value={yeni2} onChange={(e) => setYeni2(e.target.value)} required minLength={8} autoComplete="new-password" />
        </div>
      </div>
      {not && <p className={not.hata ? "hata" : "aciklama"} role="alert">{not.metin}</p>}
      <div className="dugmeler">
        <button type="submit" className="dugme-dolu" disabled={bekliyor}>{bekliyor ? "Güncelleniyor..." : "Şifreyi güncelle"}</button>
        <button type="button" className="metin-dugme" onClick={kapat}>{not && !not.hata ? "Kapat" : "Vazgeç"}</button>
      </div>
    </form>
  );
}

// Hesap kalıcı silinir: şifre tekrar istenir, neyin silineceği açıkça yazılır
function HesapSil({ kapat, onSilindi }) {
  const [sifre, setSifre] = useState("");
  const [hata, setHata] = useState("");
  const [bekliyor, setBekliyor] = useState(false);

  const gonder = async (e) => {
    e.preventDefault();
    setBekliyor(true);
    setHata("");
    try {
      await istek("/profil/sil", { method: "POST", form: { sifre } });
      onSilindi();
    } catch (e) {
      setHata(e.message);
      setBekliyor(false);
    }
  };

  return (
    <form className="kart belge-formu" onSubmit={gonder}>
      <h2 className="bolum-baslik">Hesabını sil</h2>
      <p className="aciklama">
        Raporların, yeni işlerin, tekliflerin ve anlaşmaların kalıcı olarak silinir, geri alınamaz.
        İsimsiz paylaştığın fiyatlar sana bağlı olmadığı için kalır.
      </p>
      <div className="alan">
        <label htmlFor="sil-sifre">Onaylamak için şifreni yaz</label>
        <input id="sil-sifre" type="password" value={sifre} onChange={(e) => setSifre(e.target.value)} required autoComplete="current-password" autoFocus />
      </div>
      {hata && <p className="hata" role="alert">{hata}</p>}
      <div className="dugmeler">
        <button type="submit" className="dugme-dolu tehlike" disabled={bekliyor}>{bekliyor ? "Siliniyor..." : "Hesabımı kalıcı olarak sil"}</button>
        <button type="button" className="metin-dugme" onClick={kapat}>Vazgeç</button>
      </div>
    </form>
  );
}

export default function Hesabim() {
  const { oturum, setOturum } = useOturum();
  const [profil, setProfil] = useState(null);
  const [raporlar, setRaporlar] = useState(null);
  const [isler, setIsler] = useState(null);
  const [hata, setHata] = useState("");
  const [sifreAcik, setSifreAcik] = useState(false);
  const [yerel, setYerel] = useState(profiliOku);
  const [silAcik, setSilAcik] = useState(false);
  // Çıkışta ve hesap silinince ana sayfaya, oturum kendiliğinden bitince girişe gidilir
  const ayriliyor = useRef(false);

  useEffect(() => {
    if (!oturum) {
      git(ayriliyor.current ? "/" : "/giris");
      return;
    }
    const hataVar = (e) => {
      if (e.durum === 401) setOturum(null);
      else setHata(e.message);
    };
    istek("/profil").then(setProfil).catch(hataVar);
    istek("/gecmis").then((l) => setRaporlar(l.map(arizaSatiri))).catch(hataVar);
    istek("/yeni-isler").then((l) => setIsler(l.map(isSatiri))).catch(hataVar);
  }, [oturum]);

  const yerelDegistir = (yeni) => {
    setYerel(yeni);
    try {
      localStorage.setItem(profilAnahtari(), JSON.stringify(yeni));
    } catch {}
  };

  const evDegistir = (i, secim) => yerelDegistir({ ...yerel, ev: yerel.ev.map((e, j) => (j === i ? secim || null : e)) });

  // Bir alan değişince diğerleri profildeki haliyle birlikte gönderilir
  const bilgiKaydet = async (alan, deger) => {
    const form = {
      ad: profil.ad,
      eposta: profil.eposta,
      yas: profil.yas ?? "",
      sehir: profil.sehir ?? "",
      [alan]: deger,
    };
    try {
      const yeni = await istek("/profil", { method: "POST", form });
      setProfil({ ...profil, ...yeni });
      // E-posta değişince ustalık/ev bilgisi yeni hesabın anahtarına taşınır
      const eskiAnahtar = profilAnahtari();
      setOturum({ ...oturum, ad: yeni.ad, eposta: yeni.eposta });
      try {
        const kayit = localStorage.getItem(eskiAnahtar);
        if (kayit && yeni.eposta !== oturum.eposta) localStorage.setItem(`kozProfil:${yeni.eposta}`, kayit);
      } catch {}
    } catch (e) {
      if (e.durum === 401) setOturum(null);
      throw e;
    }
  };

  const cikis = async () => {
    try {
      await istek("/cikis", { method: "POST" });
    } catch {}
    isleriSil();
    taslagiSil();
    ayriliyor.current = true;
    setOturum(null);
  };

  const isSil = async (id) => {
    try {
      await istek(`/yeni-isler/${id}`, { method: "DELETE" });
      setIsler((l) => l.filter((r) => r.id !== id));
    } catch (e) {
      if (e.durum === 401) setOturum(null);
      else setHata(e.message);
    }
  };

  const hesapSilindi = () => {
    try {
      localStorage.removeItem(profilAnahtari());
    } catch {}
    isleriSil();
    taslagiSil();
    ayriliyor.current = true;
    setOturum(null);
  };

  if (!oturum) return null;
  const ad = profil?.ad ?? oturum.ad;

  return (
    <Sayfa secili="/hesabim">
      <div className="sayfa-bas">
        <h1>Merhaba, {ad}</h1>
      </div>

      <Raporlar
        baslik="İşlerin"
        bos="Sorduğun işler ve eklediğin teklifler burada durur."
        raporlar={isler}
        hata={hata}
        onSil={isSil}
      />

      <section className="kart">
        <h2 className="bolum-baslik">Anlaşmaların</h2>
        <p>Usta ek ücret isterse ya da iş bitince kaydettiğin anlaşmadan kontrol et.</p>
        <a href="#/anlasmalar" className="dugme-cizgili">Anlaşmalarımı aç</a>
      </section>

      <section className="kart">
        <h2 className="bolum-baslik">Evin</h2>
        <p>Rapordaki uyarılar ve anlatım buna göre yazılır. İsteğe bağlı.</p>
        <div className="alanlar ikili">
          {EV_SORULARI.map(([soru, secenekler], i) => (
            <label key={soru} className="alan">
              <span>{soru}</span>
              <select value={yerel.ev[i] ?? ""} onChange={(e) => evDegistir(i, e.target.value)}>
                <option value="">Seçilmedi</option>
                {secenekler.map((s) => <option key={s}>{s}</option>)}
              </select>
            </label>
          ))}
          <label className="alan genis">
            <span>Ev işlerinde elin yatkın mı?</span>
            <select
              value={yerel.seviye ?? ""}
              onChange={(e) => yerelDegistir({ ...yerel, seviye: e.target.value === "" ? null : Number(e.target.value) })}
            >
              <option value="">Seçilmedi</option>
              {SEVIYELER.map(([baslik], i) => <option key={baslik} value={i}>{baslik}</option>)}
            </select>
            {yerel.seviye != null && <small>{SEVIYELER[yerel.seviye][1]}</small>}
          </label>
        </div>
      </section>

      <section className="kart">
        <h2 className="bolum-baslik">Bilgilerin</h2>
        <ul className="satirlar">
          {BILGILER.map(([alan, etiket, tur, otomatik]) => (
            <BilgiSatiri key={alan} alan={alan} etiket={etiket} tur={tur} otomatik={otomatik} profil={profil} kaydet={bilgiKaydet} />
          ))}
        </ul>
        {sifreAcik ? (
          <SifreFormu kapat={() => setSifreAcik(false)} />
        ) : (
          <button type="button" className="metin-dugme" onClick={() => setSifreAcik(true)}>Şifreyi değiştir</button>
        )}
      </section>

      {/* Arıza bölümü kapalıyken eski raporlar okunabilir kalır, hiç raporu olmayana bölüm gösterilmez */}
      {(ARIZA_ACIK || raporlar?.length > 0) && (
        <Raporlar baslik="Arıza raporların" bos="Henüz arıza raporun yok." raporlar={raporlar} hata={hata} />
      )}

      <div className="dugmeler">
        <button type="button" className="dugme-cizgili" onClick={cikis}>Çıkış yap</button>
        <button type="button" className="metin-dugme kirmizi" onClick={() => setSilAcik(true)} disabled={silAcik}>Hesabımı sil</button>
      </div>
      {silAcik && <HesapSil kapat={() => setSilAcik(false)} onSilindi={hesapSilindi} />}
    </Sayfa>
  );
}
