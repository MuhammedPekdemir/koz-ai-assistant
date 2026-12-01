# Uçtan uca test, 2026-12-03

| Senaryo | Kontrol | Sonuç | Ayrıntı |
|---|---|---|---|
| b | tl_yok | geçti | {"ekrana_cikan": [], "modelin_ham_cevabinda": []} |
| b | noktali_virgul_yok | geçti | {"ekranda": [], "modelin_ham_cevabinda": 0} |
| b | cikti_token | geçti | {"cikti": 1224, "hedef": "~3000", "metin_karakter": 2348, "ilk_metin_sn": 1.4} |
| b | akis_asamalari | geçti | {"gelen": [{"asama": 1, "metin": "İşi anlıyorum", "sn": 0.1}, {"asama": 2, "metin": "Fiyatları çıkarıyorum", "sn": 1.9}, {"asama": 3, "metin": "Soruları hazırlıyorum", "sn": 3.8}]} |
| b | ekler_sadece_yazilanlar | geçti | {"model": ["kirim_moloz"], "ekranda": ["kirim_moloz"], "beklenen": ["kirim_moloz"], "fazla": []} |
| b | tavsiye_paketle_uyumlu | elle | {"tavsiye": "Islak zemin için porselen seramik 60x60 ve C2 yapıştırıcı sağlam ve dengeli bir seçim.", "paket": "orta", "paket_malzemeleri": ["Porselen seramik 60x60", "C2 yapıştırıcı"]} |
| b | surpriz_payi | geçti | {"ekranda": "%15–20", "beklenen": "%15–20"} |
| b | mevsim_notu | geçti | {"ekranda": "Kışın ekipler daha boş, pazarlık payı yüksek.", "beklenen": "Kışın ekipler daha boş, pazarlık payı yüksek."} |
| b | rapor_dilimsiz | geçti | {} |
| b | odeme_riski_yok | geçti | {"hatalar": [], "odeme_satirlari": ["%30 kapora, kalanı iş bitince. Elden ödeme"]} |
| b | ozet_odeme_satiri | geçti | {"teklifteki_sart": "%30 kapora, kalanı iş bitince. Elden ödeme", "ozetteki_madde": "Ödeme: %30 kapora, kalanı iş bitince. Elden ödeme."} |

## Adımlar

- b (Ev sahibi, 25 yıldan eski bina, banyo fayans, fotoğraflı), 17.8 sn:
  - rapor: 200 iş fayans, miktar {'value': 20.0, 'unit': 'm2'}, paket orta, ekler ['kirim_moloz'], adımlar [(1, 0.1), (2, 1.9), (3, 3.8)]
  - teklif: 200 karar: Normal. Toplam önerdiğimiz aralıkta. Havuz: İyi paket için henüz yeterli örnek fiyat yok (0 kayıt, en az 5 gerekiyor). Tablodaki fiyat geçerli.
  - ozet: 200 toplam kontrolü: {'level': 'normal', 'text': 'Toplam önerdiğimiz aralıkta.'}, ödeme: %30 kapora, kalanı iş bitince. Elden ödeme
  - havuz: 200 Havuza eklendi.
  - havuz_gosterim: 200 İyi paket için henüz yeterli gerçek fiyat yok (1 kayıt, en az 5 gerekiyor). Tablodaki fiyat geçerli.

## Süre ve maliyet

- Toplam süre: 18 sn, model çağrısı: 2
- Token: 14899 girdi, 2155 çıktı
- Maliyet (Sonnet 5.5 fiyatıyla): $0.0513
- Cevap veren modeller: ['claude-sonnet-5-5']

| Senaryo | Adım | Süre (sn) | İlk yazı (sn) | Girdi | Çıktı | $ |
|---|---|---|---|---|---|---|
| b | rapor | 10.5 | 1.4 | 12614 | 1224 | 0.0375 |
| b | teklif | 7.2 | - | 2285 | 931 | 0.0139 |

## Havuza eklenen test kayıtları

Yeni kayıt Id: 22. Silmek için SSMS'te: DELETE FROM Fiyatlar_Kullanici WHERE Id IN (22);