// Yazı ya da dosya gönderilen formların altındaki kısa bilgi. Aydınlatma ile koşulların kabulü ayrı cümleler.
// Yeni sekmede açılır, formdaki dosya kaybolmaz
const Baglanti = ({ yol, children }) => <a href={`#${yol}`} target="_blank" rel="noreferrer">{children}</a>;

export default function GizlilikNotu({ metin }) {
  return (
    <p className="kucuk-not">
      {metin} Ayrıntısı <Baglanti yol="/kvkk">KVKK metninde</Baglanti>. Göndererek{" "}
      <Baglanti yol="/kosullar">kullanım koşullarını</Baglanti> kabul edersin.
    </p>
  );
}
