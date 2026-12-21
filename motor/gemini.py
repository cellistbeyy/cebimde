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


def _resim_parcasi(yol):
    import base64
    import io
    from PIL import Image
    im = Image.open(yol).convert("RGB")
    im.thumbnail((768, 768))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=85)
    return {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(b.getvalue()).decode()}}


def json_uret(istem, sicaklik=0.3, resim=None):
    """İsteme JSON cevap döndürür. Yoğunluk hatasında bekleyip tekrar dener, sonra diğer modele geçer.
    resim: verilirse fotoğraf da modele gösterilir."""
    son_hata = None
    parcalar = [{"text": istem}] + ([_resim_parcasi(resim)] if resim else [])
    _gecici[0] = False
    for tur in range(2):   # Gemini genel yoğunluktaysa (503) bir dakika bekleyip tüm modelleri bir kez daha dene
        if tur and not _gecici[0]:
            break          # yalnızca kota hatası varsa beklemek işe yaramaz
        if tur:
            print("Gemini yoğun, 60 sn bekleniyor:", _son_hata[0])
            time.sleep(60)
        sonuc = _dene(parcalar, sicaklik)
        if sonuc is not None:
            return sonuc
    raise RuntimeError(f"Gemini cevap vermedi: {_son_hata[0]}")


_son_hata = [None]
_gecici = [False]   # bu turda geçici (503) hata görüldü mü


def _dene(parcalar, sicaklik):
    son_hata = None
    for model in modeller():
        for deneme in range(3):
            try:
                r = requests.post(
                    f"{TABAN}/models/{model}:generateContent",
                    params={"key": _anahtar()}, timeout=90,
                    json={
                        "contents": [{"parts": parcalar}],
                        "generationConfig": {"responseMimeType": "application/json", "temperature": sicaklik},
                    },
                )
                if r.status_code == 429:
                    # Kota dolu: bu modelde beklemek boşuna, hemen sıradaki modele geç
                    son_hata = f"{model}: 429 (kota)"
                    print("Gemini kota dolu:", model)
                    break
                if r.status_code in (500, 502, 503, 504):
                    son_hata = f"{model}: {r.status_code}"
                    _gecici[0] = True
                    time.sleep(6 * (deneme + 1))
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
    _son_hata[0] = son_hata
    return None
