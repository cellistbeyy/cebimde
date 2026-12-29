import sys
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import ses_bol  # noqa: E402


class SesBol(unittest.TestCase):
    def test_cumle_sinirlari_duraklardan_bulunur(self):
        sureler = [2.0, 3.0, 4.0, 3.5, 4.5, 2.5]
        parcalar = []
        for i, s in enumerate(sureler):
            t = np.arange(int(24000 * s)) / 24000
            x = np.sin(2 * np.pi * 220 * t) * 8000
            x[len(x) // 2: len(x) // 2 + 4000] = 0   # cümle içi kısa duraklama
            parcalar += [x, np.zeros(12000)]
        with tempfile.TemporaryDirectory() as k:
            yol = Path(k) / "k.wav"
            with wave.open(str(yol), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(24000)
                w.writeframes(np.concatenate(parcalar).astype("<i2").tobytes())
            sonuc = ses_bol.bol(yol, ["a" * int(s * 15) for s in sureler], k)
        self.assertEqual(len(sonuc), 6)
        for (_, sn), s in zip(sonuc, sureler):
            self.assertAlmostEqual(sn, s + 0.5, delta=0.35)


if __name__ == "__main__":
    unittest.main()
