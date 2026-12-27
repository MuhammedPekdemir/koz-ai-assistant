// KVKK metni ve kullanım koşulları: zorunlu başlıklar, eksik bilginin görünmesi, yazım kuralı
import assert from "node:assert/strict";
import { test } from "node:test";
import { adresiCoz } from "../src/adresler.js";
import { EKSIK, kosullar, kvkkMetni, yasalEksikler } from "../src/yasal.js";

const DOLU = { sorumlu: "Örnek Kişi", eposta: "ornek@ornek.test", barindirma: "Örnek bulut", aktarimDayanagi: "örnek dayanak", tarih: "1 Ocak 2027" };
const duz = (bolumler) => JSON.stringify(bolumler);

test("metinde Aydınlatma Tebliği'nin istediği bilgiler var", () => {
  const m = duz(kvkkMetni(DOLU));
  for (const parca of ["Örnek Kişi", "ornek@ornek.test", "5/2-c", "5/2-f", "otomatik yolla", "Anthropic (ABD)", "Google (ABD)", "Örnek bulut", "örnek dayanak", "30 gün", "11. maddesine"]) {
    assert.ok(m.includes(parca), parca);
  }
  // Kanunun 11. maddesindeki sekiz hak
  assert.equal(kvkkMetni(DOLU).find((b) => b.baslik === "Hakların").liste.length, 8);
  assert.ok(!m.includes(EKSIK));
});

test("boş bilgi uydurulmaz, sayfada işaretli görünür", () => {
  const bos = { sorumlu: "", eposta: " ", barindirma: "", aktarimDayanagi: "" };
  assert.equal(yasalEksikler(bos, false).length, 4);
  assert.ok(duz(kvkkMetni(bos)).includes(EKSIK));
  assert.ok(duz(kosullar(bos)).includes(EKSIK));
  assert.deepEqual(yasalEksikler(DOLU, false), []);
});

test("hesap açılırsa metnin yeniden yazılması gerektiği görünür", () => {
  assert.deepEqual(yasalEksikler(DOLU, true), ["hesap açıkken saklanan bilgiler"]);
});

test("yasal sayfaların adresi var, metinde noktalı virgül yok", () => {
  assert.equal(adresiCoz("#/kvkk", false, false).yol, "/kvkk");
  assert.equal(adresiCoz("#/kosullar", false, false).yol, "/kosullar");
  assert.ok(!(duz(kvkkMetni(DOLU)) + duz(kosullar(DOLU))).includes(";"));
});
