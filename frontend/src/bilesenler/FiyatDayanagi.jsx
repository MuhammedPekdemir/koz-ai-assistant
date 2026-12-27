import { EK_BOLUMLER_ACIK } from "../ayarlar.js";
import { BIRIMLER } from "../mesaj.js";
import { HavuzKutusu } from "./FiyatHavuzu.jsx";
import { aralik } from "./RaporParcalari.jsx";

export const PAKET_ADLARI = { ekonomik: "Ekonomik", orta: "Orta", iyi: "İyi" };
export const KIM_YAPAR = { tek_usta: "Tek usta", kurumsal: "Kurumsal firma" };
export const birimYazisi = (b) => BIRIMLER[b] ?? b;
export const birimFiyat = (u, b) => `${aralik(u[0], u[1])} / ${birimYazisi(b)}`;
const tarih = (iso) => new Date(iso).toLocaleDateString("tr-TR");

// Fiyatın dayanağı tek yerde: birim fiyat, kapsam, varsayım, kaynaklar ve kullanıcıların paylaştığı fiyatlar.
// Raporda ve "Teklifim var" sonucunda aynı parça kullanılır
export function FiyatDayanagi({ r, paket }) {
  const varsayimlar = r.assumptions ?? [];
  return (
    <details className="acilir dayanak">
      <summary>Bu fiyat nasıl hesaplandı?</summary>
      <div className="acilir-ic">
        <p>
          Fiyatlar İstanbul ortalamasıdır, KDV hariçtir. Kesin fiyat ustanın yerinde keşfiyle belli olur.
          {r.price_date && ` Fiyat tarihi: ${tarih(r.price_date)}.`}
        </p>
        {r.price_note && <p>{r.price_note}</p>}
        {varsayimlar.length > 0 && <p><strong>Varsaydıklarımız:</strong> {varsayimlar.join(" ")}</p>}
        {paket.rows.map((s, i) => (
          <div key={i}>
            <strong>
              {s.who ? `${KIM_YAPAR[s.who]}: ` : "Birim fiyat: "}
              {birimFiyat(s.unit_price, s.unit)}
            </strong>
            {s.cost && <span className="kucuk-not">Toplam {aralik(s.cost.min, s.cost.max)}</span>}
            {s.sources.length > 0 && (
              <ul className="kaynaklar">
                {s.sources.map((k, j) => (
                  <li key={j}>
                    <a href={k.url} target="_blank" rel="noreferrer">{k.name}</a>
                    <span>{k.value}, {tarih(k.date)}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        ))}
        {/* Kullanıcıların girdiği gerçek fiyatlar: seçili paketle değişir, 5 kayıttan azsa ortanca gösterilmez */}
        {EK_BOLUMLER_ACIK && (
          <HavuzKutusu
            isTuru={r.job_type}
            paket={paket.key}
            fiyatTemeli={paket.rows[0]?.cost?.price_basis ?? r.price_basis ?? "malzeme_dahil"}
            miktar={r.quantity?.value ?? null}
          />
        )}
      </div>
    </details>
  );
}
