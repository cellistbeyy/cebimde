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


# ---------------------------------------------------------------- GitHub Models (ücretsiz, GitHub hesabıyla)
GH_TABAN = "https://models.github.ai/inference/chat/completions"
GH_MODELLER = [m.strip() for m in os.environ.get(
    "GH_MODELLER", "openai/gpt-4.1,openai/gpt-4.1-mini,openai/gpt-4o-mini").split(",") if m.strip()]
_gh_kapali = set()   # bu çalışmada kotası dolan / bulunmayan modeller


def _github(istem, sicaklik, resim):
    anahtar = os.environ.get("GITHUB_MODELS_TOKEN") or os.environ.get("GH_MODELS_TOKEN")
    if not anahtar:
        return None
    icerik = istem
    if resim:
        parca = _resim_parcasi(resim)["inline_data"]
        icerik = [{"type": "text", "text": istem},
                  {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{parca['data']}"}}]
    for model in GH_MODELLER:
        if model in _gh_kapali:
            continue
        for deneme in range(2):
            try:
                r = requests.post(GH_TABAN, timeout=90, headers={
                    "Authorization": f"Bearer {anahtar}", "Content-Type": "application/json"},
                    json={"model": model, "temperature": sicaklik,
                          "response_format": {"type": "json_object"},
                          "messages": [{"role": "system", "content": "Yalnızca geçerli bir JSON nesnesi döndür."},
                                       {"role": "user", "content": icerik}]})
                if r.status_code in (429, 401, 403, 404, 400, 413):
                    print(f"GitHub Models {model}: {r.status_code} {r.text[:120]}")
                    _gh_kapali.add(model)
                    break
                if r.status_code >= 500:
                    time.sleep(5 * (deneme + 1))
                    continue
                r.raise_for_status()
                try:
                    metin = r.json()["choices"][0]["message"]["content"] or ""
                except ValueError:
                    print(f"GitHub Models {model}: JSON olmayan cevap {r.status_code} {r.headers.get('content-type')} {r.text[:200]!r}")
                    raise
                metin = metin.strip()
                if metin.startswith("```"):
                    metin = metin.strip("`").split("\n", 1)[-1].rsplit("```", 1)[0]
                return _normalize(json.loads(metin))
            except (requests.RequestException, KeyError, IndexError, json.JSONDecodeError) as e:
                print(f"GitHub Models {model} hata:", e)
                time.sleep(3)
    return None


GROQ_MODELLER = [m.strip() for m in os.environ.get("GROQ_MODELLER", "openai/gpt-oss-120b,openai/gpt-oss-20b").split(",") if m.strip()]


def _groq(istem, sicaklik):
    anahtar = os.environ.get("GROQ_KEY")
    if not anahtar:
        return None
    for model in GROQ_MODELLER:
        try:
            r = requests.post("https://api.groq.com/openai/v1/chat/completions", timeout=90,
                              headers={"Authorization": f"Bearer {anahtar}"},
                              json={"model": model, "temperature": sicaklik, "response_format": {"type": "json_object"},
                                    "messages": [{"role": "system", "content": "Yalnızca geçerli bir JSON nesnesi döndür."},
                                                 {"role": "user", "content": istem}]})
            if r.status_code != 200:
                print(f"Groq {model}: {r.status_code} {r.text[:120]}")
                continue
            return _normalize(json.loads(r.json()["choices"][0]["message"]["content"]))
        except Exception as e:
            print(f"Groq {model} hata:", e)
    return None


_groq_gorsel_model = []


def _groq_gorsel(istem, resim):
    """Fotoğraf kontrolü için Groq'un görsel modeli (Qwen). Gemini kotası dolduğunda devreye girer."""
    anahtar = os.environ.get("GROQ_KEY")
    if not anahtar:
        return None
    hdr = {"Authorization": f"Bearer {anahtar}"}
    if not _groq_gorsel_model:
        try:
            ids = [m["id"] for m in requests.get("https://api.groq.com/openai/v1/models", headers=hdr, timeout=30).json().get("data", [])]
            _groq_gorsel_model.extend([i for i in ids if "qwen" in i.lower()] + [i for i in ids if "scout" in i.lower() or "vision" in i.lower()])
            print("Groq görsel modelleri:", _groq_gorsel_model)
        except Exception as e:
            print("Groq model listesi alınamadı:", e)
            return None
    veri = _resim_parcasi(resim)["inline_data"]["data"]
    for model in _groq_gorsel_model:
        try:
            r = requests.post("https://api.groq.com/openai/v1/chat/completions", headers=hdr, timeout=90, json={
                "model": model, "temperature": 0, "response_format": {"type": "json_object"},
                "messages": [{"role": "user", "content": [
                    {"type": "text", "text": istem + "\nYalnızca geçerli bir JSON nesnesi döndür."},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{veri}"}}]}]})
            if r.status_code != 200:
                print(f"Groq görsel {model}: {r.status_code} {r.text[:120]}")
                continue
            return _normalize(json.loads(r.json()["choices"][0]["message"]["content"]))
        except Exception as e:
            print(f"Groq görsel {model} hata:", e)
    return None


def _normalize(sonuc):
    # Bazı modeller nesne yerine liste döndürüyor; çağıranlar hep sözlük bekliyor
    if isinstance(sonuc, list):
        if len(sonuc) == 1 and isinstance(sonuc[0], dict):
            return sonuc[0]
        return {"secimler": sonuc, "_liste": sonuc}
    return sonuc


def json_uret(istem, sicaklik=0.3, resim=None, hafif=False):
    """Metin işleri: önce Gemini, olmazsa (GROQ_KEY eklenmişse) Groq. GitHub Models 2026'da kapandı.
    (Seslendirme ayrı: yalnızca Gemini Kore sesi.)"""
    sira = os.environ.get("LLM_SIRASI", "gemini,groq").split(",")
    for kaynak in sira:
        if kaynak.strip() == "github":
            sonuc = _github(istem, sicaklik, resim)
            if sonuc is not None:
                return sonuc
        elif kaynak.strip() == "groq":
            sonuc = _groq_gorsel(istem, resim) if resim else _groq(istem, sicaklik)
            if sonuc is not None:
                return sonuc
        elif kaynak.strip() == "gemini" and os.environ.get("GEMINI_KEY"):
            try:
                return _gemini_json(istem, sicaklik, resim, hafif)
            except RuntimeError as e:
                print("Gemini olmadı:", e)
    raise RuntimeError("Hiçbir yapay zekâ kaynağı cevap vermedi")


def _gemini_json(istem, sicaklik=0.3, resim=None, hafif=False):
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
        sonuc = _dene(parcalar, sicaklik, hafif)
        if sonuc is not None:
            return sonuc
    raise RuntimeError(f"Gemini cevap vermedi: {_son_hata[0]}")


_son_hata = [None]
_gecici = [False]   # bu turda geçici (503) hata görüldü mü


def _dene(parcalar, sicaklik, hafif=False):
    son_hata = None
    ms = modeller()
    if hafif:   # seçim/kontrol gibi basit işler önce lite modellerde: kotayı modeller arasında bölüştür
        ms = [m for m in ms if "lite" in m] + [m for m in ms if "lite" not in m]
    for model in ms:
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
