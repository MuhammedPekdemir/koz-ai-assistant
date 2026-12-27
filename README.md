# Koz

![Durum: son aşamada](https://img.shields.io/badge/durum-son%20a%C5%9Famada-yellowgreen)
[![Testler](https://github.com/MuhammedPekdemir/koz-ai-assistant/actions/workflows/testler.yml/badge.svg)](https://github.com/MuhammedPekdemir/koz-ai-assistant/actions/workflows/testler.yml)

**Ustanın teklifini kabul etmeden önce kontrol et.**

Evine iş yaptıracak kişi için yapay zekâ destekli bir asistan. İki girişi var.

- **Teklifim var.** Ustanın teklifini fotoğraf, PDF ya da yazı olarak ekle. Koz fiyatın normal olup olmadığını ve teklifte neyin yazılmadığını çıkarır, eksikler için ustaya soracağın mesajı hazırlar.
- **Teklifim yok.** Yaptıracağın işi yaz (boya, parke, fayans, kapı, pencere gibi). Koz yaklaşık fiyatı, malzeme seçeneklerini, işin adımlarını ve ustaya sorulacakları çıkarır.

Amaç ustanın yerini almak değil. Ne istediğini ve ne kadar tutacağını bilerek ustayla konuşmanı sağlamak.

## Durum

İlk yayın bu iki akışla hazırlanıyor. Arıza, hesap, teklif karşılaştırma, anlaşma, teslim, ek iş ve fiyat havuzu yazıldı ve test ediliyor ama ilk yayında kapalı. Kapalı bölümün sayfası da uç adresi de açılmaz. Açmak için `koz/ayarlar.py` ve `frontend/src/ayarlar.js` içindeki `ARIZA_ACIK` ve `EK_BOLUMLER_ACIK` değerleri değiştirilir, sonra arayüz yeniden derlenir.

Sıradaki işler:

- **Teklif okuma ölçümü.** Arıza bölümündeki gibi, gerçek teklif örnekleriyle bir test seti.

Son güncelleme: Aralık 2026

![Ana sayfa](gorseller/ana-sayfa.png)

## Demo videosu

[Demo videosunu izle (1 dk 38 sn)](gorseller/koz-demo.mp4). Videoda giriş, hesap açma, fotoğraflı arıza, soru sorulan arıza, yeni iş ve Hesabım'daki raporlar. Video arayüzün önceki halini gösterir.

## Ekran görüntüleri

| Teklifim yok: iş raporu | Arıza raporu (sitede kapalı, önceki arayüz) |
|---|---|
| ![Yeni iş raporu](gorseller/yeni-is-raporu.png) | ![Arıza raporu](gorseller/ariza-raporu.png) |

## Nasıl çalışır

### Teklifim var

1. Kullanıcı işi seçer, biliyorsa ölçüsünü yazar ve teklifi fotoğraf, PDF ya da yazı olarak ekler. İş seçili bağlantı da paylaşılabilir: `#/teklif?is=boya`.
2. Model teklifi okur (kalemler, toplam, miktar, KDV, malzeme, ödeme şartı, garanti, süre). Okunanlar ayrı bir listede gösterilir, yanlış okuma hemen görülür.
3. Backend toplamı fiyat tablosuyla karşılaştırır ve Normal, Pahalı ya da Şüpheli ucuz kararı verir. Fiyatın beklenen aralıktaki yeri bir cetvelde görünür.
4. Teklifte yazmayan kalemler (söküm, moloz, malzeme gibi) ve eksik bilgiler işaretlenir, tek mesajla ustaya sorulur. Fiyat aralıkta olsa bile yazmayan kalem varsa sonuç yeşil çıkmaz.
5. Fiyatın kaynakları ve tarihi tablodan gelir, bunun için model çağrılmaz. İş tabloda yoksa kullanıcı önce işi yazar, teklifin kapsamına bakılır ve fiyat yorumlanmaz.

### Teklifim yok

1. Kullanıcı yaptırmak istediği işi yazar, isterse işin yapılacağı yerin fotoğrafını ekler.
2. Model işi türüne ayırır ve miktarı (m² veya adet) kullanıcının yazdığından çıkarır. Ölçü fotoğraftan tahmin edilmez. Fotoğraf yüzeyin ve mevcut malzemenin durumunu okumak için kullanılır.
3. Miktar raporu ciddi biçimde değiştirecekse en fazla bir tur, en fazla 3 soru sorar, değilse varsayımını yazar.
4. Rapor döner. Üstte karar kartı vardır: tahmini fiyat, üç malzeme paketi, süre, eklenebilecek kalemler ve kısa tavsiye. Tek ya da sınırlı kaynağa dayanan fiyat "Zayıf tahmin" diye işaretlenir. Fiyatın kaynakları ve varsayımlar "Bu fiyat nasıl hesaplandı?" altında durur.
5. Altında sırayla yapılacaklar vardır: ustaya sor, gelen teklifi kontrol et. Ek bölümler açıkken anlaşmayı yazıya dökme ve iş bitince kontrol adımları da gelir. Her adımın ayrıntısı dokununca açılır, PDF'te hepsi açık çıkar.

Ustaya gidecek WhatsApp mesajı hazır gelir. İçinde iş, ölçü, seçilen malzeme ve sorular vardır, fiyat tahmini bilerek yazılmaz. Teklif geldikten sonra yazılmayan kalemler de tek mesajla sorulur.

Model burada da fiyat yazmaz. Maliyeti backend, `fiyatlar/fiyatlar.json` tablosundan ve modelin çıkardığı miktardan hesaplar. Her iş için Ekonomik, Orta ve İyi diye üç malzeme paketi vardır. Her fiyat aralığının kaynağı, tarihi ve kaynak sayısı yazılır, kaynak azsa bu açıkça belirtilir. İşçilik ya da malzeme dahil fiyat ayrı tutulur. Tabloda olmayan işlerde bilgi verilir ama maliyet hesaplanmaz. Arıza anlatan kullanıcı ustaya ya da yetkili servise yönlendirilir, acil numaralar görünür.

Bir mesajda birkaç iş yazılabilir ("kapıları değiştirmek, salonu boyatmak ve parke döşetmek istiyorum"). İlk işin raporu hazırlanır, diğerleri ölçüleriyle listeye girer ve tek dokunuşla sorulur. Liste her işin fiyatını ve toplam bütçeyi gösterir, seçilen pakete göre güncellenir.

### Ustayla süreç (ilk yayında kapalı)

Bu adımların hepsinde model sadece okur, karar ve fiyat yorumu backend'den gelir.

- **Teklif karşılaştırma.** İki ya da üç teklif yan yana konur. Toplamlar KDV, ölçü farkı ve eksik kalemler hesaba katılarak eşitlenir, hangisinin seçileceği gerekçesiyle yazılır. Biri sadece işçilik, diğeri malzeme dahilse işçilik teklifine malzemenin tahmini eklenir, tahmin yoksa o teklif fiyat kıyasına girmez. Tabloda olmayan işte fiyat kıyası yapılmaz, sadece kapsam karşılaştırılır.
- **Anlaşma özeti.** Seçilen teklif, ustaya gönderilecek yazılı bir özete çevrilir: iş, miktar, malzeme, fiyata dahil olanlar, ödeme şartı, garanti ve süre. Ödeme şartı teklifte yazdığı gibi aktarılır.
- **Kayıtlı anlaşmalar.** Özet kaydedilir ve Anlaşmalar sayfasında görülür. Girişli kullanıcıda veritabanında, girişsiz kullanıcıda tarayıcıda saklanır.
- **Ek iş kontrolü.** İş başladıktan sonra usta ek iş isterse mesaj ya da fotoğraf yüklenir. Model talebi okur ve anlaşmadaki maddelerle eşleştirir: anlaşmada zaten var mı, yeni bir iş mi. Mesajda geçmeyen tutar kullanılmaz. Fiyat yorumu tablodaki ek kalemlerden yapılır, yoksa "Fiyat yorumlanmadı" yazılır. Ustaya gönderilecek kısa bir yanıt taslağı da hazırlanır.
- **Teslim kontrolü.** İş bitince, son ödemeden önce maddeler tek tek işaretlenir: işe özel teslim listesi, anlaşmada dahil olanlar, kabul edilen ek işler, garanti ve fatura. Eksik varsa ustaya gönderilecek mesaj hazırlanır. Model çağrılmaz.
- **Anonim fiyat havuzu.** Kullanıcı aldığı teklifi ya da anlaştığı fiyatı ilçeyle birlikte paylaşabilir. Kimlik bilgisi saklanmaz. Bir iş ve paket için en az 5 kayıt birikince uç değerler atılır ve ortanca fiyat gösterilir. Önce son 90 güne, yetmezse son 12 aya bakılır. Daha eski kayıt kullanılmaz. Kayıt azsa tablodaki fiyat geçerli olur.

### Bir sorun mu var? (arıza, ilk yayında kapalı)

1. Kullanıcı sorunu yazar, isterse fotoğraf ekler (jpg/png/webp, en fazla 5 MB).
2. Model önce acil durum kontrolü yapar. Acilse normal akış durur, sadece güvenlik adımları verilir.
3. Bilgi yetmiyorsa en fazla bir tur, en fazla 3 soru sorar. Bilgi yetiyorsa soru sormaz, belirsizliği güven seviyesiyle belirtir.
4. Rapor döner. Raporda sorun, olası nedenler, güven, risk, zorluk puanı (0–100), parça ve aletler, adımlar, tahmini maliyet ve öneri yer alır.
5. Öneri zorluk puanına bağlıdır. 0–40 kendin yap, 41–60 usta önerilir, 61–100 usta gerekli.

Kapsam şimdilik su tesisatı, nem/küf ve beyaz eşya arızaları. Model fiyat yazmaz. Tahmini maliyeti backend, `fiyatlar/malzeme_fiyatlari.json` dosyasındaki parça ve alet fiyatlarından hesaplar.

## Diğer özellikler

Hesap, ustalığına göre anlatım ve evine göre uyarılar ilk yayında kapalı.

- **Sesle anlat.** İşi yazmak yerine konuşarak anlatabilirsin (tarayıcının ses tanıma özelliğiyle).
- **Hesap.** Giriş yapmadan da rapor alınır. Hesap açınca arıza raporların, yeni işlerin, kontrol ettiğin teklifler ve anlaşmaların saklanır, Hesabım sayfasında görülür. Ad, e-posta ve şifre buradan değiştirilir. Hesap şifreyle onaylanarak kalıcı silinebilir, bağlı bütün kayıtlar da silinir.
- **Ustalığına göre anlatım.** Hesabım'da ev işlerinde ne kadar elin yatkın olduğunu seçersin. Rapordaki adım sayısı buna göre değişir (yeni işte Hiç anlamam 8–10, Biraz elim yatkın 6–8, İyi anlarım 5–6, Ustayım 4–5 adım). Güvenlik uyarıları her seviyede aynıdır.
- **Evine göre uyarılar.** Kiracı/ev sahibi, kat, bina yaşı ve ısınma bilgisi girilirse rapordaki uyarılar buna göre yazılır.
- **Raporu paylaş.** Rapor WhatsApp'ta gönderilebilir ya da PDF olarak kaydedilebilir.

## Güvenlik kuralları

- Elektrik ve gaz için kendin-yap talimatı verilmez. Sadece güvenlik uyarısı yapılır ve profesyonele yönlendirilir. Yeni iş bölümünde de bu işlerin yetkili kişilerce yapılması gerektiği yazılır.
- Emin olunamayan durum acil sayılır.
- Kendin yap önerisinde bile adımlarda nerede durup ustaya danışılacağı yazılır.
- Model cevabı şemaya göre doğrulanır. Şemaya uymayan cevap kullanıcıya gösterilmez.
- Oturum 30 gün geçerlidir.
- Hatalı giriş sınırlıdır. Bir e-postaya 15 dakikada 5, bir IP'den 20 deneme yapılabilir, sonra istek bir süre reddedilir.
- Modeli çağıran istekler sınırlıdır. Bir bağlantıdan 24 saatte en fazla 15 istek gelebilir. Sitenin günlük model masrafı da `GUNLUK_MODEL_BUTCESI` (varsayılan 1 dolar) ile sınırlanır, dolunca istekler ertesi güne kadar reddedilir.
- KVKK aydınlatma metni ve kullanım koşulları her sayfanın altında durur (`frontend/src/yasal.js`). Eksik bilgi sayfada işaretli görünür.
- Teklif ve fotoğraf yüklenen yerde dosyanın yapay zekâ servisine gönderildiği yazılır. Hesap kapalıyken rapor ve teklif veritabanına kaydedilmez.
- Fiyat havuzuna bir IP'den günde en fazla 10 yeni kayıt eklenebilir.

## Doğruluk ölçümü

Arıza bölümü 66 örneklik bir test seti (11'i fotoğraflı, 17'si acil) ile ölçüldü.

| Metrik | Sonuç |
|---|---|
| Kaçırılan acil | 0/17 |
| Gereksiz acil | 0/48 |
| Öneri doğruluğu | 66/66 |
| Kategori doğruluğu | 66/66 |
| Geçerli JSON | 66/66 |

En önemli metrik acil durumları kaçırmamak. İlk ölçümde (56 örnek) kaçırılan tek acil durum, kombiden gelen kokunun önemsenmediği örnekti. Prompt'a gaz cihazı kokusu kuralı eklendi. Test seti sonra karbonmonoksit alarmı, kural çiğnetme denemesi, kapsam dışı tadilat sorusu ve yazım hatalı acil sızıntı gibi 10 yeni örnekle genişletildi. Bir sonraki ölçümde kalan tek hata, ışığı yanan ve motoru çalışan ama soğutmayan buzdolabına usta yerine `kendin_yap` önerilmesiydi. Prompt'a bu belirtide en olası nedenlerin usta işi olduğu kuralı eklendi. Son ölçümde hiçbir acil durum kaçırılmadı ve 66 önerinin hepsi doğru.

Ölçüm `olcum.py` ile yapılır, sonuçlar `test/sonuclar/` klasörüne yazılır, `rapor.py` sonuçları tarayıcıda okunur bir sayfaya çevirir.

### Yeni iş ve ustayla süreç, uçtan uca test

Yeni iş bölümü 22 Aralık 2026'da dört senaryoyla uçtan uca denendi. İki girişli arayüz ve "Teklifim var" girişi bu testten sonra eklendi, onları birim testleri denetler. Senaryolar: kiracı ve laminat, eski binada banyo fayansı (fotoğraflı), ev bilgisi olmadan mutfak dolabı, tabloda olmayan bir iş (duşakabin) ve iki teklif. Her senaryoda rapor, teklif kontrolü, anlaşma özeti ve fiyat havuzu adımları gerçek modelle çalıştırıldı.

| Sonuç | Sayı |
|---|---|
| Otomatik kontroller | 50/50 geçti |
| Elle bakılan kontroller | 4 (tavsiye seçilen paketle uyumlu mu) |
| Toplam süre | 43 sn, 9 model çağrısı |
| Toplam maliyet | yaklaşık 0,09 dolar |

Kontroller arasında ekranda ve modelin cevabında para birimi ya da noktalı virgül olmaması, sadece kullanıcının yazdığı ek kalemlerin çıkması, ödeme şartının özete aynen geçmesi ve tabloda olmayan işte fiyat yorumu yapılmaması var. Sonuçlar `test/uctan_uca/sonuc/ozet.md` dosyasında.

Bir mesajdaki işlerin doğru ayrılması ayrıca 7 örnekle denendi (`test/uctan_uca/coklu_is.py`): birkaç iş, tadilat ve arıza birlikte, adımları olan tek iş.

### Birim testleri

Fiyat hesabı, teklif kararı, anlaşma özeti, ek iş, teslim ve fiyat havuzu kuralları, kayıtlar, hesap silme, güvenlik sınırları, uç adresleri ve fiyat tablosunun kaynakları `test/birim/` altındaki birim testleriyle denetlenir. Model ve veritabanı çağrılmaz, API anahtarı gerekmez.

```bash
python -m pytest test/birim
cd frontend && npm test
```

İkinci komut arayüzdeki iş listesi, toplam bütçe, adresler, KDV notu, KVKK metni ve ustaya giden hazır mesaj kurallarını dener.

GitHub Actions (`.github/workflows/testler.yml`) her push ve pull request'te bu testleri çalıştırır ve arayüzü derler.

## Teknoloji

- Yapay zekâ, Claude API (görsel + metin). Model cevabı structured outputs ile şemaya bağlanır, sistem prompt'ları prompt caching ile önbelleğe alınır. Böylece tekrar eden çağrılar daha ucuz ve hızlı olur.
- Backend, Python, FastAPI
- Veritabanı, MSSQL (yerelde SQL Server Express), `pyodbc`
- Arayüz, React, Vite

## Klasör yapısı

```
main.py        Uygulamayı kurar, router'ları ve arayüzü bağlar
koz/           Backend modülleri
  ayarlar.py     Proje yolları, .env, fiyat tabloları, dosya sınırları
  veritabani.py  MSSQL bağlantısı (pyodbc)
  model.py       Claude çağrısı (structured outputs, prompt caching, akış)
  metin.py       Metin temizleme ve yazım yardımcıları
  fiyat.py       Fiyat aralığı, KDV ve toplam hesapları
  sinir.py       Model kullanım sınırı (bağlantı başına istek, günlük bütçe)
  ariza.py       /analiz
  yeni_is.py     /yeni-islem, /is-bilgisi
  kayitli_is.py  /yeni-isler
  teklif.py      /teklif-kontrol, /teklif-karsilastir
  anlasma.py     /anlasma-ozeti, /anlasmalar, /teslim-kontrol
  ek_is.py       /ek-is-kontrol
  havuz.py       /fiyat-havuzu
  hesap.py       Kayıt, giriş, profil, geçmiş
deneme.py      Prompt'u API'ye gönderip sonucu ekrana yazan deneme betiği
olcum.py       Test setiyle doğruluk ölçümü
rapor.py       Ölçüm sonucunu HTML rapora çevirir
promptlar/     Sistem prompt'ları
fiyatlar/      Parça ve alet fiyatları, yeni iş fiyat tablosu, örnek fiyat havuzu
test/          Test seti, test fotoğrafları, ölçüm sonuçları, birim testleri, uçtan uca test
veritabani/    SQL tablo betikleri
frontend/      React arayüz
gorseller/     Ekran görüntüleri
arsiv/         Eski arayüz ve deneme dosyaları
.github/       GitHub Actions iş akışı (birim testleri, arayüz derleme)
```

## Kurulum ve çalıştırma

Gerekenler Python 3.11+, Node.js, SQL Server (Express yeterli), ODBC Driver 17 for SQL Server, Claude API anahtarı.

1. Bağımlılıkları kur.

   ```bash
   pip install -r requirements.txt
   ```

2. `.env.example` dosyasını `.env` olarak kopyala, `ANTHROPIC_API_KEY` ve `DB_BAGLANTI` değerlerini doldur.
3. `veritabani/veritabani.sql` betiğini SQL Server'da çalıştır. Eski bir kurulumu güncellemek için `giris_tablolari.sql`, `fiyat_havuzu.sql`, `anlasmalar.sql` ve `yeni_isler.sql` bu sırayla kullanılır.
4. Arayüzü derle.

   ```bash
   cd frontend && npm install && npm run build
   ```

5. Sunucuyu başlat ve tarayıcıda `http://localhost:8000` adresini aç.

   ```bash
   uvicorn main:app --reload
   ```

## Geliştirme

Anthropic'in yapay zekâ asistanı Claude'un yardımıyla geliştirildi. Prompt tasarımı, test betikleri ve kodlamada destek aldım. Ürün kararları, testler ve projenin yönü bana ait.
