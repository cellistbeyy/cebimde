"""Telifsiz, tamamen kendi ürettiğimiz hafif 'haber bülteni' fon müziği (numpy ile sentez).
Am - F - C - G akorları, yumuşak pad + arpej + hafif ritim. 48 kHz stereo WAV yazar."""
import wave

import numpy as np

SR = 48000
BPM = 104
NOTA = {"A2": 110.0, "C3": 130.81, "E3": 164.81, "F2": 87.31, "F3": 174.61, "G2": 98.0, "G3": 196.0,
        "A3": 220.0, "B3": 246.94, "C4": 261.63, "D4": 293.66, "E4": 329.63, "F4": 349.23, "G4": 392.0,
        "A4": 440.0, "B4": 493.88, "C5": 523.25, "E5": 659.25}
AKORLAR = [("A2", ["A3", "C4", "E4"]), ("F2", ["F3", "A3", "C4"]),
           ("C3", ["G3", "C4", "E4"]), ("G2", ["G3", "B3", "D4"])]


def _zarf(n, atak, birakma):
    z = np.ones(n)
    a, b = int(atak * SR), int(birakma * SR)
    if a:
        z[:a] = np.linspace(0, 1, a)
    if b:
        z[-b:] *= np.linspace(1, 0, b)
    return z


def _ton(f, n, parlak=0.25):
    t = np.arange(n) / SR
    return np.sin(2 * np.pi * f * t) + parlak * np.sin(4 * np.pi * f * t) + 0.08 * np.sin(6 * np.pi * f * t)


def uret(sure_sn, cikis):
    vurus = 60 / BPM
    olcu = 4 * vurus
    n = int((sure_sn + 1) * SR)
    sol, sag = np.zeros(n), np.zeros(n)
    rng = np.random.default_rng(7)
    i_olcu = 0
    bas = 0.0
    while bas < sure_sn + 1:
        kok, akor = AKORLAR[i_olcu % 4]
        s0 = int(bas * SR)
        uz = int(olcu * SR)
        if s0 + uz > n:
            uz = n - s0
        # pad (yumuşak, hafif stereo)
        pad = sum(_ton(NOTA[k], uz, 0.15) for k in akor) / 3 * _zarf(uz, 0.35, 0.4) * 0.22
        sol[s0:s0 + uz] += pad
        sag[s0:s0 + uz] += pad * 0.9
        # bas
        bs = _ton(NOTA[kok], uz, 0.4) * _zarf(uz, 0.02, 0.3) * 0.28
        sol[s0:s0 + uz] += bs
        sag[s0:s0 + uz] += bs
        # arpej (sekizlik)
        sira = akor + [akor[1]]
        for j in range(8):
            a0 = s0 + int(j * vurus / 2 * SR)
            an = int(0.35 * SR)
            if a0 + an > n:
                break
            f = NOTA[sira[j % 4]] * 2
            t = np.arange(an) / SR
            pl = np.sin(2 * np.pi * f * t) * np.exp(-t * 9) * 0.10
            (sol if j % 2 else sag)[a0:a0 + an] += pl
            (sag if j % 2 else sol)[a0:a0 + an] += pl * 0.5
        # ritim: 1 ve 3'te yumuşak davul, ara vuruşlarda çok hafif hi-hat
        for j in range(4):
            v0 = s0 + int(j * vurus * SR)
            if j in (0, 2):
                kn = int(0.25 * SR)
                if v0 + kn <= n:
                    t = np.arange(kn) / SR
                    kick = np.sin(2 * np.pi * (55 + 60 * np.exp(-t * 30)) * t) * np.exp(-t * 14) * 0.35
                    sol[v0:v0 + kn] += kick
                    sag[v0:v0 + kn] += kick
            h0 = v0 + int(vurus / 2 * SR)
            hn = int(0.05 * SR)
            if h0 + hn <= n:
                gurultu = rng.standard_normal(hn)
                gurultu = np.diff(np.concatenate([[0], gurultu]))  # tiz süzgeç
                hat = gurultu * np.exp(-np.arange(hn) / SR * 70) * 0.03
                sol[h0:h0 + hn] += hat
                sag[h0:h0 + hn] += hat * 1.1
        bas += olcu
        i_olcu += 1
    karisim = np.stack([sol, sag], axis=1)[: int(sure_sn * SR)]
    karisim *= _zarf(len(karisim), 0.8, 2.0)[:, None]
    karisim /= max(1e-9, np.abs(karisim).max()) / 0.8
    with wave.open(str(cikis), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((karisim * 32767).astype("<i2").tobytes())
    return cikis


if __name__ == "__main__":
    uret(30, "/tmp/muzik.wav")
