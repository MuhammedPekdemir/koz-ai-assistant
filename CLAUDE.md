# Koz — Proje Talimatları

Bu dosya projenin kurallarını ve kararlarını tutar. Her oturumda önce bunu oku.

## Proje nedir

Koz, ev için yapay zekâ destekli bir asistan. İki bölümü var:

- **Bir sorun mu var? (arıza):** Kullanıcı evdeki arızayı yazar, isterse fotoğraf ekler. Koz olası nedenleri, riski, zorluğu ve kendin mi yapılır, usta mı gerekir sorusunun cevabını içeren yapılandırılmış bir rapor döner.
- **Yeni bir iş mi var? (yeni iş / tadilat):** Kullanıcı yaptıracağı işi yazar (boya ve badana, zemin, kapı ve pencere, dış cephe gibi). Koz malzeme seçeneklerini, iş adımlarını, ustaya sorulacakları ve kaynaklı yaklaşık fiyatı çıkarır. Usta teklifi kontrolü, teklif karşılaştırma, anlaşma özeti ve anonim fiyat havuzu bu bölüme bağlıdır.

Amaç ustanın yerini almak değil, kullanıcının doğru kararı vermesini sağlamak: arızada basit işi kendi yapsın, riskli işte vakit kaybetmeden profesyonele gitsin. Yeni işte ne istediğini ve ne kadar tutacağını bilerek ustayla konuşsun.

Kişisel CV projesi. Ürün anlatımı ve ekran görüntüleri `README.md`'de.

## Temel ilke: model fiyat uydurmaz

Fiyatları model yazmaz, backend tablolardan hesaplar:
- Arıza: `fiyatlar/malzeme_fiyatlari.json` (parça ve alet fiyatları), `estimated_cost` alanına.
- Yeni iş ve teklif kontrolü: `fiyatlar/fiyatlar.json`. Her fiyat aralığının kaynağı, tarihi ve kaynak sayısı vardır. Kaynak azsa bu açıkça yazılır.
- Fiyat havuzu: kullanıcıların paylaştığı anonim fiyatlar (`Fiyatlar_Kullanici` tablosu), örnek veri `fiyatlar/ornek_havuz.json`.

Tabloda olmayan işte fiyat yorumlanmaz, sadece bilgi verilir.

## Arıza bölümü

Tam analiz yapılan kategoriler:
- `su_tesisati` — sızıntı, damlatan musluk, tıkanık gider, rezervuar, düşük basınç
- `nem_kuf` — duvarda, tavanda, pencere kenarında nem, küf, kabarma
- `beyaz_esya` — çamaşır makinesi, bulaşık makinesi, buzdolabı

Çözüm rehberi verilmeyen, sadece güvenlik uyarısı yapılıp profesyonele yönlendirilen kategoriler:
- `elektrik`, `gaz`

Ev arızası olmayan girdiler: `kapsam_disi`.

## Promptlar

Sistem prompt'ları `promptlar/` klasöründe. Model çağrısında dosyadaki metin kullanılır, prompt'u koda gömme, dosyadan oku.
- `ariza_prompt.md`: arıza bölümü
- `yeni_islem_prompt.md`: yeni iş bölümü
- `teklif_prompt.md`: usta teklifi kontrolü
- `ek_is_prompt.md`: iş başladıktan sonra gelen ek iş talebini okuma
- `grok_bot.md`: Grok danışmanın talimatı (uygulamanın parçası değil, aşağıdaki "Grok danışman" bölümüne bak)

Aşağıdaki kurallar arıza prompt'u içindir.

Prompt'un temel kuralları:
- Analizden önce acil durum kontrolü. Acilse normal akış durur, sadece güvenlik adımları verilir.
- Emin olunamayan durum acil sayılır.
- Fotoğrafta kaba/bitmemiş görüntü tek başına acil değildir; gerçek acil belirti aranır. Önce sorulan şey değerlendirilir, sorulmayan ama dikkat çeken şey `safety_warning` alanında belirtilir.
- Soru sormak istisnadır. Bilgi yetiyorsa soru sorulmaz, belirsizlik `confidence` ile ifade edilir. En fazla bir soru turu, en fazla 3 soru.
- Öneri zorluk puanına bağlı: 0–40 `kendin_yap`, 41–60 `usta_onerilir`, 61–100 `usta_gerekli`. Elektrik/gazda en az `usta_gerekli`, acil durumda `acil_profesyonel`.
- `kendin_yap` verilse bile kullanıcıya tam güven verilmez; adımlarda nerede durup ustaya danışacağı belirtilir.
- Güven `dusuk`/`orta` ise ve en olası neden (ilk neden) usta gerektiriyorsa `kendin_yap` verilmez. Düşük olasılıklı usta nedenleri `kendin_yap`'ı engellemez; son adımda ustaya geçiş noktası yazılır. Puan ile öneri çelişmez.
- Analiz yapılmadığında `difficulty` alanı `null` olur, 0 değil.
- Liste alanları hiçbir zaman `null` olmaz, boşsa `[]`. Acil durumda `risk_level` her zaman `acil`.
- Çıktı sadece JSON. Alan değerleri ASCII kodla yazılır (`kendin_yap`, `dusuk` vb.), Türkçe karşılıkları arayüzde gösterilir. Metin alanları Türkçe.

## Arıza çıktı şeması

```json
{
  "category": "su_tesisati | nem_kuf | beyaz_esya | elektrik | gaz | kapsam_disi | null",
  "emergency": false,
  "needs_more_info": false,
  "questions": [],
  "problem": "string | null",
  "possible_causes": ["string"],
  "confidence": "dusuk | orta | yuksek | null",
  "risk_level": "dusuk | orta | acil | null",
  "difficulty": "0-100 | null",
  "parts_and_tools": [{"item": "string", "price_key": "string | null", "quantity": 1}],
  "steps": ["string"],
  "estimated_cost": "null (backend doldurur: lines, parts_min/max, tools_min/max, unpriced, note, price_date)",
  "recommendation": "kendin_yap | usta_onerilir | usta_gerekli | acil_profesyonel | null",
  "safety_warning": "string | null"
}
```

Backend her cevabı bu şemaya göre doğrular. Şemaya uymayan cevap kullanıcıya gösterilmez.

## Backend

`main.py` (FastAPI) sadece uygulamayı kurar: bölümlerin router'larını ekler, React arayüzünü `/` adresinden sunar. Çalıştırma `uvicorn main:app`. Kod `koz/` paketinde:
- `ayarlar.py`: proje kökü (`KOK`), `.env`, fiyat tabloları, dosya sınırları
- `veritabani.py`: `baglan()` (pyodbc, `DB_BAGLANTI`)
- `model.py`: Claude çağrısı (`MODEL` sabiti, structured outputs şeması, prompt caching, akış)
- `metin.py`: kullanıcıya dönük metin temizleme ve yazım yardımcıları
- `fiyat.py`: `fiyatlar.json`'dan aralık, KDV ve toplam hesapları (yeni iş, teklif, anlaşma, ek iş, havuz ortak kullanır)
- Bölümler, her biri kendi `router`'ı ile: `ariza.py`, `yeni_is.py`, `teklif.py`, `anlasma.py` (anlaşma özeti ve kayıtlı anlaşmalar), `ek_is.py`, `havuz.py`, `hesap.py` (hesap, oturum, geçmiş, deneme sınırları)

Uç adresleri:

- Arıza: `POST /analiz`. `aciklama`, isteğe bağlı `foto` (jpg/png/webp, en fazla 5 MB). Soru turu durumsuz: model soru sorarsa istemci aynı açıklama ve fotoğrafı, `sorular` ve `cevaplar` listeleriyle tekrar gönderir. Model ikinci kez soru sorarsa hata döner.
- Yeni iş: `POST /yeni-islem`, akışlı sürümü `POST /yeni-islem/akis`.
- Teklif: `POST /teklif-kontrol`, `POST /teklif-karsilastir`, `POST /anlasma-ozeti`.
- Kayıtlı anlaşmalar: `GET/POST /anlasmalar`, `POST /anlasmalar/{id}/ek-isler`, `DELETE /anlasmalar/{id}` (girişli kullanıcı, girişsizde tarayıcıda `kozAnlasmalar`).
- Ek iş kontrolü: `POST /ek-is-kontrol`. Model sadece talebi okur ve anlaşma maddeleriyle eşleştirir. Yazıyla gelen talepte mesajda geçmeyen tutar kullanılmaz. Fiyat yorumu `fiyatlar.json` ek kalemlerinden, yoksa "Fiyat yorumlanmadı.", yanıt taslağı şablondan.
- Fiyat havuzu: `GET /fiyat-havuzu`, `GET /fiyat-havuzu/ilceler`, `POST /fiyat-havuzu`.
- Hesap: `/kayit`, `/giris`, `/cikis`, `/profil`, `/profil/sifre`, `/gecmis`, `/gecmis/{kayit_id}`. Giriş yapmadan da rapor alınır, giriş yapılınca raporlar saklanır. Oturum 30 gün geçerli (`OTURUM_SURESI_GUN`). Hatalı giriş sınırı: bir e-postaya 15 dakikada 5, bir IP'den 20 deneme, sonra 429. Fiyat havuzuna bir IP'den günde en fazla 10 yeni kayıt. Sayaçlar bellekte, sunucu yeniden başlayınca sıfırlanır.

Her başarılı analiz veritabanına kaydedilir. Kayıt başarısız olsa da kullanıcı raporunu alır.

## Teknoloji

- Yapay zekâ: Claude API (görsel + metin)
- Backend: Python, FastAPI
- Veritabanı: MSSQL. Yerelde SQL Server Express, `Coz` veritabanı. Tablolar: `Kullanicilar`, `Oturumlar`, `Analizler`, `Fiyatlar_Kullanici`, `Anlasmalar` (`veritabani/veritabani.sql`, mevcut kurulum için `veritabani/anlasmalar.sql`). Bağlantı `pyodbc` ile, bağlantı metni `.env`'deki `DB_BAGLANTI`
- Arayüz: React + Vite (`frontend/`). Derlenmiş hali `frontend/dist/`, `npm run build` ile üretilir.

API anahtarları koda gömülmez, ortam değişkeninden okunur. `.env` dosyası repoya girmez.

## Ölçüm

Arıza bölümü `test/test_seti.json` (66 örnek, 11'i fotoğraflı, 17'si acil) ile `olcum.py` üzerinden ölçülür. Sonuçlar `test/sonuclar/`, HTML raporu `rapor.py` üretir. En önemli metrik acil durumları kaçırmamak. Güncel sonuçlar README'de.

Birim testleri `test/birim/` altında: fiyat hesabı, teklif kararı, anlaşma özeti, ek iş ve fiyat havuzu kuralları. Model ve veritabanı çağrılmaz, para harcamaz. Çalıştırma: `python -m pytest test/birim`. GitHub Actions (`.github/workflows/testler.yml`) her push'ta bu testleri çalıştırır ve arayüzü derler. Bu kurallarda değişiklik yapınca testleri çalıştır.

## Durum

Tamamlananlar: arıza bölümü, yeni iş bölümü, hesap ve geçmiş, React arayüzü, arıza ölçümü (66 örnek), README ve demo videosu, usta teklifi kontrolü, teklif karşılaştırma, anlaşma özeti, kayıtlı anlaşmalar, ek iş kontrolü, fiyat havuzu, güvenlik sınırları, structured outputs ve prompt caching, birim testleri ve CI, `koz/` modülleri.

## Çalışma kuralları

- Türkçe yaz.
- Sadece istenen şeyi yap, istenmeyen kod ve adım ekleme.
- Önemli bir karar değişirse bu dosyayı güncelle.
- Güvenlik kuralları pazarlık konusu değil: elektrik ve gaz için kendin-yap talimatı üretilmez, acil durum kontrolü atlanmaz. Yeni iş bölümünde de bu işlerin yetkili kişilerce yapılması gerektiği yazılır.
- Kullanıcıya dönük metinlerde Türkçe yazım kurallarına uy, noktalı virgül kullanma, kısa ve sade yaz.
- Kullanıcı açıkça istemedikçe commit atma, GitHub'a push yapma.

## Grok danışman

Projede `ask_grok` aracı var (`araclar/grok_mcp.py`, `.mcp.json`). Grok'tan (xAI API, model `.env`'deki `GROK_MODEL`) ikinci görüş alır. Grok'un talimatı `promptlar/grok_bot.md`'de, kullanıcının Grok Bot uygulamasındaki "fikir geliştir" botundan aktarıldı. Her soru-cevap `araclar/grok_gecmis/` klasörüne kaydedilir.

- **Grok'a sadece kullanıcı açıkça isterse sor** ("Grok'a sor", "Grok'a danış" gibi). Kendiliğinden, otomatik ya da her adımdan sonra çağırma. Her çağrı kullanıcının xAI kredisini harcar.
- Grok'a giden metne `.env` içeriği, API anahtarı veya bağlantı metni koyma.
- Grok'un cevabını olduğu gibi uygulama. Kullanıcıya özetle, katıldığın ve katılmadığın noktaları belirt, uygulamadan önce onay al.
- Dosyaları sadece Claude değiştirir. Grok sadece görüş verir.
- `.claude/settings.json` içindeki `ask` kuralı her Grok çağrısında kullanıcı onayını zorunlu kılar. Bu kuralı kaldırma.
- Token sınırı: Grok'a harcanan toplam token `GROK_TOKEN_LIMIT`'e (500.000) ulaşınca `ask_grok` durur ve `LIMIT:` döner. O zaman dur, kullanıcıya bildir. `grok_limit_onayla` aracını sadece kullanıcı açıkça onay verirse çağır. Kullanım `araclar/grok_kullanim.json` dosyasında tutulur, bu dosyayı elle değiştirme.
