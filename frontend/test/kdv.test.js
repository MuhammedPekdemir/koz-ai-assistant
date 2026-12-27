// KDV'li karşılıklar: pahalı kararındaki not ve rapordaki "ek kalemler ve KDV eklenince" satırı
import assert from "node:assert/strict";
import { test } from "node:test";
import { eklerleToplam, kdvEkle, kdvNotu } from "../src/kdv.js";

const kiyas = (level, ust = 21200) => ({ range: [13800, ust], decision: { level } });

test("KDV yazmayan pahalı teklifte KDV dahil ihtimali söylenir", () => {
  const not = kdvNotu({ vat: "belirtilmemis", total: 28500 }, kiyas("pahali"));
  assert.match(not, /23\.750\sTL, aralığın %12 üstünde/);
  assert.match(kdvNotu({ vat: "belirtilmemis", total: 25000 }, kiyas("pahali")), /beklediğimiz aralıkta/);
});

test("KDV yazıyorsa ya da fiyat pahalı değilse not çıkmaz", () => {
  assert.equal(kdvNotu({ vat: "haric", total: 28500 }, kiyas("pahali")), null);
  assert.equal(kdvNotu({ vat: "belirtilmemis", total: 15000 }, kiyas("normal")), null);
});

test("rapordaki ek kalemler ve KDV toplama eklenir, fiyatı bilinmeyen kalem adıyla yazılır", () => {
  const r = { extra_items: [{ name: "Eski zemin sökümü", cost: [1200, 2500] }, { name: "Süpürgelik", cost: null }] };
  const t = eklerleToplam(r, { min: 13800, max: 21200 });
  assert.deepEqual(t, { aralik: [18000, 28400], eklenen: ["eski zemin sökümü", "%20 KDV"], haric: ["süpürgelik"] });
  assert.equal(eklerleToplam(r, null), null);
  assert.equal(kdvEkle(24000), 28800);
});
