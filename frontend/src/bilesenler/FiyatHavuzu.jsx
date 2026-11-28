import { useEffect, useState } from "react";
import { istek } from "../api.js";
import { tl } from "./RaporParcalari.jsx";

const PAKET_ADLARI = { ekonomik: "Ekonomik", orta: "Orta", iyi: "İyi" };
const KDV_YAZISI = { dahil: "KDV dahil", haric: "KDV hariç", belirtilmemis: "KDV belirtilmemiş" };
const sayi = (n) => n.toLocaleString("tr-TR");

// Kullanıcıların girdiği fiyatların ortancası (İstanbul). En az 5 kayıt yoksa ortanca gösterilmez, tablodaki fiyat geçerli.
// İşte hiç gerçek kayıt yokken örnek veri gösterilir ve "Örnek veri" etiketi çıkar.
export function HavuzKutusu({ isTuru, paket, fiyatTemeli, miktar }) {
  const [o, setO] = useState(null);

  useEffect(() => {
    let iptal = false;
    const sorgu = new URLSearchParams({ is_turu: isTuru, paket, fiyat_temeli: fiyatTemeli });
    if (miktar) sorgu.set("miktar", miktar);
    istek(`/fiyat-havuzu?${sorgu}`)
      .then((veri) => !iptal && setO(veri))
      .catch(() => !iptal && setO(null));
    return () => {
      iptal = true;
    };
  }, [isTuru, paket, fiyatTemeli, miktar]);

  if (!o?.text) return null;
  const ornek = o.sample && <span className="etiket ornek-etiket">Örnek veri</span>;
  if (!o.shown) {
    return (
      <p className="havuz-kutu bos">
        {o.text} {ornek}
      </p>
    );
  }
  return (
    <div className="havuz-kutu">
      <span className="havuz-baslik">
        {o.text} {ornek}
      </span>
      <span className="havuz-fiyat">
        <strong>{tl(o.median_unit)}/{o.unit}</strong>
        <span>ortanca{o.median_total != null && `, ${sayi(miktar)} ${o.unit} için yaklaşık ${tl(o.median_total)}`}</span>
      </span>
      <span className="havuz-not">
        KDV hariç, ek kalemler düşülmüş.{o.removed > 0 && ` ${o.removed} uç değer hesaba katılmadı.`}
      </span>
    </div>
  );
}

let ilceler = null;

// Eklenen kayıtların parmak izi (iş, paket, miktar, toplam, tarih) tarayıcıda tutulur. Sunucudaki tekrar kontrolüyle
// aynı anahtar, ilçe hariç. Aynı teklif ya da özet tekrar açılınca düğme "Havuza eklendi" olarak pasif görünür.
const IZ_ANAHTARI = "kozHavuzIzleri";
const izleriOku = () => {
  try {
    const l = JSON.parse(localStorage.getItem(IZ_ANAHTARI));
    return Array.isArray(l) ? l : [];
  } catch {
    return [];
  }
};
function iziYaz(k) {
  const iz = { is_turu: k.is_turu, paket: k.paket, miktar: k.miktar, toplam: k.toplam, tarih: k.tarih };
  try {
    localStorage.setItem(IZ_ANAHTARI, JSON.stringify([...izleriOku(), iz].slice(-100)));
  } catch {
    // Tarayıcı izin vermezse düğme sadece bu sayfada pasif kalır
  }
}
const eklenmisMi = (k) => izleriOku().some((iz) => ["is_turu", "paket", "miktar", "toplam", "tarih"].every((a) => iz[a] === k[a]));

// "Bu fiyatı havuza ekle (isimsiz)": iş, paket, miktar, toplam, KDV ve tarih ekrandan dolu gelir, kullanıcı sadece ilçeyi seçer.
// Ad, usta adı ve telefon gönderilmez.
export function HavuzaEkle({ kayit, birim }) {
  const [acik, setAcik] = useState(false);
  const [liste, setListe] = useState(ilceler ?? []);
  const [ilce, setIlce] = useState("");
  const [durum, setDurum] = useState("");
  const [hata, setHata] = useState("");
  const [not, setNot] = useState("");
  const anahtar = JSON.stringify(kayit);
  const bugun = new Date().toLocaleDateString("sv-SE");

  // Tutar ya da paket değişirse yeni fiyat sayılır, tekrar eklenebilir
  useEffect(() => {
    setDurum("");
    setHata("");
    setNot("");
  }, [anahtar]);

  useEffect(() => {
    if (!acik || ilceler) return;
    istek("/fiyat-havuzu/ilceler")
      .then((l) => {
        ilceler = l;
        setListe(l);
      })
      .catch((e) => setHata(e.message));
  }, [acik]);

  if (!kayit.toplam || !kayit.miktar) return null;
  if (durum === "eklendi" || eklenmisMi({ ...kayit, tarih: bugun })) {
    return (
      <p className="havuz-eklendi yazdirma-yok">
        <button type="button" className="metin-dugme havuz-ekle-ac" disabled>Havuza eklendi</button>
        {not && <span>{not}</span>}
      </p>
    );
  }
  if (!acik) {
    return (
      <button type="button" className="metin-dugme havuz-ekle-ac yazdirma-yok" onClick={() => setAcik(true)}>
        Bu fiyatı havuza ekle (isimsiz)
      </button>
    );
  }

  async function ekle(e) {
    e.preventDefault();
    if (!ilce) return setHata("İlçeyi seç.");
    setDurum("gonderiliyor");
    setHata("");
    try {
      const gonderilen = { ...kayit, ilce, tarih: bugun };
      const cevap = await istek("/fiyat-havuzu", { method: "POST", json: gonderilen });
      iziYaz(gonderilen);
      setNot(cevap.duplicate ? cevap.message : "");
      setDurum("eklendi");
    } catch (e) {
      setDurum("");
      setHata(e.message);
    }
  }

  return (
    <form className="havuz-ekle yazdirma-yok" onSubmit={ekle}>
      <p className="havuz-ekle-ozet">
        {PAKET_ADLARI[kayit.paket]} paket · {sayi(kayit.miktar)} {birim} · {tl(kayit.toplam)}, {KDV_YAZISI[kayit.kdv]} ·{" "}
        {new Date().toLocaleDateString("tr-TR")}
      </p>
      <div className="havuz-ekle-satir">
        <label>
          <span>İlçe</span>
          <select value={ilce} onChange={(e) => setIlce(e.target.value)}>
            <option value="">Seç</option>
            {liste.map((i) => <option key={i} value={i}>{i}</option>)}
          </select>
        </label>
        <button type="submit" className="dugme-cizgili" disabled={durum === "gonderiliyor"}>
          {durum === "gonderiliyor" ? "Ekleniyor..." : "Ekle"}
        </button>
        <button type="button" className="metin-dugme" onClick={() => setAcik(false)}>Vazgeç</button>
      </div>
      <p className="havuz-ekle-not">Adın, ustanın adı ve telefonu kaydedilmez. Fiyat diğer kullanıcılara ortanca olarak gösterilir.</p>
      {hata && <p className="hata" role="alert">{hata}</p>}
    </form>
  );
}
