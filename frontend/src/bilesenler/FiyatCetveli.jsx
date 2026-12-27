import { aralik, tl } from "./RaporParcalari.jsx";

const kisa = (n) => n.toLocaleString("tr-TR");

// Teklifin beklenen aralığa göre yeri. Bant aralık, çizgi teklif. Aralık KDV hariç olduğu için teklif de KDV hariç karşılığıyla konur
export default function FiyatCetveli({ beklenen, tutar, seviye, etiket }) {
  const [alt, ust] = beklenen;
  // Aşırı tutarda (fazladan sıfır gibi) bant görünmez olmasın diye cetvel sınırlı uzar, çizgi uçta durur
  const son = Math.min(Math.max(ust * 1.25, tutar * 1.12), ust * 2.4);
  const bas = Math.max(0, Math.min(alt * 0.7, tutar * 0.85));
  const yer = (x) => Math.min(100, Math.max(0, ((x - bas) / (son - bas)) * 100));
  const nokta = yer(tutar);
  return (
    <div
      className={`cetvel ${seviye}`}
      role="img"
      aria-label={`Beklenen aralık ${aralik(alt, ust)}, teklif ${tl(tutar)}`}
    >
      <span className="cetvel-teklif" style={{ left: `${nokta}%`, transform: `translateX(-${nokta}%)` }}>{etiket}</span>
      <span className="cetvel-yol">
        <span className="cetvel-bant" style={{ left: `${yer(alt)}%`, width: `${yer(ust) - yer(alt)}%` }} />
        <span className="cetvel-isaret" style={{ left: `${nokta}%` }} />
      </span>
      <span className="cetvel-aralik" style={{ left: `${yer((alt + ust) / 2)}%`, transform: `translateX(-${yer((alt + ust) / 2)}%)` }}>
        Beklenen {kisa(alt)} –{"\u2060\u00a0"}{tl(ust)}
      </span>
    </div>
  );
}
