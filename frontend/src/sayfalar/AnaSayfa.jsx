import { useEffect, useState } from "react";
import { git, useOturum } from "../App.jsx";
import { istek } from "../api.js";
import { ARIZA_ACIK } from "../ayarlar.js";
import FiyatCetveli from "../bilesenler/FiyatCetveli.jsx";
import KonusarakAnlat from "../bilesenler/KonusarakAnlat.jsx";
import { tl } from "../bilesenler/RaporParcalari.jsx";
import Sayfa from "../bilesenler/Sayfa.jsx";
import { arizaSatiri, isSatiri } from "../gecmis.js";
import { TABLO_ISLERI } from "../isTurleri.js";
import ORNEK from "../ornek-teklif.json";

// Örnek teklif: ustanın yazdıkları ve boş bıraktıkları. Fiyat kararı fiyat tablosundan (ornek-teklif.json)
function OrnekTeklif() {
  return (
    <figure className="ornek">
      <figcaption>Örnek: 25 m² laminat parke teklifi</figcaption>
      <dl>
        <div><dt>Malzeme</dt><dd>8 mm AC3 laminat</dd></div>
        <div><dt>KDV</dt><dd>Hariç</dd></div>
        <div><dt>Eski zemin sökümü</dt><dd><mark>yazmıyor, sor</mark></dd></div>
        <div><dt>Süpürgelik</dt><dd><mark>yazmıyor, sor</mark></dd></div>
        <div><dt>Garanti</dt><dd><mark>yazmıyor, sor</mark></dd></div>
      </dl>
      <FiyatCetveli beklenen={ORNEK.beklenen} tutar={ORNEK.teklif.total} seviye={ORNEK.seviye} etiket={`Teklif ${tl(ORNEK.teklif.total)}`} />
      <p className={`karar-satiri ${ORNEK.seviye}`}><strong>{ORNEK.karar}.</strong> {ORNEK.yazi}</p>
    </figure>
  );
}

// Girişli kullanıcının son üç işi. Kayıt yoksa bölüm hiç görünmez
function SonIsler() {
  const { oturum, setOturum } = useOturum();
  const [satirlar, setSatirlar] = useState([]);

  useEffect(() => {
    if (!oturum) return;
    Promise.all([istek("/yeni-isler"), ARIZA_ACIK ? istek("/gecmis") : []])
      .then(([isler, arizalar]) =>
        setSatirlar([...isler.map(isSatiri), ...arizalar.map(arizaSatiri)].sort((a, b) => b.zaman.localeCompare(a.zaman)).slice(0, 3)),
      )
      .catch((e) => e.durum === 401 && setOturum(null));
  }, [oturum]);

  if (!oturum || satirlar.length === 0) return null;
  return (
    <section className="kart">
      <h2 className="bolum-baslik">Son işlerin</h2>
      <ul className="satirlar">
        {satirlar.map((r) => (
          <li key={r.anahtar}>
            <button type="button" className="satir" onClick={() => git(r.yol)}>
              <strong>{r.baslik}</strong>
              <span>{r.not}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

export default function AnaSayfa() {
  return (
    <Sayfa acilSatiri={ARIZA_ACIK} genis>
      <div className="vitrin">
        <div className="vitrin-sol">
          <h1>Ustanın teklifini kabul etmeden önce kontrol et.</h1>
          <p>Fiyatı normal mi, neler yazılmamış, ustaya ne sormalısın, söyleriz. Üye olman gerekmez.</p>
          <div className="girisler">
            <a href="#/teklif" className="koyu">
              <strong>Teklifim var</strong>
              <span>Fotoğrafını ya da yazısını ekle, kontrol edelim.</span>
            </a>
            <a href="#/yeni-is">
              <strong>Teklifim yok</strong>
              <span>İşi yaz, fiyatını öğren, ustaya hazır mesajı gönder.</span>
            </a>
            {ARIZA_ACIK && (
              <a href="#/ariza">
                <strong>Bir sorun mu var?</strong>
                <span>Evdeki arızayı yaz, ne yapacağını öğren.</span>
              </a>
            )}
          </div>
        </div>
        <OrnekTeklif />
      </div>

      <section className="kapsam">
        <h2>Fiyatını karşılaştırdığımız işler</h2>
        <ul className="etiketler">
          {TABLO_ISLERI.map((i) => <li key={i.key}><a href={`#/teklif?is=${i.key}`}>{i.ad}</a></li>)}
        </ul>
        <p>
          Fiyatlar İstanbul ortalamasıdır, kaynağı ve tarihi sonuçta yazar. Başka işlerde fiyatı yorumlamayız,
          kapsama, garantiye ve ödemeye bakarız.
        </p>
      </section>

      <SonIsler />
      {/* Sesli asistan iki bölüm arasında yönlendirir, arıza kapalıyken tek bölüm kalır */}
      {ARIZA_ACIK && <KonusarakAnlat />}
    </Sayfa>
  );
}
