// "Teklifim var" girişi: rapor beklemeden teklif kontrolü. Seçilen iş ve ölçü, teklif ekranının beklediği rapor biçimine çevrilir.
import { tabloIsi } from "./isTurleri.js";

const ANAHTAR = "kozTeklif";
export const BOS_TASLAK = { is: "", olcu: "", metin: "", teklifler: [] };

// Rapor olmadığı için önerilen paket yok. Teklifte malzeme yazmıyorsa Orta paketle kıyaslanır, sonuçta bu yazılır
export const VARSAYILAN_PAKET = "orta";

// "25", "25,5" ve "1.250" okunur. Okunamayan ya da sıfır ölçü yok sayılır
export function olcuyuOku(yazi) {
  const sade = String(yazi ?? "").trim().replace(/\.(?=\d{3}(\D|$))/g, "").replace(",", ".");
  const sayi = Number(sade);
  return sade && Number.isFinite(sayi) && sayi > 0 ? sayi : null;
}

export function teklifRaporu({ is, olcu }) {
  const tanim = tabloIsi(is);
  if (!tanim) return null;
  return { job_type: is, quantity: { value: olcuyuOku(olcu), unit: tanim.birim }, price_basis: "malzeme_dahil", extras: [] };
}

// Sekme açık kaldıkça saklanır, sayfa yenilenince kontrol edilen teklifler kaybolmaz
export function taslagiOku() {
  try {
    return { ...BOS_TASLAK, ...JSON.parse(sessionStorage.getItem(ANAHTAR)) };
  } catch {
    return BOS_TASLAK;
  }
}

export function taslagiYaz(taslak) {
  try {
    sessionStorage.setItem(ANAHTAR, JSON.stringify(taslak));
  } catch {
    // Tarayıcı izin vermezse teklifler sadece ekranda durur
  }
}

export function taslagiSil() {
  try {
    sessionStorage.removeItem(ANAHTAR);
  } catch {}
}
