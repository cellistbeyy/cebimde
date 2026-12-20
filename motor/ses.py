"""Seslendirme: önce Gemini TTS (tek model, tek ses), olmazsa tamamı edge-tts.
Bir videodaki bütün parçalar aynı motor ve aynı sesle okunur (ses değişmesin)."""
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
YONERGE = ("Bunu Türkçe, enerjik, akıcı ve hızlı bir haber spikeri tonuyla oku; "
           "doğal nefes al, abartma, robotik olma: ")


def _tts_modeli():
    r = requests.get(f"{TABAN}/models", params={"key": _anahtar(), "pageSize": 200}, timeout=30)
    r.raise_for_status()
    adaylar = [m["name"].split("/")[-1] for m in r.json().get("models", [])
               if "tts" in m["name"] and "generateContent" in m.get("supportedGenerationMethods", [])]
    adaylar.sort(key=lambda a: ("pro" in a, "preview" in a, a), reverse=False)
    print("TTS modelleri:", adaylar)
    if not adaylar:
        raise RuntimeError("TTS modeli yok")
    return adaylar[0]


def _gemini_parca(model, metin, cikis):
    for deneme in range(4):
        r = requests.post(
            f"{TABAN}/models/{model}:generateContent", params={"key": _anahtar()}, timeout=120,
            json={"contents": [{"parts": [{"text": YONERGE + metin}]}],
                  "generationConfig": {"responseModalities": ["AUDIO"],
                                       "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": GEMINI_SES}}}}})
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(10 * (deneme + 1))
            continue
        r.raise_for_status()
        veri = base64.b64decode(r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
        with wave.open(cikis, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(24000)
            w.writeframes(veri)
        return
    raise RuntimeError("Gemini TTS yoğun")


def _edge_parca(metin, cikis):
    mp3 = cikis + ".mp3"
    subprocess.run(["edge-tts", "--voice", EDGE_SES, "--rate", "+8%", "--text", metin, "--write-media", mp3],
                   check=True, capture_output=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp3, "-ac", "1", "-ar", "24000", cikis], check=True)


def sure(wav):
    with wave.open(wav) as w:
        return w.getnframes() / w.getframerate()


def seslendir(metinler, klasor=None):
    """metinler listesini sırayla seslendirir; [(wav_yolu, saniye)] döndürür."""
    klasor = klasor or tempfile.mkdtemp()
    yollar = [os.path.join(klasor, f"ses{i}.wav") for i in range(len(metinler))]
    motor = os.environ.get("SES_MOTORU", "gemini")
    if motor == "gemini":
        try:
            model = _tts_modeli()
            for m, y in zip(metinler, yollar):
                _gemini_parca(model, m, y)
            print("Seslendirme: Gemini", model, GEMINI_SES)
            return [(y, sure(y)) for y in yollar]
        except Exception as e:
            print("Gemini TTS olmadı, edge-tts'e geçiliyor:", e)
    for m, y in zip(metinler, yollar):
        _edge_parca(m, y)
    print("Seslendirme: edge-tts", EDGE_SES)
    return [(y, sure(y)) for y in yollar]
