import { useEffect, useRef, useState } from "react";
import { git, useOturum } from "../App.jsx";
import { fotoyuAktar, istek, raporAkisi } from "../api.js";
import { ARIZA_ACIK, EK_BOLUMLER_ACIK } from "../ayarlar.js";
import { IS_GIZLILIK } from "../metinler.js";
import GizlilikNotu from "../bilesenler/GizlilikNotu.jsx";
import { isleriOku, isleriYaz, raporuEkle } from "../isler.js";
import { TABLO_ISLERI } from "../isTurleri.js";
import Sayfa from "../bilesenler/Sayfa.jsx";
import AcilSatiri from "../bilesenler/AcilSatiri.jsx";
import useSesleAnlat, { SesDugmesi } from "../bilesenler/useSesleAnlat.jsx";
import { SoruTuru } from "../bilesenler/RaporParcalari.jsx";
import { profilAlanlari } from "../profil.js";
import IsListesi from "../bilesenler/IsListesi.jsx";
import IsRaporu, { isEtiketi } from "../bilesenler/IsRaporu.jsx";

const MAKS_METIN = 2000;
const MAKS_FOTO = 5 * 1024 * 1024;
const FOTO_TURLERI = ["image/jpeg", "image/png", "image/webp"];

// Sayaç sadece sınıra yaklaşınca görünür
const SAYAC_ESIGI = MAKS_METIN - 300;

// Kullanıcının yazdığına göre önce gösterilecek acil numara. Diğer numaralar da hep görünür
const acilNumara = (metin) =>
  /gaz|kombi|karbonmonoksit/i.test(metin) ? "187" : /elektrik|kıvılcım|priz|sigorta|kablo/i.test(metin) ? "186" : undefined;

// Anlatılan şey tadilat değil arızaysa ya da kapsam dışıysa. Arıza cevabındaki scope metni arıza bölümünü anlattığı için
// bölüm kapalıyken gösterilmez. Güvenlik uyarısı ve acil numaralar her durumda görünür, uyarı varsa en üstte.
function Yonlendirme({ r, metin, foto }) {
  const ariza = r.job_type === "ariza";
  const acil = Boolean(r.safety_warning);
  const baslik = acil ? "Önce güvenliğini sağla" : ariza ? "Bu bir arıza gibi görünüyor" : "Bu konuda yardımcı olamıyoruz";
  return (
    <section className="kart yonlendirme">
      <h2 className="bolum-baslik">{baslik}</h2>
      {acil && <p className="guvenlik"><strong>Güvenlik uyarısı:</strong> {r.safety_warning}</p>}
      {acil && <AcilSatiri one={acilNumara(metin)} />}
      {ariza && !ARIZA_ACIK ? (
        <p>Koz arızalara bakmıyor. Arıza için bir ustaya, gaz ve elektrikte yetkili servise danış.</p>
      ) : (
        r.scope && <p>{r.scope}</p>
      )}
      {ariza && !acil && <AcilSatiri />}
      {ariza && ARIZA_ACIK && (
        <button
          type="button"
          className="dugme-dolu"
          onClick={() => {
            fotoyuAktar(foto?.dosya);
            git(`/ariza?metin=${encodeURIComponent(metin)}`);
          }}
        >
          Arıza bölümüne geç
        </button>
      )}
    </section>
  );
}

// Rapor beklenirken adım adım durum. Adımı sunucu akışla söyler; akış gecikirse süreyle ilerler
const ASAMALAR = ["İşi anlıyorum", "Fiyatları çıkarıyorum", "Soruları hazırlıyorum"];
const zamanAsamasi = (ms) => (ms >= 8000 ? 3 : ms >= 4000 ? 2 : 1);

function Bekleme({ asama }) {
  return (
    <section className="kart bekleme" aria-live="polite">
      <h2 className="bolum-baslik">Hazırlanıyor</h2>
      <p>Bu genelde 10–15 saniye sürer.</p>
      <ol className="bekleme-adimlar">
        {ASAMALAR.map((ad, i) => {
          const durum = i + 1 < asama ? "bitti" : i + 1 === asama ? "suruyor" : "sirada";
          return (
            <li key={ad} className={durum}>
              <span className="bekleme-nokta" aria-hidden="true" />
              <span>{ad}</span>
              {durum === "bitti" && <span className="gizli-yazi">, bitti</span>}
            </li>
          );
        })}
      </ol>
    </section>
  );
}

export default function YeniIs({ sorgu }) {
  // Sesli asistandan gelen metin (#/yeni-is?metin=...)
  const [metin, setMetin] = useState(() => sorgu?.get("metin") ?? "");
  const [foto, setFoto] = useState(null); // { dosya, url }
  const [surukle, setSurukle] = useState(false);
  const [yukleniyor, setYukleniyor] = useState(false);
  const [asama, setAsama] = useState(1);
  const [hata, setHata] = useState("");
  const [sorular, setSorular] = useState(null);
  const [cevaplar, setCevaplar] = useState([]);
  // Hesabım'dan açılan kayıt (#/yeni-is?is=12) tek başına gösterilir, bu sekmedeki listeye karışmaz
  const kayitId = EK_BOLUMLER_ACIK ? sorgu?.get("is") : null;
  // Elinde teklif olup işi tabloda olmayan kullanıcı (#/yeni-is?teklif=1): rapor gelince doğrudan teklif ekranı açılır
  const teklifIcin = sorgu?.get("teklif") === "1";
  const { oturum, setOturum } = useOturum();
  const [isler, setIsler] = useState(() => (kayitId ? [] : isleriOku()));
  const [acikNo, setAcikNo] = useState(null);
  // Arıza ya da kapsam dışı cevap listeye girmez
  const [yonlendirme, setYonlendirme] = useState(null);
  // Hazırlanan rapor listedeki hangi işin yerine geçecek, soru turunda sayılan diğer işler
  const hedefRef = useRef(null);
  const digerleriRef = useRef([]);
  const kayitSirasi = useRef(Promise.resolve());
  const sonucRef = useRef(null);
  const dosyaRef = useRef(null);
  const metinRef = useRef(null);
  // Rapor ya da sorular ekrandayken form kapanır, "İşi düzenle" ile açılır
  const [duzenle, setDuzenle] = useState(false);
  const ses = useSesleAnlat({ metin, setMetin, setHata, maks: MAKS_METIN });

  const acik = isler.find((i) => i.no === acikNo);
  const rapor = yonlendirme ?? acik?.rapor ?? null;

  useEffect(() => {
    if (!kayitId) isleriYaz(isler);
  }, [isler, kayitId]);

  useEffect(() => {
    if (!kayitId) return;
    istek(`/yeni-isler/${kayitId}`)
      .then((v) => {
        const no = `k${kayitId}`;
        setMetin(v.aciklama ?? "");
        setIsler([{ no, metin: v.aciklama ?? "", rapor: v.rapor, paket: v.paket, teklifler: v.teklifler, ana: null }]);
        setAcikNo(no);
      })
      .catch((e) => {
        if (e.durum === 401) setOturum(null);
        setHata(e.message);
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [kayitId]);

  // Paket ya da teklif değişince liste ve hesaptaki kayıt güncellenir. İstekler sırayla gider, son hal kalır
  function isiDegistir(is, degisen) {
    const yeni = { ...is, ...degisen };
    setIsler((l) => l.map((i) => (i.no === is.no ? yeni : i)));
    const id = is.rapor.record_id;
    if (!id || !oturum) return;
    kayitSirasi.current = kayitSirasi.current
      .then(() => istek(`/yeni-isler/${id}`, { method: "PUT", json: { paket: yeni.paket, teklifler: yeni.teklifler } }))
      .catch((e) => setHata(e.durum === 401 ? e.message : "Son değişiklik hesabına kaydedilemedi, ekranda duruyor."));
  }

  // Rapor ya da sorular gelince, ilk istekte de bekleme ekranına kaydır
  const bekliyor = yukleniyor && !sorular;
  useEffect(() => {
    if (rapor || sorular || bekliyor) sonucRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [acikNo, yonlendirme, sorular, bekliyor]);

  function fotoSec(dosya) {
    if (!dosya) return;
    if (!FOTO_TURLERI.includes(dosya.type)) return setHata("Fotoğraf jpg, png veya webp olmalı.");
    if (dosya.size > MAKS_FOTO) return setHata("Fotoğraf 5 MB'tan büyük olamaz.");
    setHata("");
    if (foto) URL.revokeObjectURL(foto.url);
    setFoto({ dosya, url: URL.createObjectURL(dosya) });
  }

  function fotoKaldir() {
    if (foto) URL.revokeObjectURL(foto.url);
    setFoto(null);
    if (dosyaRef.current) dosyaRef.current.value = "";
  }

  // bekleyen: listede fiyatı sorulmamış iş. Fotoğraf ilk işe aitti, bekleyen işle gönderilmez
  async function gonder(soruTuru, bekleyen) {
    const isMetni = (bekleyen?.metin ?? metin).trim();
    const isFotosu = bekleyen ? null : foto;
    if (!isMetni && !isFotosu) return setHata("Yaptırmak istediğin işi yaz ya da fotoğraf ekle.");
    ses.durdur();
    setHata("");
    if (bekleyen) {
      setMetin(bekleyen.metin);
      fotoKaldir();
    }
    if (!soruTuru) {
      // Açık rapor varken form tekrar gönderilirse (ölçü eklemek gibi) aynı işin raporu yenilenir
      hedefRef.current = bekleyen?.no ?? acikNo;
      digerleriRef.current = [];
      setSorular(null);
    }
    setYukleniyor(true);
    setAsama(1);
    // Ekrandaki adım: sunucunun söylediği ile geçen süreye göre olanın büyüğü
    const baslangic = Date.now();
    let sunucuAsamasi = 1;
    const guncelle = () => setAsama(Math.max(sunucuAsamasi, zamanAsamasi(Date.now() - baslangic)));
    const zamanlayici = setInterval(guncelle, 1000);
    try {
      const form = {
        aciklama: isMetni,
        foto: isFotosu?.dosya,
        sorular: soruTuru ? sorular : [],
        cevaplar: soruTuru ? cevaplar.map((c) => c.trim() || "Bilmiyorum") : [],
        ...profilAlanlari(),
      };
      const r = await raporAkisi("/yeni-islem/akis", form, (a) => {
        sunucuAsamasi = a;
        guncelle();
      });
      const digerleri = r.other_jobs?.length ? r.other_jobs : digerleriRef.current;
      if (r.needs_more_info) {
        digerleriRef.current = digerleri;
        setYonlendirme(null);
        setAcikNo(null);
        setDuzenle(false);
        setSorular(r.questions);
        setCevaplar(r.questions.map(() => ""));
      } else if (r.job_type === "ariza" || r.job_type === "kapsam_disi") {
        setSorular(null);
        setAcikNo(null);
        setDuzenle(false);
        setYonlendirme(r);
        // Bekleyen iş arıza çıktıysa listeden düşer, yönlendirme kartı ne yapacağını söyler
        const hedef = hedefRef.current;
        setIsler((l) => l.filter((i) => i.no !== hedef || i.rapor));
      } else {
        const no = `r${Date.now()}`;
        const hedef = hedefRef.current;
        setSorular(null);
        setYonlendirme(null);
        setDuzenle(false);
        setIsler((l) => raporuEkle(l, { no, hedef, metin: isMetni, rapor: r, digerleri }));
        setAcikNo(no);
      }
    } catch (e) {
      setHata(e.message);
    } finally {
      clearInterval(zamanlayici);
      setYukleniyor(false);
    }
  }

  function sifirla() {
    ses.iptal();
    setMetin("");
    fotoKaldir();
    setSorular(null);
    setYonlendirme(null);
    setAcikNo(null);
    setDuzenle(false);
    setHata("");
    if (kayitId) git("/yeni-is");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function isiAc(is) {
    setSorular(null);
    setYonlendirme(null);
    setHata("");
    setDuzenle(false);
    setMetin(is.metin);
    // Formdaki fotoğraf başka işe aitti, bu iş düzenlenirse onunla gönderilmesin
    fotoKaldir();
    setAcikNo(is.no);
  }

  // Açık raporun cümlesi forma gelir, gönderilince aynı işin raporu yenilenir
  function isiDuzenle() {
    if (acik) setMetin(acik.metin);
    setHata("");
    setDuzenle(true);
    window.scrollTo({ top: 0, behavior: "smooth" });
    requestAnimationFrame(() => metinRef.current?.focus({ preventScroll: true }));
  }

  // Örnek cümledeki ölçü seçili gelir
  function ornekYaz(ornek) {
    setMetin(ornek);
    requestAnimationFrame(() => {
      metinRef.current?.focus();
      metinRef.current?.setSelectionRange(0, ornek.indexOf(" "));
    });
  }

  function isiCikar(is) {
    setIsler((l) => l.filter((i) => i.no !== is.no));
    if (is.no === acikNo) setAcikNo(null);
  }

  // Tek iş ve raporu açıksa liste gereksiz
  const listeVar = isler.length > 1 || (isler.length === 1 && !acik);
  const sonucVar = Boolean(sorular || rapor || bekliyor);
  // Hesabım'dan açılan kayıt gelene kadar boş form görünmesin
  const kayitAciliyor = Boolean(kayitId) && isler.length === 0 && !sonucVar && !hata;
  const formAcik = !kayitAciliyor && (!sonucVar || (duzenle && !bekliyor));

  return (
    <Sayfa secili="/yeni-is">
      {!sonucVar ? (
        <div className="sayfa-bas">
          <h1 id="is-baslik">{teklifIcin ? "Teklif aldığın iş ne?" : "Ne yaptırmak istiyorsun?"}</h1>
          <p>
            {teklifIcin
              ? "İşi yaz, içinde neler olması gerektiğini çıkaralım. Sonra teklifini ekle."
              : "Ne kadar tutar, ustaya ne sorman gerekir, söyleyelim."}
          </p>
        </div>
      ) : !bekliyor && (
        <div className="sayfa-bas yan yazdirma-yok">
          <h1 className="gizli-yazi">Yaptıracağın iş</h1>
          {!formAcik && <button type="button" className="metin-dugme" onClick={isiDuzenle}>İşi düzenle</button>}
          <button type="button" className="metin-dugme" onClick={sifirla}>Yeni iş yaz</button>
        </div>
      )}

      {formAcik && (
        <form
          className={`kart belge-formu yazdirma-yok${surukle ? " uzerinde" : ""}`}
          onSubmit={(e) => {
            e.preventDefault();
            gonder(false);
          }}
          onDragOver={(e) => {
            e.preventDefault();
            setSurukle(true);
          }}
          onDragLeave={() => setSurukle(false)}
          onDrop={(e) => {
            e.preventDefault();
            setSurukle(false);
            fotoSec(e.dataTransfer.files[0]);
          }}
        >
          <div className="metin-alani">
            <textarea
              id="is"
              ref={metinRef}
              rows={3}
              maxLength={MAKS_METIN}
              value={metin}
              onChange={(e) => setMetin(e.target.value)}
              aria-label="Yaptırmak istediğin iş"
              placeholder="İşi, yerini ve biliyorsan ölçüsünü yaz. Birkaç iş varsa hepsini yazabilirsin."
            />
            {metin.length > SAYAC_ESIGI && <span className="sayac">{metin.length} / {MAKS_METIN}</span>}
          </div>
          <div className="form-ekleri">
            <SesDugmesi ses={ses} />
            {/* İşin yapılacağı yerin fotoğrafı, isteğe bağlı */}
            {foto ? (
              <span className="dosya-ekli">
                <img src={foto.url} alt="Eklenen fotoğraf" />
                <span>{foto.dosya.name}</span>
                <button type="button" className="metin-dugme" onClick={fotoKaldir}>Kaldır</button>
              </span>
            ) : (
              <button type="button" className="metin-dugme" onClick={() => dosyaRef.current.click()}>Yerin fotoğrafını ekle</button>
            )}
            <input
              ref={dosyaRef}
              type="file"
              accept={FOTO_TURLERI.join(",")}
              hidden
              onChange={(e) => fotoSec(e.target.files[0])}
            />
          </div>
          <GizlilikNotu metin={IS_GIZLILIK} />
          {!teklifIcin && (
            <div className="ornek-isler">
              <span>Fiyatını bildiğimiz işler</span>
              <div className="etiketler">
                {TABLO_ISLERI.map((i) => (
                  <button key={i.key} type="button" onClick={() => ornekYaz(i.ornek)}>{i.ad}</button>
                ))}
              </div>
            </div>
          )}
          {hata && !sorular && <p className="hata" role="alert">{hata}</p>}
          <button type="submit" className="dugme-dolu" disabled={yukleniyor}>{teklifIcin ? "Devam et" : "Fiyatı öğren"}</button>
        </form>
      )}
      {formAcik && !sonucVar && !teklifIcin && (
        <p className="yan-yol">Elinde teklif mi var? <a href="#/teklif">Teklifi kontrol et</a></p>
      )}
      {kayitAciliyor && <p className="aciklama" aria-live="polite">Rapor açılıyor...</p>}
      {/* Form kapalıyken çıkan hata (listeden sorulan iş, kaydedilemeyen değişiklik) */}
      {hata && !formAcik && !sorular && <p className="hata" role="alert">{hata}</p>}

      {sonucVar && (
        <article className="rapor yeni-rapor" ref={sonucRef}>
          {bekliyor ? (
            <Bekleme asama={asama} />
          ) : sorular ? (
            <>
              <SoruTuru
                sorular={sorular}
                cevaplar={cevaplar}
                setCevaplar={setCevaplar}
                onGonder={() => gonder(true)}
                yukleniyor={yukleniyor}
                hata={hata}
                dugme="Cevapla ve fiyatı öğren"
                bekleme="Hazırlanıyor..."
              />
              {yukleniyor && <Bekleme asama={asama} />}
            </>
          ) : yonlendirme ? (
            <Yonlendirme r={yonlendirme} metin={metin} foto={foto} />
          ) : (
            <IsRaporu key={acik.no} is={acik} ilkGorunum={teklifIcin ? "teklif" : "rapor"} onDegis={(d) => isiDegistir(acik, d)} onDuzenle={isiDuzenle} />
          )}
        </article>
      )}

      {/* Açık rapor önce, liste altında: yeni rapor telefonda ilk ekranda görünsün */}
      {listeVar && (
        <IsListesi
          isler={isler}
          acikNo={bekliyor || sorular ? null : acikNo}
          mesgul={yukleniyor}
          etiket={isEtiketi}
          onAc={isiAc}
          onSor={(is) => gonder(false, is)}
          onCikar={isiCikar}
        />
      )}
    </Sayfa>
  );
}
