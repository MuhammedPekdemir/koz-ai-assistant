import { useEffect, useState } from "react";
import { anlasmalariOku, anlasmayiSil, ekIsToplami, girisli } from "../anlasmalar.js";
import { kisaTarih } from "../metinler.js";
import EkIsKontrol from "../bilesenler/EkIsKontrol.jsx";
import Sayfa from "../bilesenler/Sayfa.jsx";
import { tl } from "../bilesenler/RaporParcalari.jsx";

// Kayıtlı anlaşmalar. Her anlaşmadan ek iş kontrolüne geçilir (teslim kontrolü sonraki aşamada)
export default function Anlasmalar() {
  const [liste, setListe] = useState(null);
  const [hata, setHata] = useState("");
  const [acik, setAcik] = useState(null);
  // Silme geri alınamaz (girişsizde kayıt sadece bu tarayıcıda), önce onay sorulur
  const [silinecek, setSilinecek] = useState(null);

  useEffect(() => {
    anlasmalariOku().then(setListe).catch((e) => setHata(e.message));
  }, []);

  const guncelle = (yeni) => setListe(liste.map((k) => (k.id === yeni.id ? yeni : k)));
  const sil = async (kayit) => {
    setSilinecek(null);
    try {
      await anlasmayiSil(kayit);
      setListe(liste.filter((k) => k.id !== kayit.id));
    } catch (e) {
      setHata(e.message);
    }
  };

  const secili = liste?.find((k) => k.id === acik);
  if (secili) {
    return (
      <Sayfa>
        <AnlasmaKarti kayit={secili} />
        <EkIsKontrol kayit={secili} onGuncel={guncelle} onKapat={() => setAcik(null)} />
      </Sayfa>
    );
  }

  return (
    <Sayfa>
      <section className="hesap-giris">
        <h1 className="hesap-merhaba">Anlaşmaların</h1>
        <p>
          {girisli()
            ? "Kaydettiğin anlaşmalar. Usta ek ücret isterse buradan kontrol et."
            : "Bu tarayıcıya kaydettiğin anlaşmalar. Giriş yapıp kaydedersen hesabına kaydedilir."}
        </p>
      </section>
      {hata && <p className="hata" role="alert">{hata}</p>}
      {!liste && !hata && <p className="aciklama">Yükleniyor...</p>}
      {liste?.length === 0 && (
        <p className="aciklama">Henüz kayıtlı anlaşman yok. Anlaşma özetinde "Anlaşmayı kaydet"e bas.</p>
      )}
      {liste?.map((k) => (
        <AnlasmaKarti key={k.id} kayit={k}>
          <div className="anlasma-dugmeler">
            <button type="button" className="dugme-koyu" onClick={() => setAcik(k.id)}>Ek iş geldi</button>
            <button type="button" className="metin-dugme kirmizi" onClick={() => setSilinecek(k.id)}>Sil</button>
          </div>
          {silinecek === k.id && (
            <div className="gonder-onay" role="alert">
              <p>Bu anlaşma ve eklediğin ek işler silinsin mi? Geri alınamaz.</p>
              <div className="gonder-onay-dugmeler">
                <button type="button" className="dugme-dolu" onClick={() => sil(k)}>Evet, sil</button>
                <button type="button" className="metin-dugme" onClick={() => setSilinecek(null)}>Vazgeç</button>
              </div>
            </div>
          )}
        </AnlasmaKarti>
      ))}
    </Sayfa>
  );
}

function AnlasmaKarti({ kayit, children }) {
  const ek = ekIsToplami(kayit);
  return (
    <section className="hesap-kart anlasma-karti">
      <div className="hesap-kart-ust">
        <h2 className="hesap-baslik">{kayit.baslik.replace("Anlaşma özeti: ", "")}</h2>
        <span className="hesap-sayi">{kisaTarih(kayit.zaman)}</span>
      </div>
      <dl className="anlasma-karti-bilgi">
        <dt>Anlaşılan toplam</dt>
        <dd>{kayit.toplam ? tl(kayit.toplam) : "Yazılmamış"}</dd>
        {kayit.ek_isler.length > 0 && (
          <>
            <dt>Eklenen ek işler</dt>
            <dd>{kayit.ek_isler.map((e) => `${e.ad} ${tl(e.tutar)}`).join(", ")}</dd>
            {kayit.toplam && (
              <>
                <dt>Güncel toplam</dt>
                <dd><strong>{tl(kayit.toplam + ek)}</strong></dd>
              </>
            )}
          </>
        )}
      </dl>
      {children}
    </section>
  );
}
