import { YASAL } from "../ayarlar.js";
import Sayfa from "../bilesenler/Sayfa.jsx";
import { EKSIK, kosullar, kvkkMetni, yasalEksikler } from "../yasal.js";

// Eksik bilgi gözden kaçmasın diye sayfada işaretli görünür
const isaretle = (yazi) => yazi.split(EKSIK).flatMap((p, i) => (i ? [<mark key={i}>{EKSIK}</mark>, p] : [p]));

function Metin({ baslik, giris, bolumler, diger }) {
  const eksik = yasalEksikler();
  return (
    <Sayfa>
      <div className="sayfa-bas">
        <h1>{baslik}</h1>
        <p>{giris}</p>
        <p className="kucuk-not">Son güncelleme: {YASAL.tarih}</p>
      </div>
      {eksik.length > 0 && <p className="karar-satiri eksik"><strong>Bu metin taslak.</strong> Eksik olanlar: {eksik.join(", ")}.</p>}
      <article className="kart yasal">
        {bolumler.map((b) => (
          <section key={b.baslik}>
            <h2>{b.baslik}</h2>
            {b.satirlar && <dl>{b.satirlar.map(([ad, yazi]) => <div key={ad}><dt>{ad}</dt><dd>{isaretle(yazi)}</dd></div>)}</dl>}
            {b.yazi?.map((y) => <p key={y}>{isaretle(y)}</p>)}
            {b.liste && <ul>{b.liste.map((m) => <li key={m}>{m}</li>)}</ul>}
          </section>
        ))}
      </article>
      <p className="yan-yol">{diger}</p>
    </Sayfa>
  );
}

export function Kvkk() {
  return (
    <Metin
      baslik="KVKK aydınlatma metni"
      giris="Koz'u kullanırken hangi bilgilerin işlendiğini, nereye gittiğini ve haklarını burada bulursun."
      bolumler={kvkkMetni()}
      diger={<a href="#/kosullar">Kullanım koşullarını oku</a>}
    />
  );
}

export function Kosullar() {
  return (
    <Metin
      baslik="Kullanım koşulları"
      giris="Koz'u kullanırken geçerli olan kurallar."
      bolumler={kosullar()}
      diger={<a href="#/kvkk">KVKK aydınlatma metnini oku</a>}
    />
  );
}
