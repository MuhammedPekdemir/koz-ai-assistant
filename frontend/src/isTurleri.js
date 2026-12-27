// Fiyat tablosundaki işler (fiyatlar/fiyatlar.json). Birimler tabloyla aynı olmalı, test/isTurleri.test.js denetler.
// ornek: yeni iş formunda dokununca yazılan cümle, baştaki ölçü seçili gelir. olcu: teklif formundaki ölçü sorusu
export const TABLO_ISLERI = [
  { key: "boya", ad: "Boya ve badana", birim: "m2", ornek: "100 m² duvarı boyatmak istiyorum", olcu: "Boyanacak yüzey kaç m²?" },
  { key: "laminat_parke", ad: "Laminat parke", birim: "m2", ornek: "25 m² salona laminat parke döşetmek istiyorum", olcu: "Zemin kaç m²?" },
  { key: "fayans", ad: "Fayans", birim: "m2", ornek: "20 m² banyo duvarına fayans yaptırmak istiyorum", olcu: "Fayans kaplanacak yer kaç m²?" },
  { key: "ic_kapi", ad: "İç kapı", birim: "adet", ornek: "4 oda kapısını değiştirmek istiyorum", olcu: "Kaç kapı?" },
  { key: "cam_balkon", ad: "Cam balkon", birim: "m2", ornek: "8 m² balkona cam balkon yaptırmak istiyorum", olcu: "Camlanacak yüzey kaç m²?" },
  { key: "pvc_pencere", ad: "PVC pencere", birim: "m2", ornek: "6 m² pencereyi pimapen yaptırmak istiyorum", olcu: "Pencereler toplam kaç m²?" },
  { key: "mutfak_dolabi", ad: "Mutfak dolabı", birim: "m", ornek: "4 metre mutfak dolabı yaptırmak istiyorum", olcu: "Dolap kaç metre?" },
];
export const tabloIsi = (key) => TABLO_ISLERI.find((i) => i.key === key);
