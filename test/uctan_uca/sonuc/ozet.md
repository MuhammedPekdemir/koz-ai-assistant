# Uçtan uca test, 2026-12-05

| Senaryo | Kontrol | Sonuç | Ayrıntı |
|---|---|---|---|
| a | tl_yok | geçti | {"ekrana_cikan": [], "modelin_ham_cevabinda": []} |
| a | noktali_virgul_yok | geçti | {"ekranda": [], "modelin_ham_cevabinda": 0} |
| a | cikti_token | geçti | {"cikti": 721, "hedef": "~3000", "metin_karakter": 1426, "ilk_metin_sn": 4.3} |
| a | akis_asamalari | geçti | {"gelen": [{"asama": 1, "metin": "İşi anlıyorum", "sn": 0.1}, {"asama": 2, "metin": "Fiyatları çıkarıyorum", "sn": 4.9}, {"asama": 3, "metin": "Soruları hazırlıyorum", "sn": 5.7}]} |
| a | kiraciya_ekonomik | geçti | {"model": "ekonomik", "ekranda": "ekonomik"} |
| a | ekler_sadece_yazilanlar | geçti | {"model": ["eski_zemin_sokumu"], "ekranda": ["eski_zemin_sokumu"], "beklenen": ["eski_zemin_sokumu"], "fazla": []} |
| a | tavsiye_paketle_uyumlu | elle | {"tavsiye": "Kiralık ev için 8 mm AC3 laminat yeterli.", "paket": "ekonomik", "paket_malzemeleri": ["8 mm AC3 laminat", "Standart şilte"]} |
| a | surpriz_payi | geçti | {"ekranda": "%10–15", "beklenen": "%10–15"} |
| a | mevsim_notu | geçti | {"ekranda": "Kışın ekipler daha boş, pazarlık payı yüksek.", "beklenen": "Kışın ekipler daha boş, pazarlık payı yüksek."} |
| a | rapor_dilimsiz | geçti | {} |
| a | odeme_riski_yok | geçti | {"hatalar": [], "odeme_satirlari": ["Kapora %40, kalanı iş bitince"]} |
| a | ozet_odeme_satiri | geçti | {"teklifteki_sart": "Kapora %40, kalanı iş bitince", "ozetteki_madde": "Ödeme: Kapora %40, kalanı iş bitince."} |
| b | tl_yok | geçti | {"ekrana_cikan": [], "modelin_ham_cevabinda": []} |
| b | noktali_virgul_yok | geçti | {"ekranda": [], "modelin_ham_cevabinda": 0} |
| b | cikti_token | geçti | {"cikti": 1125, "hedef": "~3000", "metin_karakter": 2190, "ilk_metin_sn": 2.2} |
| b | akis_asamalari | geçti | {"gelen": [{"asama": 1, "metin": "İşi anlıyorum", "sn": 0.0}, {"asama": 2, "metin": "Fiyatları çıkarıyorum", "sn": 2.6}, {"asama": 3, "metin": "Soruları hazırlıyorum", "sn": 4.0}]} |
| b | ekler_sadece_yazilanlar | geçti | {"model": ["kirim_moloz"], "ekranda": ["kirim_moloz"], "beklenen": ["kirim_moloz"], "fazla": []} |
| b | tavsiye_paketle_uyumlu | elle | {"tavsiye": "Banyo için 60x60 porselen seramik ve C2 yapıştırıcı dayanıklı ve ıslak zemine uygun bir seçim.", "paket": "orta", "paket_malzemeleri": ["Porselen seramik 60x60", "C2 yapıştırıcı"]} |
| b | surpriz_payi | geçti | {"ekranda": "%15–20", "beklenen": "%15–20"} |
| b | mevsim_notu | geçti | {"ekranda": "Kışın ekipler daha boş, pazarlık payı yüksek.", "beklenen": "Kışın ekipler daha boş, pazarlık payı yüksek."} |
| b | rapor_dilimsiz | geçti | {} |
| b | odeme_riski_yok | geçti | {"hatalar": [], "odeme_satirlari": ["%30 kapora, kalanı iş bitince. Elden ödeme"]} |
| b | ozet_odeme_satiri | geçti | {"teklifteki_sart": "%30 kapora, kalanı iş bitince. Elden ödeme", "ozetteki_madde": "Ödeme: %30 kapora, kalanı iş bitince. Elden ödeme."} |
| c | tl_yok | geçti | {"ekrana_cikan": [], "modelin_ham_cevabinda": []} |
| c | noktali_virgul_yok | geçti | {"ekranda": [], "modelin_ham_cevabinda": 0} |
| c | is_turu | geçti | {"ekranda": "mutfak_dolabi", "beklenen": "mutfak_dolabi"} |
| c | miktar | geçti | {"ekranda": {"value": 4.0, "unit": "m"}, "beklenen": {"value": 4, "unit": "m"}} |
| c | malzeme_paketi | geçti | {"model": "iyi", "kiyas": "iyi", "paket_notu": "Teklifte MDF lake kapak var, İyi paketle kıyasladık.", "karar": "Normal: Toplam önerdiğimiz aralıkta.", "onerilenle": "orta: Pahalı: Önerdiğimiz aralığın %150 üstünde. Fiyata dahil olanları tekrar sor."} |
| c | cikti_token | geçti | {"cikti": 814, "hedef": "~3000", "metin_karakter": 1585, "ilk_metin_sn": 1.1} |
| c | akis_asamalari | geçti | {"gelen": [{"asama": 1, "metin": "İşi anlıyorum", "sn": 0.0}, {"asama": 2, "metin": "Fiyatları çıkarıyorum", "sn": 1.8}, {"asama": 3, "metin": "Soruları hazırlıyorum", "sn": 2.2}]} |
| c | ev_bilgisi_yokken_not_bos | geçti | {"model": null, "ekranda": null} |
| c | ekler_sadece_yazilanlar | geçti | {"model": [], "ekranda": [], "beklenen": ["eski_dolap_sokumu"], "fazla": []} |
| c | tavsiye_paketle_uyumlu | elle | {"tavsiye": "Mutfak için membran kapaklı, frenli menteşeli dolap fiyat ve dayanıklılık dengesi açısından iyi bir seçimdir.", "paket": "orta", "paket_malzemeleri": ["Membran kapak", "Suntalam gövde", "Frenli menteşe"]} |
| c | surpriz_payi | geçti | {"ekranda": "%10–15", "beklenen": "%10–15"} |
| c | mevsim_notu | geçti | {"ekranda": "Kışın ekipler daha boş, pazarlık payı yüksek.", "beklenen": "Kışın ekipler daha boş, pazarlık payı yüksek."} |
| c | rapor_dilimsiz | geçti | {} |
| c | odeme_riski_yok | geçti | {"hatalar": [], "odeme_satirlari": ["Kapora %50"]} |
| c | ozet_odeme_satiri | geçti | {"teklifteki_sart": "Kapora %50", "ozetteki_madde": "Ödeme: Kapora %50."} |
| d | tl_yok | geçti | {"ekrana_cikan": [], "modelin_ham_cevabinda": []} |
| d | noktali_virgul_yok | geçti | {"ekranda": [], "modelin_ham_cevabinda": 0} |
| d | is_turu | geçti | {"ekranda": "diger", "beklenen": "diger"} |
| d | cikti_token | geçti | {"cikti": 1050, "hedef": "~3000", "metin_karakter": 2051, "ilk_metin_sn": 1.0} |
| d | akis_asamalari | geçti | {"gelen": [{"asama": 1, "metin": "İşi anlıyorum", "sn": 0.0}, {"asama": 2, "metin": "Fiyatları çıkarıyorum", "sn": 1.4}, {"asama": 3, "metin": "Soruları hazırlıyorum", "sn": 3.0}]} |
| d | ekler_sadece_yazilanlar | geçti | {"model": [], "ekranda": [], "beklenen": [], "fazla": []} |
| d | tavsiye_paketle_uyumlu | elle | {"tavsiye": "Temperli camlı, paslanmaz ya da alüminyum profilli ve ayarlanabilir ayaklı bir model seçmek uzun ömür için yeterli olur.", "paket": null, "paket_malzemeleri": null} |
| d | surpriz_payi | geçti | {"ekranda": null, "beklenen": null} |
| d | mevsim_notu | geçti | {"ekranda": null, "beklenen": null} |
| d | kapsam_kalemleri | geçti | {"is_adi": "Duşakabin değişimi", "kalemler": ["Eski kabinin sökümü", "Duvar ve zemin ölçüsü kontrolü", "Kabin profillerinin montajı", "Cam ve kapıların takılması", "Silikon ve su testi", "Moloz ve ambalajın götürülmesi"]} |
| d | fiyatsiz_teklif | geçti | {"hatalar": [], "kararlar": ["Fiyat yorumlanmadı: Bu iş için fiyat verimiz yok, fiyatı yorumlamıyoruz.", "Fiyat yorumlanmadı: Bu iş için fiyat verimiz yok, fiyatı yorumlamıyoruz."], "uyarilar": [["KDV dahil mi yazılmamış, sor."], ["Fiyat KDV hariç yazılmış. Fatura istersen toplama %20 KDV eklenir."] |
| d | fiyatsiz_karsilastirma | geçti | {"oneri": "B'yi seç, çünkü daha çok kalem dahil. Fiyat kıyası yapılmadı."} |
| d | fiyatsiz_ozet | geçti | {"total_check": null, "maddeler": ["İş: Duşakabin değişimi, 1 adet.", "Malzeme: marka ve model yazılı belirtilecek.", "Fiyata dahil: işçilik, malzeme, eski kabinin sökümü, kabin profillerinin montajı, silikon ve su testi, moloz ve ambalajın götürülmesi."]} |
| d | rapor_dilimsiz | geçti | {} |
| d | odeme_riski_yok | geçti | {"hatalar": [], "odeme_satirlari": ["Kapora %50, elden", "Kapora %20, kalan iş bitince EFT"]} |
| d | ozet_odeme_satiri | geçti | {"teklifteki_sart": "Kapora %20, kalan iş bitince EFT", "ozetteki_madde": "Ödeme: Kapora %20, kalan iş bitince EFT."} |

## Adımlar

- a (Kiracı, 25 m² laminat, fotoğrafsız), 12.5 sn:
  - rapor: 200 iş laminat_parke, miktar {'value': 25.0, 'unit': 'm2'}, paket ekonomik, ekler ['eski_zemin_sokumu'], adımlar [(1, 0.1), (2, 4.9), (3, 5.7)]
  - teklif: 200 karar: Normal. Toplam önerdiğimiz aralıkta. Havuz: Örnek fiyatlar: 7 kayıt (5 anlaşma, 2 teklif), son 90 gün, İstanbul
  - ozet: 200 toplam kontrolü: {'level': 'normal', 'text': 'Toplam önerdiğimiz aralıkta.'}, ödeme: Kapora %40, kalanı iş bitince
  - havuz: 200 Havuza eklendi.
  - havuz_gosterim: 200 Ekonomik paket için henüz yeterli gerçek fiyat yok (1 kayıt, en az 5 gerekiyor). Tablodaki fiyat geçerli.
- b (Ev sahibi, 25 yıldan eski bina, banyo fayans, fotoğraflı), 13.8 sn:
  - rapor: 200 iş fayans, miktar {'value': 20.0, 'unit': 'm2'}, paket orta, ekler ['kirim_moloz'], adımlar [(1, 0.0), (2, 2.6), (3, 4.0)]
  - teklif: 200 karar: Normal. Toplam önerdiğimiz aralıkta. Havuz: İyi paket için henüz yeterli örnek fiyat yok (0 kayıt, en az 5 gerekiyor). Tablodaki fiyat geçerli.
  - ozet: 200 toplam kontrolü: {'level': 'normal', 'text': 'Toplam önerdiğimiz aralıkta.'}, ödeme: %30 kapora, kalanı iş bitince. Elden ödeme
  - havuz: 200 Havuza eklendi.
  - havuz_gosterim: 200 İyi paket için henüz yeterli gerçek fiyat yok (1 kayıt, en az 5 gerekiyor). Tablodaki fiyat geçerli.
- c (Ev bilgisi olmayan kullanıcı, mutfak dolabı 4 metre), 10.0 sn:
  - rapor: 200 iş mutfak_dolabi, miktar {'value': 4.0, 'unit': 'm'}, paket orta, ekler [], adımlar [(1, 0.0), (2, 1.8), (3, 2.2)]
  - teklif: 200 karar: Normal. Toplam önerdiğimiz aralıkta. Havuz: İyi paket için henüz yeterli gerçek fiyat yok (0 kayıt, en az 5 gerekiyor). Tablodaki fiyat geçerli.
  - ozet: 200 toplam kontrolü: {'level': 'normal', 'text': 'Toplam önerdiğimiz aralıkta.'}, ödeme: Kapora %50
  - havuz: 200 Havuza eklendi.
  - havuz_gosterim: 200 İyi paket için henüz yeterli gerçek fiyat yok (1 kayıt, en az 5 gerekiyor). Tablodaki fiyat geçerli.
- d (Ev sahibi, tabloda olmayan iş (duşakabin değişimi), iki teklif), 15.7 sn:
  - rapor: 200 iş diger, miktar {'value': 1.0, 'unit': 'adet'}, paket None, ekler [], adımlar [(1, 0.0), (2, 1.4), (3, 3.0)]
  - teklif: 200 karar: Fiyat yorumlanmadı. Bu iş için fiyat verimiz yok, fiyatı yorumlamıyoruz. Havuz: None
  - teklif2: 200 karar: Fiyat yorumlanmadı. Bu iş için fiyat verimiz yok, fiyatı yorumlamıyoruz. Havuz: None
  - karsilastirma: 200 öneri: B'yi seç, çünkü daha çok kalem dahil. Fiyat kıyası yapılmadı.
  - ozet: 200 toplam kontrolü: None, ödeme: Kapora %20, kalan iş bitince EFT
  - havuz: None uygulanamaz: tablo dışı iş, havuz yok

## Süre ve maliyet

- Toplam süre: 52 sn, model çağrısı: 9
- Token: 77234 girdi, 4914 çıktı
- Maliyet (Sonnet 5.5 fiyatıyla): $0.1319
- Cevap veren modeller: ['claude-sonnet-5-5']

| Senaryo | Adım | Süre (sn) | İlk yazı (sn) | Girdi | Çıktı | $ |
|---|---|---|---|---|---|---|
| a | rapor | 9.0 | 4.3 | 77 | 721 | 0.0421 |
| a | teklif | 3.4 | - | 474 | 261 | 0.0129 |
| b | rapor | 10.2 | 2.2 | 650 | 1125 | 0.0139 |
| b | teklif | 3.5 | - | 521 | 236 | 0.0125 |
| c | rapor | 6.3 | 1.1 | 97 | 814 | 0.0097 |
| c | teklif | 3.6 | - | 495 | 268 | 0.0134 |
| d | rapor | 9.2 | 1.0 | 95 | 1050 | 0.0121 |
| d | teklif | 3.8 | - | 339 | 222 | 0.0121 |
| d | teklif2 | 2.7 | - | 340 | 217 | 0.0032 |

## Havuza eklenen test kayıtları

Yeni kayıt Id: 23, 24, 25. Silmek için SSMS'te: DELETE FROM Fiyatlar_Kullanici WHERE Id IN (23, 24, 25);