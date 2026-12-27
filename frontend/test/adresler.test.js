// Adresler ve arıza bölümü ayarı
import assert from "node:assert/strict";
import { test } from "node:test";
import { adresiCoz } from "../src/adresler.js";
import { ARIZA_ACIK, EK_BOLUMLER_ACIK } from "../src/ayarlar.js";

test("iki girişin kendi adresi var, iş seçili link okunur", () => {
  assert.equal(adresiCoz("#/yeni-is", false).yol, "/yeni-is");
  const a = adresiCoz("#/teklif?is=boya", false);
  assert.equal(a.yol, "/teklif");
  assert.equal(a.sorgu.get("is"), "boya");
});

test("arıza kapalıyken #/ariza ana ekrana gider", () => {
  assert.deepEqual([adresiCoz("#/ariza", false).yol, adresiCoz("#/ariza", false).kapali], ["/", true]);
  assert.equal(adresiCoz("#/ariza?metin=musluk", false).yol, "/");
});

test("arıza kapalı, hesap açıkken eski rapor açılır", () => {
  const a = adresiCoz("#/ariza?rapor=12", false, true);
  assert.deepEqual([a.yol, a.sorgu.get("rapor"), a.kapali], ["/ariza", "12", false]);
});

test("ayar açılınca arıza sayfası geri gelir", () => {
  assert.equal(adresiCoz("#/ariza", true).yol, "/ariza");
  assert.equal(typeof ARIZA_ACIK, "boolean");
});

test("bilinmeyen adres ana sayfadır", () => {
  assert.equal(adresiCoz("", false).yol, "/");
  assert.equal(adresiCoz("#/yok", false).yol, "/");
});

test("ek bölümler kapalıyken hesap ve anlaşma sayfaları ana sayfaya gider", () => {
  for (const yol of ["#/giris", "#/hesabim", "#/anlasmalar", "#/ariza?rapor=12"]) {
    assert.deepEqual([adresiCoz(yol, false, false).yol, adresiCoz(yol, false, false).kapali], ["/", true], yol);
  }
  assert.equal(adresiCoz("#/hesabim", false, true).yol, "/hesabim");
  assert.equal(EK_BOLUMLER_ACIK, false);
});
