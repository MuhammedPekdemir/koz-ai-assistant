"""Uçtan uca testin fiyat havuzuna eklediği kayıtları siler.

Id'ler test/uctan_uca/sonuc/ham.json içindeki "_havuz_idleri" listesinden okunur (son test çalışması).
Çalıştırma (proje klasöründe): python test\\uctan_uca\\temizle.py
"""
import json
import os
from pathlib import Path

KOK = Path(__file__).resolve().parents[2]
HAM = Path(__file__).parent / "sonuc" / "ham.json"

try:
    idler = [int(i) for i in json.loads(HAM.read_text(encoding="utf-8")).get("_havuz_idleri") or []]
except (OSError, ValueError, AttributeError, TypeError):
    idler = []
if not idler:
    print("Silinecek test kaydı yok.")
    raise SystemExit

# DB importları burada: silinecek kayıt yoksa pyodbc kurulu olmasa da hata vermez
import pyodbc
from dotenv import load_dotenv

load_dotenv(KOK / ".env")
yer = ", ".join("?" * len(idler))
with pyodbc.connect(os.environ["DB_BAGLANTI"]) as b:
    silinen = sorted(r[0] for r in b.execute(f"DELETE FROM Fiyatlar_Kullanici OUTPUT DELETED.Id WHERE Id IN ({yer})", idler).fetchall())
    b.commit()
if silinen:
    print(f"{len(silinen)} test kaydı silindi (Id: {', '.join(map(str, silinen))}).")
else:
    print("Silinecek test kaydı yok.")
# Aynı kayıtlar ikinci kez silinmeye çalışılmasın
veri = json.loads(HAM.read_text(encoding="utf-8"))
veri["_havuz_idleri"] = []
HAM.write_text(json.dumps(veri, ensure_ascii=False), encoding="utf-8")
