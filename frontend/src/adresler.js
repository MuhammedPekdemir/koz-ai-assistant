// Sayfalar adres çubuğunda # ile tutulur (#/teklif gibi), backend'in /giris ucuyla karışmaz.
// Paylaşılabilen girişler: #/teklif (teklifim var), #/teklif?is=boya (iş seçili), #/yeni-is (teklifim yok)
const YOLLAR = ["/", "/teklif", "/yeni-is", "/ariza", "/giris", "/hesabim", "/anlasmalar", "/kvkk", "/kosullar"];

// Hesap gerektiren sayfalar. Eski arıza raporu da (#/ariza?rapor=12) hesaptan okunur
const EK_YOLLAR = ["/giris", "/hesabim", "/anlasmalar"];

export function adresiCoz(hash, arizaAcik, ekAcik) {
  const [ham, sorguMetni = ""] = hash.replace(/^#/, "").split("?");
  const sorgu = new URLSearchParams(sorguMetni);
  const kapali = ham === "/ariza" ? !arizaAcik && !(ekAcik && sorgu.get("rapor")) : EK_YOLLAR.includes(ham) && !ekAcik;
  if (kapali || !YOLLAR.includes(ham)) return { yol: "/", sorgu: new URLSearchParams(), kapali };
  return { yol: ham, sorgu, kapali: false };
}
