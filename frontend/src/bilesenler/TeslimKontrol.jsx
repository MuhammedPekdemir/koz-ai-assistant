import { useEffect, useRef, useState } from "react";
import { istek } from "../api.js";
import { teslimiKaydet } from "../anlasmalar.js";

const GRUPLAR = [
  ["is", "İşin kendisi"],
  ["anlasma", "Anlaşma ve temizlik"],
  ["belge", "Belgeler"],
];
const BOS = { tamam: [], eksik: [], aciklama: "" };

// İş bitince, son ödemeden önce. Maddeler, sonuç ve ustaya mesaj backend'den şablonla gelir (model çağrılmaz).
// İşaretler her değişiklikte kaydedilir, sayfa kapanınca kaldığı yerden devam eder.
export default function TeslimKontrol({ kayit, onGuncel }) {
  const [durum, setDurum] = useState(kayit.teslim ?? BOS);
  const [sonuc, setSonuc] = useState(null);
  const [hata, setHata] = useState("");
  const [kopyalandi, setKopyalandi] = useState(false);
  const ilk = useRef(true);
  const kayitSirasi = useRef(Promise.resolve());
  const kaydedilmemis = useRef(null);

  useEffect(() => {
    let iptal = false;
    setKopyalandi(false);
    const zamanlayici = setTimeout(() => {
      istek("/teslim-kontrol", { method: "POST", json: { girdi: kayit.girdi, ek_isler: kayit.ek_isler, teslim: durum } })
        .then((s) => !iptal && setSonuc(s))
        .catch((e) => !iptal && setHata(e.message));
    }, sonuc ? 150 : 0);
    return () => {
      iptal = true;
      clearTimeout(zamanlayici);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [durum]);

  function kaydet() {
    const yeni = kaydedilmemis.current;
    if (!yeni) return;
    kaydedilmemis.current = null;
    kayitSirasi.current = kayitSirasi.current
      .then(() => teslimiKaydet(kayit, yeni))
      .then(() => setHata(""))
      .catch((e) => setHata(e.durum === 401 ? e.message : "İşaretlerin kaydedilemedi, tekrar dene."));
  }

  // Ekrandan hemen çıkılırsa son işaret kaybolmasın
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => kaydet, []);

  // Not yazılırken her harfte değil, yazma durunca kaydedilir
  useEffect(() => {
    if (ilk.current) {
      ilk.current = false;
      return;
    }
    onGuncel({ ...kayit, teslim: durum });
    kaydedilmemis.current = durum;
    const zamanlayici = setTimeout(kaydet, 400);
    return () => clearTimeout(zamanlayici);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [durum]);

  // Aynı düğmeye tekrar basınca işaret kalkar
  function isaretle(anahtar, liste) {
    const vardi = durum[liste].includes(anahtar);
    const temiz = { ...durum, tamam: durum.tamam.filter((k) => k !== anahtar), eksik: durum.eksik.filter((k) => k !== anahtar) };
    setDurum(vardi ? temiz : { ...temiz, [liste]: [...temiz[liste], anahtar] });
  }

  // Eksik varken sunucu cümlesi bakılmayan maddeleri söylemez
  const bakilmayan = sonuc?.items.filter((m) => !durum.tamam.includes(m.key) && !durum.eksik.includes(m.key)).length;

  return (
    <section className="kart teslim-kontrol">
      {!sonuc && !hata && <p className="aciklama">Yükleniyor...</p>}
      {sonuc && (
        <>
          {GRUPLAR.map(([grup, baslik]) => {
            const maddeler = sonuc.items.filter((m) => m.group === grup);
            if (maddeler.length === 0) return null;
            return (
              <div className="teslim-grup" key={grup}>
                <h2 className="bolum-baslik">{baslik}</h2>
                <ul>
                  {maddeler.map((m) => (
                    <li key={m.key}>
                      <span>{m.text}</span>
                      <span className="teslim-sec" role="group" aria-label={m.text}>
                        {[["tamam", "Tamam"], ["eksik", "Eksik"]].map(([liste, yazi]) => (
                          <button key={liste} type="button" className={liste} aria-pressed={durum[liste].includes(m.key)} onClick={() => isaretle(m.key, liste)}>
                            {yazi}
                          </button>
                        ))}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            );
          })}

          <p className={`teslim-ozet ${sonuc.level}`} role="status"><strong>{sonuc.text}</strong>{sonuc.level === "eksik" && bakilmayan > 0 && ` ${bakilmayan} maddeye daha bakmadın.`}</p>
          <p>Ödeme şartı: <strong>{sonuc.payment}</strong></p>

          {sonuc.message && (
            <div className="taslak">
              <label className="alan">
                <span>Mesaja eklenecek not (isteğe bağlı)</span>
                <textarea
                  value={durum.aciklama}
                  maxLength={500}
                  placeholder="Örnek: Salonun cam kenarında süpürgelik açık kalmış."
                  onChange={(e) => setDurum({ ...durum, aciklama: e.target.value })}
                />
              </label>
              <h2 className="bolum-baslik">Ustaya mesaj</h2>
              <pre>{sonuc.message}</pre>
              <div className="dugmeler">
                <button
                  type="button"
                  className="dugme-dolu"
                  onClick={() => window.open("https://wa.me/?text=" + encodeURIComponent(sonuc.message), "_blank")}
                >
                  WhatsApp'la ustaya gönder
                </button>
                <button
                  type="button"
                  className="dugme-cizgili"
                  onClick={() => navigator.clipboard?.writeText(sonuc.message).then(() => setKopyalandi(true)).catch(() => {})}
                >
                  {kopyalandi ? "Kopyalandı" : "Kopyala"}
                </button>
              </div>
            </div>
          )}
        </>
      )}
      {hata && <p className="hata" role="alert">{hata}</p>}
    </section>
  );
}
