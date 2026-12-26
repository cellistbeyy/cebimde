"""Aynı olay için eş zamanlı rezervasyon: gerçek git kopyaları, gerçek eşzamanlı süreçler."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
HELPER = KOK / "tests" / "rezerve_calistir.py"


def git(cwd, *a):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, check=True).stdout


class RezerveTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        bare = self.tmp / "uzak.git"
        subprocess.run(["git", "clone", "-q", "--bare", str(KOK), str(bare)], check=True)
        self.klonlar = []
        for ad in ("a", "b"):
            k = self.tmp / ad
            subprocess.run(["git", "clone", "-q", str(bare), str(k)], check=True)
            git(k, "config", "user.name", "test")
            git(k, "config", "user.email", "test@example.com")
            # güncel (henüz commit edilmemiş de olabilen) bot kodunu kopyaya al
            shutil.copytree(KOK / "motor", k / "motor", dirs_exist_ok=True)
            self.klonlar.append(k)

    def _paralel(self, basliklar, bicimler=("haber", "haber")):
        ps = [subprocess.Popen([sys.executable, str(HELPER), str(k), b, bic],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
              for k, b, bic in zip(self.klonlar, basliklar, bicimler)]
        sonuc = []
        for p in ps:
            cikti, hata = p.communicate()
            if hata.strip():
                print("[süreç stderr]", hata.strip()[-400:], file=sys.stderr)
            satirlar = cikti.strip().splitlines()
            self.assertTrue(satirlar, f"süreç çıktı vermedi: {hata[-400:]}")
            sonuc.append(next(x for x in satirlar if x in ("OK", "NONE")))
        return sonuc

    def test_ayni_baslik_ayni_anda_tek_kazanan(self):
        b = "Antalya'da deprem: 4,1 büyüklüğünde sarsıntı"
        sonuc = self._paralel([b, b])
        self.assertEqual(sorted(sonuc), ["NONE", "OK"], sonuc)

    def test_ilcesiz_supheli_eslesme_en_fazla_bir_kez_yayinlanir(self):
        # İlçe yok, kelimeler farklı: düşük güven = inceleme. Yayınlanmaz; iki süreç de
        # birbirini inceleme olarak görürse ikisi de durur. Asla iki yayın olmaz.
        sonuc = self._paralel(["Antalya'da deprem: 4,1 büyüklüğünde sarsıntı",
                               "Antalya'da deprem sarsıntı 4,1 büyüklüğünde ikinci kaynak"])
        self.assertLessEqual(sonuc.count("OK"), 1, sonuc)

    def test_ilce_var_farkli_kelime_tek_kazanan(self):
        sonuc = self._paralel(["Kemer'de orman yangını: 5 hektar alan etkilendi",
                               "Kemer'de orman yangını 5 hektar alanı etkiledi"])
        self.assertEqual(sorted(sonuc), ["NONE", "OK"], sonuc)

    def test_farkli_olaylar_birbirini_engellemez(self):
        sonuc = self._paralel(["Manavgat'ta yangın: 3 hektar alan etkilendi",
                               "Konyaaltı'nda trafik kazası: 2 yaralı"])
        self.assertEqual(sonuc, ["OK", "OK"], sonuc)

    def test_haber_ve_reels_ayni_anda_tek_kazanan(self):
        b = "Alanya'da orman yangını: 5 hektar alan etkilendi"
        sonuc = self._paralel([b, b], bicimler=("haber", "reel"))
        self.assertEqual(sorted(sonuc), ["NONE", "OK"], sonuc)


if __name__ == "__main__":
    unittest.main()
