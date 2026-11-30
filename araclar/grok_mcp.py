"""Grok danışman MCP sunucusu.

Claude Code'a `ask_grok` aracını ekler. Araç, verilen metni xAI API'sine
gönderir ve Grok'un cevabını döner. Ek paket gerektirmez (sadece standart kütüphane).

Kural: Bu araç sadece kullanıcı açıkça "Grok'a sor" dediğinde çağrılır.

Ayarlar (.env veya ortam değişkeni):
    XAI_API_KEY   zorunlu, console.x.ai'den alınan API anahtarı
    GROK_MODEL    isteğe bağlı, varsayılan "grok-4.7"
    GROK_MAX_TOKENS isteğe bağlı, cevap uzunluk sınırı, varsayılan 2000
    GROK_TOKEN_LIMIT isteğe bağlı, onay gerektiren toplam token sınırı, varsayılan 500000

Token sınırı: Harcanan toplam token `araclar/grok_kullanim.json` dosyasında tutulur.
Toplam sınıra ulaşınca `ask_grok` çalışmayı durdurur. Kullanıcı onay verince
`grok_limit_onayla` aracı sınırı bir GROK_TOKEN_LIMIT daha artırır.
"""

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

PROJE_KOKU = Path(__file__).resolve().parent.parent
API_URL = "https://api.x.ai/v1/chat/completions"
KULLANIM_DOSYASI = Path(__file__).resolve().parent / "grok_kullanim.json"
BOT_PROMPT_DOSYASI = PROJE_KOKU / "promptlar" / "grok_bot.md"
GECMIS_KLASORU = Path(__file__).resolve().parent / "grok_gecmis"

VARSAYILAN_SISTEM_MESAJI = (
    "Sen bir yazılım projesinde ikinci görüş veren danışmansın. "
    "Projeyi Claude yönetiyor; sen ona gönderilen planı, kodu veya sonucu eleştirirsin. "
    "Kısa ve somut ol: hataları, riskleri ve eksikleri önem sırasıyla yaz. "
    "Her şeyi onaylama; gerçekten bir sorun yoksa bunu açıkça söyle. Türkçe yanıt ver."
)


def env_yukle():
    """Proje kökündeki .env dosyasını okur, zaten tanımlı değişkenleri ezmez."""
    env_dosyasi = PROJE_KOKU / ".env"
    if not env_dosyasi.exists():
        return
    for satir in env_dosyasi.read_text(encoding="utf-8-sig").splitlines():
        satir = satir.strip()
        if not satir or satir.startswith("#") or "=" not in satir:
            continue
        anahtar, deger = satir.split("=", 1)
        os.environ.setdefault(anahtar.strip(), deger.strip().strip('"').strip("'"))


def sistem_mesaji() -> str:
    """promptlar/grok_bot.md varsa onu kullanır (her çağrıda yeniden okunur)."""
    if BOT_PROMPT_DOSYASI.exists():
        metin = BOT_PROMPT_DOSYASI.read_text(encoding="utf-8-sig").strip()
        if metin:
            return metin
    return VARSAYILAN_SISTEM_MESAJI


def gecmise_yaz(soru: str, baglam: str, cevap: str, model: str, harcanan: int, toplam: int):
    """Her soru-cevabı araclar/grok_gecmis/ altına tarihli bir Markdown dosyası olarak kaydeder."""
    try:
        GECMIS_KLASORU.mkdir(exist_ok=True)
        simdi = datetime.now()
        dosya = GECMIS_KLASORU / f"{simdi:%Y-%m-%d_%H%M%S}.md"
        sayac = 2
        while dosya.exists():
            dosya = GECMIS_KLASORU / f"{simdi:%Y-%m-%d_%H%M%S}_{sayac}.md"
            sayac += 1
        parcalar = [
            f"# Grok danışma: {simdi:%d.%m.%Y %H:%M:%S}",
            "",
            f"- Model: {model}",
            f"- Bu çağrı: {harcanan:,} token",
            f"- Toplam: {toplam:,} token",
            "",
            "## Soru",
            "",
            soru,
        ]
        if baglam:
            parcalar += ["", "## Bağlam", "", baglam]
        parcalar += ["", "## Grok'un cevabı", "", cevap, ""]
        dosya.write_text("\n".join(parcalar), encoding="utf-8")
    except OSError as e:  # kayıt başarısız olsa da cevap kullanıcıya gider
        sys.stderr.write(f"grok_mcp geçmiş kaydı yazılamadı: {e}\n")


def token_limiti() -> int:
    return int(os.environ.get("GROK_TOKEN_LIMIT", "500000"))


def kullanim_oku() -> dict:
    if KULLANIM_DOSYASI.exists():
        try:
            return json.loads(KULLANIM_DOSYASI.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    return {"toplam_token": 0, "cagri_sayisi": 0, "sinir": token_limiti()}


def kullanim_yaz(kullanim: dict):
    KULLANIM_DOSYASI.write_text(json.dumps(kullanim, indent=2), encoding="utf-8")


def limit_mesaji(kullanim: dict) -> str:
    return (
        f"LIMIT: Grok token sınırına ulaşıldı ({kullanim['toplam_token']:,} / "
        f"{kullanim['sinir']:,} token). Grok'a soru GÖNDERİLMEDİ. "
        "DUR ve kullanıcıya durumu bildir. Kullanıcı açıkça onay verirse "
        f"`grok_limit_onayla` aracıyla sınırı {token_limiti():,} token artır. "
        "Onay almadan bu aracı ya da ask_grok'u tekrar çağırma."
    )


def limit_onayla() -> str:
    kullanim = kullanim_oku()
    kullanim["sinir"] = kullanim["toplam_token"] + token_limiti()
    kullanim_yaz(kullanim)
    return (
        f"Onaylandı. Yeni sınır: {kullanim['sinir']:,} token "
        f"(şu ana kadar harcanan: {kullanim['toplam_token']:,})."
    )


def grok_sor(soru: str, baglam: str = "") -> str:
    api_anahtari = os.environ.get("XAI_API_KEY", "")
    if not api_anahtari or "buraya" in api_anahtari:
        return "HATA: XAI_API_KEY tanımlı değil. Anahtarı projedeki .env dosyasına ekleyin."

    kullanim_kaydi = kullanim_oku()
    if kullanim_kaydi["toplam_token"] >= kullanim_kaydi["sinir"]:
        return limit_mesaji(kullanim_kaydi)

    icerik = soru if not baglam else f"{soru}\n\n--- Bağlam ---\n{baglam}"
    govde = {
        "model": os.environ.get("GROK_MODEL", "grok-4.7"),
        "max_tokens": int(os.environ.get("GROK_MAX_TOKENS", "2000")),
        "messages": [
            {"role": "system", "content": sistem_mesaji()},
            {"role": "user", "content": icerik},
        ],
    }
    istek = urllib.request.Request(
        API_URL,
        data=json.dumps(govde).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_anahtari}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(istek, timeout=180) as yanit:
            veri = json.loads(yanit.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return f"HATA: xAI API {e.code} döndü: {e.read().decode('utf-8', 'replace')[:500]}"
    except Exception as e:  # ağ hatası, zaman aşımı vb.
        return f"HATA: xAI API'ye ulaşılamadı: {e}"

    cevap = veri["choices"][0]["message"].get("content") or (
        "(Grok boş cevap döndü. Cevap sınırı düşünmeye harcanmış olabilir; "
        ".env içinde GROK_MAX_TOKENS değerini artırın.)"
    )
    kullanim = veri.get("usage", {})
    harcanan = kullanim.get("total_tokens") or (
        (kullanim.get("prompt_tokens") or 0) + (kullanim.get("completion_tokens") or 0)
    )

    kullanim_kaydi = kullanim_oku()  # başka oturum bu arada yazmış olabilir
    kullanim_kaydi["toplam_token"] += harcanan
    kullanim_kaydi["cagri_sayisi"] += 1
    kullanim_yaz(kullanim_kaydi)
    gecmise_yaz(soru, baglam, cevap, str(veri.get("model")), harcanan,
                kullanim_kaydi["toplam_token"])

    metin = (
        f"{cevap}\n\n"
        f"[model: {veri.get('model')}, bu çağrı: {harcanan:,} token, "
        f"toplam: {kullanim_kaydi['toplam_token']:,} / {kullanim_kaydi['sinir']:,}]"
    )
    if kullanim_kaydi["toplam_token"] >= kullanim_kaydi["sinir"]:
        metin += (
            "\n\nUYARI: Token sınırına ulaşıldı. Bundan sonraki Grok çağrıları "
            "kullanıcı onay verene kadar durdurulacak. Kullanıcıya bildir."
        )
    return metin


ARAC = {
    "name": "ask_grok",
    "description": (
        "Grok'tan (xAI) ikinci görüş alır. SADECE kullanıcı bu mesajda açıkça "
        "Grok'a sorulmasını istediğinde çağır; kendiliğinden, otomatik ya da "
        "'faydalı olur' diye ASLA çağırma. Her çağrı kullanıcının kredisini harcar."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "soru": {"type": "string", "description": "Grok'a sorulacak soru veya istek."},
            "baglam": {
                "type": "string",
                "description": "İsteğe bağlı: incelenecek plan, kod veya sonuç metni.",
            },
        },
        "required": ["soru"],
    },
}

ONAY_ARACI = {
    "name": "grok_limit_onayla",
    "description": (
        "Grok token sınırına ulaşıldıktan sonra sınırı bir dilim daha artırır. "
        "SADECE kullanıcı bu mesajda açıkça 'devam et', 'onaylıyorum', 'sınırı artır' "
        "gibi bir onay verdiğinde çağır. Kendiliğinden ASLA çağırma."
    ),
    "inputSchema": {"type": "object", "properties": {}},
}


def gonder(mesaj: dict):
    sys.stdout.write(json.dumps(mesaj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def isle(mesaj: dict):
    yontem = mesaj.get("method")
    kimlik = mesaj.get("id")
    if kimlik is None:  # bildirim (ör. notifications/initialized), cevap gerekmez
        return

    if yontem == "initialize":
        sonuc = {
            "protocolVersion": mesaj.get("params", {}).get("protocolVersion", "2025-06-18"),
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "grok-danisman", "version": "1.1.0"},
        }
    elif yontem == "tools/list":
        sonuc = {"tools": [ARAC, ONAY_ARACI]}
    elif yontem == "tools/call":
        params = mesaj.get("params", {})
        ad = params.get("name")
        args = params.get("arguments", {}) or {}
        if ad == "ask_grok":
            metin = grok_sor(args.get("soru", ""), args.get("baglam", ""))
        elif ad == "grok_limit_onayla":
            metin = limit_onayla()
        else:
            gonder({"jsonrpc": "2.0", "id": kimlik,
                    "error": {"code": -32602, "message": "Bilinmeyen araç"}})
            return
        sonuc = {"content": [{"type": "text", "text": metin}],
                 "isError": metin.startswith(("HATA:", "LIMIT:"))}
    elif yontem == "ping":
        sonuc = {}
    else:
        gonder({"jsonrpc": "2.0", "id": kimlik,
                "error": {"code": -32601, "message": f"Desteklenmeyen yöntem: {yontem}"}})
        return

    gonder({"jsonrpc": "2.0", "id": kimlik, "result": sonuc})


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    env_yukle()
    for satir in sys.stdin:
        satir = satir.strip().lstrip("﻿")
        if not satir:
            continue
        try:
            isle(json.loads(satir))
        except Exception as e:
            sys.stderr.write(f"grok_mcp hata: {e}\n")


if __name__ == "__main__":
    main()
