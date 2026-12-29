"""Panelden yüklenen tek parça ses kaydını, metnin cümlelerine göre parçalara böler.
Bölme yerleri: cümle uzunluğuna göre beklenen ana en yakın duraklar."""
import os
import subprocess
import tempfile
import wave

import numpy as np

ORAN = 24000


def _duraklar(x):
    """(orta_sn, uzunluk_sn) listesi: en az 0,15 sn süren sessizlikler."""
    adim = ORAN // 100
    n = len(x) // adim
    guc = np.sqrt((x[:n * adim].reshape(n, adim) ** 2).mean(axis=1))
    sessiz = guc < 0.03 * np.percentile(guc, 95)
    sonuc, bas = [], None
    for i, s in enumerate(list(sessiz) + [False]):
        if s and bas is None:
            bas = i
        elif not s and bas is not None:
            if i - bas >= 15 and bas > 0 and i < n:
                sonuc.append(((bas + i) / 200, (i - bas) / 100))
            bas = None
    return sonuc


def sinirlar(x, metinler):
    """Cümleler arasındaki len(metinler)-1 kesim anı (sn)."""
    dolu = np.where(np.abs(x) > 0.02 * max(1.0, np.abs(x).max()))[0]
    bas, son = (dolu[0] / ORAN, dolu[-1] / ORAN) if len(dolu) else (0.0, len(x) / ORAN)
    uzunluk = [len(m) for m in metinler]
    beklenen = [bas + (son - bas) * sum(uzunluk[:i]) / sum(uzunluk) for i in range(1, len(metinler))]
    duraklar, k = _duraklar(x), len(beklenen)
    if len(duraklar) < k:
        return beklenen
    # sıralı en iyi eşleşme: beklenen ana yakın ve uzun durak tercih edilir
    maliyet = [[abs(d - b) - 2.0 * min(u, 0.8) for d, u in duraklar] for b in beklenen]
    en = [maliyet[0][:]]
    iz = [[None] * len(duraklar)]
    for i in range(1, k):
        satir, geri, iyi, iyi_j = [], [], float("inf"), None
        for j in range(len(duraklar)):
            satir.append(maliyet[i][j] + iyi)
            geri.append(iyi_j)
            if en[i - 1][j] < iyi:
                iyi, iyi_j = en[i - 1][j], j
        en.append(satir)
        iz.append(geri)
    j = min(range(len(duraklar)), key=lambda j: en[-1][j])
    secilen = []
    for i in range(k - 1, -1, -1):
        secilen.append(duraklar[j][0])
        j = iz[i][j]
    return secilen[::-1]


def bol(dosya, metinler, klasor=None):
    """[(wav_yolu, saniye)] döndürür; seslendir() ile aynı biçim."""
    klasor = klasor or tempfile.mkdtemp()
    tam = os.path.join(klasor, "tam.wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(dosya), "-ac", "1", "-ar", str(ORAN),
                    "-c:a", "pcm_s16le", tam], check=True)
    with wave.open(tam) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32)
    toplam = len(x) / ORAN
    if not 8 <= toplam <= 90:
        raise ValueError(f"ses kaydı {toplam:.0f} sn; 8-90 sn arası olmalı")
    kesim = [0.0] + sinirlar(x, metinler) + [toplam]
    sonuc = []
    for i, (a, b) in enumerate(zip(kesim, kesim[1:])):
        yol = os.path.join(klasor, f"ses{i}.wav")
        with wave.open(yol, "wb") as o:
            o.setnchannels(1)
            o.setsampwidth(2)
            o.setframerate(ORAN)
            o.writeframes(x[int(a * ORAN):int(b * ORAN)].astype("<i2").tobytes())
        sonuc.append((yol, b - a))
    return sonuc
