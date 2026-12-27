# Koz — Proje Talimatları

Bu dosya projenin kurallarını ve kararlarını tutar. Her oturumda önce bunu oku.

## Proje nedir

Koz, evine iş yaptıracak kişi için yapay zekâ destekli bir asistan. Sitenin tek fikri: **"Ustanın teklifini kabul etmeden önce kontrol et."** İki girişi var:

- **Teklifim var (`#/teklif`, iş seçili bağlantı `#/teklif?is=boya`):** Kullanıcı ustanın teklifini ekler. Koz fiyatını tabloyla karşılaştırır, yazmayan kalemleri gösterir ve ustaya sorulacak mesajı hazırlar.
- **Teklifim yok (`#/yeni-is`):** Kullanıcı yaptıracağı işi yazar. Koz malzeme seçeneklerini, iş adımlarını, ustaya sorulacakları ve kaynaklı yaklaşık fiyatı çıkarır.

Arıza bölümü ("Bir sorun mu var?") ayrı bir bölümdür, ölçüldü ama sitede kapalı: kullanıcı arızayı yazar, Koz olası nedenleri, riski, zorluğu ve kendin mi yapılır, usta mı gerekir sorusunun cevabını verir.

Amaç ustanın yerini almak değil, kullanıcının doğru kararı vermesini sağlamak: ne istediğini ve ne kadar tutacağını bilerek ustayla konuşsun.

**İlk yayının kapsamı (Aralık 2026):** Sitede iki akış açık: "Teklifim var" (teklif kontrolü) ve "Teklifim yok" (tadilat planı). Arıza `ARIZA_ACIK`, diğer bölümler (hesap, geçmiş, teklif karşılaştırma, anlaşma, teslim, ek iş, fiyat havuzu) `EK_BOLUMLER_ACIK` ile kapalı. Ayar iki yerde: `koz/ayarlar.py` ve `frontend/src/ayarlar.js`, ikisi aynı olmalı. Kapalı bölümün uç adresi açılmaz (`main.py`, `uygulama_kur`), veritabanına gidilmez. Kodları ve testleri silinmez, birim testleri bütün bölümleri açık çalıştırır, kapalı hâli `test/birim/test_kapsam.py` denetler. Aşağıda anlatılan kapalı bölümler ayar açılınca geçerlidir.

**KVKK metni ve kullanım koşulları:** `frontend/src/yasal.js` (`#/kvkk`, `#/kosullar`). Metin sitenin gerçekte yaptığını anlatır, veri akışı değişirse (hesap açılması, yeni servis, kayıt) önce metin güncellenir. Ad, e-posta, barındırma ve aktarım dayanağı `ayarlar.js` içindeki `YASAL` alanından gelir. Bilinmeyen bilgi uydurulmaz, boş bırakılır.

Kişisel CV projesi. Ürün anlatımı ve ekran görüntüleri `README.md`'de.

## Temel ilke: model fiyat uydurmaz

Fiyatları model yazmaz, backend tablolardan hesaplar:
- Arıza: `fiyatlar/malzeme_fiyatlari.json` (parça ve alet fiyatları), `estimated_cost` alanına.
- Yeni iş ve teklif kontrolü: `fiyatlar/fiyatlar.json`. Her fiyat aralığının kaynağı, tarihi ve kaynak sayısı vardır. Kaynak azsa bu açıkça yazılır.
- Fiyat havuzu: kullanıcıların paylaştığı anonim fiyatlar (`Fiyatlar_Kullanici` tablosu), örnek veri `fiyatlar/ornek_havuz.json`.

Tabloda olmayan işte fiyat yorumlanmaz, sadece bilgi verilir. Tabloda sadece işçilik fiyatı olmayan işte (kapı, pencere, cam balkon, dolap) işçilik teklifi de yorumlanmaz, malzemeli fiyatla kıyaslanmaz.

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
- `sinir.py`: modeli çağıran uçların kullanım sınırı. Bağlantı başına 24 saatte 15 istek (`model_siniri`, uca `Depends` ile eklenir) ve günlük dolar bütçesi (`HARCAMA`, `model.py` her çağrıda denetler, `.env`'deki `GUNLUK_MODEL_BUTCESI`, varsayılan 1 dolar). Uçtan uca testler bu sınırlardan muaftır. Modeli çağıran yeni uç eklenirse `model_siniri` de eklenir. `MODEL` değişirse `MODEL_FIYATI` güncellenir. Site bir ara sunucunun arkasında çalışacaksa uvicorn'un `FORWARDED_ALLOW_IPS` ayarı yapılır, yoksa bütün ziyaretçiler tek bağlantı sayılır. Sayaçlar bellekte olduğu için sunucu tek süreçle (tek worker) çalıştırılır, birden çok süreçte sınır o kadar katına çıkar
- `metin.py`: kullanıcıya dönük metin temizleme ve yazım yardımcıları
- `fiyat.py`: `fiyatlar.json`'dan aralık, KDV ve toplam hesapları (yeni iş, teklif, anlaşma, ek iş, havuz ortak kullanır)
- Bölümler, her biri kendi `router`'ı ile: `ariza.py`, `yeni_is.py`, `kayitli_is.py` (kayıtlı yeni iş raporları), `teklif.py`, `anlasma.py` (anlaşma özeti, kayıtlı anlaşmalar ve teslim kontrolü), `ek_is.py`, `havuz.py`, `hesap.py` (hesap, oturum, geçmiş, deneme sınırları)

Uç adresleri:

- Arıza: `POST /analiz`. `aciklama`, isteğe bağlı `foto` (jpg/png/webp, en fazla 5 MB). Soru turu durumsuz: model soru sorarsa istemci aynı açıklama ve fotoğrafı, `sorular` ve `cevaplar` listeleriyle tekrar gönderir. Model ikinci kez soru sorarsa hata döner.
- Yeni iş: `POST /yeni-islem`, akışlı sürümü `POST /yeni-islem/akis`. Bir mesajda birkaç iş varsa rapor ilk işindir, diğerleri `other_jobs` alanında cümle olarak gelir, "hangisinden başlayalım" diye sorulmaz. İş listesi ve toplam bütçe arayüzde (`frontend/src/isler.js`, `sessionStorage` `kozIsler`).
- Yeni iş raporunun düzeni (`frontend/src/bilesenler/IsRaporu.jsx`): karar kartı, "Sırayla ne yapacaksın?" adımları, paylaşma. Aynı bilgi iki yerde yazılmaz, ayrıntılar kapalı gelir, ekranda tek koyu düğme sıradaki adımı gösterir. Yeni bilgi eklenecekse yeni kart açma, ilgili adımın içine koy.
- Ustaya giden mesajlar şablondan (`frontend/src/mesaj.js`), model çağrılmaz. Mesaja fiyat tahminimiz yazılmaz.
- Kayıtlı yeni işler: `GET /yeni-isler`, `GET/PUT/DELETE /yeni-isler/{id}`. Rapor sadece girişli kullanıcıda kaydedilir, seçili paket ve teklifler değiştikçe güncellenir.
- Teklif kararı ekranda `frontend/src/mesaj.js` `kararSatiri` ile yazılır: fiyat aralıkta olsa da yazmayan kalem varsa yeşil gösterilmez. Tekliften okunanlar (`okunanlar`) bizim yorumumuzdan ayrı listelenir.
- Teklif: `POST /teklif-kontrol`, `POST /teklif-karsilastir`, `POST /anlasma-ozeti`.
- "Teklifim var" girişi: `GET /is-bilgisi` tablodaki işin paketlerini, kaynaklarını ve tarihini verir, model çağrılmaz. Teklif raporsuz da `POST /teklif-kontrol` ile kontrol edilir, malzeme yazmıyorsa Orta paketle kıyaslanır ve bu ekranda yazılır. İş tabloda yoksa kullanıcı önce işi yazar (`#/yeni-is?teklif=1`).
- Kayıtlı anlaşmalar: `GET/POST /anlasmalar`, `POST /anlasmalar/{id}/ek-isler`, `PUT /anlasmalar/{id}/teslim`, `DELETE /anlasmalar/{id}` (girişli kullanıcı, girişsizde tarayıcıda `kozAnlasmalar`).
- Teslim kontrolü: `POST /teslim-kontrol`. Maddeler `teslim_listesi`, anlaşmada dahil olanlar ve ek işlerden, mesaj şablondan gelir. Model çağrılmaz, girişsiz de çalışır.
- Ek iş kontrolü: `POST /ek-is-kontrol`. Model sadece talebi okur ve anlaşma maddeleriyle eşleştirir. Yazıyla gelen talepte mesajda geçmeyen tutar kullanılmaz. Fiyat yorumu `fiyatlar.json` ek kalemlerinden, yoksa "Fiyat yorumlanmadı.", yanıt taslağı şablondan.
- Fiyat havuzu: `GET /fiyat-havuzu`, `GET /fiyat-havuzu/ilceler`, `POST /fiyat-havuzu`.
- Hesap: `/kayit`, `/giris`, `/cikis`, `/profil`, `/profil/sifre`, `/profil/sil`, `/gecmis`, `/gecmis/{kayit_id}`. Giriş yapmadan da rapor alınır, giriş yapılınca raporlar saklanır. Hesap silme şifre ister, kullanıcıya bağlı bütün tabloları siler. Kullanıcıya bağlı yeni tablo eklenirse `hesap_sil` listesine de eklenir. Oturum 30 gün geçerli (`OTURUM_SURESI_GUN`). Hatalı giriş sınırı: bir e-postaya 15 dakikada 5, bir IP'den 20 deneme, sonra 429. Fiyat havuzuna bir IP'den günde en fazla 10 yeni kayıt. Sayaçlar bellekte, sunucu yeniden başlayınca sıfırlanır.

Her başarılı analiz veritabanına kaydedilir. Kayıt başarısız olsa da kullanıcı raporunu alır.

## Teknoloji

- Yapay zekâ: Claude API (görsel + metin)
- Backend: Python, FastAPI
- Veritabanı: MSSQL. Yerelde SQL Server Express, `Coz` veritabanı. Tablolar: `Kullanicilar`, `Oturumlar`, `Analizler`, `Fiyatlar_Kullanici`, `YeniIsler`, `Anlasmalar` (`veritabani/veritabani.sql`, mevcut kurulum için `veritabani/anlasmalar.sql`, sonra `veritabani/yeni_isler.sql`). Bağlantı `pyodbc` ile, bağlantı metni `.env`'deki `DB_BAGLANTI`
- Arayüz: React + Vite (`frontend/`). Derlenmiş hali `frontend/dist/`, `npm run build` ile üretilir. Stil `src/stil.css`, arıza bölümünün stili `src/ariza.css`.

API anahtarları koda gömülmez, ortam değişkeninden okunur. `.env` dosyası repoya girmez.

## Ölçüm

Arıza bölümü `test/test_seti.json` (66 örnek, 11'i fotoğraflı, 17'si acil) ile `olcum.py` üzerinden ölçülür. Sonuçlar `test/sonuclar/`, HTML raporu `rapor.py` üretir. En önemli metrik acil durumları kaçırmamak. Güncel sonuçlar README'de.

Birim testleri `test/birim/` altında: fiyat hesabı, teklif kararı, anlaşma özeti, teklif karşılaştırma, ek iş, teslim ve fiyat havuzu kuralları, kayıtlar, hesap silme, güvenlik sınırları, uç adresleri (model sahte), geliştirme proxy listesi ve fiyat tablosunun kaynakları. Yeni uç eklenince `frontend/vite.config.js` listesine de eklenir. Model ve veritabanı çağrılmaz, para harcamaz. Çalıştırma: `python -m pytest test/birim`. Arayüzün iş listesi ve hazır mesaj kuralları: `frontend` klasöründe `npm test`. Çoklu iş ayrımı gerçek modelle `test/uctan_uca/coklu_is.py` ile denenir (yaklaşık 0,1 dolar). GitHub Actions (`.github/workflows/testler.yml`) her push'ta bu testleri çalıştırır ve arayüzü derler. Bu kurallarda değişiklik yapınca testleri çalıştır. Ana sayfadaki örnek teklif (`frontend/src/ornek-teklif.json`) tabloyla denetlenir, fiyat değişince yeniden hesaplanır.

## Durum

Tamamlananlar: arıza bölümü (sitede kapalı), yeni iş bölümü, "Teklifim var" girişi, ilk yayın kapsamı, model kullanım sınırı, KVKK metni (kişi ve sunucu bilgisi eksik), hesap ve geçmiş, React arayüzü, arıza ölçümü (66 örnek), README ve demo videosu, usta teklifi kontrolü, teklif karşılaştırma, anlaşma özeti, kayıtlı anlaşmalar, ek iş kontrolü, teslim kontrolü, çoklu iş ve toplam bütçe, yeni iş geçmişi, hesap silme, fiyat havuzu, güvenlik sınırları, structured outputs ve prompt caching, birim testleri ve CI, `koz/` modülleri.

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
