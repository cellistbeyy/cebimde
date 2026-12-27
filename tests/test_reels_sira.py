"""Reels: ses-süre eşlemesi (kapanış logosu son haberin sesinden sonra gelir) ve en etkili haberin sona konması."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import reels_video  # noqa: E402


class SureEslemesi(unittest.TestCase):
    def test_giris_kanca_ve_tanitim_haberler_sonra_kapanis(self):
        giris, haberler, kapanis = reels_video.sahne_sureleri([2.0, 3.0, 5.0, 6.0, 7.0, 1.5], 3)
        self.assertEqual(giris, 5.0)              # kanca + tanıtım
        self.assertEqual(haberler, [5.0, 6.0, 7.0])  # her haberin kendi sesi
        self.assertEqual(kapanis, 1.5)            # slogan, son haberden sonra

    def test_parca_sayisi_yanlissa_hata(self):
        with self.assertRaises(ValueError):
            reels_video.sahne_sureleri([1.0, 2.0, 3.0], 3)


class EtkiliSona(unittest.TestCase):
    def test_rakamli_vurgu_ve_puan_sona_gelir(self):
        haberler = [
            {"baslik": "Sıradan bir haber", "vurgu": {"deger": ""}},
            {"baslik": "Kesilen ceza 10,8 milyon TL", "vurgu": {"deger": "10,8 milyon TL"}},
            {"baslik": "Başka bir konu", "vurgu": {"deger": "önemli"}},
        ]
        sirali = reels_video.etkili_sona(haberler)
        self.assertEqual(sirali[-1]["baslik"], "Kesilen ceza 10,8 milyon TL")
        self.assertEqual(len(sirali), 3)


if __name__ == "__main__":
    unittest.main()
