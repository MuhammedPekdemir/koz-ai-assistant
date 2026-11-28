import { useRef, useState } from "react";
import { istek } from "../api.js";
import { ekIsleriEkle, ekIsToplami } from "../anlasmalar.js";
import Ok from "./Ok.jsx";
import { tl } from "./RaporParcalari.jsx";

const DOSYA_TURLERI = ["image/jpeg", "image/png", "image/webp", "application/pdf"];
const MAKS_FOTO = 5 * 1024 * 1024;
const MAKS_PDF = 10 * 1024 * 1024;
const DURUM = { evet: "Anlaşmada var", hayir: "Anlaşmada yok", belirsiz: "Belirsiz" };
const bugun = () => new Date().toLocaleDateString("sv-SE");

// İş başladıktan sonra ustanın istediği ek ücreti anlaşmayla karşılaştırır.
// Model sadece mesajı okur, fiyat yorumu, toplam ve ustaya yanıt backend'den gelir.
export default function EkIsKontrol({ kayit, onGuncel, onKapat }) {
  const [metin, setMetin] = useState("");
  const [dosya, setDosya] = useState(null);
  const [sonuc, setSonuc] = useState(null);
  const [hata, setHata] = useState("");
  const [yukleniyor, setYukleniyor] = useState(false);
  // Kullanıcının kabul edip anlaşmaya eklemek istediği kalemler (sıra numarası)
  const [secili, setSecili] = useState([]);
  const [eklendi, setEklendi] = useState(false);
  const dosyaRef = useRef(null);

  function dosyaSec(d) {
    if (!d) return;
    if (!DOSYA_TURLERI.includes(d.type)) return setHata("Dosya jpg, png, webp ya da PDF olmalı.");
    if (d.size > (d.type === "application/pdf" ? MAKS_PDF : MAKS_FOTO))
      return setHata(d.type === "application/pdf" ? "PDF 10 MB'tan büyük olamaz." : "Fotoğraf 5 MB'tan büyük olamaz.");
    setHata("");
    setDosya(d);
  }

  async function gonder(e) {
    e.preventDefault();
    if (!metin.trim() && !dosya) return setHata("Ustanın mesajını yapıştır ya da fotoğrafını, PDF'ini ekle.");
    setYukleniyor(true);
    setHata("");
    try {
      const s = await istek("/ek-is-kontrol", {
        method: "POST",
        form: {
          anlasma: JSON.stringify(kayit.girdi),
          onceki_ek_toplam: ekIsToplami(kayit),
          metin,
          dosya: dosya ?? undefined,
        },
      });
      setSonuc(s);
      setSecili([]);
      setEklendi(false);
    } catch (e) {
      setHata(e.message);
    } finally {
      setYukleniyor(false);
    }
  }

  async function ekle() {
    const ekler = secili.map((i) => ({ ad: sonuc.items[i].name, tutar: sonuc.items[i].amount, tarih: bugun() }));
    try {
      onGuncel(await ekIsleriEkle(kayit, ekler));
      setEklendi(true);
    } catch (e) {
      setHata(e.message);
    }
  }

  const sec = (i) => setSecili(secili.includes(i) ? secili.filter((x) => x !== i) : [...secili, i]);
  const yeniMesaj = () => {
    setSonuc(null);
    setMetin("");
    setDosya(null);
    setHata("");
  };

  return (
    <section className="beyaz-kart ek-is">
      <div className="anlasma-ust">
        <h2 className="bolum-baslik">Ek iş kontrolü</h2>
        <p>Ustanın ek ücret mesajını anlaşmanla karşılaştırıyoruz. Anlaşmada olan iş için ek ücret ödemezsin.</p>
      </div>

      {!sonuc && (
        <form className="teklif-form" onSubmit={gonder}>
          <label className="teklif-metin">
            <span>Ustanın mesajı</span>
            <textarea
              value={metin}
              maxLength={10000}
              placeholder="WhatsApp'tan gelen ek iş mesajını buraya yapıştır."
              onChange={(e) => setMetin(e.target.value)}
            />
          </label>
          <div className={`foto-satir${dosya ? " dolu" : ""}`}>
            <span className="foto-satir-metin">
              <strong>{dosya ? "Dosya eklendi" : "Ya da fotoğrafını, PDF'ini ekle"}</strong>
              <span>{dosya ? dosya.name : "Mesajın ekran görüntüsü ya da ustanın kâğıdı."}</span>
            </span>
            <span className="foto-satir-dugmeler">
              <button type="button" className="dugme-cizgili" onClick={() => dosyaRef.current.click()}>
                {dosya ? "Değiştir" : "Dosya seç"}
              </button>
              {dosya && (
                <button
                  type="button"
                  className="metin-dugme"
                  onClick={() => {
                    setDosya(null);
                    dosyaRef.current.value = "";
                  }}
                >
                  Kaldır
                </button>
              )}
            </span>
            <input ref={dosyaRef} type="file" accept={DOSYA_TURLERI.join(",")} hidden onChange={(e) => dosyaSec(e.target.files[0])} />
          </div>
          {hata && <p className="hata" role="alert">{hata}</p>}
          <button type="submit" className="dugme-koyu" disabled={yukleniyor}>
            {yukleniyor ? "Mesaj okunuyor..." : "Ek işi kontrol et"}
            <Ok renk="var(--ikinci)" />
          </button>
        </form>
      )}

      {sonuc && (
        <>
          <p className="ek-is-onay" role="alert">{sonuc.warnings[0]}</p>
          <ul className="ek-is-kalemler">
            {sonuc.items.map((k, i) => {
              const secilebilir = k.status !== "evet" && k.amount != null && !eklendi;
              return (
                <li key={i} className={`ek-is-kalem ${k.status}`}>
                  <div className="ek-is-kalem-ust">
                    <span className={`ek-is-durum ${k.status}`}>{DURUM[k.status]}</span>
                    <strong>{k.name}</strong>
                    <span className="ek-is-tutar">{k.amount != null ? tl(k.amount) : "Tutar yok"}</span>
                  </div>
                  <span className="kucuk-not">{k.scope_text}</span>
                  <span className={`ek-is-fiyat ${k.price.level}`}>{k.price.text}</span>
                  {secilebilir && (
                    <label className="ek-is-sec">
                      <input type="checkbox" checked={secili.includes(i)} onChange={() => sec(i)} />
                      Kabul ettim, anlaşmaya ekle
                    </label>
                  )}
                </li>
              );
            })}
          </ul>

          <p className="toplam-kontrol normal">{sonuc.total_text}</p>
          {sonuc.warnings.length > 1 && (
            <ul className="liste teklif-uyarilar">
              {sonuc.warnings.slice(1).map((u) => <li key={u}>{u}</li>)}
            </ul>
          )}

          {secili.length > 0 && !eklendi && (
            <button type="button" className="dugme-dolu" onClick={ekle}>Seçtiklerimi anlaşmaya ekle</button>
          )}
          {eklendi && <p className="kayit-notu" role="status">Ek işler anlaşmaya eklendi.</p>}
          {hata && <p className="hata" role="alert">{hata}</p>}

          <div className="ek-is-yanit">
            <h3 className="teklif-form-baslik">Ustaya yanıt taslağı</h3>
            <pre>{sonuc.reply}</pre>
            <div className="anlasma-dugmeler">
              <button
                type="button"
                className="dugme-dolu"
                onClick={() => window.open("https://wa.me/?text=" + encodeURIComponent(sonuc.reply), "_blank")}
              >
                WhatsApp'la ustaya gönder
              </button>
              <button type="button" className="dugme-cizgili" onClick={() => navigator.clipboard?.writeText(sonuc.reply)}>
                Kopyala
              </button>
              <button type="button" className="metin-dugme" onClick={yeniMesaj}>Başka bir mesajı kontrol et</button>
            </div>
          </div>
        </>
      )}

      <button type="button" className="metin-dugme teklif-donus" onClick={onKapat}>Anlaşmalarıma dön</button>
    </section>
  );
}
