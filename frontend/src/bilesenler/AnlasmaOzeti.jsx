import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { istek, oturumuOku } from "../api.js";
import { anlasmayiKaydet, girisli } from "../anlasmalar.js";
import { HavuzaEkle } from "./FiyatHavuzu.jsx";
import { SiraliListe } from "./RaporParcalari.jsx";

const binlik = (rakamlar) => rakamlar.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
const BIRIM = { m2: "m²", adet: "adet", m: "metre" };

// Toplam alanı sadece rakam alır ve yazarken binlik ayracı koyar (18.000). Backend'e düz rakam gider.
function TutarAlani({ deger, onDegis }) {
  const ref = useRef(null);
  const imlec = useRef(null);
  useLayoutEffect(() => {
    if (imlec.current != null && ref.current) imleciKoy(ref.current, imlec.current);
    imlec.current = null;
  });
  return (
    <input
      ref={ref}
      type="text"
      inputMode="numeric"
      autoComplete="off"
      placeholder="Örnek: 18.000"
      value={binlik(deger)}
      onChange={(e) => {
        const el = e.target;
        const yazi = el.value;
        let solda = yazi.slice(0, el.selectionStart).replace(/\D/g, "").length;
        let rakamlar = yazi.replace(/\D/g, "");
        // Silinen sadece binlik ayraçsa (18|.500) ayracın solundaki rakam silinir
        if (rakamlar === deger && yazi.length < binlik(deger).length && solda > 0) {
          rakamlar = rakamlar.slice(0, solda - 1) + rakamlar.slice(solda);
          solda -= 1;
        }
        rakamlar = rakamlar.replace(/^0+/, "").slice(0, 9);
        solda = Math.min(solda, rakamlar.length);
        if (rakamlar === deger) {
          // Harf yazıldı: değer değişmez. Yazı burada geri alınır ki imleç sona kaçmasın
          el.value = binlik(deger);
          imleciKoy(el, solda);
          return;
        }
        imlec.current = solda;
        onDegis(rakamlar);
      }}
    />
  );
}

// İmleci soldan "rakam" kadar rakamın sağına koyar (aradaki noktalar sayılmaz)
function imleciKoy(el, rakam) {
  let sayac = 0;
  let i = 0;
  while (i < el.value.length && sayac < rakam) {
    if (/\d/.test(el.value[i])) sayac++;
    i++;
  }
  el.setSelectionRange(i, i);
}

// Ustaya gönderilecek anlaşma özeti. Maddeleri backend şablonla hazırlar (model yazmaz);
// kullanıcı alanları doldurdukça özet yenilenir.
// ilk: teklif kontrolünden gelince toplam, KDV durumu, dahil/yazılmamış kalemler, usta adı, miktar, garanti ve ödeme şartı dolu gelir.
export default function AnlasmaOzeti({ r, paket, ilk, onKapat, donus = "Rapora dön" }) {
  const [usta, setUsta] = useState(ilk?.usta ?? "");
  const [telefon, setTelefon] = useState("");
  const [baslangic, setBaslangic] = useState("");
  const [bitis, setBitis] = useState("");
  const [toplam, setToplam] = useState(ilk?.toplam ?? "");
  const [kdv, setKdv] = useState(ilk?.kdv ?? "belirtilmemis");
  // Ödeme şartı: tekliften gelince ustanın yazdığı şart, kullanıcı serbest metinle değiştirebilir. Boşsa "Belirtilmedi"
  const [odeme, setOdeme] = useState(ilk?.odeme ?? "");
  const [ozet, setOzet] = useState(null);
  const [hata, setHata] = useState("");
  // Toplam beklenenden çok farklıysa WhatsApp'tan önce onay sorulur
  const [onay, setOnay] = useState(false);
  // Tablo dışı işte paket yok: kapsam kalemleri rapordan gelir (k1, k2, ... sırayla), rapordan açılınca hepsi dahil sayılır
  const fiyatsiz = r.job_type === "diger";
  const kapsam = fiyatsiz ? r.scope_items ?? [] : undefined;
  // Tekliften gelince teklifin kıyaslandığı paket (teklifteki malzemeye göre), değilse rapordaki seçili paket
  const ozetPaketi = ilk?.paket ?? paket;
  // Kaydedilen anlaşma: ek iş kontrolü bu alanlarla çalışır. Alan değişince "Kaydedildi" kalkar, tekrar kaydedilebilir
  const [kayit, setKayit] = useState({ durum: "bos" });

  // /anlasma-ozeti'ye giden alanlar. Anlaşma kaydedilirken de aynısı saklanır
  const girdi = useMemo(
    () => ({
      is_turu: r.job_type,
      paket: ozetPaketi ?? undefined,
      ...(fiyatsiz && { kapsam, is_adi: r.job_name ?? "", birim: r.quantity?.unit ?? "" }),
      miktar: ilk?.miktar ?? r.quantity?.value ?? undefined,
      ekler: ilk?.ekler ?? (fiyatsiz ? kapsam.map((_, i) => `k${i + 1}`) : r.extras ?? []),
      netlesecek: ilk?.netlesecek ?? [],
      garanti_yil: ilk?.garanti ?? undefined,
      fiyat_temeli: ilk?.fiyatTemeli ?? r.price_basis ?? "malzeme_dahil",
      baslangic,
      bitis,
      toplam,
      kdv,
      odeme,
      usta_adi: usta,
      telefon,
      kullanici_adi: oturumuOku()?.ad ?? "",
    }),
    [r, ozetPaketi, ilk, usta, telefon, baslangic, bitis, toplam, kdv, odeme],
  );

  useEffect(() => {
    setKayit({ durum: "bos" });
    let iptal = false;
    const zamanlayici = setTimeout(async () => {
      try {
        const o = await istek("/anlasma-ozeti", { method: "POST", form: girdi });
        if (!iptal) {
          setOzet(o);
          setHata("");
        }
      } catch (e) {
        if (!iptal) setHata(e.message);
      }
    }, 300);
    return () => {
      iptal = true;
      clearTimeout(zamanlayici);
    };
  }, [girdi]);

  useEffect(() => setOnay(false), [toplam, kdv]);

  async function kaydet() {
    setKayit({ durum: "bekliyor" });
    try {
      await anlasmayiKaydet(girdi, ozet);
      setKayit({ durum: "tamam" });
    } catch (e) {
      setKayit({ durum: "hata", metin: e.message });
    }
  }

  const kontrol = ozet?.total_check;
  // Toplam büyük olasılıkla yanlış yazıldıysa WhatsApp'tan önce onay sorulur, havuz düğmesi gizlenir
  const yazimHatasi = kontrol?.level === "cok_dusuk" || kontrol?.level === "cok_yuksek";
  const miktar = ilk?.miktar ?? r.quantity?.value;
  const whatsappAc = () => window.open("https://wa.me/?text=" + encodeURIComponent(ozet.text), "_blank");

  return (
    <section className="beyaz-kart anlasma">
      <div className="anlasma-ust">
        <h2 className="bolum-baslik">{ozet?.title ?? "Anlaşma özeti"}</h2>
        <p className="yazdirma-yok">
          {ilk
            ? "Teklifteki toplam ve kalemleri yazdık. Tarihleri ekle, özeti ustaya gönder."
            : "Ustayla anlaştığın tarihleri ve toplamı yaz, özeti ustaya gönder."}
        </p>
      </div>

      <div className="anlasma-alanlar yazdirma-yok">
        <label>
          <span>Usta / firma adı (isteğe bağlı)</span>
          <input type="text" maxLength={80} autoComplete="off" value={usta} onChange={(e) => setUsta(e.target.value)} />
        </label>
        <label>
          <span>Telefon (isteğe bağlı)</span>
          <input
            type="tel"
            inputMode="tel"
            maxLength={20}
            autoComplete="off"
            placeholder="05xx xxx xx xx"
            value={telefon}
            onChange={(e) => setTelefon(e.target.value.replace(/[^\d\s()+-]/g, ""))}
          />
        </label>
      </div>
      <div className="anlasma-alanlar yazdirma-yok">
        <label>
          <span>Başlangıç tarihi</span>
          <input type="date" value={baslangic} onChange={(e) => setBaslangic(e.target.value)} />
        </label>
        <label>
          <span>Bitiş tarihi</span>
          <input type="date" value={bitis} min={baslangic || undefined} onChange={(e) => setBitis(e.target.value)} />
        </label>
        <label>
          <span>Anlaşılan toplam (TL)</span>
          <TutarAlani deger={toplam} onDegis={setToplam} />
        </label>
        <label>
          <span>KDV</span>
          <select value={kdv} onChange={(e) => setKdv(e.target.value)}>
            <option value="belirtilmemis">Belirtilmedi</option>
            <option value="dahil">KDV dahil</option>
            <option value="haric">KDV hariç</option>
          </select>
        </label>
      </div>
      <div className="anlasma-alanlar yazdirma-yok">
        <label className="anlasma-odeme">
          <span>Ödeme şartı</span>
          <input
            type="text"
            maxLength={150}
            autoComplete="off"
            placeholder="Belirtilmedi"
            value={odeme}
            onChange={(e) => setOdeme(e.target.value.replace(/;/g, ","))}
          />
        </label>
      </div>
      {hata && <p className="hata" role="alert">{hata}</p>}

      {ozet && (
        <>
          {/* Toplam kontrolü sadece ekranda; WhatsApp metnine ve PDF'e girmez */}
          {kontrol && <p className={`toplam-kontrol ${kontrol.level} yazdirma-yok`}>{kontrol.text}</p>}
          <SiraliListe
            ogeler={ozet.parties ? [ozet.parties, ...ozet.items] : ozet.items}
            baslangic={ozet.parties ? 0 : 1}
          />
        </>
      )}

      {onay && (
        <div className="gonder-onay yazdirma-yok" role="alert">
          <p>Toplam beklenenden çok farklı, yine de gönderilsin mi?</p>
          <div className="gonder-onay-dugmeler">
            <button
              type="button"
              className="dugme-dolu"
              onClick={() => {
                setOnay(false);
                whatsappAc();
              }}
            >
              Yine de gönder
            </button>
            <button type="button" className="metin-dugme" onClick={() => setOnay(false)}>Vazgeç</button>
          </div>
        </div>
      )}

      <div className="anlasma-dugmeler yazdirma-yok">
        <button
          type="button"
          className="dugme-dolu"
          disabled={!ozet}
          onClick={() => (yazimHatasi ? setOnay(true) : whatsappAc())}
        >
          WhatsApp'la ustaya gönder
        </button>
        <button type="button" className="dugme-cizgili" disabled={!ozet} onClick={() => window.print()}>PDF olarak kaydet</button>
        <button
          type="button"
          className="dugme-cizgili"
          disabled={!ozet || kayit.durum === "bekliyor" || kayit.durum === "tamam"}
          onClick={kaydet}
        >
          {kayit.durum === "tamam" ? "Kaydedildi" : kayit.durum === "bekliyor" ? "Kaydediliyor..." : "Anlaşmayı kaydet"}
        </button>
        <button type="button" className="metin-dugme" onClick={onKapat}>{donus}</button>
      </div>
      {kayit.durum === "tamam" && (
        <p className="kayit-notu yazdirma-yok" role="status">
          {girisli() ? "Anlaşma hesabına kaydedildi." : "Anlaşma bu tarayıcıya kaydedildi."} Usta ek ücret isterse{" "}
          <a href="#/anlasmalar">Anlaşmalarım</a> sayfasından kontrol et.
        </p>
      )}
      {kayit.durum === "hata" && <p className="hata yazdirma-yok" role="alert">{kayit.metin}</p>}
      {/* Havuz sadece fiyat tablosundaki işlerde, toplam büyük olasılıkla yanlış yazıldıysa gösterilmez */}
      {!fiyatsiz && !yazimHatasi && <HavuzaEkle
        birim={BIRIM[r.quantity?.unit] ?? BIRIM[r.packages?.[0]?.unit] ?? ""}
        kayit={{
          is_turu: r.job_type,
          paket: ozetPaketi,
          miktar: miktar ?? null,
          fiyat_temeli: ilk?.fiyatTemeli ?? r.price_basis ?? "malzeme_dahil",
          toplam: toplam ? Number(toplam) : null,
          kdv,
          ekler: ilk?.ekler ?? r.extras ?? [],
          kaynak: "anlasma_ozeti",
        }}
      />}
    </section>
  );
}
