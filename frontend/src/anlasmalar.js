// Kayıtlı anlaşmalar. Giriş yapan kullanıcınınki sunucuda (Anlasmalar tablosu), girişsiz kullanıcınınki bu tarayıcıda.
// İki yerde de kayıt aynı biçimde: { id, zaman, baslik, toplam, girdi, ek_isler: [{ ad, tutar, tarih }], teslim: { tamam, eksik, aciklama } | null }
import { istek, oturumuOku } from "./api.js";

const YEREL = "kozAnlasmalar";
const MAKS_YEREL = 20;

export const girisli = () => Boolean(oturumuOku()?.token);

function yereliOku() {
  try {
    const liste = JSON.parse(localStorage.getItem(YEREL));
    return Array.isArray(liste) ? liste : [];
  } catch {
    return [];
  }
}

export const yerelAnlasmaVar = () => yereliOku().length > 0;

function yereleYaz(liste) {
  try {
    localStorage.setItem(YEREL, JSON.stringify(liste.slice(0, MAKS_YEREL)));
  } catch {
    throw new Error("Bu tarayıcı kayıt yapmaya izin vermiyor. Giriş yapıp kaydedebilirsin.");
  }
}

export async function anlasmalariOku() {
  return girisli() ? istek("/anlasmalar") : yereliOku();
}

// girdi: /anlasma-ozeti'ye giden alanlar, ozet: onun cevabı (girişsizde başlık ve toplam buradan)
// eski: aynı özet az önce kaydedilip değiştirildiyse o kayıt. Yenisi onun yerine geçer, listede iki kez durmaz
export async function anlasmayiKaydet(girdi, ozet, eski) {
  if (girisli()) {
    const yeni = await istek("/anlasmalar", { method: "POST", json: girdi });
    if (eski) await anlasmayiSil(eski);
    return yeni;
  }
  const kayit = {
    id: `y${Date.now()}`,
    zaman: new Date().toISOString(),
    baslik: ozet.title,
    toplam: girdi.toplam ? Number(girdi.toplam) : null,
    girdi,
    ek_isler: [],
    teslim: null,
  };
  yereleYaz([kayit, ...yereliOku().filter((k) => k.id !== eski?.id)]);
  return kayit;
}

export async function ekIsleriEkle(kayit, ekler) {
  if (girisli()) return istek(`/anlasmalar/${kayit.id}/ek-isler`, { method: "POST", json: ekler });
  const guncel = { ...kayit, ek_isler: [...kayit.ek_isler, ...ekler] };
  yereleYaz(yereliOku().map((k) => (k.id === kayit.id ? guncel : k)));
  return guncel;
}

export async function teslimiKaydet(kayit, teslim) {
  if (girisli()) await istek(`/anlasmalar/${kayit.id}/teslim`, { method: "PUT", json: teslim });
  else yereleYaz(yereliOku().map((k) => (k.id === kayit.id ? { ...k, teslim } : k)));
}

export async function anlasmayiSil(kayit) {
  if (girisli()) await istek(`/anlasmalar/${kayit.id}`, { method: "DELETE" });
  else yereleYaz(yereliOku().filter((k) => k.id !== kayit.id));
}

export const ekIsToplami = (kayit) => kayit.ek_isler.reduce((t, e) => t + e.tutar, 0);
