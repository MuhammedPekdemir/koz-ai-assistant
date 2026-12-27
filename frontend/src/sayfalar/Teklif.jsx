import { useEffect, useState } from "react";
import AnlasmaOzeti from "../bilesenler/AnlasmaOzeti.jsx";
import Sayfa from "../bilesenler/Sayfa.jsx";
import TeklifKontrol from "../bilesenler/TeklifKontrol.jsx";
import { BOS_TASLAK, VARSAYILAN_PAKET, taslagiOku, taslagiYaz, teklifRaporu } from "../dogrudanTeklif.js";
import { TABLO_ISLERI, tabloIsi } from "../isTurleri.js";
import { miktarYazisi } from "../mesaj.js";

const BASKA = "baska";

// "Teklifim var" girişi (#/teklif, işi seçili link #/teklif?is=boya). Rapor beklenmez, teklif doğrudan kontrol edilir.
// Fiyat tablosunda olmayan işte kapsam rapordan geldiği için kullanıcı önce işi yazar, rapor gelince teklif ekranı açılır.
export default function Teklif({ sorgu }) {
  const [taslak, setTaslak] = useState(() => {
    const kayit = taslagiOku();
    const linktenGelen = tabloIsi(sorgu.get("is"))?.key;
    return linktenGelen && linktenGelen !== kayit.is ? { ...BOS_TASLAK, is: linktenGelen } : kayit;
  });
  // Anlaşma özeti teklifin yerine açılır
  const [ozetIlk, setOzetIlk] = useState(null);
  // Kontrol edilen teklifler tek dokunuşla silinmesin
  const [silOnay, setSilOnay] = useState(false);
  useEffect(() => taslagiYaz(taslak), [taslak]);

  const { is, olcu, teklifler } = taslak;
  const tanim = tabloIsi(is);
  const r = teklifRaporu(taslak);
  const degistir = (yeni) => setTaslak((t) => ({ ...t, ...yeni }));

  function ozet(ilk) {
    setOzetIlk(ilk);
    window.scrollTo(0, 0);
  }

  if (ozetIlk) {
    return (
      <Sayfa secili="/teklif">
        <h1 className="gizli-yazi">Teklif kontrolü</h1>
        <AnlasmaOzeti r={r} paket={VARSAYILAN_PAKET} ilk={ozetIlk} donus="Teklife dön" onKapat={() => ozet(null)} />
      </Sayfa>
    );
  }

  const isSecimi = (
    <>
      <fieldset>
        <legend>Hangi iş?</legend>
        <div className="secenekler">
          {[...TABLO_ISLERI, { key: BASKA, ad: "Başka bir iş" }].map((i) => (
            <label key={i.key}>
              <input type="radio" name="is" value={i.key} checked={is === i.key} onChange={() => degistir({ is: i.key, olcu: "" })} />
              <span>{i.ad}</span>
            </label>
          ))}
        </div>
      </fieldset>
      {tanim && (
        <label className="alan">
          <span>{tanim.olcu} <small>Teklifte yazıyorsa boş bırak</small></span>
          <input type="text" inputMode="decimal" autoComplete="off" value={olcu} onChange={(e) => degistir({ olcu: e.target.value.replace(/[^\d.,]/g, "") })} />
        </label>
      )}
    </>
  );

  return (
    <Sayfa secili="/teklif">
      {teklifler.length === 0 ? (
        <div className="sayfa-bas">
          <h1>Ustanın teklifini ekle</h1>
          <p>Fiyatına, yazılmayan kalemlere, garantiye ve ödemeye bakalım.</p>
        </div>
      ) : (
        <div className="sayfa-bas yan">
          <h1>{[tanim.ad, miktarYazisi(r.quantity)].filter(Boolean).join(", ")}</h1>
          <button type="button" className="metin-dugme" onClick={() => setSilOnay(true)}>Baştan başla</button>
        </div>
      )}

      {silOnay && teklifler.length > 0 && (
        <div className="gonder-onay" role="alert">
          <p>Kontrol ettiğin {teklifler.length > 1 ? `${teklifler.length} teklif` : "teklif"} silinsin mi?</p>
          <div className="dugmeler">
            <button type="button" className="dugme-dolu" onClick={() => { setSilOnay(false); setTaslak(BOS_TASLAK); }}>Evet, sil</button>
            <button type="button" className="metin-dugme" onClick={() => setSilOnay(false)}>Vazgeç</button>
          </div>
        </div>
      )}

      {is === BASKA ? (
        <section className="kart belge-formu">
          {isSecimi}
          <p className="aciklama">
            Bu işin fiyatı tablomuzda yok. Önce işi yaz, içinde neler olması gerektiğini çıkaralım. Fiyatını yorumlayamayız ama teklifinin eksiklerine
            bakarız.{taslak.metin.trim() && " Yapıştırdığın teklif saklanır."}
          </p>
          <a href="#/yeni-is?teklif=1" className="dugme-dolu">İşi yaz</a>
        </section>
      ) : (
        <TeklifKontrol
          dogrudan
          r={r}
          paket={VARSAYILAN_PAKET}
          teklifler={teklifler}
          setTeklifler={(yeni) => degistir({ teklifler: yeni })}
          onOzet={ozet}
          formUstu={isSecimi}
          ilkMetin={taslak.metin}
          onMetin={(metin) => degistir({ metin })}
          dogrula={() => (tanim ? null : "Önce işi seç.")}
        />
      )}

      {teklifler.length === 0 && <p className="yan-yol">Henüz teklif almadın mı? <a href="#/yeni-is">Önce fiyatı öğren</a></p>}
    </Sayfa>
  );
}
