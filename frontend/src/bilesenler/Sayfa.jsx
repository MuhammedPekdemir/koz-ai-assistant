import { useOturum } from "../App.jsx";
import { yerelAnlasmaVar } from "../anlasmalar.js";
import { ARIZA_ACIK, EK_BOLUMLER_ACIK } from "../ayarlar.js";
import AcilSatiri from "./AcilSatiri.jsx";

const BOLUMLER = [
  ["/teklif", "Teklifim var"],
  ["/yeni-is", "Teklifim yok"],
  ...(ARIZA_ACIK ? [["/ariza", "Bir sorun mu var?"]] : []),
];

// Her ekranın ortak çerçevesi. secili: başlıkta işaretlenecek adres. Telefonda iki giriş menüde değil, sayfanın içinde.
// genis: ana sayfa iki sütun, diğer ekranlar okunur genişlikte tek sütun
export default function Sayfa({ children, secili, acilSatiri = false, genis = false }) {
  const { oturum } = useOturum();
  const hesap = oturum ? ["/hesabim", "Hesabım"] : ["/giris", "Giriş yap"];
  // Girişli kullanıcının anlaşmaları Hesabım'da. Girişsizde sadece bu tarayıcıda kayıt varsa görünür
  const sag = !EK_BOLUMLER_ACIK ? [] : !oturum && yerelAnlasmaVar() ? [["/anlasmalar", "Anlaşmalarım"], hesap] : [hesap];
  const baglanti = ([yol, yazi]) => (
    <a key={yol} href={`#${yol}`} aria-current={yol === secili ? "page" : undefined}>{yazi}</a>
  );
  return (
    <div className={genis ? "kap genis" : "kap"}>
      <header className="ust">
        <a href="#/" className="logo" aria-label="Koz, ana sayfa">Koz</a>
        <nav aria-label="Menü">
          <span className="ust-bolumler">{BOLUMLER.map(baglanti)}</span>
          {sag.map(baglanti)}
        </nav>
      </header>
      <main>{children}</main>
      {acilSatiri && <AcilSatiri />}
      <footer className="alt">
        <a href="#/kvkk">KVKK aydınlatma metni</a>
        <a href="#/kosullar">Kullanım koşulları</a>
      </footer>
    </div>
  );
}
