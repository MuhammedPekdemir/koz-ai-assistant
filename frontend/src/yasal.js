// KVKK aydınlatma metni ve kullanım koşulları. Metin sitenin bugün gerçekten yaptığını anlatır.
// Veri akışı değişirse (hesap açılması, yeni servis, saklama) önce bu dosya güncellenir.
// Dayanak: 6698 sayılı Kanun md. 5, 9, 10, 11, 13 ve Aydınlatma Tebliği md. 4–5
import { EK_BOLUMLER_ACIK, YASAL } from "./ayarlar.js";

export const EKSIK = "Yayından önce yazılacak";
const deger = (v) => v?.trim() || EKSIK;

// Boş bırakılan bilgiler. Liste boşalmadan site yayına alınmaz
export function yasalEksikler(yasal = YASAL, hesapAcik = EK_BOLUMLER_ACIK) {
  return [
    !yasal.sorumlu?.trim() && "veri sorumlusunun adı",
    !yasal.eposta?.trim() && "iletişim e-postası",
    !yasal.barindirma?.trim() && "sunucunun yeri ve kayıt süresi",
    !yasal.aktarimDayanagi?.trim() && "yurt dışı aktarımın dayanağı",
    hesapAcik && "hesap açıkken saklanan bilgiler",
  ].filter(Boolean);
}

// Bölüm: { baslik, yazi: [paragraf], satirlar: [[ad, açıklama]], liste: [madde] }
export function kvkkMetni(yasal = YASAL) {
  return [
    {
      baslik: "Bilgilerini kim işliyor?",
      satirlar: [["Veri sorumlusu", deger(yasal.sorumlu)], ["İletişim", deger(yasal.eposta)]],
    },
    {
      baslik: "Hangi bilgiyi neden kullanıyoruz?",
      satirlar: [
        ["Yazdığın iş, cevapların ve fotoğrafın", "Raporu ve yaklaşık fiyatı hazırlamak için."],
        ["Eklediğin teklif", "Teklifi okuyup fiyatına ve eksiklerine bakmak için."],
        ["IP adresin", "Günlük kullanım sınırını uygulamak ve kötüye kullanımı önlemek için."],
      ],
      yazi: ["Teklifte senin ya da ustanın adı, telefonu veya adresi yazıyorsa onlar da teklifle birlikte işlenir. Bunlara ihtiyacımız yok, eklemeden önce kapatmanı öneririz."],
    },
    {
      baslik: "Hukuki sebep ve toplama yöntemi",
      yazi: [
        "İş ve teklif bilgilerini, istediğin hizmeti verebilmek için işliyoruz (Kanun madde 5/2-c, sözleşmenin ifası).",
        "Teklifte geçen başka kişilerin bilgilerini ve IP adresini meşru menfaat sebebiyle işliyoruz (madde 5/2-f).",
        "Bilgiler sitedeki formlardan ve internet bağlantından, tamamen otomatik yolla alınır.",
      ],
    },
    {
      baslik: "Bilgiler kimlere gidiyor?",
      satirlar: [
        ["Anthropic (ABD)", "Yazdıkların, fotoğrafın ve teklifin, yapay zekâyla okunması için gönderilir. IP adresin gönderilmez."],
        ["Google (ABD)", "Sitenin yazı tipleri Google'dan yüklenir. Tarayıcın bu sırada IP adresini Google'a iletir."],
        ["Tarayıcının ses servisi", "Sadece \"Sesle anlat\" düğmesine basarsan. Sesin, tarayıcını yapan şirketin servisine gidebilir. Koz ses kaydı almaz."],
        ["WhatsApp", "Sadece WhatsApp düğmesine basarsan. Hazır mesaj WhatsApp'a aktarılır, sen göndermeden ustaya gitmez."],
        ["Sunucu sağlayıcısı", deger(yasal.barindirma)],
      ],
      yazi: [`Yurt dışına aktarımın kanundaki dayanağı: ${deger(yasal.aktarimDayanagi)}.`],
    },
    {
      baslik: "Ne kadar saklanıyor?",
      satirlar: [
        ["Koz", "Yazdıkların, fotoğrafın, teklifin ve raporun sunucumuza kaydedilmez."],
        ["Tarayıcın", "Rapor ve teklif sonucu sadece açık sekmede durur, sekmeyi kapatınca silinir. Çerez kullanmıyoruz."],
        ["IP adresin", "Kullanım sınırı için geçici bellekte yaklaşık 24 saat tutulur."],
        ["Anthropic", "Kendi kuralına göre 30 gün içinde siler. Kural ihlali şüphesinde ya da kanun gerektirirse daha uzun tutabilir. İzin verilmedikçe model eğitiminde kullanmaz."],
      ],
    },
    {
      baslik: "Hakların",
      yazi: ["Kanunun 11. maddesine göre bize başvurup şunları isteyebilirsin:"],
      liste: [
        "Bilgilerinin işlenip işlenmediğini öğrenmek ve bununla ilgili bilgi almak",
        "Neden işlendiğini ve amacına uygun kullanılıp kullanılmadığını öğrenmek",
        "Yurt içinde ve yurt dışında kimlere aktarıldığını bilmek",
        "Eksik ya da yanlışsa düzeltilmesini istemek",
        "Kanundaki şartlarla silinmesini ya da yok edilmesini istemek",
        "Düzeltme ve silmenin, bilginin aktarıldığı kişilere de bildirilmesini istemek",
        "Sadece otomatik sistemlerle yapılan analizden aleyhine çıkan sonuca itiraz etmek",
        "Kanuna aykırı işleme yüzünden zarara uğrarsan zararının giderilmesini istemek",
      ],
    },
    {
      baslik: "Nasıl başvurursun?",
      yazi: [
        `Talebini ${yasal.eposta?.trim() || `e-posta adresimize (${EKSIK})`} yazabilirsin. En geç 30 gün içinde ücretsiz cevaplarız. İşlem ayrıca masraf gerektirirse Kurulun belirlediği ücret istenebilir.`,
        "Cevabımızı yetersiz bulursan Kişisel Verileri Koruma Kurulu'na şikâyet edebilirsin.",
      ],
    },
  ];
}

export function kosullar(yasal = YASAL) {
  return [
    { baslik: "Koz ne yapar?", yazi: ["Yaptıracağın işin yaklaşık fiyatını çıkarır ve ustanın teklifinde yazmayanları gösterir. Ücretsizdir, üyelik gerekmez."] },
    { baslik: "Fiyatlar tahmindir", yazi: ["Fiyatlar kaynağı ve tarihi yazılı bir tablodan hesaplanır, İstanbul ortalamasıdır. Teklif, keşif ya da ekspertiz yerine geçmez. Kesin fiyat ustanın yerinde bakmasıyla belli olur."] },
    { baslik: "Yapay zekâ yanılabilir", yazi: ["Teklifini yapay zekâ okur, bir rakamı ya da kalemi yanlış okuyabilir. Karar vermeden önce \"Tekliften okuduklarımız\" listesini kendi teklifinle karşılaştır."] },
    { baslik: "Karar ve anlaşma senin", yazi: ["Usta seçimi, sözleşme ve ödeme seninle usta arasındadır. Koz bu anlaşmanın tarafı değildir, usta önermez ve ustalardan komisyon almaz."] },
    { baslik: "Güvenlik gerektiren işler", yazi: ["Elektrik, gaz ve binanın taşıyıcı kısımlarıyla ilgili işleri yetkili kişilere yaptır. Rapordaki iş adımları bilgi içindir, kendin yapman için talimat değildir."] },
    { baslik: "Ne ekleyebilirsin?", yazi: ["Sana ait olan ya da paylaşmaya hakkın olan yazı, fotoğraf ve teklifleri ekle. Kimlik, telefon, adres ve hesap numarası gibi bilgileri önce kapat."] },
    { baslik: "Kullanım sınırı", yazi: ["Siteyi herkes kullanabilsin diye günlük sınır vardır. Sınırı aşmaya çalışma, siteyi otomatik araçlarla çağırma. Sınır dolarsa ertesi gün tekrar deneyebilirsin."] },
    { baslik: "Sorumluluk", yazi: ["Kanunun izin verdiği ölçüde, tahminlere dayanarak verdiğin kararların sonucundan Koz sorumlu tutulamaz. Kasıt ve ağır kusur hâlleri ile kanundan doğan hakların saklıdır."] },
    { baslik: "Değişiklikler ve iletişim", yazi: [`Site ve bu koşullar değişebilir, son güncelleme tarihi yukarıda yazar. Soruların için: ${deger(yasal.eposta)}.`] },
  ];
}
