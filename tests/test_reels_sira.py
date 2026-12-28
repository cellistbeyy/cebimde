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


class CokluFoto(unittest.TestCase):
    def test_serit_ayrilir_ve_sure_esit_bolunur(self):
        import tempfile
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            serit = Path(d) / "haber-1.jpg"
            Image.new("RGB", (reels_video.KARE_G, reels_video.KARE_Y * 4), (10, 90, 60)).save(serit)
            parcalar = reels_video.serit_ac(serit, d)
            self.assertEqual(len(parcalar), 4)
            tek = Path(d) / "tek.jpg"
            Image.new("RGB", (800, 1200)).save(tek)
            self.assertEqual(reels_video.serit_ac(tek, d), [str(tek)])
            h = reels_video.Haber(1, 3, {"baslik": "Deneme", "kaynak": "AA", "esit": True}, parcalar, 6.0, "Deneme cümlesi.")
            self.assertEqual(len(h.gorseller), 4)
            istenen = []
            h._hareket = lambda vurus, yerel: (istenen.append(vurus), Image.new("RGB", (reels_video.VW, reels_video.VH)))[1]
            for t in (0.5, 2.0, 3.5, 5.0):
                h._arka(t)
            self.assertEqual(istenen, [0, 1, 2, 3])
