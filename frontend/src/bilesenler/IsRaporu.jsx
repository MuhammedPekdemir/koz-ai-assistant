import { useEffect, useState } from "react";
import { useOturum } from "../App.jsx";
import { EK_BOLUMLER_ACIK } from "../ayarlar.js";
import { taslagiOku } from "../dogrudanTeklif.js";
import { tabloIsi } from "../isTurleri.js";
import { eklerleToplam } from "../kdv.js";
import { miktarYazisi, ustaMesaji, ustayaSorular } from "../mesaj.js";
import AnlasmaOzeti from "./AnlasmaOzeti.jsx";
import { FiyatDayanagi, KIM_YAPAR, PAKET_ADLARI, birimFiyat } from "./FiyatDayanagi.jsx";
import { Paylas, SiraliListe, aralik, baslikliListe, birlestir } from "./RaporParcalari.jsx";
import TeklifKontrol from "./TeklifKontrol.jsx";

// Yeni iş raporu üç parça: karar kartı (fiyat, paket), sırayla ne yapacaksın, paylaşma.
// Ayrıntılar kapalı gelir, PDF alınırken hepsi açılır.

// Tablo dışı iş: fiyat yok, teklif kontrolü ve anlaşma özeti kapsam kalemleriyle çalışır
const fiyatsizMi = (r) => r.job_type === "diger";
export const isEtiketi = (r) => tabloIsi(r.job_type)?.ad ?? r.job_name ?? "Tadilat";

// Satırın gösterilecek fiyatı: miktar belliyse toplam, değilse birim fiyat
const satirFiyati = (s) => (s.cost ? aralik(s.cost.min, s.cost.max) : birimFiyat(s.unit_price, s.unit));
const ekFiyati = (e) => (e.cost ? aralik(...e.cost) : e.price ? birimFiyat(e.price, e.unit) : "Ayrı ücret çıkabilir");
const guvenYazisi = (s, isTuru) =>
  s.source_count === 1 && isTuru === "cam_balkon" ? "1 kaynak, tek firma" : `${s.source_count} kaynak`;
const OLCU_ISTEGI = { adet: "kaç adet olduğunu", m: "kaç metre olduğunu" };
const ilkHarfBuyuk = (m) => m.charAt(0).toLocaleUpperCase("tr-TR") + m.slice(1);

// Bilgi satırlarının sonu: ek kalemler ve KDV eklenince. Büyük fiyatla yarışmasın diye ayrı satırda
function EklerleToplam({ r, maliyet }) {
  const t = eklerleToplam(r, maliyet);
  if (!t) return null;
  return (
    <div>
      <dt>{t.eklenen.length > 1 ? "Ek iş ve KDV eklenince" : "KDV eklenince"}{t.haric.length > 0 && ` (${t.haric.join(", ")} hariç)`}</dt>
      <dd>{aralik(...t.aralik)}</dd>
    </div>
  );
}

function paylasMetni(r, paket) {
  const t = eklerleToplam(r, paket?.rows[0]?.cost);
  return birlestir([
    "Yapılacak iş: " + (r.scope || "-"),
    "Miktar: " + (miktarYazisi(r.quantity) ?? "Belirtilmedi"),
    paket
      ? `${PAKET_ADLARI[paket.key]} paket: ` +
        paket.rows.map((s) => (s.who ? KIM_YAPAR[s.who] + " " : "") + satirFiyati(s)).join(", ") +
        ` (${[r.price_label, "KDV hariç"].filter(Boolean).join(", ")})`
      : "",
    t ? `${ilkHarfBuyuk(t.eklenen.join(", ").replace(/, ([^,]*)$/, " ve $1"))} eklenince: ${aralik(...t.aralik)}` : "",
    r.duration ? "Süre: " + r.duration : "",
    baslikliListe("Ustaya soracaklarım", ustayaSorular(r).map((q) => q.question)),
  ]);
}

// Karar kartı: fiyat seçili pakete göre değişir, yeni istek atılmaz
function KararKarti({ r, paket, setSecili, onDuzenle }) {
  const paketler = r.packages ?? [];
  // Tek fiyat görünür. Kurumsal firma gibi diğer satırlar "Bu fiyat nasıl hesaplandı?" içinde
  const [ilk] = paket?.rows ?? [];
  // Önerilen pakette tavsiye malzemeyi zaten söyler, diğer paketlerde malzeme ve kime uygun olduğu yazılır
  const tavsiye = (!paket || paket.key === r.recommended_package) && r.advice;
  // Tek ya da sınırlı kaynaklı fiyat kesin öneri gibi durmasın
  const zayif = ilk && (ilk.source_count < 2 || ilk.limited);
  return (
    <section className="karar">
      <div className="karar-sol">
        <div className="karar-is">
          <h2>{isEtiketi(r)}</h2>
          {r.scope && <p>{r.scope}</p>}
        </div>

        {ilk ? (
          <div className="karar-fiyat" aria-live="polite">
            <span className={zayif ? "karar-guven zayif" : "karar-guven"}>{zayif ? "Zayıf tahmin" : "Yaklaşık fiyat"}</span>
            <strong className={[!ilk.cost && "birimli", zayif && "zayif"].filter(Boolean).join(" ")}>{satirFiyati(ilk)}</strong>
            <span>
              {ilkHarfBuyuk([ilk.who && KIM_YAPAR[ilk.who].toLocaleLowerCase("tr-TR"), r.price_label, "KDV hariç"].filter(Boolean).join(", "))}
            </span>
            {/* Az kaynaklı ya da geniş aralıklı fiyat açıkça görünsün */}
            <span className="kucuk-not">
              {[guvenYazisi(ilk, r.job_type), ilk.wide && "aralık geniş", ilk.limited && "kaynak sınırlı"].filter(Boolean).join(", ")}.
              {zayif ? " Karar için en az iki ustadan teklif al." : " Kesin fiyat keşifte belli olur."}
            </span>
            {!ilk.cost && (
              <span className="karar-eksik">
                Toplam fiyat için {OLCU_ISTEGI[ilk.unit] ?? "işin ölçüsünü"} yaz.
                <button type="button" className="metin-dugme yazdirma-yok" onClick={onDuzenle}>Ölçüyü ekle</button>
              </span>
            )}
          </div>
        ) : (
          <div className="karar-fiyat">
            <strong className="bos">Bu iş için fiyat verimiz yok</strong>
            <span>Ustalardan teklif al, ödeme, garanti ve kapsamı birlikte kontrol edelim.</span>
          </div>
        )}
      </div>

      <dl className="karar-bilgi">
        <div><dt>Miktar</dt><dd>{miktarYazisi(r.quantity) ?? "Belirtilmedi"}</dd></div>
        <div><dt>Süre</dt><dd>{r.duration || "-"}</dd></div>
        {(r.extra_items ?? []).map((e) => (
          <div key={e.key}><dt>+ {e.name}</dt><dd>{ekFiyati(e)}</dd></div>
        ))}
        <EklerleToplam r={r} maliyet={ilk?.cost} />
        {r.surprise_margin && <div><dt>+ Beklenmedik iş payı</dt><dd>{r.surprise_margin}</dd></div>}
      </dl>

      {paket && (
        <div className="paket-secim" role="group" aria-label="Malzeme paketi seç">
          {paketler.map((p) => (
            <button key={p.key} type="button" aria-pressed={p.key === paket.key} onClick={() => setSecili(p.key)}>
              <span className="paket-ad">
                {PAKET_ADLARI[p.key]}
                {p.key === r.recommended_package && <span className="paket-oneri">Önerimiz</span>}
              </span>
              <span className="paket-fiyat">{p.title}</span>
            </button>
          ))}
        </div>
      )}

      <div className="karar-not">
        {tavsiye ? <p>{tavsiye}</p> : paket && <p><strong>Kime uygun:</strong> {paket.for_whom}.</p>}
        {r.personal_note && <p><strong>Senin evin için:</strong> {r.personal_note}</p>}
        {paket && <FiyatDayanagi r={r} paket={paket} />}
      </div>
    </section>
  );
}

// Süreç adımı: başlığa dokununca ayrıntısı açılır, düğmesi hep görünür
function Adim({ no, baslik, not, dugme, children }) {
  const ust = (
    <>
      <span className="surec-no" aria-hidden="true">{no}</span>
      <span className="surec-ad">
        <strong>{baslik}</strong>
        <span>{not}</span>
      </span>
    </>
  );
  return (
    <li className="surec-adim">
      {children ? (
        <details>
          <summary>{ust}</summary>
          <div className="surec-ic">{children}</div>
        </details>
      ) : (
        <div className="surec-ust">{ust}</div>
      )}
      {dugme}
    </li>
  );
}

function KopyalaDugmesi({ metin }) {
  const [kopyalandi, setKopyalandi] = useState(false);
  return (
    <button
      type="button"
      className="metin-dugme yazdirma-yok"
      onClick={() => navigator.clipboard?.writeText(metin).then(() => setKopyalandi(true)).catch(() => {})}
    >
      {kopyalandi ? "Kopyalandı" : "Mesajı kopyala"}
    </button>
  );
}

function Surec({ r, paket, teklifSayisi, onTeklif, onOzet }) {
  const fiyatsiz = fiyatsizMi(r);
  const sorular = ustayaSorular(r);
  const ozelSayisi = r.extra_questions?.length ?? 0;
  const dikkat = r.red_flags ?? [];
  const teslim = r.handover_checklist ?? [];
  const adimlar = r.work_steps ?? [];
  const mesaj = ustaMesaji(r, paket);
  // Tek koyu düğme sıradaki adımı gösterir
  const dugmeSinifi = (sirada) => `${sirada ? "dugme-dolu" : "dugme-cizgili"} yazdirma-yok`;
  return (
    <section className="kart surec">
      <h2 className="bolum-baslik">Sırayla ne yapacaksın?</h2>
      <ol>
        <Adim
          no={1}
          baslik="Ustaya sor"
          not={`${sorular.length} soruluk mesaj hazır, fiyat tahminimiz yazmaz`}
          dugme={
            <button
              type="button"
              className={dugmeSinifi(teklifSayisi === 0)}
              onClick={() => window.open("https://wa.me/?text=" + encodeURIComponent(mesaj), "_blank")}
            >
              WhatsApp'la ustaya sor
            </button>
          }
        >
          <ol className="soru-listesi">
            {sorular.map((q, i) => (
              <li key={i}>
                <strong>{q.question}{i < ozelSayisi && <span className="sana-ozel">Sana özel</span>}</strong>
                <span>Cevap hayırsa: {q.if_no}</span>
              </li>
            ))}
          </ol>
          {r.season_note && <p className="surec-not"><strong>Zamanlama:</strong> {r.season_note}</p>}
          <KopyalaDugmesi metin={mesaj} />
        </Adim>

        {(paket || fiyatsiz) && (
          <Adim
            no={2}
            baslik="Gelen teklifi kontrol et"
            not={(fiyatsiz ? "Ödeme, garanti ve kapsama bakarız" : "Fiyatına ve eksiklerine bakarız") + (EK_BOLUMLER_ACIK ? ", 3 teklife kadar" : "")}
            dugme={
              <button type="button" className={dugmeSinifi(teklifSayisi > 0)} onClick={onTeklif}>
                {teklifSayisi === 0 ? "Teklifi kontrol et" : EK_BOLUMLER_ACIK ? `Tekliflerini aç (${teklifSayisi})` : "Teklif sonucunu aç"}
              </button>
            }
          >
            {dikkat.length > 0 && (
              <>
                <p className="surec-not"><strong>{fiyatsiz ? "Teklifte bunlara bak:" : "Teklifte bunları görürsen dikkat et:"}</strong></p>
                <ul className="surec-liste">{dikkat.map((d) => <li key={d}>{d}</li>)}</ul>
              </>
            )}
          </Adim>
        )}

        {EK_BOLUMLER_ACIK && (paket || fiyatsiz) && (
          <Adim
            no={3}
            baslik="Anlaşmayı yazıya dök"
            not="Fiyat, tarih, ödeme ve garanti tek özette"
            dugme={<button type="button" className={dugmeSinifi(false)} onClick={onOzet}>Anlaşma özetini hazırla</button>}
          />
        )}

        {EK_BOLUMLER_ACIK && teslim.length > 0 && (
          <Adim no={4} baslik="İş bitince kontrol et" not={`Son ödemeden önce ${teslim.length} madde`}>
            <ul className="surec-liste">{teslim.map((k) => <li key={k}>{k}</li>)}</ul>
            <p className="surec-not yazdirma-yok">Anlaşmanı kaydedersen bu listeyi Anlaşmalar sayfasında tek tek işaretleyebilirsin.</p>
          </Adim>
        )}

        {adimlar.length > 0 && (
          <Adim baslik="İş nasıl yapılır?" not={`Ustanın izleyeceği ${adimlar.length} adım`}>
            <SiraliListe ogeler={adimlar} />
          </Adim>
        )}
      </ol>
    </section>
  );
}

// Kapalı ayrıntılar PDF'te açık çıksın, yazdırma bitince eski haline dönsün
function useYazdirincaAc() {
  useEffect(() => {
    let acilanlar = [];
    const ac = () => {
      acilanlar = [...document.querySelectorAll(".yeni-rapor details:not([open])")];
      acilanlar.forEach((d) => (d.open = true));
    };
    const kapat = () => acilanlar.forEach((d) => (d.open = false));
    window.addEventListener("beforeprint", ac);
    window.addEventListener("afterprint", kapat);
    return () => {
      window.removeEventListener("beforeprint", ac);
      window.removeEventListener("afterprint", kapat);
    };
  }, []);
}

// is: iş listesindeki kayıt. Seçili paket ve teklifler orada tutulur (toplam bütçe ve hesaptaki kayıt da onu kullanır)
// ilkGorunum "teklif": kullanıcı elindeki teklif için geldi, teklif ekranı hemen açılır
export default function IsRaporu({ is, onDegis, onDuzenle, ilkGorunum = "rapor" }) {
  const { oturum } = useOturum();
  const r = is.rapor;
  const paketler = r.packages ?? [];
  const secili = is.paket ?? paketler[0]?.key;
  const paket = paketler.find((p) => p.key === secili);
  // Anlaşma özeti ve teklif kontrolü raporun yerine açılır; "Rapora dön" ile geri gelinir.
  const [gorunum, setGorunum] = useState(ilkGorunum);
  const [ozetIlk, setOzetIlk] = useState(null);
  useYazdirincaAc();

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
      <>
        <div className="sayfa-bas yan">
          <h2>{!is.teklifler.length ? "Teklifi ekle" : EK_BOLUMLER_ACIK ? "Tekliflerin" : "Teklif sonucu"}: {isEtiketi(r)}</h2>
          <button type="button" className="metin-dugme" onClick={() => goster("rapor")}>Rapora dön</button>
        </div>
        <TeklifKontrol
          r={r}
          paket={secili}
          teklifler={is.teklifler}
          setTeklifler={(teklifler) => onDegis({ teklifler })}
          onOzet={(ilk) => goster("ozet", ilk)}
          // "Teklifim var" girişinde yapıştırılan teklif, iş tabloda yoksa buraya taşınır
          ilkMetin={ilkGorunum === "teklif" ? taslagiOku().metin : ""}
        />
      </>
    );
  }

  return (
    <>
      <KararKarti r={r} paket={paket} setSecili={(p) => onDegis({ paket: p })} onDuzenle={onDuzenle} />
      {r.safety_warning && (
        <p className="guvenlik"><strong>Güvenlik uyarısı:</strong> {r.safety_warning}</p>
      )}
      <Surec r={r} paket={paket} teklifSayisi={is.teklifler.length} onTeklif={() => goster("teklif")} onOzet={() => goster("ozet")} />
      <Paylas metin={paylasMetni(r, paket)}>
        {paket && "Fiyat tahminimiz de içinde, ustaya bunu gönderme. "}
        {!EK_BOLUMLER_ACIK ? "Rapor kaydedilmez, saklamak için PDF al." : r.record_id && oturum ? "Hesabına kaydedildi." : !oturum ? <><a href="#/giris">Giriş yap</a>, rapor hesabında kalsın.</> : null}
      </Paylas>
    </>
  );
}
