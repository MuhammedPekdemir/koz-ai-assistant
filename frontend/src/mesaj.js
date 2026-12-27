// Ustaya gönderilecek hazır mesaj. Model yazmaz, rapordaki bilgilerden kurulur.
// Fiyat tahminimiz bilerek yazılmaz: usta tahmini görüp teklifini ona göre vermesin.
export const BIRIMLER = { m2: "m²", adet: "adet", m: "metre" };
export const miktarYazisi = (m) => (m?.value ? `${m.value.toLocaleString("tr-TR")} ${BIRIMLER[m.unit] ?? ""}`.trim() : null);

// "8 mm AC3 laminat, standart şilte": ilk kelimeden sonrakiler küçük harfle, AC4, C2 ve Low-E gibi adlar olduğu gibi
export const malzemeYazisi = (paket) =>
  (paket?.materials ?? [])
    .map((m, i) => (i > 0 && /^\p{Lu}\p{Ll}+(\s|$)/u.test(m) ? m.charAt(0).toLocaleLowerCase("tr-TR") + m.slice(1) : m))
    .join(", ");

// Sana özel sorular önce gelir
export const ustayaSorular = (r) => [...(r.extra_questions ?? []), ...(r.contractor_questions ?? [])];

// paket: seçili paket. Malzeme yazılınca gelen teklifler aynı malzemeyle verilir, karşılaştırması kolay olur
export function ustaMesaji(r, paket) {
  const miktar = miktarYazisi(r.quantity);
  const sorular = ustayaSorular(r).map((q, i) => `${i + 1}. ${q.question}`);
  const malzeme =
    r.price_basis === "sadece_iscilik"
      ? "Malzemeyi ben alacağım, sadece işçilik fiyatı istiyorum."
      : malzemeYazisi(paket) && `Malzeme: ${malzemeYazisi(paket)}`;
  return [
    "Merhaba, şu iş için teklif almak istiyorum:",
    [r.scope, miktar && `Miktar: ${miktar}`, malzeme].filter(Boolean).join("\n"),
    sorular.length > 0 && `Teklifini yazılı gönderirken şunları da yazar mısın?\n${sorular.join("\n")}`,
    "Teşekkürler.",
  ].filter(Boolean).join("\n\n");
}

// Malzemeli teklifte marka ve model hiç yazılmamışsa
const malzemeYok = (s) => s.offer.price_basis !== "sadece_iscilik" && s.offer.materials?.length === 0;

// Teklif sonucunda işaretlenen boşluklar, kısa adlarıyla. "Gerekirse" kalemler burada yok, mesajda sorulur
export const eksikAdlari = (s) => [
  s.total == null && "Toplam fiyat",
  malzemeYok(s) && "Malzemenin markası",
  ...s.scope.filter((m) => m.status === "yazilmamis" && !m.optional).map((m) => m.name),
  s.vat === "belirtilmemis" && "KDV",
  s.duration == null && "Süre",
  s.offer.warranty_years == null && "Garanti",
  s.payment_terms == null && "Ödeme şartı",
].filter(Boolean);

// Karar cümlesi. Fiyat aralıkta olsa bile teklifte boşluk varsa sonuç yeşil değildir: kullanıcı yeşili görüp kabul etmesin.
// karar: backend'in fiyat kararı, eksikSayisi: eksikAdlari(s).length
export function kararSatiri(karar, eksikSayisi) {
  if (karar.level !== "normal" || eksikSayisi === 0) return { seviye: karar.level, baslik: `${karar.label}.`, yazi: karar.text };
  if (/aralıkta/.test(karar.text)) {
    return { seviye: "eksik", baslik: `Fiyat aralıkta ama ${eksikSayisi} kalem yazmıyor.`, yazi: "Kabul etmeden önce sor." };
  }
  return { seviye: "eksik", baslik: "Kabul etmeden önce sor.", yazi: `${karar.text} ${eksikSayisi} kalem de yazmıyor.` };
}

// Modelin tekliften okudukları, bizim yorumumuzdan ayrı gösterilir: yanlış okunan bilgi hemen görülsün.
// Teklifte yazmayanlar burada yok, onlar eksikler listesinde. Ölçüyü kullanıcı yazdıysa bu belirtilir
export function okunanlar(s, birim) {
  const adlar = (durum) => s.scope.filter((m) => m.status === durum).map((m) => m.name).join(", ");
  const okunanOlcu = miktarYazisi(s.offer.quantity);
  return [
    ["Ölçü", okunanOlcu ?? (s.quantity ? `${miktarYazisi({ value: s.quantity })} ${birim} (sen yazdın)` : null)],
    ["Malzeme", s.offer.materials.join(", ")],
    ["Fiyata dahil", { malzeme_dahil: "Malzeme ve işçilik", sadece_iscilik: "Sadece işçilik" }[s.offer.price_basis]],
    ["KDV", { dahil: "Dahil", haric: "Hariç" }[s.vat]],
    ["Ödeme", s.payment_terms],
    ["Süre", s.duration],
    ["Garanti", s.offer.warranty_years != null && s.warranty],
    ["Dahil yazılan", adlar("dahil")],
    ["Hariç yazılan", adlar("haric")],
  ].filter(([, deger]) => deger);
}

// Backend uyarılarından "yazılmamış" diyenler eksikler listesinde zaten var, iki kez gösterilmez
export const digerUyarilar = (s) => s.warnings.filter((u) => !/yazılmamış|toplam tutar yok/.test(u));

// Teklifte yazılmayanlar tek mesajda sorulur. s: /teklif-kontrol cevabı. Eksik yoksa null
export function eksikSorulari(s) {
  const kalemler = s.scope.filter((m) => m.status === "yazilmamis");
  return [
    s.total == null && "Toplam fiyat ne kadar?",
    malzemeYok(s) && "Malzemenin markası ve modeli ne?",
    ...kalemler.filter((m) => !m.optional).map((m) => `${m.name} fiyata dahil mi, değilse ne kadar?`),
    ...kalemler.filter((m) => m.optional).map((m) => `Gerekirse ${m.name.charAt(0).toLocaleLowerCase("tr-TR")}${m.name.slice(1)} ne kadar tutar?`),
    s.vat === "belirtilmemis" && "Fiyata KDV dahil mi?",
    s.duration == null && "İş kaç günde biter?",
    s.offer.warranty_years == null && "İşçilik garantisi kaç yıl, yazılı verir misin?",
    s.payment_terms == null && "Ödeme nasıl olacak?",
  ].filter(Boolean);
}

// Karşılaştırmada karar vermeden önce sorulacaklar: "A'ya KDV ve garanti, B'ye ödeme şartı". Hepsi yazılıysa null
const HARF_EKI = { A: "A'ya", B: "B'ye", C: "C'ye" };
export function karsilastirmaSorulari(k) {
  const parcalar = k.offers
    .map((o) => [
      o.name,
      [o.vat === "belirtilmemis" && "KDV", o.warranty === "Yazılmamış" && "garanti", o.payment === "Belirtilmedi" && "ödeme şartı"].filter(Boolean),
    ])
    .filter(([, konular]) => konular.length > 0)
    .map(([ad, konular]) => `${HARF_EKI[ad]} ${konular.join(", ").replace(/, ([^,]*)$/, " ve $1")}`);
  return parcalar.length > 0 ? parcalar.join(", ") : null;
}

export function eksikMesaji(s) {
  const sorular = eksikSorulari(s);
  if (sorular.length === 0) return null;
  return `Merhaba, teklifin için teşekkürler. Karar vermeden önce şunları yazar mısın?\n\n${sorular.map((q, i) => `${i + 1}. ${q}`).join("\n")}\n\nTeşekkürler.`;
}
