// Ustaya gönderilen hazır mesajların kuralları. Çalıştırma: npm test (frontend klasöründe)
import assert from "node:assert/strict";
import { test } from "node:test";
import { digerUyarilar, eksikAdlari, eksikMesaji, eksikSorulari, karsilastirmaSorulari, kararSatiri, malzemeYazisi, okunanlar, ustaMesaji } from "../src/mesaj.js";

const soru = (question) => ({ question, if_no: "Sor." });
const paket = { materials: ["10 mm AC4 laminat", "Nem bariyerli şilte"], rows: [{ cost: { min: 16200, max: 23800 } }] };
const rapor = {
  scope: "Salona laminat döşenmesi.",
  quantity: { value: 25, unit: "m2" },
  price_basis: "malzeme_dahil",
  packages: [paket],
  contractor_questions: [soru("Süpürgelik dahil mi?")],
  extra_questions: [soru("Zemin kontrol edilecek mi?")],
};
const teklif = (alanlar) => ({
  total: 17500, vat: "haric", duration: "2 gün", payment_terms: "İş bitince", scope: [], offer: { warranty_years: 1 }, ...alanlar,
});

test("ilk mesajda miktar, malzeme ve sorular var, fiyat tahmini yok", () => {
  const m = ustaMesaji(rapor, paket);
  assert.match(m, /Miktar: 25 m²/);
  assert.match(m, /Malzeme: 10 mm AC4 laminat, nem bariyerli şilte/);
  assert.match(m, /1\. Zemin kontrol edilecek mi\?\n2\. Süpürgelik dahil mi\?/);
  assert.doesNotMatch(m, /TL|16\.?200|23\.?800/);
});

test("malzemeyi kullanıcı alacaksa malzeme istenmez", () => {
  const m = ustaMesaji({ ...rapor, price_basis: "sadece_iscilik" }, paket);
  assert.match(m, /Malzemeyi ben alacağım/);
  assert.doesNotMatch(m, /Malzeme: /);
});

test("miktarı ve paketi olmayan işte boş satır kalmaz", () => {
  const m = ustaMesaji({ scope: "Duşakabin değişimi.", quantity: { value: null, unit: null } }, undefined);
  assert.equal(m, "Merhaba, şu iş için teklif almak istiyorum:\n\nDuşakabin değişimi.\n\nTeşekkürler.");
});

test("malzeme adındaki kodlar küçültülmez", () => {
  assert.equal(malzemeYazisi({ materials: ["70 mm profil", "Low-E ısıcam", "C2 yapıştırıcı", "Astar"] }), "70 mm profil, Low-E ısıcam, C2 yapıştırıcı, astar");
});

test("eksiksiz teklifte mesaj yok", () => {
  assert.equal(eksikMesaji(teklif({})), null);
});

test("teklifte yazılmayanlar tek mesajda sorulur, dahil ve hariç olanlar sorulmaz", () => {
  const s = teklif({
    vat: "belirtilmemis",
    offer: { warranty_years: null },
    scope: [
      { name: "Süpürgelik", status: "dahil", optional: false },
      { name: "Şap", status: "haric", optional: false },
      { name: "Kapı altı kesimi", status: "yazilmamis", optional: false },
      { name: "Zemin tesviyesi", status: "yazilmamis", optional: true },
    ],
  });
  assert.deepEqual(eksikSorulari(s), [
    "Kapı altı kesimi fiyata dahil mi, değilse ne kadar?",
    "Gerekirse zemin tesviyesi ne kadar tutar?",
    "Fiyata KDV dahil mi?",
    "İşçilik garantisi kaç yıl, yazılı verir misin?",
  ]);
  assert.match(eksikMesaji(s), /4\. İşçilik garantisi/);
});

test("ekranda işaretlenen boşluklar kısa adla yazılır, gerekirse kalemi eksik sayılmaz", () => {
  const s = teklif({
    vat: "belirtilmemis",
    offer: { warranty_years: null, materials: [] },
    scope: [
      { name: "Kapı altı kesimi", status: "yazilmamis", optional: false },
      { name: "Zemin tesviyesi", status: "yazilmamis", optional: true },
    ],
  });
  assert.deepEqual(eksikAdlari(s), ["Malzemenin markası", "Kapı altı kesimi", "KDV", "Garanti"]);
  assert.equal(eksikSorulari(s)[0], "Malzemenin markası ve modeli ne?");
});

test("sadece işçilik teklifinde malzeme markası sorulmaz", () => {
  assert.deepEqual(eksikAdlari(teklif({ offer: { warranty_years: 1, materials: [], price_basis: "sadece_iscilik" } })), []);
});

test("eksikler listesinde olan uyarı ikinci kez yazılmaz", () => {
  const uyarilar = ["Garanti yazılmamış, sor.", "Kapora %60, yüksek. İşin yarısından fazlasını peşin ödeme."];
  assert.deepEqual(digerUyarilar({ warnings: uyarilar }), [uyarilar[1]]);
});

test("karşılaştırmada her teklife sorulacaklar yazılır, hepsi yazılıysa satır çıkmaz", () => {
  const tam = { vat: "haric", warranty: "2 yıl", payment: "İş bitince" };
  const k = { offers: [{ ...tam, name: "A", vat: "belirtilmemis", warranty: "Yazılmamış" }, { ...tam, name: "B", payment: "Belirtilmedi" }, { ...tam, name: "C" }] };
  assert.equal(karsilastirmaSorulari(k), "A'ya KDV ve garanti, B'ye ödeme şartı");
  assert.equal(karsilastirmaSorulari({ offers: [{ ...tam, name: "A" }] }), null);
});

const NORMAL = { level: "normal", label: "Normal", text: "Toplam beklediğimiz aralıkta." };

test("eksik kalem varken karar yeşil değildir", () => {
  assert.deepEqual(kararSatiri(NORMAL, 5), { seviye: "eksik", baslik: "Fiyat aralıkta ama 5 kalem yazmıyor.", yazi: "Kabul etmeden önce sor." });
  assert.equal(kararSatiri(NORMAL, 0).seviye, "normal");
});

test("ucuz paket uyarısı ve pahalı kararı eksik kalem yüzünden kaybolmaz", () => {
  const altinda = kararSatiri({ ...NORMAL, text: "Fiyat Orta paketin altında. Malzemenin Orta paket olduğunu yazılı iste." }, 2);
  assert.equal(altinda.seviye, "eksik");
  assert.match(altinda.yazi, /Orta paketin altında.*2 kalem de yazmıyor/);
  assert.deepEqual(kararSatiri({ level: "pahali", label: "Pahalı", text: "Aralığın %34 üstünde." }, 3), {
    seviye: "pahali", baslik: "Pahalı.", yazi: "Aralığın %34 üstünde.",
  });
});

test("tekliften okunanlar listelenir, yazmayan bilgi listede yok", () => {
  const s = teklif({
    quantity: 280, warranty: "Yazılmamış",
    offer: { quantity: { value: 280, unit: "m2" }, materials: ["Filli Boya silikonlu"], price_basis: null, warranty_years: null },
    scope: [{ name: "İki kat boya", status: "dahil" }, { name: "Astar", status: "yazilmamis" }],
  });
  assert.deepEqual(okunanlar(s, "m²"), [
    ["Ölçü", "280 m²"], ["Malzeme", "Filli Boya silikonlu"], ["KDV", "Hariç"], ["Ödeme", "İş bitince"], ["Süre", "2 gün"], ["Dahil yazılan", "İki kat boya"],
  ]);
});

test("ölçü teklifte yoksa kullanıcının yazdığı belirtilir", () => {
  const s = teklif({ quantity: 25, offer: { quantity: { value: null, unit: null }, materials: [], warranty_years: null } });
  assert.deepEqual(okunanlar(s, "m²")[0], ["Ölçü", "25 m² (sen yazdın)"]);
});
