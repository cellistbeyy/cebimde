"""Görev 6: görsel ve Reels kalitesi.
Tekrar eden görsel (farklı kaynaktan aynı içerik), bozuk görsel, boş kare, ses hatası, bozuk video,
3 sn'lik görsel değişimi ve normal Reels."""
import json
import random
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import foto  # noqa: E402
import reels_video as rv  # noqa: E402


def _resim(yol, seed, ters=False):
    rnd = random.Random(seed)
    im = Image.new("RGB", (64, 64))
    im.putdata([(rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)) for _ in range(64 * 64)])
    if ters:
        im = Image.eval(im, lambda v: 255 - v)
    im.save(yol, "JPEG", quality=95)
    return str(yol)


class GorselTekrar(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.a = _resim(self.tmp / "a.jpg", 1)
        self.c = _resim(self.tmp / "c.jpg", 1, ters=True)   # içerik olarak farklı
        self.kopya_a = _resim(self.tmp / "kopya.jpg", 1)    # aynı içerik, başka kaynak kimliği
        self.yollar = {"u-a": self.a, "u-c": self.c, "u-kopya": self.kopya_a, "u-bozuk": None}
        self.bozuk = self.tmp / "bozuk.jpg"
        self.bozuk.write_text("bu bir görsel değil")
        self.yollar["u-bozuk"] = str(self.bozuk)

    def _ara(self, pix, ov=(), hashler=None):
        with mock.patch.object(foto, "_pixabay", new=lambda s, k: list(pix)), \
             mock.patch.object(foto, "_pexels", new=lambda s, k: []), \
             mock.patch.object(foto, "_openverse", new=lambda s, k: list(ov)), \
             mock.patch.object(foto, "_indir", side_effect=lambda url: self.yollar[url]):
            return foto.foto_bul(["yangın"], kullanilan=[], kontrol=None, kullanilan_hash=hashler)

    def test_farkli_kaynak_ayni_gorsel_tekrar_sayilir(self):
        hashler = [foto.ahash(self.a)]
        sonuc = self._ara(pix=[{"id": "pixabay-2", "url": "u-kopya", "kredi": "k"}],
                          ov=[{"id": "ov-9", "url": "u-a", "kredi": "k"}], hashler=hashler)
        self.assertIsNone(sonuc)

    def test_farkli_gorsel_kabul_edilir(self):
        hashler = [foto.ahash(self.a)]
        sonuc = self._ara(pix=[{"id": "pixabay-3", "url": "u-c", "kredi": "k"}], hashler=hashler)
        self.assertIsNotNone(sonuc)
        self.assertEqual(sonuc["id"], "pixabay-3")
        self.assertIn("hash", sonuc)

    def test_bozuk_gorsel_atlanir(self):
        self.assertIsNone(self._ara(pix=[{"id": "pixabay-4", "url": "u-bozuk", "kredi": "k"}]))

    def test_indirilemeyen_gorsel_atlanir(self):
        with mock.patch.object(foto, "_pixabay", new=lambda s, k: [{"id": "p-5", "url": "u-yok", "kredi": "k"}]), \
             mock.patch.object(foto, "_pexels", new=lambda s, k: []), \
             mock.patch.object(foto, "_openverse", new=lambda s, k: []), \
             mock.patch.object(foto, "_indir", side_effect=OSError("ağ hatası")):
            self.assertIsNone(foto.foto_bul(["yangın"]))

    def test_ahash_benzerlik(self):
        self.assertTrue(foto.benzer_mi(foto.ahash(self.a), foto.ahash(self.kopya_a)))
        self.assertFalse(foto.benzer_mi(foto.ahash(self.a), foto.ahash(self.c)))


class BosKare(unittest.TestCase):
    def test_tek_renk_kare_bos(self):
        self.assertTrue(rv.kare_bos_mu(Image.new("RGB", (200, 200), (10, 10, 10))))

    def test_gorsel_dolu_kare_bos_degil(self):
        self.assertFalse(rv.kare_bos_mu(Image.effect_noise((200, 200), 60).convert("RGB")))


class SesVeVideo(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def _wav(self, ad, kare):
        yol = self.tmp / ad
        with wave.open(str(yol), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(24000)
            w.writeframes(b"\x00\x00" * kare)
        return str(yol)

    def test_bos_ses_parcasi_hata(self):
        with self.assertRaises(ValueError):
            rv.ses_birlestir([(self._wav("bos.wav", 0), "x")], str(self.tmp / "cikis.wav"))

    def test_ses_gecerlilik(self):
        self.assertFalse(rv.ses_gecerli([])[0])
        self.assertFalse(rv.ses_gecerli([2.0, 0.1])[0])
        self.assertTrue(rv.ses_gecerli([2.0, 3.5])[0])

    def test_normal_ses_gecerli(self):
        sureler = rv.ses_birlestir([(self._wav("a.wav", 24000), "x"), (self._wav("b.wav", 36000), "y")],
                                   str(self.tmp / "cikis.wav"))
        self.assertEqual(len(sureler), 2)
        self.assertTrue(rv.ses_gecerli(sureler)[0])

    def _probe(self, akislar, sure):
        return json.dumps({"streams": akislar, "format": {"duration": str(sure)}})

    VIDEO = {"codec_type": "video"}
    SES = {"codec_type": "audio"}

    def test_probe_normal_video(self):
        self.assertEqual(rv.probe_ayikla(self._probe([self.VIDEO, self.SES], 15.1), 15.0), (True, "ok"))

    def test_probe_sessiz_video_reddedilir(self):
        ok, neden = rv.probe_ayikla(self._probe([self.VIDEO], 15.0), 15.0)
        self.assertFalse(ok)
        self.assertIn("ses akışı yok", neden)

    def test_probe_videosuz_reddedilir(self):
        self.assertIn("video akışı yok", rv.probe_ayikla(self._probe([self.SES], 15.0), 15.0)[1])

    def test_probe_sure_uyusmazsa_reddedilir(self):
        ok, neden = rv.probe_ayikla(self._probe([self.VIDEO, self.SES], 5.0), 15.0)
        self.assertFalse(ok)
        self.assertIn("süre uyuşmuyor", neden)

    def test_probe_bozuk_cikti(self):
        self.assertFalse(rv.probe_ayikla("bu json değil", 10.0)[0])

    def test_bozuk_video_dogrulanamaz(self):
        ok, _ = rv.video_dogrula(self.tmp / "yok.mp4", 10.0)
        self.assertFalse(ok)


class GorselDegisimi(unittest.TestCase):
    def test_yaklasik_uc_saniyede_bir_degisim(self):
        for sure in (9, 12, 15, 30):
            with self.subTest(sure=sure):
                n = rv.gorsel_sayisi(sure)
                self.assertLessEqual(abs(sure / n - 3.0), 0.2)

    def test_kisa_haber_en_az_uc_vurus(self):
        self.assertEqual(rv.gorsel_sayisi(5), 3)


if __name__ == "__main__":
    unittest.main()
