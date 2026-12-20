"""Gemini API ile JSON üreten küçük yardımcı. Anahtar: GEMINI_KEY (GitHub Secrets)."""
import json
import os
import re
import time
import requests

TABAN = "https://generativelanguage.googleapis.com/v1beta"
_modeller = None


def _anahtar():
    k = os.environ.get("GEMINI_KEY")
    if not k:
        raise RuntimeError("GEMINI_KEY tanımlı değil (GitHub Secrets).")
    return k


def _surum(ad):
    m = re.search(r"gemini-(\d+(?:\.\d+)?)", ad)
    return float(m.group(1)) if m else 0.0


def modeller():
    """Kullanılabilir 'flash' modellerini en yeniden eskiye sıralar."""
    global _modeller
    if _modeller is not None:
        return _modeller
    if os.environ.get("GEMINI_MODEL"):
        _modeller = [os.environ["GEMINI_MODEL"]]
        return _modeller
    r = requests.get(f"{TABAN}/models", params={"key": _anahtar(), "pageSize": 200}, timeout=30)
    r.raise_for_status()
    adaylar = []
    for m in r.json().get("models", []):
        ad = m["name"].split("/")[-1]
        if "generateContent" not in m.get("supportedGenerationMethods", []):
            continue
        if "flash" not in ad or any(x in ad for x in ("image", "tts", "live", "audio", "embedding", "exp", "thinking")):
            continue
        adaylar.append(ad)
    # Önce kararlı sürümler, sonra önizlemeler; aynı grupta yeni sürüm önce
    adaylar.sort(key=lambda a: ("preview" in a, "lite" in a, -_surum(a)))
    # Önce en iyi 3 normal model, sonra kota dolarsa ayrı kotası olan 'lite' modeller
    normal = [a for a in adaylar if "lite" not in a][:3]
    lite = [a for a in adaylar if "lite" in a][:2]
    _modeller = (normal + lite) or ["gemini-flash-latest"]
    print("Gemini modelleri:", _modeller)
    return _modeller


def json_uret(istem, sicaklik=0.3):
    """İsteme JSON cevap döndürür. Yoğunluk hatasında bekleyip tekrar dener, sonra diğer modele geçer."""
    son_hata = None
    for model in modeller():
        for deneme in range(3):
            try:
                r = requests.post(
                    f"{TABAN}/models/{model}:generateContent",
                    params={"key": _anahtar()}, timeout=90,
                    json={
                        "contents": [{"parts": [{"text": istem}]}],
                        "generationConfig": {"responseMimeType": "application/json", "temperature": sicaklik},
                    },
                )
                if r.status_code in (429, 500, 502, 503, 504):
                    son_hata = f"{model}: {r.status_code}"
                    time.sleep(8 * (deneme + 1))
                    continue
                r.raise_for_status()
                metin = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                sonuc = json.loads(metin)
                # Bazı modeller nesne yerine liste döndürüyor; çağıranlar hep sözlük bekliyor
                if isinstance(sonuc, list):
                    if len(sonuc) == 1 and isinstance(sonuc[0], dict):
                        return sonuc[0]
                    return {"secimler": sonuc, "_liste": sonuc}
                return sonuc
            except (requests.RequestException, KeyError, IndexError, json.JSONDecodeError) as e:
                son_hata = f"{model}: {e}"
                time.sleep(4)
    raise RuntimeError(f"Gemini cevap vermedi: {son_hata}")
