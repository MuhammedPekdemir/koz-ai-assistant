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

const KAPSAM_DURUMLARI = [["dahil", "Dahil"], ["haric", "Dahil değil"], ["yazilmamis", "Sorulacak"]];

// Ustaya gönderilecek anlaşma özeti. Maddeleri backend şablonla hazırlar (model yazmaz);
// kullanıcı alanları doldurdukça özet yenilenir.
// ilk: teklif kontrolünden gelince toplam, KDV durumu, kapsam (kalem ve durumu), usta adı, miktar, garanti ve ödeme şartı dolu gelir.
export default function AnlasmaOzeti({ r, paket, ilk, onKapat, donus = "Rapora dön" }) {
  const [usta, setUsta] = useState(ilk?.usta ?? "");
  const [telefon, setTelefon] = useState("");
  const [baslangic, setBaslangic] = useState("");
  const [bitis, setBitis] = useState("");
  const [toplam, setToplam] = useState(ilk?.toplam ?? "");
  const [kdv, setKdv] = useState(ilk?.kdv ?? "belirtilmemis");
  // Ödeme şartı: tekliften gelince ustanın yazdığı şart, kullanıcı serbest metinle değiştirebilir. Boşsa "Belirtilmedi"
  const [odeme, setOdeme] = useState(ilk?.odeme ?? "");
  // Teklifteki kalemler. Usta sonradan cevap verince kullanıcı burada değiştirir
  const [teklifKapsami, setTeklifKapsami] = useState(ilk?.kapsam ?? null);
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
  const sonKayit = useRef(null);
  // Teklifteki ya da rapordaki dahil kalemler
  const ekler = useMemo(
    () => (teklifKapsami ? teklifKapsami.filter((m) => m.durum === "dahil").map((m) => m.key) : fiyatsiz ? kapsam.map((_, i) => `k${i + 1}`) : r.extras ?? []),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [r, teklifKapsami],
  );

  // /anlasma-ozeti'ye giden alanlar. Anlaşma kaydedilirken de aynısı saklanır
  const girdi = useMemo(
    () => ({
      is_turu: r.job_type,
      paket: ozetPaketi ?? undefined,
      ...(fiyatsiz && { kapsam, is_adi: r.job_name ?? "", birim: r.quantity?.unit ?? "" }),
      miktar: ilk?.miktar ?? r.quantity?.value ?? undefined,
      ekler,
      netlesecek: (teklifKapsami ?? []).filter((m) => m.durum === "yazilmamis").map((m) => m.key),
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
    [r, ozetPaketi, ilk, ekler, teklifKapsami, usta, telefon, baslangic, bitis, toplam, kdv, odeme],
  );

  const tarihHatasi = baslangic && bitis && bitis < baslangic ? "Bitiş tarihi başlangıçtan önce olamaz." : "";

  useEffect(() => {
    setKayit({ durum: "bos" });
    if (tarihHatasi) return;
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
  const [eksik, setEksik] = useState("");
  useEffect(() => setEksik(""), [toplam]);

  // Tarihler ters ya da tutar boşken özet gönderilmez, kaydedilmez
  function eksikVar() {
    if (hata || tarihHatasi) return true;
    if (toplam) return false;
    setEksik("Önce anlaşılan toplamı yaz.");
    return true;
  }

  async function kaydet() {
    if (eksikVar()) return;
    setKayit({ durum: "bekliyor" });
    try {
      sonKayit.current = await anlasmayiKaydet(girdi, ozet, sonKayit.current);
      setKayit({ durum: "tamam" });
    } catch (e) {
      setKayit({ durum: "hata", metin: e.message });
    }
  }

  const kontrol = ozet?.total_check;
  // Toplam büyük olasılıkla yanlış yazıldıysa WhatsApp'tan önce onay sorulur, fiyat paylaşma düğmesi gizlenir
  const yazimHatasi = kontrol?.level === "cok_dusuk" || kontrol?.level === "cok_yuksek";
  const miktar = ilk?.miktar ?? r.quantity?.value;
  const whatsappAc = () => window.open("https://wa.me/?text=" + encodeURIComponent(ozet.text), "_blank");

  return (
    <section className="kart anlasma">
      <div className="sayfa-bas yan">
        <h2>{ozet?.title ?? "Anlaşma özeti"}</h2>
        <button type="button" className="metin-dugme yazdirma-yok" onClick={onKapat}>{donus}</button>
      </div>

      <div className="alanlar yazdirma-yok">
        <label className="alan">
          <span>Anlaşılan toplam (TL)</span>
          <TutarAlani deger={toplam} onDegis={setToplam} />
        </label>
        <label className="alan">
          <span>KDV</span>
          <select value={kdv} onChange={(e) => setKdv(e.target.value)}>
            <option value="belirtilmemis">Belirtilmedi</option>
            <option value="dahil">KDV dahil</option>
            <option value="haric">KDV hariç</option>
          </select>
        </label>
        <label className="alan">
          <span>Başlangıç tarihi</span>
          <input type="date" value={baslangic} onChange={(e) => setBaslangic(e.target.value)} />
        </label>
        <label className="alan">
          <span>Bitiş tarihi</span>
          <input type="date" value={bitis} min={baslangic || undefined} aria-invalid={Boolean(tarihHatasi)} onChange={(e) => setBitis(e.target.value)} />
          {tarihHatasi && <strong className="hata" role="alert">{tarihHatasi}</strong>}
        </label>
        <label className="alan genis">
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
      {teklifKapsami?.length > 0 && (
        <details className="acilir yazdirma-yok">
          <summary>Fiyata neler dahil?</summary>
          <div className="acilir-ic alanlar">
            {teklifKapsami.map((m) => (
              <label className="alan" key={m.key}>
                <span>{m.ad}</span>
                <select
                  value={m.durum}
                  onChange={(e) => setTeklifKapsami(teklifKapsami.map((x) => (x.key === m.key ? { ...x, durum: e.target.value } : x)))}
                >
                  {KAPSAM_DURUMLARI.map(([deger, yazi]) => <option key={deger} value={deger}>{yazi}</option>)}
                </select>
              </label>
            ))}
          </div>
        </details>
      )}
      <details className="acilir yazdirma-yok">
        <summary>Usta adı ve telefon ekle</summary>
        <div className="acilir-ic alanlar">
          <label className="alan">
            <span>Usta ya da firma adı</span>
            <input type="text" maxLength={80} autoComplete="off" value={usta} onChange={(e) => setUsta(e.target.value)} />
          </label>
          <label className="alan">
            <span>Telefon</span>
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
      </details>
      {hata && !tarihHatasi && <p className="hata" role="alert">{hata}</p>}

      {ozet && (
        <>
          {/* Toplam kontrolü sadece ekranda; WhatsApp metnine ve PDF'e girmez */}
          {kontrol && <p className={`toplam-kontrol ${kontrol.level} yazdirma-yok`}>{kontrol.text}</p>}
          {ozet.parties && <p>{ozet.parties}</p>}
          <SiraliListe ogeler={ozet.items} />
        </>
      )}

      {onay && (
        <div className="gonder-onay yazdirma-yok" role="alert">
          <p>Toplam beklenenden çok farklı, yine de gönderilsin mi?</p>
          <div className="dugmeler">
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

      {eksik && <p className="hata yazdirma-yok" role="alert">{eksik}</p>}
      <div className="dugmeler yazdirma-yok">
        <button
          type="button"
          className="dugme-dolu"
          disabled={!ozet}
          onClick={() => !eksikVar() && (yazimHatasi ? setOnay(true) : whatsappAc())}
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
          ekler,
          kaynak: "anlasma_ozeti",
        }}
      />}
    </section>
  );
}
