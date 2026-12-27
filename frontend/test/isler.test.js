// İş listesi ve toplam bütçe kuralları. Çalıştırma: npm test (frontend klasöründe)
import assert from "node:assert/strict";
import { test } from "node:test";
import { isMaliyeti, raporuEkle, toplamButce } from "../src/isler.js";

const rapor = (min, max) => ({
  recommended_package: "orta",
  packages: [
    { key: "ekonomik", rows: [{ cost: { min: 1, max: 2 } }] },
    { key: "orta", rows: [{ cost: min == null ? null : { min, max } }] },
  ],
});
const ozet = (l) => l.map((i) => [i.metin, Boolean(i.rapor)]);

test("mesajdaki diğer işler sorulmamış olarak arkaya girer", () => {
  const l = raporuEkle([], { no: "r1", metin: "kapı, boya", rapor: rapor(10, 20), digerleri: ["Salon boyası", "Parke"] });
  assert.deepEqual(ozet(l), [["kapı, boya", true], ["Salon boyası", false], ["Parke", false]]);
});

test("bekleyen işin raporu kendi yerine geçer", () => {
  let l = raporuEkle([], { no: "r1", metin: "kapı", rapor: rapor(10, 20), digerleri: ["Boya", "Parke"] });
  l = raporuEkle(l, { no: "r2", hedef: l[1].no, metin: "Boya", rapor: rapor(5, 6) });
  assert.deepEqual(ozet(l), [["kapı", true], ["Boya", true], ["Parke", false]]);
});

test("bekleyen iş formdan gönderilince ikinci kez eklenmez", () => {
  let l = raporuEkle([], { no: "r1", metin: "kapı", rapor: rapor(10, 20), digerleri: ["Boya"] });
  l = raporuEkle(l, { no: "r2", hedef: null, metin: "boya ", rapor: rapor(5, 6) });
  assert.equal(l.length, 2);
});

test("aynı iş ölçüyle tekrar sorulunca toplam iki kez sayılmaz", () => {
  let l = raporuEkle([], { no: "r1", metin: "kapı ve boya", rapor: rapor(null), digerleri: ["Boya"] });
  l = raporuEkle(l, { no: "r2", hedef: "r1", metin: "4 kapı ve boya", rapor: rapor(10, 20), digerleri: ["Salon boyası"] });
  assert.deepEqual(ozet(l), [["4 kapı ve boya", true], ["Salon boyası", false]]);
  assert.deepEqual(toplamButce(l), { min: 10, max: 20, sayi: 1, eksik: 1 });
});

test("düzenlenen cümlede başka iş yoksa bekleyen iş sessizce silinmez", () => {
  let l = raporuEkle([], { no: "r1", metin: "kapı ve boya", rapor: rapor(10, 20), digerleri: ["Boya"] });
  l = raporuEkle(l, { no: "r2", hedef: "r1", metin: "4 kapı", rapor: rapor(10, 20) });
  assert.deepEqual(ozet(l), [["4 kapı", true], ["Boya", false]]);
  // Bekleyen iş yeni rapora bağlanır, sonraki düzenlemede yenisiyle değişebilir
  l = raporuEkle(l, { no: "r3", hedef: "r2", metin: "4 kapı ve salon boyası", rapor: rapor(10, 20), digerleri: ["Salon boyası"] });
  assert.deepEqual(ozet(l), [["4 kapı ve salon boyası", true], ["Salon boyası", false]]);
});

test("başka bir iş sona eklenir, bekleyenler durur", () => {
  let l = raporuEkle([], { no: "r1", metin: "kapı", rapor: rapor(10, 20), digerleri: ["Boya"] });
  l = raporuEkle(l, { no: "r2", hedef: null, metin: "Fayans", rapor: rapor(1, 1) });
  assert.deepEqual(ozet(l), [["kapı", true], ["Boya", false], ["Fayans", true]]);
});

test("toplam seçili pakete göre değişir", () => {
  const [is] = raporuEkle([], { no: "r1", metin: "kapı", rapor: rapor(10, 20) });
  assert.deepEqual(isMaliyeti(is), { min: 10, max: 20 });
  assert.deepEqual(toplamButce([{ ...is, paket: "ekonomik" }]), { min: 1, max: 2, sayi: 1, eksik: 0 });
});

test("fiyatlı iş yoksa toplam yok", () => {
  assert.equal(toplamButce([{ rapor: { packages: [] }, paket: null }]), null);
});

test("aynı cümle tekrar sorulunca iş ikinci kez eklenmez, teklifleri kalır", () => {
  const rapor = { recommended_package: "orta" };
  const liste = [{ no: "r1", metin: "25 m² laminat", rapor, paket: "iyi", teklifler: [{ total: 1 }], ana: null }];
  const yeni = raporuEkle(liste, { no: "r2", hedef: null, metin: " 25 M² laminat ", rapor });
  assert.deepEqual(yeni.map((i) => [i.no, i.teklifler.length]), [["r2", 1]]);
});
