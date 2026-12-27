// Backend'e istek atan ortak yardımcılar. Oturum eski arayüzle aynı yerde tutulur ("kozOturum").
import { EK_BOLUMLER_ACIK } from "./ayarlar.js";

const ANAHTAR = "kozOturum";

// Hesap bölümü kapalıyken tarayıcıda eski oturum kalsa da girişsiz sayılır
export function oturumuOku() {
  if (!EK_BOLUMLER_ACIK) return null;
  try {
    return JSON.parse(localStorage.getItem(ANAHTAR));
  } catch {
    return null;
  }
}

export function oturumuYaz(oturum) {
  if (oturum) localStorage.setItem(ANAHTAR, JSON.stringify(oturum));
  else localStorage.removeItem(ANAHTAR);
}

// Yeni iş ekranından arızaya yönlendirirken eklenen fotoğraf (adres çubuğuna dosya konamaz, bellekte tutulur)
let bekleyenFoto = null;
export const fotoyuAktar = (dosya) => {
  bekleyenFoto = dosya ?? null;
};
export const aktarilanFoto = () => bekleyenFoto;
export const aktarilanFotoyuSil = () => {
  bekleyenFoto = null;
};

function basliklar() {
  const b = {};
  const oturum = oturumuOku();
  if (oturum?.token) b.Authorization = `Bearer ${oturum.token}`;
  return b;
}

function formVerisi(form) {
  const govde = new FormData();
  for (const [ad, deger] of Object.entries(form)) {
    if (Array.isArray(deger)) deger.forEach((d) => govde.append(ad, d));
    else if (deger !== undefined && deger !== null) govde.append(ad, deger);
  }
  return govde;
}

const SORUN = "Şu an bir sorun yaşıyoruz. Biraz sonra tekrar dene.";

// Sunucu tarafı hatalar (500 ve üstü) teknik yazı içerir; müşteriye sade bir cümle gösterilir
function hataYap(durum, detay) {
  if (durum === 401) oturumuYaz(null);
  const hata = new Error(durum < 500 && typeof detay === "string" ? detay : SORUN);
  hata.durum = durum;
  return hata;
}

async function gonder(yol, secenekler) {
  try {
    return await fetch(yol, secenekler);
  } catch {
    throw new Error("Bağlantı kurulamadı. İnternetini kontrol edip tekrar dene.");
  }
}

// form verilirse FormData olarak gönderilir; diziler (sorular, cevaplar) tekrar eden alan olur.
// json verilirse gövde JSON olur (teklif karşılaştırma)
export async function istek(yol, { method = "GET", form, json } = {}) {
  const b = basliklar();
  let govde;
  if (form) {
    govde = formVerisi(form);
  } else if (json !== undefined) {
    b["Content-Type"] = "application/json";
    govde = JSON.stringify(json);
  }
  const cevap = await gonder(yol, { method, headers: b, body: govde });
  const veri = await cevap.json().catch(() => null);
  if (!cevap.ok) throw hataYap(cevap.status, veri?.detail);
  return veri;
}

// Rapor akışı (/yeni-islem/akis): sunucu satır satır JSON yollar. {"asama": n} gelince onAsama(n) çağrılır,
// {"rapor": ...} gelince rapor döner, {"hata": ..., "durum": ...} gelince hata atılır.
// Tarayıcı akışı okuyamıyorsa cevap bitince bir kerede işlenir.
export async function raporAkisi(yol, form, onAsama) {
  const cevap = await gonder(yol, { method: "POST", headers: basliklar(), body: formVerisi(form) });
  if (!cevap.ok) {
    const veri = await cevap.json().catch(() => null);
    throw hataYap(cevap.status, veri?.detail);
  }
  let sonuc = null;
  const isle = (satir) => {
    if (!satir.trim()) return;
    let olay;
    try {
      olay = JSON.parse(satir);
    } catch {
      return;
    }
    if (olay.hata) throw hataYap(olay.durum ?? 502, olay.hata);
    if (olay.asama) onAsama?.(olay.asama);
    if (olay.rapor) sonuc = olay.rapor;
  };
  try {
    if (cevap.body?.getReader) {
      const okuyucu = cevap.body.getReader();
      const cozucu = new TextDecoder();
      let tampon = "";
      for (;;) {
        const { done, value } = await okuyucu.read();
        if (done) break;
        tampon += cozucu.decode(value, { stream: true });
        const satirlar = tampon.split("\n");
        tampon = satirlar.pop();
        satirlar.forEach(isle);
      }
      isle(tampon + cozucu.decode());
    } else {
      (await cevap.text()).split("\n").forEach(isle);
    }
  } catch (e) {
    // Sunucunun yolladığı hata olduğu gibi, akış yarıda koptuysa sade cümle
    if (e.durum) throw e;
    throw new Error("Bağlantı koptu. İnternetini kontrol edip tekrar dene.");
  }
  if (!sonuc) throw hataYap(502);
  return sonuc;
}
