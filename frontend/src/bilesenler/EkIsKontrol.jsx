import { useState } from "react";
import { istek } from "../api.js";
import { ekIsleriEkle, ekIsToplami } from "../anlasmalar.js";
import BelgeFormu from "./BelgeFormu.jsx";
import { tl } from "./RaporParcalari.jsx";

const DURUM = { evet: "Anlaşmada var", hayir: "Anlaşmada yok", belirsiz: "Belirsiz" };
const bugun = () => new Date().toLocaleDateString("sv-SE");

// İş başladıktan sonra ustanın istediği ek ücreti anlaşmayla karşılaştırır.
// Model sadece mesajı okur, fiyat yorumu, toplam ve ustaya yanıt backend'den gelir.
export default function EkIsKontrol({ kayit, onGuncel }) {
  const [sonuc, setSonuc] = useState(null);
  const [hata, setHata] = useState("");
  // Kabul edilip anlaşmaya eklenen kalemler (sıra numarası)
  const [eklenen, setEklenen] = useState([]);
  const [ekleniyor, setEkleniyor] = useState(false);
  const [kopyalandi, setKopyalandi] = useState(false);

  async function gonder({ metin, dosya }) {
    const s = await istek("/ek-is-kontrol", {
      method: "POST",
      form: { anlasma: JSON.stringify(kayit.girdi), onceki_ek_toplam: ekIsToplami(kayit), metin, dosya },
    });
    setSonuc(s);
    setEklenen([]);
    setKopyalandi(false);
  }

  async function ekle(i) {
    const { name, amount } = sonuc.items[i];
    setEkleniyor(true);
    setHata("");
    try {
      onGuncel(await ekIsleriEkle(kayit, [{ ad: name, tutar: amount, tarih: bugun() }]));
      setEklenen((l) => [...l, i]);
    } catch (e) {
      setHata(e.message);
    } finally {
      setEkleniyor(false);
    }
  }

  if (!sonuc) {
    return (
      <section className="kart">
        <BelgeFormu
          etiket="Ustanın ek iş mesajı"
          ornekYazi="Ya da mesajı buraya yapıştır"
          dugme="Ek işi kontrol et"
          bekleme="Mesaj okunuyor..."
          bosHata="Ustanın mesajını yapıştır ya da fotoğrafını, PDF'ini ekle."
          onGonder={gonder}
        />
      </section>
    );
  }

  return (
    <section className="kart ek-is">
      <p className="ek-is-onay" role="alert">{sonuc.warnings[0]}</p>
      <ul className="ek-is-kalemler">
        {sonuc.items.map((k, i) => {
          return (
            <li key={i} className={`ek-is-kalem ${k.status}`}>
              <div className="ek-is-kalem-ust">
                <span className={`ek-is-durum ${k.status}`}>{DURUM[k.status]}</span>
                <strong>{k.name}</strong>
                <span className="ek-is-tutar">{k.amount != null ? tl(k.amount) : "Tutar yok"}</span>
              </div>
              <span className="kucuk-not">{k.scope_text}</span>
              <span className={`ek-is-fiyat ${k.price.level}`}>{k.price.text}</span>
              {k.status !== "evet" && k.amount != null && (
                eklenen.includes(i) ? (
                  <span className="kayit-notu" role="status">Anlaşmaya eklendi</span>
                ) : (
                  <button type="button" className="metin-dugme" disabled={ekleniyor} onClick={() => ekle(i)}>
                    Kabul ettim, {tl(k.amount)} ekle
                  </button>
                )
              )}
            </li>
          );
        })}
      </ul>

      <p className="ek-is-toplam">{sonuc.total_text}</p>
      {sonuc.warnings.length > 1 && (
        <ul className="maddeler">
          {sonuc.warnings.slice(1).map((u) => <li key={u}>{u}</li>)}
        </ul>
      )}

      {hata && <p className="hata" role="alert">{hata}</p>}

      <div className="taslak">
        <h2 className="bolum-baslik">Ustaya yanıt</h2>
        <pre>{sonuc.reply}</pre>
        <div className="dugmeler">
          <button
            type="button"
            className="dugme-dolu"
            onClick={() => window.open("https://wa.me/?text=" + encodeURIComponent(sonuc.reply), "_blank")}
          >
            WhatsApp'la ustaya gönder
          </button>
          <button
            type="button"
            className="dugme-cizgili"
            onClick={() => navigator.clipboard?.writeText(sonuc.reply).then(() => setKopyalandi(true)).catch(() => {})}
          >
            {kopyalandi ? "Kopyalandı" : "Kopyala"}
          </button>
        </div>
      </div>
      <button type="button" className="metin-dugme" onClick={() => { setSonuc(null); setHata(""); }}>Başka bir mesajı kontrol et</button>
    </section>
  );
}
