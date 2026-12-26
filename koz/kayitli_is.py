"""Kayıtlı yeni iş raporları (YeniIsler): /yeni-isler. Kaydı yeni_is.py açar, burada listelenir, açılır, güncellenir, silinir."""

import json
from typing import Literal

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .hesap import giris_gerekli
from .teklif import TeklifSonucu
from .veritabani import baglan

router = APIRouter()

MAKS_TEKLIF = 3


class IsDurumu(BaseModel):
    """Raporda değişebilen kısım: seçili paket ve kontrol edilen teklifler."""

    model_config = ConfigDict(extra="forbid")

    paket: Literal["ekonomik", "orta", "iyi"] | None = None
    teklifler: list[TeklifSonucu] = Field(default=[], max_length=MAKS_TEKLIF)


def paket_toplami(rapor: dict, paket: str | None) -> list[int] | None:
    """Listede gösterilen aralık: seçili paketin ilk satırı (raporun üstündeki fiyatla aynı). Miktar yoksa boş."""
    for p in rapor.get("packages") or []:
        if p["key"] == paket and p["rows"] and p["rows"][0].get("cost"):
            maliyet = p["rows"][0]["cost"]
            return [maliyet["min"], maliyet["max"]]
    return None


@router.get("/yeni-isler")
def yeni_isler(authorization: str | None = Header(None)) -> list[dict]:
    """Kullanıcının yeni iş raporlarının özeti, yeniden eskiye."""
    kullanici_id = giris_gerekli(authorization)
    with baglan() as baglanti:
        satirlar = baglanti.execute(
            "SELECT Id, OlusturmaZamani, Baslik, Paket, Rapor, Teklifler FROM YeniIsler WHERE KullaniciId = ? ORDER BY Id DESC",
            kullanici_id,
        ).fetchall()
    sonuc = []
    for s in satirlar:
        rapor = json.loads(s.Rapor)
        sonuc.append({
            "id": s.Id,
            "zaman": s.OlusturmaZamani.isoformat() + "Z",
            "baslik": s.Baslik,
            "kapsam": rapor.get("scope"),
            "paket": s.Paket,
            "aralik": paket_toplami(rapor, s.Paket),
            "teklif_sayisi": len(json.loads(s.Teklifler)),
        })
    return sonuc


@router.get("/yeni-isler/{is_id}")
def yeni_is_ac(is_id: int, authorization: str | None = Header(None)) -> dict:
    """Kayıtlı raporun tamamı, seçili paket ve teklifler. Eski kayıtta yeni alan olmayabilir, rapor şemaya sokulmaz."""
    kullanici_id = giris_gerekli(authorization)
    with baglan() as baglanti:
        # Başkasının raporu da "bulunamadı" döner
        s = baglanti.execute(
            "SELECT Id, Aciklama, Paket, Rapor, Teklifler FROM YeniIsler WHERE Id = ? AND KullaniciId = ?", is_id, kullanici_id
        ).fetchone()
    if s is None:
        raise HTTPException(404, "Rapor bulunamadı.")
    return {
        "aciklama": s.Aciklama,
        "rapor": json.loads(s.Rapor) | {"record_id": s.Id},
        "paket": s.Paket,
        "teklifler": json.loads(s.Teklifler),
    }


@router.put("/yeni-isler/{is_id}")
def yeni_is_guncelle(is_id: int, durum: IsDurumu, authorization: str | None = Header(None)) -> dict:
    """Paket seçimi ya da teklifler değişince çağrılır. Raporun kendisi değişmez."""
    kullanici_id = giris_gerekli(authorization)
    teklifler = json.dumps([t.model_dump(mode="json") for t in durum.teklifler], ensure_ascii=False)
    with baglan() as baglanti:
        degisen = baglanti.execute(
            "UPDATE YeniIsler SET Paket = ?, Teklifler = ? WHERE Id = ? AND KullaniciId = ?",
            durum.paket, teklifler, is_id, kullanici_id,
        ).rowcount
    if not degisen:
        raise HTTPException(404, "Rapor bulunamadı.")
    return {"tamam": True}


@router.delete("/yeni-isler/{is_id}")
def yeni_is_sil(is_id: int, authorization: str | None = Header(None)) -> dict:
    kullanici_id = giris_gerekli(authorization)
    with baglan() as baglanti:
        silinen = baglanti.execute("DELETE FROM YeniIsler WHERE Id = ? AND KullaniciId = ?", is_id, kullanici_id).rowcount
    if not silinen:
        raise HTTPException(404, "Rapor bulunamadı.")
    return {"silindi": True}
