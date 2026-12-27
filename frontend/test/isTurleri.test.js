// Arayüzdeki iş listesi fiyat tablosuyla aynı olmalı
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { TABLO_ISLERI } from "../src/isTurleri.js";

const tablo = JSON.parse(readFileSync(new URL("../../fiyatlar/fiyatlar.json", import.meta.url), "utf-8"));

test("tablodaki her iş aynı birimle listede", () => {
  const beklenen = Object.entries(tablo).filter(([, v]) => v?.paketler).map(([key, v]) => [key, v.birim]);
  assert.deepEqual(TABLO_ISLERI.map((i) => [i.key, i.birim]).sort(), beklenen.sort());
});
