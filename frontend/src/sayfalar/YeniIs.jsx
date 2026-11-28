import { useEffect, useRef, useState } from "react";
import { git } from "../App.jsx";
import { fotoyuAktar, raporAkisi } from "../api.js";
import Sayfa from "../bilesenler/Sayfa.jsx";
import Ok from "../bilesenler/Ok.jsx";
import BolumMenusu from "../bilesenler/BolumMenusu.jsx";
import useSesleAnlat, { SesDugmesi } from "../bilesenler/useSesleAnlat.jsx";
import { Paylas, RaporSonu, SiraliListe, SoruTuru, aralik, baslikliListe, birlestir } from "../bilesenler/RaporParcalari.jsx";
import { profilAlanlari } from "../profil.js";
import AnlasmaOzeti from "../bilesenler/AnlasmaOzeti.jsx";
import TeklifKontrol from "../bilesenler/TeklifKontrol.jsx";
import { HavuzKutusu } from "../bilesenler/FiyatHavuzu.jsx";

const MAKS_METIN = 2000;
const MAKS_FOTO = 5 * 1024 * 1024;
const FOTO_TURLERI = ["image/jpeg", "image/png", "image/webp"];

// Fiyat tablosundaki işler (fiyatlar.json) ve dokununca yazılan örnek cümle
const ISLER = [
  ["Boya ve badana", "m²", "3+1 evin içini boyatmak istiyorum"],
  ["Laminat parke", "m²", "25 m² salona laminat parke döşetmek istiyorum"],
  ["Fayans", "m²", "Banyo duvarlarını fayans yaptıracağım"],
  ["İç kapı", "adet", "Evdeki 4 oda kapısını değiştirmek istiyorum"],
  ["Cam balkon", "m²", "Balkona cam balkon yaptırmak istiyorum"],
  ["PVC pencere", "m²", "Salondaki 2 pencereyi pimapen yaptırmak istiyorum"],
  ["Mutfak dolabı", "metre", "4 metre mutfak dolabı yaptırmak istiyorum"],
];
const IS_ADLARI = {
  boya: "Boya ve badana",
  laminat_parke: "Zemin · Laminat parke",
  fayans: "Fayans ve seramik",
  ic_kapi: "Kapı ve pencere · İç kapı",
  cam_balkon: "Kapı ve pencere · Cam balkon",
  pvc_pencere: "Kapı ve pencere · PVC pencere",
  mutfak_dolabi: "Mutfak · Mutfak dolabı",
  diger: "Tadilat",
};
const BIRIMLER = { m2: "m²", adet: "adet", m: "metre" };
// Tablo dışı iş: fiyat yok, teklif kontrolü ve anlaşma özeti kapsam kalemleriyle çalışır
const fiyatsizMi = (r) => r.job_type === "diger";
const isEtiketi = (r) => (fiyatsizMi(r) && r.job_name ? `Tadilat · ${r.job_name}` : IS_ADLARI[r.job_type] ?? "Tadilat");

const tarih = (iso) => new Date(iso).toLocaleDateString("tr-TR");
const miktarYazisi = (m) => (m?.value ? `${m.value.toLocaleString("tr-TR")} ${BIRIMLER[m.unit] ?? ""}` : "Belirtilmedi");

const PAKET_ADLARI = { ekonomik: "Ekonomik", orta: "Orta", iyi: "İyi" };
// Paket farkı bir önceki pakete göre yazılır
const FARK_BASLIGI = { orta: "Ekonomikten farkı", iyi: "Ortadan farkı" };
const KIM_YAPAR = { tek_usta: "Tek usta", kurumsal: "Kurumsal firma" };
const birimYazisi = (b) => BIRIMLER[b] ?? b;
const birimFiyat = (u, b) => `${aralik(u[0], u[1])} / ${birimYazisi(b)}`;
// Satırın gösterilecek fiyatı: miktar belliyse toplam, değilse birim fiyat
const satirFiyati = (s) => (s.cost ? aralik(s.cost.min, s.cost.max) : birimFiyat(s.unit_price, s.unit));
const guvenYazisi = (s, isTuru) =>
  s.source_count === 1 && isTuru === "cam_balkon" ? "1 kaynak, tek firma" : `${s.source_count} kaynak`;

function paylasMetni(r, paket) {
  const satirlar = paket?.rows ?? [];
  return birlestir([
    "Yapılacak iş: " + (r.scope || "-"),
    "Miktar: " + miktarYazisi(r.quantity),
    paket ? `${PAKET_ADLARI[paket.key]} paket: ` + satirlar.map((s) => (s.who ? KIM_YAPAR[s.who] + " " : "") + satirFiyati(s)).join(", ") : "",
    r.duration ? "Süre: " + r.duration : "",
    baslikliListe("Ustaya soracaklarım", [...(r.contractor_questions ?? []), ...(r.extra_questions ?? [])].map((q) => q.question)),
  ]);
}

// Uzun listelerde ilk 3 madde görünür, kalanı "+N ... daha" düğmesiyle açılır.
// Gizli maddeler yine de çizilir (gizli sınıfı), PDF'te hepsi çıkar.
const ILK_MADDE = 3;
function useKisaListe(uzunluk) {
  const [acik, setAcik] = useState(false);
  const kalan = acik ? 0 : Math.max(0, uzunluk - ILK_MADDE);
  return { gizli: (i) => (kalan > 0 && i >= ILK_MADDE ? "gizli" : undefined), kalan, ac: () => setAcik(true) };
}
function DahaFazla({ kalan, ad, onAc }) {
  if (!kalan) return null;
  return (
    <button type="button" className="daha-fazla yazdirma-yok" onClick={onAc}>+{kalan} {ad} daha</button>
  );
}

// Dokununca "Cevap hayırsa" açılan soru listesi
// Sana özel sorular (modelin eklediği, en fazla 2) listenin en üstünde, etiketle gelir; böylece hep ilk 3'te kalır
function SoruListesi({ sorular, ozel = [] }) {
  const hepsi = [...ozel.map((q) => ({ ...q, ozel: true })), ...sorular];
  const kisa = useKisaListe(hepsi.length);
  return (
    <>
    <ul className="acilir-liste">
      {hepsi.map((q, i) => (
        <li key={i} className={kisa.gizli(i)}>
          <details>
            <summary>
              <span className="sira-no">{i + 1}</span>
              <span>
                {q.ozel && <span className="sana-ozel">Sana özel</span>}
                {q.question}
              </span>
            </summary>
            <p><strong>Cevap hayırsa:</strong> {q.if_no}</p>
          </details>
        </li>
      ))}
    </ul>
    <DahaFazla kalan={kisa.kalan} ad="soru" onAc={kisa.ac} />
    </>
  );
}

function DikkatListesi({ maddeler }) {
  const kisa = useKisaListe(maddeler.length);
  return (
    <>
      <ul className="liste">
        {maddeler.map((d, i) => (
          <li key={i} className={kisa.gizli(i)}><span className="dikkat-nokta" /><span>{d}</span></li>
        ))}
      </ul>
      <DahaFazla kalan={kisa.kalan} ad="madde" onAc={kisa.ac} />
    </>
  );
}

// Anlatılan şey tadilat değil arızaysa ya da kapsam dışıysa
function Yonlendirme({ r, metin, foto, onSifirla }) {
  const ariza = r.job_type === "ariza";
  return (
    <>
    <section className="beyaz-kart yonlendirme">
      <h2 className="bolum-baslik">{ariza ? "Bu bir arıza gibi görünüyor" : "Bu konuda yardımcı olamıyoruz"}</h2>
      {r.scope && <p className="aciklama">{r.scope}</p>}
      {r.safety_warning && (
        <div className="guvenlik">
          <span className="guvenlik-nokta" />
          <p><strong>Güvenlik uyarısı:</strong> {r.safety_warning}</p>
        </div>
      )}
      {ariza && (
        <button
          type="button"
          className="dugme-koyu"
          onClick={() => {
            fotoyuAktar(foto?.dosya);
            git(`/ariza?metin=${encodeURIComponent(metin)}`);
          }}
        >
          Arıza bölümüne geç
          <Ok renk="var(--mavi)" />
        </button>
      )}
    </section>
    <RaporSonu dugme="Başka bir işim var" onSifirla={onSifirla} />
    </>
  );
}

// Ev bilgisine göre tek cümle, fiyat kutusunun içinde tavsiyenin altında
function KisiselNot({ metin }) {
  return (
    <span className="kisisel-not">
      <strong>Senin evin için:</strong> {metin}
    </span>
  );
}

function Rapor({ r, onSifirla }) {
  const paketler = r.packages ?? [];
  const [secili, setSecili] = useState(r.recommended_package ?? paketler[0]?.key);
  const paket = paketler.find((p) => p.key === secili);
  // Anlaşma özeti ve teklif kontrolü raporun yerine açılır; "Rapora dön" ile geri gelinir.
  // Kontrol edilen teklifler burada tutulur, özetten tekliflere dönünce kaybolmaz.
  const [gorunum, setGorunum] = useState("rapor");
  const [teklifler, setTeklifler] = useState([]);
  const [ozetIlk, setOzetIlk] = useState(null);
  const onerilen = paketler.find((p) => p.key === r.recommended_package);
  const ilk = onerilen?.rows[0];
  const ekler = r.extra_items ?? [];
  const sorular = r.contractor_questions ?? [];
  const ozel = r.extra_questions ?? [];
  const dikkat = r.red_flags ?? [];
  const adimlar = r.work_steps ?? [];
  const varsayimlar = r.assumptions ?? [];
  const fiyatsiz = fiyatsizMi(r);
  const temel = (ilk?.cost?.price_basis ?? r.price_basis) === "sadece_iscilik" ? "sadece işçilik" : "malzeme ve işçilik dahil";

  function goster(yeni, ilk = null) {
    setGorunum(yeni);
    setOzetIlk(ilk);
    requestAnimationFrame(() => document.querySelector(".yeni-rapor")?.scrollIntoView({ behavior: "smooth", block: "start" }));
  }

  if (gorunum === "ozet") {
    return (
      <AnlasmaOzeti
        r={r}
        paket={secili}
        ilk={ozetIlk}
        donus={ozetIlk ? "Tekliflere dön" : "Rapora dön"}
        onKapat={() => goster(ozetIlk ? "teklif" : "rapor")}
      />
    );
  }
  if (gorunum === "teklif") {
    return (
      <TeklifKontrol
        r={r}
        paket={secili}
        teklifler={teklifler}
        setTeklifler={setTeklifler}
        onOzet={(ilk) => goster("ozet", ilk)}
        onKapat={() => goster("rapor")}
      />
    );
  }

  return (
    <>
      {/* 1. Önerilen paketin fiyatı ve tavsiye */}
      <div className="fiyat-vitrin">
        <div className="fiyat-vitrin-sol">
          <div className="fiyat-vitrin-ust">
            <span className="etiket">{isEtiketi(r)}</span>
            <span className="fiyat-vitrin-is">{r.scope || "Yapılacak iş"}</span>
          </div>
          {ilk ? (
            <div className="fiyat-vitrin-fiyat">
              <span className="kutu-etiket">
                Önerimiz: {PAKET_ADLARI[onerilen.key]} paket{ilk.who ? ", " + KIM_YAPAR[ilk.who].toLocaleLowerCase("tr-TR") : ""} · {temel}
              </span>
              <strong className={ilk.cost ? "" : "birimli"}>{satirFiyati(ilk)}</strong>
              <span className="guven-satiri">
                {/* Tek kaynaklı fiyat açıkça görünsün */}
                {ilk.source_count < 2 ? <b>{guvenYazisi(ilk, r.job_type)}</b> : guvenYazisi(ilk, r.job_type)}
                {r.price_date && ` · ${tarih(r.price_date)}`}
                {(ilk.source_count < 3 || ilk.wide) && <b> · aralık geniş</b>}
                {ilk.limited && <b> · kaynak sınırlı</b>}
              </span>
              {!ilk.cost && (
                <span className="fiyat-vitrin-not">
                  Toplam fiyat için {ilk.unit === "adet" ? "kaç adet olduğunu" : ilk.unit === "m" ? "dolabın kaç metre olduğunu" : "işin ölçüsünü"} yazarak tekrar dene.
                </span>
              )}
              {r.advice && <span className="fiyat-vitrin-tavsiye">{r.advice}</span>}
              {r.personal_note && <KisiselNot metin={r.personal_note} />}
              <span className="tahmin-notu">
                Tahmin, keşiften sonra netleşir.{r.surprise_margin && ` ${r.surprise_margin} ek pay ayır.`}
              </span>
            </div>
          ) : (
            <div className="fiyat-vitrin-fiyat">
              <span className="kutu-etiket">Tahmini fiyat</span>
              <strong className="bos">Bu iş için fiyat verimiz yok</strong>
              <span className="fiyat-vitrin-not">Ustalardan teklif al, aşağıda ödeme, garanti ve kapsamı kontrol edelim.</span>
              {r.advice && <span className="fiyat-vitrin-tavsiye">{r.advice}</span>}
              {r.personal_note && <KisiselNot metin={r.personal_note} />}
            </div>
          )}
        </div>
        <dl className="fiyat-vitrin-bilgi">
          <div><dt>Miktar</dt><dd>{miktarYazisi(r.quantity)}</dd></div>
          <div><dt>Ne kadar sürer?</dt><dd>{r.duration || "-"}</dd></div>
          {r.season_note && <div className="mevsim-satir"><dt>Ne zaman yaptırmalı?</dt><dd>{r.season_note}</dd></div>}
        </dl>
      </div>

      {r.safety_warning && (
        <div className="guvenlik">
          <span className="guvenlik-nokta" />
          <p><strong>Güvenlik uyarısı:</strong> {r.safety_warning}</p>
        </div>
      )}

      {/* 2. Paketler: seçim sadece ekranda, yeni istek atılmaz */}
      {paket && (
        <section className="beyaz-kart paketler">
          <h3 className="bolum-baslik">Paketler</h3>
          <div className="paket-secim" role="group" aria-label="Paket seç">
            {paketler.map((p) => (
              <button key={p.key} type="button" aria-pressed={p.key === secili} onClick={() => setSecili(p.key)}>
                <span className="paket-ad">
                  {PAKET_ADLARI[p.key]}
                  {p.key === r.recommended_package && <span className="paket-oneri">Önerimiz</span>}
                </span>
                <span className="paket-fiyat">{satirFiyati(p.rows[0])}</span>
              </button>
            ))}
          </div>
          <div className="paket-detay">
            <div className="paket-bilgi">
              <strong>{paket.title}</strong>
              <span>{paket.for_whom}</span>
              {paket.difference && (
                <span className="paket-fark"><b>{FARK_BASLIGI[paket.key]}:</b> {paket.difference}</span>
              )}
              {paket.materials.length > 0 && (
                <div className="malzeme-etiketleri">
                  {paket.materials.map((m) => <span key={m} className="etiket">{m}</span>)}
                </div>
              )}
            </div>
            <ul className="paket-satirlar">
              {paket.rows.map((s, i) => (
                <li key={i}>
                  <span className="paket-satir-ust">
                    <span>{s.who ? KIM_YAPAR[s.who] : "Tahmini fiyat"}</span>
                    <span className={`guven-etiket${s.source_count < 2 ? " dusuk" : ""}`}>
                      {guvenYazisi(s, r.job_type)}
                      {s.limited && " · kaynak sınırlı"}
                    </span>
                  </span>
                  <strong>{satirFiyati(s)}</strong>
                  {s.cost && <span className="paket-birim">{birimFiyat(s.unit_price, s.unit)}</span>}
                  {s.sources.length > 0 && (
                    <details className="kaynaklar">
                      <summary>Kaynakları gör</summary>
                      <ul>
                        {s.sources.map((k, j) => (
                          <li key={j}>
                            <a href={k.url} target="_blank" rel="noreferrer">{k.name}</a>
                            <span>{k.value} · {k.date}</span>
                          </li>
                        ))}
                      </ul>
                    </details>
                  )}
                </li>
              ))}
            </ul>
          </div>
          {/* Kullanıcıların girdiği gerçek fiyatlar: seçili paketle değişir, 5 kayıttan azsa ortanca gösterilmez */}
          <HavuzKutusu
            isTuru={r.job_type}
            paket={secili}
            fiyatTemeli={paket.rows[0]?.cost?.price_basis ?? r.price_basis ?? "malzeme_dahil"}
            miktar={r.quantity?.value ?? null}
          />
        </section>
      )}

      {/* 3. Fiyatı artıranlar: modelin bu işte gördüğü ek kalemler */}
      {ekler.length > 0 && (
        <section className="beyaz-kart">
          <h3 className="bolum-baslik">Fiyatı artıranlar</h3>
          <ul className="ek-kalemler">
            {ekler.map((e) => (
              <li key={e.key}>
                <span>{e.name}</span>
                <b>{e.price ? birimFiyat(e.price, e.unit) : "Ayrı ücret çıkabilir"}</b>
              </li>
            ))}
          </ul>
        </section>
      )}

      {/* 4. Ustaya sor ve Dikkat et */}
      {(sorular.length > 0 || ozel.length > 0 || dikkat.length > 0) && (
        <div className="rapor-ikili">
          {(sorular.length > 0 || ozel.length > 0) && (
            <section className="beyaz-kart">
              <h3 className="bolum-baslik">Ustaya sor</h3>
              <SoruListesi sorular={sorular} ozel={ozel} />
            </section>
          )}
          {dikkat.length > 0 && (
            <section className="beyaz-kart dikkat-kart">
              <h3 className="bolum-baslik">Teklifte bunları görürsen dikkat et</h3>
              <DikkatListesi maddeler={dikkat} />
            </section>
          )}
        </div>
      )}

      {/* Teslim listesi kapalı gelir */}
      {r.handover_checklist?.length > 0 && (
        <details className="beyaz-kart detay-kart teslim-kart">
          <summary>İş bitince, son ödemeden önce kontrol et</summary>
          <ul className="liste">
            {r.handover_checklist.map((k) => <li key={k}><span className="kutu-isaret" />{k}</li>)}
          </ul>
        </details>
      )}

      {/* Anlaşma özeti seçili paketle ayrı açılır. Tablo dışı işte paket yok, kapsam kalemleriyle hazırlanır */}
      {(paket || fiyatsiz) && (
        <button type="button" className="dugme-koyu anlasma-dugme yazdirma-yok" onClick={() => goster("ozet")}>
          Anlaşma özetini hazırla
          <Ok renk="var(--ikinci)" />
        </button>
      )}

      {/* Teklif kontrolü seçili paketle açılır. Tablo dışı işte fiyat yorumlanmaz, ödeme ve kapsam kontrol edilir */}
      {(paket || fiyatsiz) && (
        <section className="teklif-kart yazdirma-yok">
          <h3 className="bolum-baslik">Teklif aldın mı?</h3>
          <p>
            {fiyatsiz
              ? "Ustanın teklifini ekle. Fiyatı yorumlamıyoruz ama ödeme, garanti ve kapsamı kontrol edelim. İki ya da üç teklifi yan yana koyabilirsin."
              : "Ustanın teklifini ekle, bu fiyatlarla karşılaştıralım. İki ya da üç teklifi yan yana koyabilirsin."}
          </p>
          <button type="button" className="teklif-ac" onClick={() => goster("teklif")}>
            Teklifi kontrol et
            <Ok renk="var(--ikinci)" />
          </button>
        </section>
      )}

      <Paylas metin={paylasMetni(r, paket)} />

      {(adimlar.length > 0 || varsayimlar.length > 0) && (
        <details className="beyaz-kart detay-kart">
          <summary>İş nasıl yapılır?{adimlar.length > 0 ? ` (${adimlar.length} adım)` : ""}</summary>
          {adimlar.length > 0 && <SiraliListe ogeler={adimlar} />}
          {varsayimlar.length > 0 && <p className="varsayimlar"><strong>Varsayımlar:</strong> {varsayimlar.join(" ")}</p>}
        </details>
      )}

      <RaporSonu dugme="Başka bir işim var" onSifirla={onSifirla} />
    </>
  );
}

// Rapor beklenirken adım adım durum. Adımı sunucu akışla söyler; akış gecikirse süreyle ilerler
const ASAMALAR = ["İşi anlıyorum", "Fiyatları çıkarıyorum", "Soruları hazırlıyorum"];
const zamanAsamasi = (ms) => (ms >= 8000 ? 3 : ms >= 4000 ? 2 : 1);

function Bekleme({ asama }) {
  return (
    <section className="beyaz-kart bekleme" aria-live="polite">
      <h2 className="bolum-baslik">Raporun hazırlanıyor</h2>
      <p className="bekleme-not">Bu genelde 10–15 saniye sürer.</p>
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
  // Ana sayfadaki sesli asistandan gelen metin (#/yeni-is?metin=...)
  const [metin, setMetin] = useState(() => sorgu?.get("metin") ?? "");
  const [foto, setFoto] = useState(null); // { dosya, url }
  const [surukle, setSurukle] = useState(false);
  const [yukleniyor, setYukleniyor] = useState(false);
  const [asama, setAsama] = useState(1);
  const [hata, setHata] = useState("");
  const [sorular, setSorular] = useState(null);
  const [cevaplar, setCevaplar] = useState([]);
  const [rapor, setRapor] = useState(null);
  const sonucRef = useRef(null);
  const dosyaRef = useRef(null);
  const ses = useSesleAnlat({ metin, setMetin, setHata, maks: MAKS_METIN });

  // Rapor ya da sorular gelince, ilk istekte de bekleme ekranına kaydır
  const bekliyor = yukleniyor && !sorular;
  useEffect(() => {
    if (rapor || sorular || bekliyor) sonucRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [rapor, sorular, bekliyor]);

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

  async function gonder(soruTuru) {
    if (!metin.trim() && !foto) return setHata("Yaptırmak istediğin işi yaz ya da fotoğraf ekle.");
    ses.durdur();
    setHata("");
    setYukleniyor(true);
    setAsama(1);
    // Ekrandaki adım: sunucunun söylediği ile geçen süreye göre olanın büyüğü
    const baslangic = Date.now();
    let sunucuAsamasi = 1;
    const guncelle = () => setAsama(Math.max(sunucuAsamasi, zamanAsamasi(Date.now() - baslangic)));
    const zamanlayici = setInterval(guncelle, 1000);
    try {
      const form = {
        aciklama: metin.trim(),
        foto: foto?.dosya,
        sorular: soruTuru ? sorular : [],
        cevaplar: soruTuru ? cevaplar.map((c) => c.trim() || "Bilmiyorum") : [],
        ...profilAlanlari(),
      };
      const r = await raporAkisi("/yeni-islem/akis", form, (a) => {
        sunucuAsamasi = a;
        guncelle();
      });
      if (r.needs_more_info) {
        setRapor(null);
        setSorular(r.questions);
        setCevaplar(r.questions.map(() => ""));
      } else {
        setSorular(null);
        setRapor({ ...r, _no: Date.now() });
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
    setRapor(null);
    setHata("");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  const yonlendir = rapor && (rapor.job_type === "ariza" || rapor.job_type === "kapsam_disi");

  return (
    <Sayfa sagDugme={<BolumMenusu secili="yeni-is" />} acilSatiri={false}>
      <section className="ariza-giris yazdirma-yok">
        <h1 className="dev-baslik">Yeni bir iş mi var?</h1>
        <p>Yaptırmak istediğin işi yaz.<br />Ne kadar tutar, ustaya ne sorman lazım, öğren.</p>
      </section>

      <section className="yeni-bildirme yazdirma-yok">
        <form
          className="ariza-form yeni-form"
          onSubmit={(e) => {
            e.preventDefault();
            gonder(false);
          }}
        >
          <div className="ariza-form-ust">
            <label htmlFor="is" className="ariza-form-baslik">Ne yaptırmak istiyorsun?</label>
            <SesDugmesi ses={ses} />
          </div>
          <div className="metin-alani">
            <textarea
              id="is"
              rows={4}
              maxLength={MAKS_METIN}
              value={metin}
              onChange={(e) => setMetin(e.target.value)}
              placeholder="İşi, yerini ve biliyorsan ölçüsünü yaz."
            />
            <span className="sayac">{metin.length} / {MAKS_METIN}</span>
          </div>
          {/* İşin yapılacağı yerin fotoğrafı, isteğe bağlı */}
          <div
            className={`foto-satir${surukle ? " uzerinde" : ""}${foto ? " dolu" : ""}`}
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
            {foto && <img className="foto-kucuk" src={foto.url} alt="Eklenen fotoğraf" />}
            <span className="foto-satir-metin">
              <strong>{foto ? "Fotoğraf eklendi" : "Fotoğraf ekle"}</strong>
              <span>{foto ? foto.dosya.name : "İsteğe bağlı. İşin yapılacağı yeri çek, daha iyi anlatalım."}</span>
            </span>
            <span className="foto-satir-dugmeler">
              <button type="button" className="dugme-cizgili" onClick={() => dosyaRef.current.click()}>
                {foto ? "Değiştir" : "Fotoğraf seç"}
              </button>
              {foto && <button type="button" className="metin-dugme" onClick={fotoKaldir}>Kaldır</button>}
            </span>
            <input
              ref={dosyaRef}
              type="file"
              accept={FOTO_TURLERI.join(",")}
              hidden
              onChange={(e) => fotoSec(e.target.files[0])}
            />
          </div>
          {hata && !sorular && <p className="hata" role="alert">{hata}</p>}
          <button type="submit" className="dugme-koyu" disabled={yukleniyor}>
            {yukleniyor && !sorular ? "Hazırlanıyor..." : "Fiyatı öğren"}
            <Ok renk="var(--ikinci)" />
          </button>
        </form>

        <div className="beyaz-kart is-listesi">
          <span className="is-listesi-baslik">En çok sorulan işler</span>
          <span className="is-listesi-not">Birine dokun, örnek cümleyle başla.</span>
          <ul>
            {ISLER.map(([ad, birim, ornek]) => (
              <li key={ad}>
                <button type="button" onClick={() => setMetin(ornek)}>
                  {ad}
                  <span>{birim}</span>
                </button>
              </li>
            ))}
          </ul>
          <span className="is-listesi-alt">Diğer işlerde de detayları anlatırız ama fiyat vermeyiz.</span>
        </div>
      </section>

      {(sorular || rapor || bekliyor) && (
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
                okRengi="var(--ikinci)"
                dugme="Cevapla ve fiyatı öğren"
                bekleme="Hazırlanıyor..."
              />
              {yukleniyor && <Bekleme asama={asama} />}
            </>
          ) : yonlendir ? (
            <Yonlendirme r={rapor} metin={metin} foto={foto} onSifirla={sifirla} />
          ) : (
            <Rapor key={rapor._no} r={rapor} onSifirla={sifirla} />
          )}
        </article>
      )}

      {/* KDV notu ve fiyat tarihi sadece fiyat gösterilen raporda */}
      {rapor?.packages?.length > 0 && (
        <section className="fiyat-alt-not">
          <p><strong>Fiyatlar İstanbul ortalamasıdır, KDV hariçtir.</strong> Kesin fiyat ustanın yerinde keşfiyle belli olur.</p>
          {rapor.price_date && <span>Fiyat tarihi: {tarih(rapor.price_date)}</span>}
        </section>
      )}
    </Sayfa>
  );
}
