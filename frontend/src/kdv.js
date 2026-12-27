// KDV'li karşılıklar. Fiyat tablosu KDV hariçtir, oran backend'deki KDV_ORANI ile aynıdır (test/birim/test_uclar.py denetler).
export const KDV_ORANI = 20;
const yuz = (x) => Math.round(x / 100) * 100;
const tl = (n) => n.toLocaleString("tr-TR") + "\u00a0TL";
const kucuk = (m) => m.charAt(0).toLocaleLowerCase("tr-TR") + m.slice(1);

export const kdvEkle = (tutar) => Math.round(tutar * (1 + KDV_ORANI / 100));

// Pahalı görünen teklifte KDV yazmıyorsa karar değişebilir: usta haksız yere pahalı sayılmasın.
// s: /teklif-kontrol cevabı, kiyas: ekrandaki kıyas (karar ve aralık). Gerekmiyorsa null
export function kdvNotu(s, kiyas) {
  if (s.vat !== "belirtilmemis" || !s.total || !kiyas.range || kiyas.decision.level !== "pahali") return null;
  const haric = Math.round(s.total / (1 + KDV_ORANI / 100));
  const fark = Math.round((haric / kiyas.range[1] - 1) * 100);
  return `Teklifte KDV yazmıyor. KDV dahilse karşılığı ${tl(haric)}, ${fark > 0 ? `aralığın %${fark} üstünde` : "beklediğimiz aralıkta"}. Önce KDV'yi sor.`;
}

// Raporda büyük rakam ek kalemsiz ve KDV hariçtir. Bu işte çıkan ek kalemler ve KDV eklenince ne olacağı.
// Fiyatı bilinmeyen ek kalem toplama girmez, adı "haric" içinde döner
export function eklerleToplam(r, maliyet) {
  if (!maliyet) return null;
  const ekler = r.extra_items ?? [];
  const fiyatli = ekler.filter((e) => e.cost);
  const topla = (i, ilk) => yuz(kdvEkle(fiyatli.reduce((t, e) => t + e.cost[i], ilk)));
  return {
    aralik: [topla(0, maliyet.min), topla(1, maliyet.max)],
    eklenen: [...fiyatli.map((e) => kucuk(e.name)), `%${KDV_ORANI} KDV`],
    haric: ekler.filter((e) => !e.cost).map((e) => kucuk(e.name)),
  };
}
