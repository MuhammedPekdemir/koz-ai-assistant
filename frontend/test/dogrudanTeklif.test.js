// "Teklifim var" girişi: seçilen iş ve ölçü teklif kontrolüne nasıl gider
import assert from "node:assert/strict";
import { test } from "node:test";
import { BOS_TASLAK, olcuyuOku, taslagiOku, taslagiSil, taslagiYaz, teklifRaporu } from "../src/dogrudanTeklif.js";

test("ölçü Türkçe yazımla okunur", () => {
  assert.deepEqual(["25", "25,5", "1.250", " 4 "].map(olcuyuOku), [25, 25.5, 1250, 4]);
});

test("boş, sıfır ya da okunamayan ölçü gönderilmez", () => {
  assert.deepEqual(["", "0", ",", "1,2,3", undefined].map(olcuyuOku), [null, null, null, null, null]);
});

test("işin birimi tablodan gelir", () => {
  const r = teklifRaporu({ is: "ic_kapi", olcu: "4" });
  assert.equal(r.job_type, "ic_kapi");
  assert.deepEqual(r.quantity, { value: 4, unit: "adet" });
});

test("tabloda olmayan iş rapor olmadan kontrol edilmez", () => {
  assert.equal(teklifRaporu({ is: "baska", olcu: "" }), null);
  assert.equal(teklifRaporu(BOS_TASLAK), null);
});

test("taslak sekmede saklanır, çıkışta silinir", () => {
  const depo = new Map();
  globalThis.sessionStorage = { getItem: (k) => depo.get(k) ?? null, setItem: (k, v) => depo.set(k, v), removeItem: (k) => depo.delete(k) };
  taslagiYaz({ is: "boya", olcu: "100", teklifler: [{ total: 1 }] });
  assert.equal(taslagiOku().is, "boya");
  taslagiSil();
  assert.deepEqual(taslagiOku(), BOS_TASLAK);
  delete globalThis.sessionStorage;
});
