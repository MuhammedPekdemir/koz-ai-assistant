import { useState } from "react";
import { git, useOturum } from "../App.jsx";
import { istek } from "../api.js";
import Sayfa from "../bilesenler/Sayfa.jsx";

const METIN = {
  giris: { baslik: "Giriş yap", dugme: "Giriş yap", soru: "Hesabın yok mu?", diger: "Hesap aç" },
  kayit: { baslik: "Hesap aç", dugme: "Hesabımı aç", soru: "Hesabın var mı?", diger: "Giriş yap" },
};

export default function Giris() {
  const { setOturum } = useOturum();
  const [mod, setMod] = useState("giris");
  const [ad, setAd] = useState("");
  const [eposta, setEposta] = useState("");
  const [sifre, setSifre] = useState("");
  const [hata, setHata] = useState("");
  const [not, setNot] = useState("");
  const [bekliyor, setBekliyor] = useState(false);
  const kayit = mod === "kayit";
  const m = METIN[mod];

  const modDegistir = () => {
    setMod(kayit ? "giris" : "kayit");
    setHata("");
    setNot("");
  };

  const gonder = async (e) => {
    e.preventDefault();
    setHata("");
    setBekliyor(true);
    try {
      const form = kayit ? { ad, eposta, sifre } : { eposta, sifre };
      const cevap = await istek(kayit ? "/kayit" : "/giris", { method: "POST", form });
      setOturum(cevap);
      git("/");
    } catch (err) {
      setHata(err.message);
    } finally {
      setBekliyor(false);
    }
  };

  return (
    <Sayfa secili="/giris">
      <div className="sayfa-bas">
        <h1>{m.baslik}</h1>
        <p>Raporların, tekliflerin ve anlaşmaların hesabında kalır. Hesap açmadan da kullanabilirsin.</p>
      </div>
      <form className="kart belge-formu" onSubmit={gonder}>
        {kayit && (
          <div className="alan">
            <label htmlFor="ad">Adın</label>
            <input id="ad" type="text" placeholder="Örnek: Ayşe" value={ad} onChange={(e) => setAd(e.target.value)} required autoComplete="given-name" />
          </div>
        )}
        <div className="alan">
          <label htmlFor="eposta">E-posta</label>
          <input id="eposta" type="email" placeholder="ornek@eposta.com" value={eposta} onChange={(e) => setEposta(e.target.value)} required autoComplete="email" />
        </div>
        <div className="alan">
          <label htmlFor="sifre">Şifre</label>
          <input
            id="sifre"
            type="password"
            placeholder={kayit ? "En az 8 karakter" : "Şifren"}
            value={sifre}
            onChange={(e) => setSifre(e.target.value)}
            required
            minLength={kayit ? 8 : undefined}
            autoComplete={kayit ? "new-password" : "current-password"}
          />
        </div>
        {hata && <p className="hata" role="alert">{hata}</p>}
        <button type="submit" className="dugme-dolu" disabled={bekliyor}>{bekliyor ? "Bekle..." : m.dugme}</button>
        {kayit ? (
          <p className="kucuk-not">Hesap açarak kullanım koşullarını ve KVKK metnini kabul etmiş olursun.</p>
        ) : (
          <>
            {/* Şifre sıfırlama backend'de henüz yok */}
            <button type="button" className="metin-dugme" onClick={() => setNot("Şifre sıfırlama yakında gelecek.")}>Şifremi unuttum</button>
            {not && <p className="kucuk-not">{not}</p>}
          </>
        )}
      </form>
      <p className="yan-yol">{m.soru} <button type="button" className="metin-dugme" onClick={modDegistir}>{m.diger}</button></p>
    </Sayfa>
  );
}
