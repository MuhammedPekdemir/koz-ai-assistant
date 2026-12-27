import { useEffect, useState } from "react";
import { anlasmalariOku, anlasmayiSil, ekIsToplami, girisli } from "../anlasmalar.js";
import { istek } from "../api.js";
import { kisaTarih } from "../metinler.js";
import EkIsKontrol from "../bilesenler/EkIsKontrol.jsx";
import TeslimKontrol from "../bilesenler/TeslimKontrol.jsx";
import Sayfa from "../bilesenler/Sayfa.jsx";
import { SiraliListe, tl } from "../bilesenler/RaporParcalari.jsx";

// Kayıtlı anlaşmalar. Her anlaşmadan ek iş kontrolüne ve iş bitince teslim kontrolüne geçilir
export default function Anlasmalar() {
  const [liste, setListe] = useState(null);
  const [hata, setHata] = useState("");
  const [acik, setAcik] = useState(null); // { id, ekran: "ek_is" | "teslim" }
  // Silme geri alınamaz (girişsizde kayıt sadece bu tarayıcıda), önce onay sorulur
  const [silinecek, setSilinecek] = useState(null);

  useEffect(() => {
    anlasmalariOku().then(setListe).catch((e) => setHata(e.message));
  }, []);

  const guncelle = (yeni) => setListe((liste) => liste.map((k) => (k.id === yeni.id ? yeni : k)));
  const sil = async (kayit) => {
    setSilinecek(null);
    try {
      await anlasmayiSil(kayit);
      setListe(liste.filter((k) => k.id !== kayit.id));
    } catch (e) {
      setHata(e.message);
    }
  };

  const ac = (yeni) => {
    setAcik(yeni);
    window.scrollTo(0, 0);
  };
  const secili = liste?.find((k) => k.id === acik?.id);
  if (secili) {
    return (
      <Sayfa secili="/anlasmalar">
        <div className="sayfa-bas yan">
          <h1>{acik.ekran === "teslim" ? "Teslim kontrolü" : "Ek iş kontrolü"}</h1>
          <button type="button" className="metin-dugme" onClick={() => ac(null)}>Listeye dön</button>
          <p>
            {acik.ekran === "teslim"
              ? "Son ödemeden önce işi ustayla birlikte gez, her maddeyi işaretle."
              : "Ustanın ek ücret mesajını anlaşmanla karşılaştırırız."}
          </p>
        </div>
        <AnlasmaKarti kayit={secili} />
        {acik.ekran === "teslim" ? <TeslimKontrol kayit={secili} onGuncel={guncelle} /> : <EkIsKontrol kayit={secili} onGuncel={guncelle} />}
      </Sayfa>
    );
  }

  return (
    <Sayfa secili="/anlasmalar">
      <div className="sayfa-bas">
        <h1>Anlaşmaların</h1>
        <p>
          Usta ek ücret isterse ya da iş bitince buradan kontrol et.
          {!girisli() && " Kayıtlar sadece bu tarayıcıda durur."}
        </p>
      </div>
      {hata && <p className="hata" role="alert">{hata}</p>}
      {!liste && !hata && <p className="aciklama">Yükleniyor...</p>}
      {liste?.length === 0 && (
        <section className="kart">
          <p>Henüz kayıtlı anlaşman yok. Teklifini kontrol edip anlaşma özetini kaydedince burada görünür.</p>
          <a href="#/teklif" className="dugme-dolu">Teklifi kontrol et</a>
        </section>
      )}
      {liste?.map((k) => (
        <AnlasmaKarti key={k.id} kayit={k}>
          <div className="dugmeler">
            <button type="button" className="dugme-cizgili" onClick={() => ac({ id: k.id, ekran: "ek_is" })}>Ek iş geldi</button>
            <button type="button" className="dugme-cizgili" onClick={() => ac({ id: k.id, ekran: "teslim" })}>İş bitti, kontrol et</button>
            <button type="button" className="metin-dugme kirmizi" onClick={() => setSilinecek(k.id)}>Sil</button>
          </div>
          {silinecek === k.id && (
            <div className="gonder-onay" role="alert">
              <p>Bu anlaşma ve eklediğin ek işler silinsin mi? Geri alınamaz.</p>
              <div className="dugmeler">
                <button type="button" className="dugme-dolu" onClick={() => sil(k)}>Evet, sil</button>
                <button type="button" className="metin-dugme" onClick={() => setSilinecek(null)}>Vazgeç</button>
              </div>
            </div>
          )}
        </AnlasmaKarti>
      ))}
    </Sayfa>
  );
}

const KDV_YAZISI = { dahil: "KDV dahil", haric: "KDV hariç" };

// Kaydedilen özetin tamamı, dokununca aynı girdiyle yeniden hazırlanır (model çağrılmaz)
function AnlasmaMetni({ girdi }) {
  const [ozet, setOzet] = useState(null);
  const [hata, setHata] = useState("");
  const ac = (e) => {
    if (!e.currentTarget.open || ozet) return;
    setHata("");
    istek("/anlasma-ozeti", { method: "POST", form: girdi }).then(setOzet).catch((e) => setHata(e.message));
  };
  return (
    <details className="acilir" onToggle={ac}>
      <summary>Anlaşmanın tamamı</summary>
      <div className="acilir-ic">
        {hata && <p className="hata" role="alert">{hata}</p>}
        {!ozet && !hata && <p className="aciklama">Yükleniyor...</p>}
        {ozet && (
          <>
            {ozet.parties && <p>{ozet.parties}</p>}
            <SiraliListe ogeler={ozet.items} />
            <button
              type="button"
              className="metin-dugme"
              onClick={() => window.open("https://wa.me/?text=" + encodeURIComponent(ozet.text), "_blank")}
            >
              WhatsApp'la ustaya gönder
            </button>
          </>
        )}
      </div>
    </details>
  );
}

function AnlasmaKarti({ kayit, children }) {
  const { usta_adi: usta, kdv, baslangic, bitis } = kayit.girdi;
  const ek = ekIsToplami(kayit);
  const t = kayit.teslim;
  const teslimYazisi = t?.eksik.length > 0 ? `${t.eksik.length} eksik` : t?.tamam.length > 0 ? `${t.tamam.length} madde tamam` : "";
  return (
    <section className="kart anlasma-karti">
      <header>
        <h2>{kayit.baslik.replace("Anlaşma özeti: ", "")}</h2>
        <span>{kisaTarih(kayit.zaman)}</span>
      </header>
      <dl className="bilgi">
        {usta && <div><dt>Usta</dt><dd>{usta}</dd></div>}
        {(baslangic || bitis) && (
          <div><dt>Tarih</dt><dd>{[baslangic, bitis].map((t) => (t ? kisaTarih(t) : "?")).join(" – ")}</dd></div>
        )}
        <div>
          <dt>Anlaşılan toplam</dt>
          <dd>{kayit.toplam ? [tl(kayit.toplam), KDV_YAZISI[kdv]].filter(Boolean).join(", ") : "Yazılmamış"}</dd>
        </div>
        {kayit.ek_isler.length > 0 && (
          <div><dt>Eklenen ek işler</dt><dd>{kayit.ek_isler.map((e) => `${e.ad} ${tl(e.tutar)}`).join(", ")}</dd></div>
        )}
        {kayit.ek_isler.length > 0 && kayit.toplam && (
          <div><dt>Güncel toplam</dt><dd><strong>{tl(kayit.toplam + ek)}</strong></dd></div>
        )}
        {teslimYazisi && <div><dt>Teslim kontrolü</dt><dd>{teslimYazisi}</dd></div>}
      </dl>
      <AnlasmaMetni girdi={kayit.girdi} />
      {children}
    </section>
  );
}
