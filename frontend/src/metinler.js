import { EK_BOLUMLER_ACIK } from "./ayarlar.js";

// Backend'den gelen kodların ekranda görünen karşılıkları
export const ONERI = {
  kendin_yap: "Kendin yapabilirsin",
  usta_onerilir: "Usta önerilir",
  usta_gerekli: "Usta gerekli",
  acil_profesyonel: "Acil",
};

// Dosya eklenen yerlerde görünür. Hesap açıkken rapor kaydedildiği için "saklanmaz" yazılmaz
const SAKLAMA = EK_BOLUMLER_ACIK ? "" : ", Koz'da saklanmaz";
export const TEKLIF_GIZLILIK = `Teklifin okunması için yapay zekâ servisine (Anthropic) gönderilir${SAKLAMA}. Ad, telefon ve adresi kapatabilirsin.`;
export const IS_GIZLILIK = `Yazdıkların ve fotoğrafın rapor için yapay zekâ servisine (Anthropic) gönderilir${SAKLAMA}.`;

export function kisaTarih(iso) {
  return new Date(iso).toLocaleDateString("tr-TR", { day: "numeric", month: "long" });
}
