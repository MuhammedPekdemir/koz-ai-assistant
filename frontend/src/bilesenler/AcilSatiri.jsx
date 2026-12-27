// Acil satırı, acil rapor ve arıza yönlendirmesi aynı numaraları kullanır
export const ACIL_NUMARALAR = [
  ["112", "Acil çağrı"],
  ["187", "Doğalgaz"],
  ["186", "Elektrik"],
];

// one: durum belliyse (gaz kokusu gibi) önce ve koyu gösterilecek numara, o zaman soru da yazılmaz
export default function AcilSatiri({ one }) {
  const numaralar = [...ACIL_NUMARALAR].sort((a, b) => (b[0] === one) - (a[0] === one));
  return (
    <section className="acil">
      {!one && <p><strong>Gaz kokusu, kıvılcım ya da su baskını mı var?</strong> Beklemeden ara.</p>}
      <div className="acil-numaralar">
        {numaralar.map(([no, ad]) => (
          <a key={no} className={no === one ? "one" : undefined} href={`tel:${no}`}><strong>{no}</strong> {ad}</a>
        ))}
      </div>
    </section>
  );
}
