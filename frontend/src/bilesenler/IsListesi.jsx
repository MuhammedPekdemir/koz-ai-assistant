import { isMaliyeti, toplamButce } from "../isler.js";
import { aralik } from "./RaporParcalari.jsx";

// Birden fazla iş olunca: her işin fiyatı, sırada bekleyenler ve toplam bütçe
export default function IsListesi({ isler, acikNo, mesgul, etiket, onAc, onSor, onCikar }) {
  const toplam = toplamButce(isler);
  return (
    <section className="kart isler" aria-labelledby="isler-baslik">
      <h2 className="bolum-baslik" id="isler-baslik">İşlerin</h2>
      <ul className="isler-liste">
        {isler.map((is) => {
          const m = isMaliyeti(is);
          const acik = is.no === acikNo;
          return (
            <li key={is.no} className={acik ? "acik" : undefined}>
              <span className="isler-ad">
                <strong>{is.rapor ? etiket(is.rapor) : is.metin}</strong>
                {is.rapor?.scope && <span>{is.rapor.scope}</span>}
              </span>
              <span className="isler-fiyat">
                {m ? <b>{aralik(m.min, m.max)}</b> : <span>{!is.rapor ? "Fiyatı sorulmadı" : is.rapor.packages?.length ? "Ölçü eksik" : "Fiyat verimiz yok"}</span>}
                {m && <span>{[is.rapor.price_label, "KDV hariç"].filter(Boolean).join(", ")}</span>}
              </span>
              <span className="isler-dugmeler yazdirma-yok">
                {!is.rapor ? (
                  <button type="button" className="dugme-cizgili" disabled={mesgul} onClick={() => onSor(is)}>Fiyatını öğren</button>
                ) : acik ? (
                  <span className="isler-acik">Açık olan</span>
                ) : (
                  <button type="button" className="dugme-cizgili" disabled={mesgul} onClick={() => onAc(is)}>Raporu aç</button>
                )}
                <button
                  type="button"
                  className="metin-dugme"
                  disabled={mesgul}
                  aria-label={`${is.rapor ? etiket(is.rapor) : is.metin} listeden çıkar`}
                  onClick={() => onCikar(is)}
                >
                  Çıkar
                </button>
              </span>
            </li>
          );
        })}
      </ul>
      {/* Tek fiyatlı iş varken toplam aynı rakamı tekrar eder */}
      {toplam?.sayi > 1 && (
        <p className="isler-toplam">
          <span>
            Toplam bütçe
            <span className="kucuk-not">
              Ek kalemler ve KDV hariç.{toplam.eksik > 0 && ` ${toplam.eksik} iş bu toplama girmedi.`}
            </span>
          </span>
          <strong>{aralik(toplam.min, toplam.max)}</strong>
        </p>
      )}
    </section>
  );
}
