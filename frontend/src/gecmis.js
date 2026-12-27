// Kayıtlı raporların liste satırları. Ana sayfa ve Hesabım aynı biçimi kullanır: { anahtar, yol, baslik, not, zaman }
import { aralik } from "./bilesenler/RaporParcalari.jsx";
import { ONERI, kisaTarih } from "./metinler.js";

export const arizaSatiri = (r) => ({
  anahtar: `a${r.id}`,
  yol: `/ariza?rapor=${r.id}`,
  baslik: r.problem,
  not: `${r.acil || r.oneri === "acil_profesyonel" ? "Acil" : ONERI[r.oneri] ?? "Rapor"}, ${kisaTarih(r.zaman)}`,
  zaman: r.zaman,
});

export const isSatiri = (r) => ({
  anahtar: `i${r.id}`,
  id: r.id,
  yol: `/yeni-is?is=${r.id}`,
  baslik: r.baslik,
  not: [
    r.aralik ? aralik(...r.aralik) : "Yeni iş",
    r.teklif_sayisi > 0 && `${r.teklif_sayisi} teklif`,
    kisaTarih(r.zaman),
  ].filter(Boolean).join(", "),
  zaman: r.zaman,
});
