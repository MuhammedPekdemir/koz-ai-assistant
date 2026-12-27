import { Suspense, createContext, lazy, useContext, useEffect, useState } from "react";
import { adresiCoz } from "./adresler.js";
import { oturumuOku, oturumuYaz } from "./api.js";
import { ARIZA_ACIK, EK_BOLUMLER_ACIK } from "./ayarlar.js";
import AnaSayfa from "./sayfalar/AnaSayfa.jsx";
import Anlasmalar from "./sayfalar/Anlasmalar.jsx";
import Giris from "./sayfalar/Giris.jsx";
import Hesabim from "./sayfalar/Hesabim.jsx";
import Teklif from "./sayfalar/Teklif.jsx";
import { Kosullar, Kvkk } from "./sayfalar/Yasal.jsx";
import YeniIs from "./sayfalar/YeniIs.jsx";

// Arıza bölümü ayrı paket: sitede kapalıyken sadece eski rapor açılınca yüklenir
const Ariza = lazy(() => import("./sayfalar/Ariza.jsx"));

function adresiOku() {
  const adres = adresiCoz(window.location.hash, ARIZA_ACIK, EK_BOLUMLER_ACIK);
  if (adres.kapali) window.history.replaceState(null, "", "#/");
  return adres;
}

export function git(yol) {
  window.location.hash = yol;
}

const OturumBaglami = createContext(null);
export const useOturum = () => useContext(OturumBaglami);

const SAYFALAR = {
  "/": AnaSayfa,
  "/teklif": Teklif,
  "/yeni-is": YeniIs,
  "/ariza": Ariza,
  "/giris": Giris,
  "/hesabim": Hesabim,
  "/anlasmalar": Anlasmalar,
  "/kvkk": Kvkk,
  "/kosullar": Kosullar,
};

export default function App() {
  const [adres, setAdres] = useState(adresiOku);
  const [oturum, setOturumDurumu] = useState(oturumuOku);

  useEffect(() => {
    const degisti = () => {
      setAdres(adresiOku());
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", degisti);
    return () => window.removeEventListener("hashchange", degisti);
  }, []);

  const setOturum = (yeni) => {
    oturumuYaz(yeni);
    setOturumDurumu(yeni);
  };

  const Sayfa = SAYFALAR[adres.yol];
  return (
    <OturumBaglami.Provider value={{ oturum, setOturum }}>
      <Suspense fallback={null}>
        <Sayfa key={window.location.hash} sorgu={adres.sorgu} />
      </Suspense>
    </OturumBaglami.Provider>
  );
}
