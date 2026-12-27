"""Claude API çağrısı: istek parametreleri, structured outputs şeması, prompt caching, akış."""

import base64
import json

import anthropic
from fastapi import HTTPException
from pydantic import BaseModel

from .sinir import HARCAMA, cagri_maliyeti


MODEL = "claude-sonnet-5-5"

client = anthropic.Anthropic()  # ANTHROPIC_API_KEY ortam değişkeninden okunur


def json_ayikla(metin: str) -> dict:
    temiz = metin.strip()
    # Model JSON'u ```json ... ``` içine koyarsa çıkar
    if temiz.startswith("```"):
        temiz = temiz.split("\n", 1)[1].rsplit("```", 1)[0]
    return json.loads(temiz)


def soru_turunu_ekle(aciklama: str, sorular: list[str], cevaplar: list[str], son_cumle: str) -> str:
    satirlar = [f"Soru: {s.strip()}\nCevap: {c.strip()}" for s, c in zip(sorular, cevaplar)]
    return (
        aciklama + "\n\nSorduğun sorular ve kullanıcının cevapları:\n" + "\n".join(satirlar)
        + "\n\nSoru turu tamamlandı. Tekrar soru sorma, " + son_cumle
    )


# Hesabım'daki ustalık ve ev bilgileri (tarayıcıda tutulur, istekle gelir). Sadece bilinen seçenekler kabul edilir.
PROFIL_SECENEKLERI = {
    "ustalik": ("Ev işlerinde ustalığı", ["Hiç anlamam", "Biraz elim yatkın", "İyi anlarım", "Ustayım"]),
    "oturma": ("Oturma", ["Kiracı", "Ev sahibi"]),
    "kat": ("Kat", ["Ara kat", "En üst kat", "Zemin kat", "Müstakil"]),
    "bina_yasi": ("Binanın yaşı", ["10 yıldan yeni", "10–25 yıl", "25 yıldan eski", "Bilmiyorum"]),
    "isinma": ("Isınma", ["Kombi", "Kalorifer", "Klima", "Soba"]),
}


def profili_ekle(aciklama: str, **profil: str) -> str:
    """Seçilmiş profil bilgilerini modele giden metnin sonuna ekler; hiçbiri yoksa metin değişmez."""
    satirlar = [
        f"- {baslik}: {profil[alan]}"
        for alan, (baslik, secenekler) in PROFIL_SECENEKLERI.items()
        if profil.get(alan) in secenekler
    ]
    if not satirlar:
        return aciklama
    return aciklama + "\n\nKullanıcı bilgisi (Hesabım'dan):\n" + "\n".join(satirlar)


def ev_bilgisi_var(**ev: str) -> bool:
    """Hesabım'daki ev sorularından (oturma, kat, bina yaşı, ısınma) en az biri geçerli seçilmiş mi?"""
    return any(ev.get(alan) in PROFIL_SECENEKLERI[alan][1] for alan in ev)


def _baslik_ve_varsayilani_sil(sema):
    if isinstance(sema, dict):
        return {k: _baslik_ve_varsayilani_sil(v) for k, v in sema.items() if k not in ("title", "default")}
    if isinstance(sema, list):
        return [_baslik_ve_varsayilani_sil(v) for v in sema]
    return sema


def cikti_semasi(model_sinifi: type[BaseModel], alanlar: list[str] | None = None, degisen: dict | None = None) -> dict:
    """Structured outputs için modelin yazdığı alanların JSON şeması.
    alanlar: sadece bu alanlar, bu sırayla (backend'in doldurduğu alanlar modele verilmez).
    degisen: alan şemasını değiştirir (örn. isteğe göre değişen kapsam anahtarları).
    Tüm alanlar zorunlu: isteğe bağlı alan sınırına (24) takılmaz, alan sırası da korunur."""
    sema = _baslik_ve_varsayilani_sil(model_sinifi.model_json_schema())
    ozellikler = sema["properties"]
    if alanlar is not None:
        ozellikler = {a: ozellikler[a] for a in alanlar}
    ozellikler.update(degisen or {})
    sema["properties"] = ozellikler
    sema["required"] = list(ozellikler)
    # Çıkarılan alanların alt tanımları (paketler, maliyet) şemada kalmasın, karmaşıklık sınırını şişirir
    tanimlar, kullanilan, bekleyen = sema.pop("$defs", {}), {}, [ozellikler]
    while bekleyen:
        metin = json.dumps(bekleyen.pop())
        for ad, tanim in tanimlar.items():
            if ad not in kullanilan and f'"#/$defs/{ad}"' in metin:
                kullanilan[ad] = tanim
                bekleyen.append(tanim)
    if kullanilan:
        sema["$defs"] = kullanilan
    # Desteklenmeyen kısıtlar (ge, le, max_length) açıklamaya taşınır, pydantic yine doğrular
    return anthropic.transform_schema(sema)


def istek_parametreleri(
    aciklama: str, foto: bytes | None, foto_turu: str | None, system_prompt: str, efor: str | None,
    sema: dict | None = None,
) -> dict:
    icerik = aciklama
    if foto is not None:
        icerik = [
            {
                # PDF (teklif) document bloğuyla, fotoğraf image bloğuyla gider
                "type": "document" if foto_turu == "application/pdf" else "image",
                "source": {"type": "base64", "media_type": foto_turu, "data": base64.standard_b64encode(foto).decode()},
            },
            {"type": "text", "text": aciklama},
        ]
    parametreler = dict(
        model=MODEL,
        max_tokens=16000,
        # System prompt her istekte aynı, önbelleğe alınır (soru turu ve art arda gelen isteklerde ucuzlar)
        system=[{"type": "text", "text": system_prompt, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": icerik}],
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    cikti = {}
    if efor:
        cikti["effort"] = efor
    if sema:
        cikti["format"] = {"type": "json_schema", "schema": sema}
    if cikti:
        parametreler["output_config"] = cikti
    return parametreler


def claude_cevabi(
    aciklama: str, foto: bytes | None, foto_turu: str | None, system_prompt: str,
    efor: str | None = None, sema: dict | None = None,
) -> str:
    HARCAMA.ayir()
    try:
        response = client.beta.messages.create(**istek_parametreleri(aciklama, foto, foto_turu, system_prompt, efor, sema))
    except anthropic.APIError:
        HARCAMA.duzelt(0)
        raise
    HARCAMA.duzelt(cagri_maliyeti(response.usage, response.model != MODEL))
    if response.stop_reason == "refusal":
        raise HTTPException(502, "Model yanıt vermeyi reddetti.")
    return "".join(b.text for b in response.content if b.type == "text")


ASAMA_ISARETLERI = (('"quantity"', 2), ('"extra_questions"', 3))


def claude_akisi(
    aciklama: str, foto: bytes | None, foto_turu: str | None, system_prompt: str, efor: str | None = None,
    sema: dict | None = None,
):
    """Akışlı çağrı. Model yazdıkça (asama, None), en sonda (None, metin) verir."""
    asama = 1
    biriken = ""
    HARCAMA.ayir()
    try:
        with client.beta.messages.stream(**istek_parametreleri(aciklama, foto, foto_turu, system_prompt, efor, sema)) as akis:
            for olay in akis:
                if olay.type != "content_block_delta" or olay.delta.type != "text_delta":
                    continue
                biriken += olay.delta.text
                for isaret, no in ASAMA_ISARETLERI:
                    if no > asama and isaret in biriken:
                        asama = no
                        yield asama, None
            son = akis.get_final_message()
    except anthropic.APIError:
        HARCAMA.duzelt(0)
        raise
    # Kullanıcı beklerken sayfayı kapatırsa buraya gelinmez, tahmini pay harcanmış sayılır
    HARCAMA.duzelt(cagri_maliyeti(son.usage, son.model != MODEL))
    if son.stop_reason == "refusal":
        raise HTTPException(502, "Model yanıt vermeyi reddetti.")
    yield None, "".join(b.text for b in son.content if b.type == "text")
