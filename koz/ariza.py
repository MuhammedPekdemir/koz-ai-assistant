"""Arıza bölümü: POST /analiz, arıza raporu şeması ve malzeme maliyeti."""

import json
from typing import Literal

import anthropic
import pyodbc
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .ayarlar import FOTO_ACIKLAMASI, FOTO_TURLERI, KOK, MAKS_FOTO_BOYUTU, MALZEME_FIYATLARI
from .hesap import kullanici_bul
from .model import cikti_semasi, claude_cevabi, json_ayikla, profili_ekle, soru_turunu_ekle
from .sinir import model_siniri
from .veritabani import baglan

router = APIRouter()


PROMPT_DOSYASI = KOK / "promptlar" / "ariza_prompt.md"

# Model price_key olarak sadece tablodaki anahtarları kullanabilsin diye anahtarlar prompt'un sonuna eklenir
MALZEME_ANAHTARLARI = "\n".join(
    f"- `{k}`: {v['ad']}" for k, v in MALZEME_FIYATLARI.items() if not k.startswith("_")
)
SYSTEM_PROMPT = (
    PROMPT_DOSYASI.read_text(encoding="utf-8")
    + "\n\n## Fiyat tablosu anahtarları (`price_key` için)\n\n" + MALZEME_ANAHTARLARI
)


class Malzeme(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item: str
    price_key: str | None
    quantity: int = Field(ge=1)


class MaliyetKalemi(BaseModel):
    item: str
    quantity: int
    kind: Literal["parca", "alet"]
    min: int
    max: int


class ArizaMaliyeti(BaseModel):
    """Backend'in malzeme fiyat tablosundan hesapladığı maliyet. Model bu alanı doldurmaz."""

    lines: list[MaliyetKalemi]
    parts_min: int
    parts_max: int
    tools_min: int
    tools_max: int
    unpriced: list[str]
    note: str
    price_date: str


class ArizaRaporu(BaseModel):
    """CLAUDE.md'deki çıktı şeması. Bu şemaya uymayan cevap kullanıcıya gösterilmez."""

    model_config = ConfigDict(extra="forbid")

    category: Literal["su_tesisati", "nem_kuf", "beyaz_esya", "elektrik", "gaz", "kapsam_disi"] | None
    emergency: bool
    needs_more_info: bool
    questions: list[str] = Field(max_length=3)
    problem: str | None
    possible_causes: list[str]
    confidence: Literal["dusuk", "orta", "yuksek"] | None
    risk_level: Literal["dusuk", "orta", "yuksek", "acil"] | None
    risk_reason: str | None
    difficulty: int | None = Field(ge=0, le=100)
    parts_and_tools: list[Malzeme]
    steps: list[str]
    # Model yazmaz (structured outputs şemasında yok), backend doldurur
    estimated_cost: ArizaMaliyeti | None = None
    recommendation: Literal["kendin_yap", "usta_onerilir", "usta_gerekli", "acil_profesyonel"] | None
    safety_warning: str | None


def ariza_maliyeti_hesapla(rapor: ArizaRaporu) -> ArizaMaliyeti | None:
    """Parça fiyatını model değil tablo belirler. Tabloda olmayan parçalar unpriced listesine girer."""
    if not rapor.parts_and_tools:
        return None
    kalemler, fiyatsiz = [], []
    for m in rapor.parts_and_tools:
        fiyat = MALZEME_FIYATLARI.get(m.price_key or "")
        if m.price_key is None or m.price_key.startswith("_") or fiyat is None:
            fiyatsiz.append(m.item)
            continue
        alt, ust = fiyat["fiyat"]
        kalemler.append(MaliyetKalemi(
            item=m.item, quantity=m.quantity, kind=fiyat["tur"], min=alt * m.quantity, max=ust * m.quantity,
        ))
    if not kalemler:
        return None
    parcalar = [k for k in kalemler if k.kind == "parca"]
    aletler = [k for k in kalemler if k.kind == "alet"]
    return ArizaMaliyeti(
        lines=kalemler,
        parts_min=sum(k.min for k in parcalar),
        parts_max=sum(k.max for k in parcalar),
        tools_min=sum(k.min for k in aletler),
        tools_max=sum(k.max for k in aletler),
        unpriced=fiyatsiz,
        note="Yaklaşık perakende fiyatlardır (İstanbul, KDV dahil). Aletler evde varsa ayrıca alınmaz.",
        price_date=MALZEME_FIYATLARI["_tarih"],
    )


# Structured outputs şemaları: model sadece bu alanları, bu sırayla yazar
ARIZA_SEMASI = cikti_semasi(ArizaRaporu, [a for a in ArizaRaporu.model_fields if a != "estimated_cost"])


def kaydet(
    aciklama: str, foto_var: bool, sorular: list[str], cevaplar: list[str], rapor: ArizaRaporu,
    kullanici_id: int | None,
) -> None:
    soru_cevaplar = None
    if sorular:
        soru_cevaplar = json.dumps(
            [{"soru": s, "cevap": c} for s, c in zip(sorular, cevaplar)], ensure_ascii=False
        )
    with baglan() as baglanti:
        baglanti.execute(
            "INSERT INTO Analizler"
            " (Aciklama, FotoVar, SoruCevaplar, Kategori, Acil, SoruSoruldu, Oneri, Zorluk, Rapor, KullaniciId)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            aciklama, foto_var, soru_cevaplar, rapor.category, rapor.emergency, rapor.needs_more_info,
            rapor.recommendation, rapor.difficulty, rapor.model_dump_json(), kullanici_id,
        )


@router.post("/analiz", response_model=ArizaRaporu, dependencies=[Depends(model_siniri)])
def analiz(
    aciklama: str = Form(""),
    foto: UploadFile | None = File(None),
    sorular: list[str] = Form([]),
    cevaplar: list[str] = Form([]),
    ustalik: str = Form(""),
    oturma: str = Form(""),
    kat: str = Form(""),
    bina_yasi: str = Form(""),
    isinma: str = Form(""),
    authorization: str | None = Header(None),
) -> ArizaRaporu:
    # Girişsiz de analiz yapılabilir; giriş varsa rapor o kişiye kaydedilir
    kullanici_id = kullanici_bul(authorization)
    aciklama = aciklama.strip()
    if len(sorular) != len(cevaplar):
        raise HTTPException(400, "Her sorunun bir cevabı olmalı.")
    if len(sorular) > 3:
        raise HTTPException(400, "En fazla 3 soru cevaplanabilir.")
    soru_turu_yapildi = bool(sorular)
    foto_verisi = None
    if foto is not None and foto.filename:
        if foto.content_type not in FOTO_TURLERI:
            raise HTTPException(400, "Fotoğraf jpg, png veya webp olmalı.")
        foto_verisi = foto.file.read()
        if len(foto_verisi) > MAKS_FOTO_BOYUTU:
            raise HTTPException(400, "Fotoğraf 5 MB'tan büyük olamaz.")
    if not aciklama and foto_verisi is None:
        raise HTTPException(400, "Arızayı yaz ya da fotoğraf ekle.")
    # Veritabanına kullanıcının yazdığı kaydedilir (sadece fotoğraf gönderildiyse boş)
    kullanici_aciklamasi = aciklama
    # Açıklama yazılmazsa sadece fotoğrafa bakılır
    aciklama = aciklama or FOTO_ACIKLAMASI
    if soru_turu_yapildi:
        aciklama = soru_turunu_ekle(aciklama, sorular, cevaplar, "eldeki bilgiyle analizi yap.")
    aciklama = profili_ekle(
        aciklama, ustalik=ustalik, oturma=oturma, kat=kat, bina_yasi=bina_yasi, isinma=isinma
    )

    try:
        metin = claude_cevabi(
            aciklama, foto_verisi, foto.content_type if foto_verisi else None, SYSTEM_PROMPT, sema=ARIZA_SEMASI
        )
    except anthropic.AuthenticationError:
        raise HTTPException(500, "API anahtarı geçersiz. .env dosyasını kontrol et.")
    except anthropic.APIError as e:
        raise HTTPException(502, f"Claude API hatası: {e}")

    try:
        rapor = ArizaRaporu.model_validate(json_ayikla(metin))
    except (json.JSONDecodeError, ValidationError):
        raise HTTPException(502, "Model şemaya uygun bir cevap döndürmedi.")
    # Prompt kuralı: en fazla bir soru turu
    if soru_turu_yapildi and rapor.needs_more_info:
        raise HTTPException(502, "Model soru turundan sonra tekrar soru sordu.")
    rapor.estimated_cost = ariza_maliyeti_hesapla(rapor)
    try:
        kaydet(kullanici_aciklamasi, foto_verisi is not None, sorular, cevaplar, rapor, kullanici_id)
    except pyodbc.Error as e:
        # Kayıt başarısız olsa da kullanıcı raporunu alır
        print(f"!! Veritabanına kaydedilemedi: {e}")
    return rapor
