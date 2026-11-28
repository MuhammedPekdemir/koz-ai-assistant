import { useEffect, useRef, useState } from "react";
import { istek } from "../api.js";
import { HavuzaEkle } from "./FiyatHavuzu.jsx";
import Ok from "./Ok.jsx";
import { aralik, tl } from "./RaporParcalari.jsx";

const DOSYA_TURLERI = ["image/jpeg", "image/png", "image/webp", "application/pdf"];
const MAKS_FOTO = 5 * 1024 * 1024;
const MAKS_PDF = 10 * 1024 * 1024;
const MAKS_TEKLIF = 3;
const HARFLER = "ABC";
const BIRIM = { m2: "m²", adet: "adet", m: "metre" };
const PAKET_ADLARI = { ekonomik: "Ekonomik", orta: "Orta", iyi: "İyi" };

const tahmin = (m) => (m.estimate ? ` (bizim tahminimiz ${aralik(...m.estimate)})` : "");

// Kapsam kalemi; sadece yerinde görülürse gereken kalemde "gerekirse" etiketi
function KapsamKalemi({ m }) {
  return (
    <li>
      {m.name}
      {m.optional && <span className="gerekirse-etiket">gerekirse</span>}
      {tahmin(m)}
    </li>
  );
}

// Kontrol edilen tek teklif: karar en üstte tek satır, gerisi kapalı detayda.
// Teklifteki malzeme başka pakete denk geliyorsa fiyat o paketle kıyaslanır, kullanıcı önerdiğimiz pakete dönebilir.
function TeklifSonucu({ harf, s, birim, temel, onOzet, onSil }) {
  const [oneriyle, setOneriyle] = useState(false);
  // Gösterilen kıyas: karar, aralık, birim aralığı ve havuz
  const kiyas = oneriyle && s.report_package ? s.report_package : s;
  const kiyasPaketi = oneriyle && s.report_package ? s.report_package.package : s.package ?? temel.paket;
  const dahil = s.scope.filter((m) => m.status === "dahil");
  const haric = s.scope.filter((m) => m.status === "haric");
  const yazilmamis = s.scope.filter((m) => m.status === "yazilmamis");
  const sinif = kiyas.decision.level;
  const sayilar = [
    s.warnings.length > 0 && `${s.warnings.length} uyarı`,
    yazilmamis.length > 0 && (s.priced ? `${yazilmamis.length} kalem fiyatlatılmalı` : `${yazilmamis.length} kalem yazılmamış`),
  ].filter(Boolean);
  // Ödeme: ustanın teklifte yazdığı şart, düz metin
  const odeme = s.payment_terms ?? "Belirtilmedi";

  return (
    <article className="teklif-sonuc">
      <div className="teklif-sonuc-ust">
        <span className="etiket">Teklif {harf}</span>
        {s.offer.contractor && <span className="teklif-firma">{s.offer.contractor}</span>}
        <strong className="teklif-toplam">{s.total != null ? tl(s.total) : "Toplam yok"}</strong>
        {/* Bizim fiyatlar KDV hariç: karar bu tutarla verilir */}
        {s.vat === "dahil" && s.net_total != null && <span className="kdv-satir">KDV hariç karşılığı: {tl(s.net_total)}</span>}
      </div>
      <p className={`teklif-karar ${sinif}`}>
        <strong>{kiyas.decision.label}.</strong>
        {/* Fiyatsız işte sadece "Fiyat yorumlanmadı." (nedeni bölüm başında yazıyor) */}
        {s.priced && ` ${kiyas.decision.text}`}
      </p>

      <details className="teklif-detay">
        <summary>Detay{sayilar.length > 0 ? `: ${sayilar.join(", ")}` : ""}</summary>
        <dl className="teklif-bilgi">
          {(kiyas.range || s.report_package) && (
            <div>
              <dt>Bizim aralık</dt>
              <dd>
                {kiyas.range ? aralik(...kiyas.range) : "Miktar yok"}
                {kiyas.range && s.range_extras.length > 0 && <span className="kucuk-not">{s.range_extras.join(", ")} dahil</span>}
                {s.report_package && (
                  <span className="kucuk-not paket-kiyas">
                    {oneriyle ? `Önerdiğimiz ${PAKET_ADLARI[kiyasPaketi]} paketle kıyasladık.` : s.package_note}{" "}
                    <button type="button" className="metin-dugme" onClick={() => setOneriyle(!oneriyle)}>
                      {oneriyle ? "Teklifteki malzemeyle kıyasla" : "Önerdiğimiz paketle kıyasla"}
                    </button>
                  </span>
                )}
              </dd>
            </div>
          )}
          {s.unit_price != null && kiyas.unit_range && (
            <div>
              <dt>Birim fiyat</dt>
              <dd>
                {tl(s.unit_price)}/{birim}, bizde {aralik(...kiyas.unit_range)}
                {s.range_extras.length > 0 && <span className="kucuk-not">Ek kalemler hariç</span>}
                {/* Havuz ortancası sadece bilgi, karara girmez */}
                {kiyas.pool?.shown && (
                  <span className="kucuk-not">
                    Havuzda ortanca {tl(kiyas.pool.median_unit)}/{kiyas.pool.unit} ({kiyas.pool.count} kayıt{kiyas.pool.sample && ", örnek veri"})
                  </span>
                )}
              </dd>
            </div>
          )}
          <div><dt>Süre</dt><dd>{s.duration ?? "Yazılmamış"}</dd></div>
          <div><dt>Garanti</dt><dd>{s.warranty}</dd></div>
          <div><dt>Ödeme</dt><dd>{odeme}</dd></div>
        </dl>
        {s.warnings.length > 0 && (
          <ul className="liste teklif-uyarilar">
            {s.warnings.map((u) => <li key={u}>{u}</li>)}
          </ul>
        )}
        {yazilmamis.length > 0 && (
          <div className="teklif-grup">
            <h4>{s.priced ? "Bunu fiyatlat" : "Teklifte yazılmamış"}</h4>
            <p>{s.priced ? "Teklifte yazılmamış. Dahil mi, değilse ne kadar, yazılı sor." : "Fiyata dahil mi, yazılı sor."}</p>
            <ul className="liste">
              {yazilmamis.map((m) => <KapsamKalemi key={m.key} m={m} />)}
            </ul>
          </div>
        )}
        {haric.length > 0 && (
          <div className="teklif-grup">
            <h4>Hariç yazılmış</h4>
            <ul className="liste">
              {haric.map((m) => <KapsamKalemi key={m.key} m={m} />)}
            </ul>
          </div>
        )}
        {dahil.length > 0 && (
          <div className="teklif-grup">
            <h4>Dahil</h4>
            <p>{dahil.map((m) => m.name).join(", ")}</p>
          </div>
        )}
      </details>

      <div className="teklif-dugmeler">
        <button type="button" className="dugme-koyu" onClick={() => onOzet(kiyasPaketi)}>
          Bu teklifle anlaşma özeti hazırla
          <Ok renk="var(--ikinci)" />
        </button>
        <button type="button" className="metin-dugme" onClick={onSil}>Teklifi sil</button>
      </div>
      {/* Fiyat havuzu sadece fiyat tablosundaki işlerde */}
      {s.priced && <HavuzaEkle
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
    </article>
  );
}

// 2–3 teklif yan yana: kapsam eşitlenmiş toplam, süre, ödeme, garanti, altta tek cümle öneri
function Karsilastirma({ k }) {
  // Tablo dışı işte kapsam eşitlenmez: sadece yan yana tablo, öneri ödeme ve garanti şartlarıyla
  const fiyatli = k.priced !== false;
  const soruVar = fiyatli && k.offers.some((o) => o.ask.length > 0);
  // KDV dahil teklif varsa eşitlenmiş toplamlar KDV hariç karşılıkla yazılır
  const kdvVar = k.offers.some((o) => o.vat === "dahil");
  return (
    <section className="karsilastirma">
      <h3 className="bolum-baslik">Teklifler yan yana</h3>
      <div className="karsilastirma-kap">
        <table className="karsilastirma-tablo">
          <thead>
            <tr>
              <th scope="col"><span className="gizli-yazi">Bilgi</span></th>
              {k.offers.map((o) => (
                <th scope="col" key={o.name}>
                  <span className="etiket">Teklif {o.name}</span>
                  {o.contractor && <span className="kt-firma">{o.contractor}</span>}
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
            {fiyatli && (
              <tr className="kt-vurgu">
                <th scope="row">
                  Kapsam eşitlenince
                  {kdvVar && <span className="kt-ek">KDV hariç</span>}
                </th>
                {k.offers.map((o) => (
                  <td key={o.name}>
                    <strong>{o.adjusted_total != null ? tl(o.adjusted_total) : "—"}</strong>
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
            <tr>
              <th scope="row">Karar</th>
              {k.offers.map((o) => <td key={o.name}><span className={`kt-karar ${o.decision.level}`}>{o.decision.label}</span></td>)}
            </tr>
          </tbody>
        </table>
      </div>
      {k.recommendation && <p className="karsilastirma-oneri">{k.recommendation}</p>}
    </section>
  );
}

// Teklif kontrolü: ustanın teklifini (fotoğraf, PDF ya da yazı) rapordaki seçili paketle karşılaştırır.
// Model sadece teklifi okur; karar, kapsam ve karşılaştırma backend'de. Teklifler Rapor'da tutulur.
export default function TeklifKontrol({ r, paket, teklifler, setTeklifler, onOzet, onKapat }) {
  const [metin, setMetin] = useState("");
  const [dosya, setDosya] = useState(null);
  const [yukleniyor, setYukleniyor] = useState(false);
  const [hata, setHata] = useState("");
  const [karsilastirma, setKarsilastirma] = useState(null);
  const dosyaRef = useRef(null);
  const birim = BIRIM[r.quantity?.unit] ?? BIRIM[r.packages?.[0]?.unit] ?? "birim";
  // Tablo dışı işte paket yok: raporun kapsam kalemleri, iş adı ve miktar birimi gider
  const fiyatsiz = r.job_type === "diger";
  const temel = {
    is_turu: r.job_type,
    paket: paket ?? "",
    miktar: r.quantity?.value ?? undefined,
    fiyat_temeli: r.price_basis ?? "malzeme_dahil",
    ...(fiyatsiz && { kapsam: r.scope_items ?? [], birim: r.quantity?.unit ?? "" }),
  };

  // İki ya da üç teklif olunca karşılaştırma backend'den istenir (model çağrılmaz)
  useEffect(() => {
    if (teklifler.length < 2) {
      setKarsilastirma(null);
      return;
    }
    let iptal = false;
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

  function dosyaSec(d) {
    if (!d) return;
    if (!DOSYA_TURLERI.includes(d.type)) return setHata("Teklif jpg, png, webp ya da PDF olmalı.");
    if (d.type === "application/pdf" ? d.size > MAKS_PDF : d.size > MAKS_FOTO) {
      return setHata(d.type === "application/pdf" ? "PDF 10 MB'tan büyük olamaz." : "Fotoğraf 5 MB'tan büyük olamaz.");
    }
    setHata("");
    setDosya(d);
  }

  async function gonder(e) {
    e.preventDefault();
    if (!metin.trim() && !dosya) return setHata("Teklifin fotoğrafını, PDF'ini ya da yazısını ekle.");
    setYukleniyor(true);
    setHata("");
    try {
      const s = await istek("/teklif-kontrol", {
        method: "POST",
        form: { ...temel, ...(fiyatsiz && { is_adi: r.job_name ?? "" }), metin, dosya: dosya ?? undefined },
      });
      setTeklifler([...teklifler, s]);
      setMetin("");
      setDosya(null);
      if (dosyaRef.current) dosyaRef.current.value = "";
    } catch (e) {
      setHata(e.message);
    } finally {
      setYukleniyor(false);
    }
  }

  // Anlaşma özetine geçiş: toplam, dahil ve yazılmamış kalemler, usta adı, miktar, garanti, ödeme şartı ve kıyaslanan paket tekliften gelir
  function ozeteGec(s, pk) {
    onOzet({
      paket: fiyatsiz ? undefined : pk,
      toplam: s.total ? String(s.total) : "",
      ekler: s.scope.filter((m) => m.status === "dahil").map((m) => m.key),
      netlesecek: s.scope.filter((m) => m.status === "yazilmamis").map((m) => m.key),
      usta: s.offer.contractor ?? "",
      miktar: s.quantity ?? undefined,
      garanti: s.offer.warranty_years ?? undefined,
      fiyatTemeli: s.offer.price_basis ?? undefined,
      kdv: s.vat,
      odeme: s.payment_terms ?? "",
    });
  }

  return (
    <section className="beyaz-kart teklif-kontrol">
      <div className="anlasma-ust">
        <h2 className="bolum-baslik">Teklif kontrolü</h2>
        <p>
          {fiyatsiz
            ? "Bu iş için fiyat verimiz yok, fiyatı yorumlamıyoruz. Ödeme, garanti, KDV ve kapsamı kontrol ediyoruz."
            : `Ustanın teklifini ${PAKET_ADLARI[paket]} paketin fiyatlarıyla karşılaştırıyoruz, teklifteki malzeme başka pakete uyuyorsa o paketle.`}{" "}
          En fazla {MAKS_TEKLIF} teklifi yan yana koyabilirsin.
        </p>
      </div>

      {teklifler.map((s, i) => (
        <TeklifSonucu
          key={i}
          harf={HARFLER[i]}
          s={s}
          birim={birim}
          temel={temel}
          onOzet={(pk) => ozeteGec(s, pk)}
          onSil={() => setTeklifler(teklifler.filter((_, j) => j !== i))}
        />
      ))}

      {karsilastirma && <Karsilastirma k={karsilastirma} />}

      {teklifler.length < MAKS_TEKLIF && (
        <form className="teklif-form" onSubmit={gonder}>
          <h3 className="teklif-form-baslik">{teklifler.length === 0 ? "Teklifi ekle" : "Bir teklif daha ekle"}</h3>
          <label className="teklif-metin">
            <span>Teklif yazısı</span>
            <textarea
              value={metin}
              maxLength={10000}
              placeholder="WhatsApp'tan gelen teklifi buraya yapıştır."
              onChange={(e) => setMetin(e.target.value)}
            />
          </label>
          <div className={`foto-satir${dosya ? " dolu" : ""}`}>
            <span className="foto-satir-metin">
              <strong>{dosya ? "Dosya eklendi" : "Ya da fotoğrafını, PDF'ini ekle"}</strong>
              <span>{dosya ? dosya.name : "Teklif kâğıdının fotoğrafı ya da PDF'i."}</span>
            </span>
            <span className="foto-satir-dugmeler">
              <button type="button" className="dugme-cizgili" onClick={() => dosyaRef.current.click()}>
                {dosya ? "Değiştir" : "Dosya seç"}
              </button>
              {dosya && (
                <button
                  type="button"
                  className="metin-dugme"
                  onClick={() => {
                    setDosya(null);
                    dosyaRef.current.value = "";
                  }}
                >
                  Kaldır
                </button>
              )}
            </span>
            <input ref={dosyaRef} type="file" accept={DOSYA_TURLERI.join(",")} hidden onChange={(e) => dosyaSec(e.target.files[0])} />
          </div>
          {hata && <p className="hata" role="alert">{hata}</p>}
          <button type="submit" className="dugme-koyu" disabled={yukleniyor}>
            {yukleniyor ? "Teklif okunuyor..." : "Teklifi kontrol et"}
            <Ok renk="var(--ikinci)" />
          </button>
        </form>
      )}
      {teklifler.length >= MAKS_TEKLIF && hata && <p className="hata" role="alert">{hata}</p>}

      <button type="button" className="metin-dugme teklif-donus" onClick={onKapat}>Rapora dön</button>
    </section>
  );
}
