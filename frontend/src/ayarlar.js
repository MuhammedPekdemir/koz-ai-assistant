// Arıza bölümü ("Bir sorun mu var?") sitede kapalı. true yapılınca menüde, ana sayfada ve yönlendirmede geri gelir.
// Kapalıyken #/ariza ana sayfaya gider, sadece eski raporlar (#/ariza?rapor=12) okunur.
export const ARIZA_ACIK = false;

// İlk sürüm iki akış: "Teklifim var" ve "Teklifim yok". Giriş, Hesabım, teklif karşılaştırma, anlaşma, teslim, ek iş ve
// fiyat havuzu kapalı. Kodları duruyor, true yapılınca geri gelir. Sunucudaki karşılığı koz/ayarlar.py, ikisi aynı olmalı
export const EK_BOLUMLER_ACIK = false;

// KVKK metni ve kullanım koşullarında görünen bilgiler. Boş kalan alan sayfada işaretli çıkar, yayından önce doldurulur.
// Ek bölümler açılırsa hesap ve kayıtlar için metin (yasal.js) yeniden yazılır
export const YASAL = {
  sorumlu: "", // ad soyad ya da şirket unvanı
  eposta: "", // başvuru ve iletişim adresi
  barindirma: "", // örn. "Microsoft Azure, Hollanda. Erişim kayıtları 30 gün saklanır."
  aktarimDayanagi: "", // yurt dışı aktarım, Kanun md. 9 (standart sözleşme gibi). İmzalanmadan yazılmaz
  tarih: "27 Aralık 2026",
};
