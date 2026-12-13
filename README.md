# Koz

![Durum: son aşamada](https://img.shields.io/badge/durum-son%20a%C5%9Famada-yellowgreen)
[![Testler](https://github.com/MuhammedPekdemir/koz-ai-assistant/actions/workflows/testler.yml/badge.svg)](https://github.com/MuhammedPekdemir/koz-ai-assistant/actions/workflows/testler.yml)

**Uğraşmadan önce, Koz sende.**

Ev için yapay zekâ destekli bir asistan. Evde bir şey bozulduğunda da, eve bir iş yaptırmak istediğinde de (cam balkon, pencere, boya, parke gibi) kullanılır. İki bölümü var.

- **Bir sorun mu var?** Evdeki arızayı yaz ya da fotoğrafını çek. Koz olası nedenleri, riski ve zorluğu çıkarır. Kendin mi yaparsın, usta mı gerekir, söyler. Tesisat, ev aletleri, nem ve küf sorunlarında tam analiz yapar. Elektrik ve gazda güvenlik uyarısı verip profesyonele yönlendirir.
- **Yeni bir iş mi var?** Yaptıracağın işi yaz (boya ve badana, zemin, kapı ve pencere, dış cephe). Koz malzeme seçeneklerini, işin adımlarını, ustaya sorulacakları ve yaklaşık fiyatı çıkarır. Böylece ustayla bilerek konuşursun. Ustadan teklif gelince teklifi kontrol eder, teklifleri karşılaştırır, anlaşmayı özetler ve iş sırasında gelen ek iş taleplerini okur.

Amaç ustanın yerini almak değil, doğru kararı vermeni sağlamak. Arızada basit işi kendin yap, riskli işte vakit kaybetmeden profesyonele git. Yeni bir işte ne istediğini ve ne kadar tutacağını bilerek ustayla konuş.

## Durum

İki bölüm de çalışıyor ve yerelde kurulabiliyor. Yeni iş bölümüne bağlı özellikler (teklif kontrolü, teklif karşılaştırma, anlaşma özeti, ek iş kontrolü, fiyat havuzu) eklendi ve uçtan uca testten geçti. Backend modüllere bölündü. Şu sıralar bu özellikler gerçek tekliflerle deneniyor.

Sıradaki işler:

- **Fiyat havuzunu büyütmek.** Bir iş için en az 5 gerçek kayıt birikmeden havuz fiyatı gösterilmiyor. Şimdilik çoğu işte tablodaki fiyat geçerli.
- **Teklif okuma ölçümü.** Arıza bölümündeki gibi, gerçek teklif örnekleriyle bir test seti.

Son güncelleme: Aralık 2026

![Ana sayfa](gorseller/ana-sayfa.png)

## Demo videosu

[Demo videosunu izle (1 dk 38 sn)](gorseller/koz-demo.mp4). Videoda giriş, hesap açma, fotoğraflı arıza, soru sorulan arıza, yeni iş ve Hesabım'daki raporlar.

## Ekran görüntüleri

| Arıza raporu | Yeni iş raporu |
|---|---|
| ![Arıza raporu](gorseller/ariza-raporu.png) | ![Yeni iş raporu](gorseller/yeni-is-raporu.png) |

## Nasıl çalışır

### Bir sorun mu var? (arıza)

1. Kullanıcı sorunu yazar, isterse fotoğraf ekler (jpg/png/webp, en fazla 5 MB).
2. Model önce acil durum kontrolü yapar. Acilse normal akış durur, sadece güvenlik adımları verilir.
3. Bilgi yetmiyorsa en fazla bir tur, en fazla 3 soru sorar. Bilgi yetiyorsa soru sormaz, belirsizliği güven seviyesiyle belirtir.
4. Rapor döner. Raporda sorun, olası nedenler, güven, risk, zorluk puanı (0–100), parça ve aletler, adımlar, tahmini maliyet ve öneri yer alır.
5. Öneri zorluk puanına bağlıdır. 0–40 kendin yap, 41–60 usta önerilir, 61–100 usta gerekli.

Kapsam şimdilik su tesisatı, nem/küf ve beyaz eşya arızaları. Model fiyat yazmaz. Tahmini maliyeti backend, `fiyatlar/malzeme_fiyatlari.json` dosyasındaki parça ve alet fiyatlarından hesaplar.

### Yeni bir iş mi var? (yeni iş)

1. Kullanıcı yaptırmak istediği işi yazar, isterse işin yapılacağı yerin fotoğrafını ekler.
2. Model işi türüne ayırır ve miktarı (m² veya adet) kullanıcının yazdığından çıkarır. Ölçü fotoğraftan tahmin edilmez. Fotoğraf yüzeyin ve mevcut malzemenin durumunu okumak için kullanılır.
3. Miktar raporu ciddi biçimde değiştirecekse en fazla bir tur, en fazla 3 soru sorar, değilse varsayımını yazar.
4. Rapor döner. Raporda işin tanımı, malzeme seçenekleri, teknik detaylar, iş adımları, ustaya sorulacaklar, dikkat edilecek noktalar, süre, varsayımlar ve tahmini maliyet yer alır.

Model burada da fiyat yazmaz. Maliyeti backend, `fiyatlar/fiyatlar.json` tablosundan ve modelin çıkardığı miktardan hesaplar. Her iş için Ekonomik, Orta ve İyi diye üç malzeme paketi vardır. Her fiyat aralığının kaynağı, tarihi ve kaynak sayısı yazılır, kaynak azsa bu açıkça belirtilir. İşçilik ya da malzeme dahil fiyat ayrı tutulur. Tabloda olmayan işlerde bilgi verilir ama maliyet hesaplanmaz. Arıza anlatan girdiler arıza bölümüne yönlendirilir.

### Ustayla süreç

Yeni iş raporundan sonra ustayla konuşma aşamasına geçilir. Bu adımların hepsinde model sadece okur, karar ve fiyat yorumu backend'den gelir.

- **Teklif kontrolü.** Ustanın teklifi fotoğraf, PDF ya da yazı olarak yüklenir. Model teklifi okur (kalemler, toplam, miktar, KDV, malzeme, ödeme şartı, garanti, süre). Backend toplamı fiyat tablosuyla karşılaştırır ve Normal, Pahalı ya da Şüpheli ucuz kararı verir. Teklifte yazılmamış kalemler (söküm, moloz, malzeme gibi) ve eksik bilgiler uyarı olarak çıkar.
- **Teklif karşılaştırma.** İki ya da üç teklif yan yana konur. Toplamlar KDV ve eksik kalemler hesaba katılarak eşitlenir, hangisinin seçileceği gerekçesiyle yazılır. Tabloda olmayan işte fiyat kıyası yapılmaz, sadece kapsam karşılaştırılır.
- **Anlaşma özeti.** Seçilen teklif, ustaya gönderilecek yazılı bir özete çevrilir: iş, miktar, malzeme, fiyata dahil olanlar, ödeme şartı, garanti ve süre. Ödeme şartı teklifte yazdığı gibi aktarılır.
- **Kayıtlı anlaşmalar.** Özet kaydedilir ve Anlaşmalar sayfasında görülür. Girişli kullanıcıda veritabanında, girişsiz kullanıcıda tarayıcıda saklanır.
- **Ek iş kontrolü.** İş başladıktan sonra usta ek iş isterse mesaj ya da fotoğraf yüklenir. Model talebi okur ve anlaşmadaki maddelerle eşleştirir: anlaşmada zaten var mı, yeni bir iş mi. Mesajda geçmeyen tutar kullanılmaz. Fiyat yorumu tablodaki ek kalemlerden yapılır, yoksa "Fiyat yorumlanmadı" yazılır. Ustaya gönderilecek kısa bir yanıt taslağı da hazırlanır.
- **Anonim fiyat havuzu.** Kullanıcı aldığı teklifi ya da anlaştığı fiyatı ilçeyle birlikte paylaşabilir. Kimlik bilgisi saklanmaz. Bir iş ve paket için en az 5 kayıt birikince uç değerler atılır ve ortanca fiyat gösterilir. Önce son 90 güne, yetmezse son 12 aya bakılır. Daha eski kayıt kullanılmaz. Kayıt azsa tablodaki fiyat geçerli olur.

## Diğer özellikler

- **Sesle anlat.** Sorunu ya da işi yazmak yerine konuşarak anlatabilirsin (tarayıcının ses tanıma özelliğiyle).
- **Hesap.** Giriş yapmadan da rapor alınır. Hesap açınca raporların ve anlaşmaların saklanır, Hesabım sayfasında görülür. Ad, e-posta ve şifre buradan değiştirilir.
- **Ustalığına göre anlatım.** Hesabım'da ev işlerinde ne kadar elin yatkın olduğunu seçersin. Rapordaki adım sayısı buna göre değişir (Hiç anlamam 8–12, Biraz elim yatkın 6–8, İyi anlarım 4–6, Ustayım 3–5 adım). Güvenlik uyarıları her seviyede aynıdır.
- **Evine göre uyarılar.** Kiracı/ev sahibi, kat, bina yaşı ve ısınma bilgisi girilirse rapordaki uyarılar buna göre yazılır.
- **Raporu paylaş.** Rapor WhatsApp'ta gönderilebilir ya da PDF olarak kaydedilebilir.

## Güvenlik kuralları

- Elektrik ve gaz için kendin-yap talimatı verilmez. Sadece güvenlik uyarısı yapılır ve profesyonele yönlendirilir. Yeni iş bölümünde de bu işlerin yetkili kişilerce yapılması gerektiği yazılır.
- Emin olunamayan durum acil sayılır.
- Kendin yap önerisinde bile adımlarda nerede durup ustaya danışılacağı yazılır.
- Model cevabı şemaya göre doğrulanır. Şemaya uymayan cevap kullanıcıya gösterilmez.
- Oturum 30 gün geçerlidir.
- Hatalı giriş sınırlıdır. Bir e-postaya 15 dakikada 5, bir IP'den 20 deneme yapılabilir, sonra istek bir süre reddedilir.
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

Yeni iş bölümü dört senaryoyla uçtan uca denendi: kiracı ve laminat, eski binada banyo fayansı (fotoğraflı), ev bilgisi olmadan mutfak dolabı, tabloda olmayan bir iş (duşakabin) ve iki teklif. Her senaryoda rapor, teklif kontrolü, anlaşma özeti ve fiyat havuzu adımları gerçek modelle çalıştırıldı.

| Sonuç | Sayı |
|---|---|
| Otomatik kontroller | 50/50 geçti |
| Elle bakılan kontroller | 4 (tavsiye seçilen paketle uyumlu mu) |
| Toplam süre | 52 sn, 9 model çağrısı |
| Toplam maliyet | yaklaşık 0,13 dolar |

Kontroller arasında ekranda ve modelin cevabında para birimi ya da noktalı virgül olmaması, sadece kullanıcının yazdığı ek kalemlerin çıkması, ödeme şartının özete aynen geçmesi ve tabloda olmayan işte fiyat yorumu yapılmaması var. Sonuçlar `test/uctan_uca/sonuc/ozet.md` dosyasında.

### Birim testleri

Fiyat hesabı, teklif kararı, anlaşma özeti, ek iş ve fiyat havuzu kuralları ile güvenlik sınırları `test/birim/` altındaki birim testleriyle denetlenir. Model ve veritabanı çağrılmaz, API anahtarı gerekmez.

```bash
python -m pytest test/birim
```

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
  ariza.py       /analiz
  yeni_is.py     /yeni-islem
  teklif.py      /teklif-kontrol, /teklif-karsilastir
  anlasma.py     /anlasma-ozeti, /anlasmalar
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
3. `veritabani/veritabani.sql` betiğini SQL Server'da çalıştır. Eski bir kurulumu güncellemek için `giris_tablolari.sql`, `fiyat_havuzu.sql` ve `anlasmalar.sql` kullanılır.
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
