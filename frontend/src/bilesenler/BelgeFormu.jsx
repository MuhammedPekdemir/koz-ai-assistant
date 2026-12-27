import { useRef, useState } from "react";

const DOSYA_TURLERI = ["image/jpeg", "image/png", "image/webp", "application/pdf"];
const MAKS_FOTO = 5 * 1024 * 1024;
const MAKS_PDF = 10 * 1024 * 1024;

// Ustadan gelen belge (teklif ya da ek iş mesajı): fotoğraf, PDF ya da yazı. Teklif kontrolü ve ek iş kontrolü ortak kullanır.
// ust: formun başına konan alanlar. not: dosya alanının altındaki gizlilik cümlesi. dogrula: gönderilmeden önce çağrılır, hata cümlesi dönerse istek gitmez.
// ilkMetin, onMetin: yazılan metin form kapanınca kaybolmasın diye çağıran ekranda saklanır
export default function BelgeFormu({ etiket, ornekYazi, dugme, bekleme, bosHata, ust, not, dogrula, ilkMetin = "", onMetin, onGonder }) {
  const [metin, setMetin] = useState(ilkMetin);
  const [dosya, setDosya] = useState(null);
  const [bekliyor, setBekliyor] = useState(false);
  const [hata, setHata] = useState("");
  const dosyaRef = useRef(null);

  function dosyaSec(d) {
    if (!d) return;
    if (!DOSYA_TURLERI.includes(d.type)) return setHata("Dosya jpg, png, webp ya da PDF olmalı.");
    const pdf = d.type === "application/pdf";
    if (d.size > (pdf ? MAKS_PDF : MAKS_FOTO)) return setHata(pdf ? "PDF 10 MB'tan büyük olamaz." : "Fotoğraf 5 MB'tan büyük olamaz.");
    setHata("");
    setDosya(d);
  }

  function dosyaKaldir() {
    setDosya(null);
    if (dosyaRef.current) dosyaRef.current.value = "";
  }

  async function gonder(e) {
    e.preventDefault();
    const sorun = dogrula?.() ?? (!metin.trim() && !dosya ? bosHata : null);
    if (sorun) return setHata(sorun);
    setBekliyor(true);
    setHata("");
    try {
      // Başarılı cevapta form ekrandan kalkar
      await onGonder({ metin, dosya: dosya ?? undefined });
    } catch (e) {
      setHata(e.message);
      setBekliyor(false);
    }
  }

  return (
    <form
      className="belge-formu"
      onSubmit={gonder}
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        dosyaSec(e.dataTransfer.files[0]);
      }}
    >
      {ust}
      <fieldset>
        <legend>{etiket}</legend>
        {dosya ? (
          <p className="dosya-ekli">
            <span>{dosya.name}</span>
            <button type="button" className="metin-dugme" onClick={dosyaKaldir}>Kaldır</button>
          </p>
        ) : (
          <button type="button" className="dugme-cizgili dosya-ekle" onClick={() => dosyaRef.current.click()}>Fotoğraf ya da PDF ekle</button>
        )}
        <input ref={dosyaRef} type="file" accept={DOSYA_TURLERI.join(",")} hidden onChange={(e) => dosyaSec(e.target.files[0])} />
        <textarea aria-label={`${etiket}, yazı`} value={metin} maxLength={10000} placeholder={ornekYazi} onChange={(e) => {
            setMetin(e.target.value);
            onMetin?.(e.target.value);
          }}
        />
        {not}
      </fieldset>
      {hata && <p className="hata" role="alert">{hata}</p>}
      <button type="submit" className="dugme-dolu" disabled={bekliyor}>{bekliyor ? bekleme : dugme}</button>
      {bekliyor && <p className="kucuk-not" role="status">Birkaç saniye sürer.</p>}
    </form>
  );
}
