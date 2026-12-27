// Yeni iş ekranındaki iş listesi: bir mesajda birkaç iş yazılınca ya da "Başka bir işim var" denince büyür.
// Sekme açık kaldıkça saklanır (sessionStorage), sayfa yenilenince ya da başka ekrana geçince rapor kaybolmaz.
// İş: { no, metin, rapor, paket, teklifler, ana }. rapor null ise fiyatı henüz sorulmamış, ana: hangi işin mesajından çıktığı
const ANAHTAR = "kozIsler";
const MAKS_IS = 12;

export function isleriOku() {
  try {
    const liste = JSON.parse(sessionStorage.getItem(ANAHTAR));
    return Array.isArray(liste) ? liste : [];
  } catch {
    return [];
  }
}

export function isleriYaz(liste) {
  try {
    sessionStorage.setItem(ANAHTAR, JSON.stringify(liste.slice(-MAKS_IS)));
  } catch {
    // Tarayıcı izin vermezse liste sadece ekranda durur
  }
}

// Çıkışta ve hesap silinince: aynı sekmeyi kullanan başka biri görmesin
export function isleriSil() {
  try {
    sessionStorage.removeItem(ANAHTAR);
  } catch {}
}

const sade = (m) => m.trim().toLocaleLowerCase("tr-TR");

// Yeni raporu listeye koyar. hedef: yerine geçeceği iş (bekleyen iş ya da ölçüsü düzeltilip tekrar sorulan iş), yoksa sona eklenir.
// digerleri: aynı mesajdaki diğer işler, fiyatı sorulmamış olarak hemen arkasına girer
export function raporuEkle(liste, { no, hedef: istenen, metin, rapor, digerleri = [] }) {
  // Aynı cümle tekrar gönderildiyse aynı iştir: listede ikinci kez yer alıp toplam bütçeye iki kez girmez
  const ayni = istenen == null && sade(metin) ? liste.find((i) => sade(i.metin) === sade(metin)) : undefined;
  const hedef = istenen ?? ayni?.no;
  const is = { no, metin, rapor, paket: rapor.recommended_package ?? null, teklifler: ayni?.teklifler ?? [], ana: null };
  // Tekrar sorulan işin önceki mesajından çıkan ve henüz sorulmamış işler yenileriyle değişir.
  // Yeni cevapta başka iş yoksa kalırlar: kullanıcı cümleyi kısalttı diye bekleyen iş sessizce silinmesin
  const yenilenir = hedef != null && digerleri.length > 0;
  const kalan = liste
    .filter((i) => i.no === hedef || i.rapor || i.ana !== hedef || !yenilenir)
    .map((i) => (hedef != null && i.ana === hedef ? { ...i, ana: no } : i));
  const varOlan = new Set(kalan.filter((i) => i.no !== hedef).map((i) => sade(i.metin)));
  const bekleyen = digerleri
    .filter((d) => !varOlan.has(sade(d)) && sade(d) !== sade(metin))
    .map((d, i) => ({ no: `${no}-${i}`, metin: d, rapor: null, paket: null, teklifler: [], ana: no }));
  const sira = kalan.findIndex((i) => i.no === hedef);
  if (sira < 0) return [...kalan, is, ...bekleyen];
  return [...kalan.slice(0, sira), is, ...bekleyen, ...kalan.slice(sira + 1)];
}

// Raporun üstündeki fiyatla aynı satır: seçili paketin ilk satırı. Miktar yoksa ya da iş tabloda değilse null
export function isMaliyeti(is) {
  const paket = is.rapor?.packages?.find((p) => p.key === is.paket);
  return paket?.rows[0]?.cost ?? null;
}

export function toplamButce(liste) {
  const maliyetler = liste.map(isMaliyeti);
  const fiyatli = maliyetler.filter(Boolean);
  if (fiyatli.length === 0) return null;
  return {
    min: fiyatli.reduce((t, m) => t + m.min, 0),
    max: fiyatli.reduce((t, m) => t + m.max, 0),
    sayi: fiyatli.length,
    eksik: maliyetler.length - fiyatli.length,
  };
}
