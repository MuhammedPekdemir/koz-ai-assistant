import { useEffect, useRef, useState } from "react";
import { istek } from "../api.js";
import { EK_BOLUMLER_ACIK } from "../ayarlar.js";
import { kdvEkle, kdvNotu } from "../kdv.js";
import { TEKLIF_GIZLILIK } from "../metinler.js";
import GizlilikNotu from "./GizlilikNotu.jsx";
import { digerUyarilar, eksikAdlari, eksikMesaji, karsilastirmaSorulari, kararSatiri, okunanlar } from "../mesaj.js";
import BelgeFormu from "./BelgeFormu.jsx";
import FiyatCetveli from "./FiyatCetveli.jsx";
import { HavuzaEkle } from "./FiyatHavuzu.jsx";
import { FiyatDayanagi, PAKET_ADLARI } from "./FiyatDayanagi.jsx";
import { aralik, tl } from "./RaporParcalari.jsx";

// Karşılaştırma ek bölümlerde, kapalıyken tek teklif kontrol edilir
const MAKS_TEKLIF = EK_BOLUMLER_ACIK ? 3 : 1;
const HARFLER = "ABC";
const BIRIM = { m2: "m²", adet: "adet", m: "metre" };

const tahmin = (m) => (m.estimate ? ` (bizim tahminimiz ${aralik(...m.estimate)})` : "");

// "Teklifim var" girişinde rapor yok: fiyatın kaynağı dokununca tablodan istenir (model çağrılmaz)
function TeklifDayanagi({ s, isTuru, paket, temel }) {
  const [r, setR] = useState(null);
  const [hata, setHata] = useState("");
  useEffect(() => {
    let iptal = false;
    const sorgu = new URLSearchParams({ is_turu: isTuru, fiyat_temeli: s.offer.price_basis ?? temel });
    if (s.quantity) sorgu.set("miktar", s.quantity);
    istek(`/is-bilgisi?${sorgu}`)
      .then((veri) => !iptal && setR(veri))
      .catch((e) => !iptal && setHata(e.message));
    return () => {
      iptal = true;
    };
  }, [isTuru, s, temel]);
  if (hata) return <p className="hata">{hata}</p>;
  if (!r) return null;
  return <FiyatDayanagi r={r} paket={r.packages.find((p) => p.key === paket)} />;
}

// Rapor olmadan gelen teklifte hangi malzeme sınıfıyla kıyaslandığı açıkça yazılır
function kiyasNotu(s, dogrudan) {
  if (s.package_note) return s.package_note;
  if (!dogrudan || !s.range) return null;
  const ad = PAKET_ADLARI[s.package];
  if (!s.offer.materials.length) return `Teklifte malzeme yazmıyor, ${ad} paketle kıyasladık.`;
  return `Malzemeyi ${ad} paketle kıyasladık.`;
}

// Kontrol edilen tek teklif: karar ve yazılmayanlar, sıradaki adım, sonra tekliften okuduklarımız. Gerisi kapalı.
// Teklifteki malzeme başka pakete denk geliyorsa fiyat o paketle kıyaslanır, kullanıcı raporda önerdiğimiz pakete dönebilir.
// tek: ekranda tek teklif. Karşılaştırma varken aynı bilgiler tabloda olduğu için sonuç kapalı gelir.
function TeklifSonucu({ harf, s, birim, temel, fiyatsiz, dogrudan, tek, sirada, onOzet, onSil }) {
  const [oneriyle, setOneriyle] = useState(false);
  // Gösterilen kıyas: karar, aralık, birim aralığı ve havuz
  const kiyas = oneriyle && s.report_package ? s.report_package : s;
  const kiyasPaketi = oneriyle && s.report_package ? s.report_package.package : s.package ?? temel.paket;
  const dahil = s.scope.filter((m) => m.status === "dahil");
  const haric = s.scope.filter((m) => m.status === "haric");
  const gerekirse = s.scope.filter((m) => m.status === "yazilmamis" && m.optional);
  const eksikler = eksikAdlari(s);
  const karar = kararSatiri(kiyas.decision, eksikler.length);
  const haricTahmini = haric.filter((m) => m.estimate);
  const mesaj = eksikMesaji(s);
  const kdv = kdvNotu(s, kiyas);
  // Dahil yazılmış ama tabloda fiyatı olmayan ek kalem aralıkta yoktur, bu söylenir. İşin kendi parçası (iki kat boya) sayılmaz
  const araliktaYok = kiyas.range ? dahil.filter((m) => !m.estimate && m.extra !== false).map((m) => m.name) : [];
  const uyarilar = digerUyarilar(s);
  const not = oneriyle ? `Önerdiğimiz ${PAKET_ADLARI[kiyasPaketi]} paketle kıyasladık.` : kiyasNotu(s, dogrudan);

  const sonuc = (
    <>
      {kiyas.range && s.net_total != null && (
        <FiyatCetveli
          beklenen={kiyas.range}
          tutar={s.net_total}
          seviye={kiyas.decision.level}
          etiket={s.vat === "dahil" ? `KDV hariç ${tl(s.net_total)}` : "Teklif"}
        />
      )}
      {!fiyatsiz && (
        <p className={`karar-satiri ${karar.seviye}`}>
          <strong>{karar.baslik}</strong> {karar.yazi}
        </p>
      )}
      {kdv && <p>{kdv}</p>}
      {araliktaYok.length > 0 && <p>{araliktaYok.join(", ")} teklife dahil. Fiyatını bilmediğimiz için beklenen aralığa eklemedik.</p>}
      {(not || kiyas.range) && (
        <p className="kucuk-not">
          {[not, kiyas.range && "Beklenen aralık KDV hariçtir, kesin fiyat keşifte belli olur."].filter(Boolean).join(" ")}{" "}
          {s.report_package && !dogrudan && (
            <button type="button" className="metin-dugme" onClick={() => setOneriyle(!oneriyle)}>
              {oneriyle ? "Teklifteki malzemeyle kıyasla" : "Önerdiğimiz paketle kıyasla"}
            </button>
          )}
        </p>
      )}
      {eksikler.length > 0 && (
        <div className="eksikler">
          <h3>Teklifte yazmıyor</h3>
          <ul>{eksikler.map((e) => <li key={e}><mark>{e}</mark></li>)}</ul>
        </div>
      )}
      {uyarilar.length > 0 && <ul className="maddeler">{uyarilar.map((u) => <li key={u}>{u}</li>)}</ul>}
    </>
  );

  const okunan = (
    <div className="okunanlar">
      <h3>Tekliften okuduklarımız</h3>
      <dl className="bilgi">{okunanlar(s, birim).map(([ad, deger]) => <div key={ad}><dt>{ad}</dt><dd>{deger}</dd></div>)}</dl>
      <p className="kucuk-not">Yanlış okuduysak teklifi sil, yazı olarak yapıştır.</p>
    </div>
  );

  const ayrintiVar = kiyas.unit_range || haricTahmini.length > 0 || gerekirse.length > 0;
  const ayrinti = (
    <>
      <dl className="bilgi">
        {s.unit_price != null && kiyas.unit_range && (
          <div>
            <dt>Birim fiyat</dt>
            <dd>
              {tl(s.unit_price)} / {birim}
              <span className="kucuk-not">Beklenen {aralik(...kiyas.unit_range)}{s.range_extras.length > 0 && ", ek kalemler hariç"}</span>
              {/* Havuz ortancası sadece bilgi, karara girmez */}
              {kiyas.pool?.shown && !kiyas.pool.sample && (
                <span className="kucuk-not">
                  Paylaşılan fiyatların ortancası {tl(kiyas.pool.median_unit)} ({kiyas.pool.count} kayıt)
                </span>
              )}
            </dd>
          </div>
        )}
        {kiyas.range && s.range_extras.length > 0 && <div><dt>Aralığa eklediklerimiz</dt><dd>{s.range_extras.join(", ")}</dd></div>}
        {haricTahmini.length > 0 && <div><dt>Hariç yazılanlar</dt><dd>{haricTahmini.map((m) => m.name + tahmin(m)).join(", ")}</dd></div>}
        {gerekirse.length > 0 && <div><dt>Gerekirse çıkabilir</dt><dd>{gerekirse.map((m) => m.name + tahmin(m)).join(", ")}</dd></div>}
      </dl>
      {/* Fiyat havuzu sadece fiyat tablosunda karşılığı olan tekliflerde */}
      {EK_BOLUMLER_ACIK && s.priced && kiyas.unit_range && <HavuzaEkle
        birim={birim}
        kayit={{
          is_turu: temel.is_turu,
          paket: kiyasPaketi,
          miktar: s.quantity,
          fiyat_temeli: s.offer.price_basis ?? temel.fiyat_temeli,
          toplam: s.total,
          kdv: s.vat,
          ekler: dahil.map((m) => m.key),
          kaynak: "teklif",
          karar: kiyas.decision.level,
        }}
      />}
    </>
  );

  const dayanak = dogrudan && kiyas.unit_range && (
    <TeklifDayanagi s={s} isTuru={temel.is_turu} paket={kiyasPaketi} temel={temel.fiyat_temeli} />
  );

  return (
    <article className="kart teklif-sonuc">
      <header>
        <h2>{tek && !EK_BOLUMLER_ACIK ? "Teklif" : `Teklif ${harf}`}{s.offer.contractor && <span>{s.offer.contractor}</span>}</h2>
        <strong>{s.total != null ? tl(s.total) : "Toplam yok"}</strong>
      </header>
      {tek && sonuc}

      <div className="dugmeler">
        {mesaj && (
          <button
            type="button"
            className={sirada ? "dugme-dolu" : "dugme-cizgili"}
            onClick={() => window.open("https://wa.me/?text=" + encodeURIComponent(mesaj), "_blank")}
          >
            Eksikleri WhatsApp'tan sor
          </button>
        )}
        {EK_BOLUMLER_ACIK && (
          <button type="button" className={sirada && !mesaj ? "dugme-dolu" : "dugme-cizgili"} onClick={() => onOzet(kiyasPaketi)}>
            Anlaşma özetini hazırla
          </button>
        )}
      </div>

      {mesaj && (
        <details className="acilir">
          <summary>Ustaya gidecek mesaj</summary>
          <div className="acilir-ic taslak"><pre>{mesaj}</pre></div>
        </details>
      )}
      {tek && okunan}
      {(!tek || ayrintiVar) && (
        <details className="acilir">
          <summary>{tek ? "Birim fiyat ve ek kalemler" : "Teklifin ayrıntıları"}</summary>
          <div className="acilir-ic">
            {!tek && sonuc}
            {!tek && okunan}
            {ayrinti}
            {!tek && dayanak}
          </div>
        </details>
      )}
      {tek && dayanak}
      <button type="button" className="metin-dugme" onClick={onSil}>Teklifi sil</button>
    </article>
  );
}

// 2–3 teklif yan yana: üstte tek cümle öneri, altında kapsam eşitlenmiş toplam, süre, ödeme, garanti
function Karsilastirma({ k, kutuRef }) {
  // Tablo dışı işte kapsam eşitlenmez: sadece yan yana tablo, öneri ödeme ve garanti şartlarıyla
  const fiyatli = k.priced !== false;
  const soruVar = fiyatli && k.offers.some((o) => o.ask.length > 0);
  const sorulacak = karsilastirmaSorulari(k);
  // Malzeme farkı cümlesi tablodaki Malzeme satırını tekrar eder
  const oneri = k.recommendation?.split(" Fiyat farkının bir kısmı malzemeden:")[0];
  return (
    <section className="kart karsilastirma" ref={kutuRef}>
      <h2 className="bolum-baslik">Teklifler yan yana</h2>
      {oneri && <p className="karsilastirma-oneri">{oneri}</p>}
      {sorulacak && <p><strong>Karar vermeden önce sor:</strong> {sorulacak}.</p>}
      <div className="karsilastirma-kap">
        <table className={`karsilastirma-tablo${k.offers.length > 2 ? " uclu" : ""}`}>
          <thead>
            <tr>
              <th scope="col"><span className="gizli-yazi">Bilgi</span></th>
              {k.offers.map((o) => (
                <th scope="col" key={o.name}>
                  Teklif {o.name}
                  {o.contractor && <span className="kt-ek">{o.contractor}</span>}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">Teklifteki toplam</th>
              {k.offers.map((o) => (
                <td key={o.name}>
                  {o.total != null ? tl(o.total) : "Yazılmamış"}
                  {o.vat === "dahil" && o.net_total != null && <span className="kt-ek">KDV hariç {tl(o.net_total)}</span>}
                </td>
              ))}
            </tr>
            <tr>
              <th scope="row">KDV</th>
              {k.offers.map((o) => (
                <td key={o.name}>
                  {o.vat === "dahil" ? "Dahil" : o.vat === "haric" ? "Hariç" : <mark>yazmıyor, sor</mark>}
                  {o.vat === "haric" && o.total != null && <span className="kt-ek">KDV ile {tl(kdvEkle(o.total))}</span>}
                </td>
              ))}
            </tr>
            {fiyatli && (
              <tr className="kt-vurgu">
                <th scope="row">Eksikler eklenince</th>
                {k.offers.map((o) => (
                  <td key={o.name}>
                    <strong>{o.adjusted_total != null ? tl(o.adjusted_total) : "—"}</strong>
                    {o.adjusted_total != null && <span className="kt-ek">{o.vat === "belirtilmemis" ? "KDV belli değil" : "KDV hariç"}</span>}
                    {o.added.map((e) => <span className="kt-ek" key={e}>+ {e}</span>)}
                  </td>
                ))}
              </tr>
            )}
            {soruVar && (
              <tr>
                <th scope="row">Fiyatını sor</th>
                {k.offers.map((o) => <td key={o.name}>{o.ask.length > 0 ? o.ask.join(", ") : "—"}</td>)}
              </tr>
            )}
            <tr>
              <th scope="row">Malzeme</th>
              {k.offers.map((o) => (
                <td key={o.name}>
                  {o.material ?? "Yazılmamış"}
                  {o.package && <span className="kt-ek">{PAKET_ADLARI[o.package].toLocaleLowerCase("tr")} paket</span>}
                </td>
              ))}
            </tr>
            <tr>
              <th scope="row">Süre</th>
              {k.offers.map((o) => <td key={o.name}>{o.duration ?? "Yazılmamış"}</td>)}
            </tr>
            <tr>
              <th scope="row">Ödeme</th>
              {k.offers.map((o) => <td key={o.name}>{o.payment}</td>)}
            </tr>
            <tr>
              <th scope="row">Garanti</th>
              {k.offers.map((o) => <td key={o.name}>{o.warranty}</td>)}
            </tr>
            {fiyatli && (
              <tr>
                <th scope="row">Karar</th>
                {k.offers.map((o) => <td key={o.name}><span className={`kt-karar ${o.decision.level}`}>{o.decision.label}</span></td>)}
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}

// Teklif kontrolü: ustanın teklifini (fotoğraf, PDF ya da yazı) fiyat tablosuyla karşılaştırır. İki yerden açılır:
// rapordan (r rapordur, paket seçili pakettir) ve "Teklifim var" girişinden (dogrudan, r seçilen iş ve ölçüden kurulur).
// Model sadece teklifi okur, karar, kapsam ve karşılaştırma backend'de. Teklifler çağıran ekranda tutulur.
export default function TeklifKontrol({ r, paket, teklifler, setTeklifler, onOzet, dogrudan = false, formUstu, dogrula, ilkMetin, onMetin }) {
  const [hata, setHata] = useState("");
  const [karsilastirma, setKarsilastirma] = useState(null);
  // İlk teklifte form açık, sonra "Başka bir teklifle karşılaştır" ile açılır
  const [ekleniyor, setEkleniyor] = useState(false);
  // İkinci teklif eklenince karşılaştırma ekranın başına gelir
  const tabloRef = useRef(null);
  const yeniEklendi = useRef(false);
  useEffect(() => {
    if (!karsilastirma || !yeniEklendi.current) return;
    yeniEklendi.current = false;
    tabloRef.current?.scrollIntoView({ block: "start" });
  }, [karsilastirma]);
  const birim = BIRIM[r?.quantity?.unit] ?? BIRIM[r?.packages?.[0]?.unit] ?? "birim";
  // Tablo dışı işte paket yok: raporun kapsam kalemleri, iş adı ve miktar birimi gider
  const fiyatsiz = r?.job_type === "diger";
  const temel = {
    is_turu: r?.job_type,
    paket: paket ?? "",
    miktar: r?.quantity?.value ?? undefined,
    fiyat_temeli: r?.price_basis ?? "malzeme_dahil",
    ...(fiyatsiz && { kapsam: r.scope_items ?? [], birim: r.quantity?.unit ?? "" }),
  };

  // İki ya da üç teklif olunca karşılaştırma backend'den istenir (model çağrılmaz)
  useEffect(() => {
    if (teklifler.length < 2 || !EK_BOLUMLER_ACIK) {
      setKarsilastirma(null);
      return;
    }
    let iptal = false;
    setHata("");
    istek("/teklif-karsilastir", {
      method: "POST",
      json: { ...temel, miktar: temel.miktar ?? null, birim: temel.birim || null, offers: teklifler.map((t) => t.offer) },
    })
      .then((k) => !iptal && setKarsilastirma(k))
      .catch((e) => !iptal && setHata(e.message));
    return () => {
      iptal = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [teklifler, r, paket]);

  async function gonder({ metin, dosya }) {
    const s = await istek("/teklif-kontrol", {
      method: "POST",
      form: { ...temel, ...(fiyatsiz && { is_adi: r.job_name ?? "" }), metin, dosya },
    });
    setTeklifler([...teklifler, s]);
    setEkleniyor(false);
    onMetin?.("");
    if (teklifler.length > 0) yeniEklendi.current = true;
    else window.scrollTo(0, 0);
  }

  // Anlaşma özetine geçiş: toplam, dahil ve yazılmamış kalemler, usta adı, miktar, garanti, ödeme şartı ve kıyaslanan paket tekliften gelir
  function ozeteGec(s, pk) {
    onOzet({
      paket: fiyatsiz ? undefined : pk,
      toplam: s.total ? String(s.total) : "",
      kapsam: s.scope.map((m) => ({ key: m.key, ad: m.name, durum: m.status })),
      usta: s.offer.contractor ?? "",
      miktar: s.quantity ?? undefined,
      garanti: s.offer.warranty_years ?? undefined,
      fiyatTemeli: s.offer.price_basis ?? undefined,
      kdv: s.vat,
      odeme: s.payment_terms ?? "",
    });
  }

  // Koyu düğme önerilen teklifte ("B'yi seç, ..."), öneri yoksa ilkinde
  const onerilen = Math.max(0, HARFLER.indexOf(karsilastirma?.recommendation?.match(/^([ABC])'/)?.[1] ?? "A"));
  const formAcik = teklifler.length === 0 || (ekleniyor && teklifler.length < MAKS_TEKLIF);

  return (
    <div className="teklif-kontrol">
      {fiyatsiz && <p className="aciklama">Bu iş için fiyat verimiz yok, fiyatı yorumlamıyoruz. Ödeme, garanti, KDV ve kapsama bakıyoruz.</p>}
      {karsilastirma && <Karsilastirma k={karsilastirma} kutuRef={tabloRef} />}

      {teklifler.map((s, i) => (
        <TeklifSonucu
          key={i}
          harf={HARFLER[i]}
          s={s}
          birim={birim}
          temel={temel}
          fiyatsiz={fiyatsiz}
          dogrudan={dogrudan}
          tek={teklifler.length === 1}
          sirada={!formAcik && i === onerilen}
          onOzet={(pk) => ozeteGec(s, pk)}
          onSil={() => setTeklifler(teklifler.filter((_, j) => j !== i))}
        />
      ))}
      {hata && <p className="hata" role="alert">{hata}</p>}

      {teklifler.length > 0 && teklifler.length < MAKS_TEKLIF && !ekleniyor && (
        <button type="button" className="dugme-cizgili" onClick={() => setEkleniyor(true)}>Başka bir teklifle karşılaştır</button>
      )}
      {formAcik && (
        <section className="kart">
          {teklifler.length > 0 && <h2 className="bolum-baslik">Bir teklif daha ekle</h2>}
          <BelgeFormu
            etiket="Ustanın teklifi"
            ornekYazi="Ya da teklifi buraya yapıştır"
            dugme="Teklifi kontrol et"
            bekleme="Teklif okunuyor..."
            bosHata="Teklifin fotoğrafını, PDF'ini ya da yazısını ekle."
            ust={teklifler.length === 0 && formUstu}
            not={<GizlilikNotu metin={TEKLIF_GIZLILIK} />}
            dogrula={dogrula}
            ilkMetin={teklifler.length === 0 ? ilkMetin : ""}
            onMetin={teklifler.length === 0 ? onMetin : undefined}
            onGonder={gonder}
          />
        </section>
      )}
    </div>
  );
}
