"""Seslendirme: YALNIZCA Gemini TTS, sabit model ve sabit kadın sesi (Kore).
Ceyhun bu sesi istiyor: başka model ya da başka ses kullanılmaz. Ses alınamazsa hata verilir,
video o turda paylaşılmaz ve zamanlayıcı yarım saat sonra yeniden dener."""
import base64
import os
import subprocess
import tempfile
import time
import wave

import requests

from gemini import TABAN, _anahtar

GEMINI_SES = os.environ.get("GEMINI_SES", "Kore")
EDGE_SES = os.environ.get("EDGE_SES", "tr-TR-EmelNeural")
YONERGE = ""  # TTS modelleri yönergeyi de sesli okuyabiliyor; metin yalın gönderilir


TTS_MODELI = os.environ.get("TTS_MODELI", "gemini-3.8-flash-tts")  # ilk videoda kullanılan, beğenilen model


class SesYok(RuntimeError):
    """Gemini sesi şu an alınamıyor (yoğunluk ya da kota); daha sonra tekrar denenecek."""


def _tts_modeli_eski():
    r = requests.get(f"{TABAN}/models", params={"key": _anahtar(), "pageSize": 200}, timeout=30)
    r.raise_for_status()
    adaylar = [m["name"].split("/")[-1] for m in r.json().get("models", [])
               if "tts" in m["name"] and "generateContent" in m.get("supportedGenerationMethods", [])]
    from gemini import _surum
    adaylar.sort(key=lambda a: ("pro" in a, "lite" in a, "preview" in a, -_surum(a)))
    print("TTS modelleri:", adaylar)
    if not adaylar:
        raise RuntimeError("TTS modeli yok")
    return adaylar[0]


def _gemini_parca(model, metin, cikis):
    son = None
    for deneme in range(5):
        r = requests.post(
            f"{TABAN}/models/{model}:generateContent", params={"key": _anahtar()}, timeout=120,
            json={"contents": [{"parts": [{"text": YONERGE + metin}]}],
                  "generationConfig": {"responseModalities": ["AUDIO"],
                                       "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": GEMINI_SES}}}}})
        if r.status_code in (429, 500, 502, 503, 504):
            son = r.status_code
            time.sleep(20 * (deneme + 1))   # 20, 40, 60, 80 sn bekle
            continue
        r.raise_for_status()
        veri = base64.b64decode(r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
        with wave.open(cikis, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(24000)
            w.writeframes(veri)
        return
    raise SesYok(f"Gemini TTS şu an cevap vermiyor ({son})")


def _edge_parca(metin, cikis):
    mp3 = cikis + ".mp3"
    subprocess.run(["edge-tts", "--voice", EDGE_SES, "--rate", "+8%", "--text", metin, "--write-media", mp3],
                   check=True, capture_output=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp3, "-ac", "1", "-ar", "24000", cikis], check=True)


def sure(wav):
    with wave.open(wav) as w:
        return w.getnframes() / w.getframerate()


def seslendir(metinler, klasor=None):
    """metinler listesini sırayla Gemini (Kore) sesiyle okur; [(wav_yolu, saniye)] döndürür.
    Ses alınamazsa SesYok hatası verir; başka sese geçilmez."""
    klasor = klasor or tempfile.mkdtemp()
    yollar = [os.path.join(klasor, f"ses{i}.wav") for i in range(len(metinler))]
    for m, y in zip(metinler, yollar):
        _gemini_parca(TTS_MODELI, m, y)
    print("Seslendirme: Gemini", TTS_MODELI, GEMINI_SES)
    return [(y, sure(y)) for y in yollar]
