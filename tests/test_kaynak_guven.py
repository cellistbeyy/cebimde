"""Görev 2: kaynak güvenilirliği. Kategori listesi, alan adı kontrolü, geçersiz adres,
URL biçim varyantları ve listede olmayan kaynağın incelemeye düşmesi."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import gecmis  # noqa: E402
import kaynak_guven  # noqa: E402
from test_rezerve_dayaniklilik import Simule  # noqa: E402


class Guvenilir(unittest.TestCase):
    def test_guvenilir_haber_kaynagi(self):
        self.assertEqual(kaynak_guven.degerlendir("https://www.aa.com.tr/tr/gundem/x-123"), ("guvenilir", "haber"))
        self.assertEqual(kaynak_guven.degerlendir("https://haber.trthaber.com/a"), ("guvenilir", "haber"))

    def test_resmi_kurum_kaynagi(self):
        self.assertEqual(kaynak_guven.degerlendir("https://www.antalyaeo.org.tr/tr/nobetci-eczaneler"),
                         ("guvenilir", "resmi"))
        self.assertEqual(kaynak_guven.degerlendir("https://www.afad.gov.tr/duyuru"), ("guvenilir", "resmi"))

    def test_bilinmeyen_kaynak_guvenilir_sayilmaz(self):
        self.assertEqual(kaynak_guven.degerlendir("https://sahte-aa.com.tr/x"), ("bilinmeyen", None))
        self.assertEqual(kaynak_guven.degerlendir("https://example.com/haber"), ("bilinmeyen", None))
        # Google Haberler yönlendirmesi yayıncıyı göstermez: çözülmeden güvenilir sayılmaz
        self.assertEqual(kaynak_guven.degerlendir("https://news.google.com/rss/articles/abc"), ("bilinmeyen", None))

    def test_taklit_alan_adi_eslesmez(self):
        self.assertEqual(kaynak_guven.degerlendir("https://aa.com.tr.evil.net/x")[0], "bilinmeyen")
        self.assertEqual(kaynak_guven.degerlendir("https://evilaa.com.tr/x")[0], "bilinmeyen")

    def test_gecersiz_adres(self):
        for adres in (None, "", "   ", 42, "http://", "not a url", "https://[::1"):
            with self.subTest(adres=adres):
                self.assertEqual(kaynak_guven.degerlendir(adres), ("gecersiz", None))

    def test_url_bicim_varyantlari(self):
        for adres in ("https://www.aa.com.tr/x", "AA.COM.TR/tr/x", "aa.com.tr", "//www.aa.com.tr/x",
                      "https://AA.com.tr:443/x?y=1", "https://www.aa.com.tr./x", "http://aa.com.tr"):
            with self.subTest(adres=adres):
                self.assertEqual(kaynak_guven.degerlendir(adres), ("guvenilir", "haber"))

    def test_liste_dosyasi_okunur_ve_guncellenebilir(self):
        liste = kaynak_guven.liste_yukle()
        self.assertIn("aa.com.tr", liste["haber"])
        self.assertIn("antalyaeo.org.tr", liste["resmi"])
        self.assertNotIn("_aciklama", liste)
        self.assertEqual(kaynak_guven.degerlendir("https://yerel.test/x", {"yerel": ["yerel.test"]}),
                         ("guvenilir", "yerel"))


class ListeDosyasi(unittest.TestCase):
    def test_json_gecerli(self):
        json.loads((kaynak_guven.LISTE_DOSYASI).read_text(encoding="utf-8"))


class IncelemeKaydi(Simule):
    def test_listede_olmayan_kaynak_incelemeye_duser_ve_yayinlanmaz(self):
        durum, _ = kaynak_guven.degerlendir("https://sahte-aa.com.tr/x")
        self.assertNotEqual(durum, "guvenilir")
        kayit = gecmis.incelemeye_al("haber", "Manavgat'ta yangın: 3 hektar", "Sahte", "",
                                     neden="kaynak bilinmeyen", kok=self.tmp)
        self.assertEqual(kayit["durum"], "inceleme")
        self.assertIn("kaynak bilinmeyen", kayit["not"])
        # İnceleme kaydı diğer haberi engellemez
        self.assertIsNotNone(self.rez("Konyaaltı'nda trafik kazası: 2 yaralı"))


if __name__ == "__main__":
    unittest.main()
