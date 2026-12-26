"""Yayın öncesi ortak kapılar: yayıncı kaynağı (kapilar.yayinci_kapisi) ve başlık akışı (baslik_sec).
Ağa çıkılmaz; adresler ve metinler sabittir."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import kapilar  # noqa: E402
import kaynak_guven  # noqa: E402

GECERLI = "Kepez'de su kesintisi yarın 09.00'da"


class YayinciKapisi(unittest.TestCase):
    def test_listedeki_yayinci_gecer(self):
        for adres in ("https://www.aa.com.tr/tr/x/1", "https://hurriyet.com.tr/haber/2",
                      "https://antalya.bel.tr/duyuru", "https://biletino.com/tr/e-abc/konser"):
            ok, _ = kapilar.yayinci_kapisi(adres)
            self.assertTrue(ok, adres)

    def test_resmi_kurum_engellenmez(self):
        ok, kat = kapilar.yayinci_kapisi("https://www.antalyaeo.org.tr/duyuru")
        self.assertTrue(ok)
        self.assertEqual(kat, "resmi")

    def test_google_yonlendirmesi_yayinci_sayilmaz(self):
        ok, neden = kapilar.yayinci_kapisi("https://news.google.com/rss/articles/CBMi123")
        self.assertFalse(ok)
        self.assertIn("Google", neden)

    def test_listede_olmayan_ve_okunamayan_adres_gecmez(self):
        for adres in ("https://ornek-haber.example/x", "https://aa.com.tr.evil.net/x", "", None):
            ok, _ = kapilar.yayinci_kapisi(adres)
            self.assertFalse(ok, repr(adres))

    def test_liste_dosyasi_etkinlik_kategorisi_icerir(self):
        veri = json.loads((Path(kaynak_guven.LISTE_DOSYASI)).read_text(encoding="utf-8"))
        self.assertIn("biletino.com", veri["etkinlik"])


class BaslikAkisi(unittest.TestCase):
    def test_gecerli_baslik_ilk_denemede_secilir(self):
        cagri = []
        icerik = {"baslik": GECERLI, "basliklar": [{"metin": GECERLI}], "uygun": True}
        yeni, secim = kapilar.baslik_sec(icerik, lambda: cagri.append(1) or {}, metin=GECERLI, maxlen=95)
        self.assertEqual(secim, GECERLI)
        self.assertEqual(cagri, [])   # yeniden üretim gerekmedi

    def test_gecersiz_baslik_bir_kez_yeniden_uretilir(self):
        cagri = []
        gecersiz = {"baslik": "Bakın ne oldu!!", "basliklar": [{"metin": "Bakın ne oldu!!"}], "uygun": True}

        def yeniden():
            cagri.append(1)
            return {"baslik": GECERLI, "basliklar": [{"metin": GECERLI}], "uygun": True}

        icerik, secim = kapilar.baslik_sec(gecersiz, yeniden, metin=GECERLI, maxlen=95)
        self.assertEqual(len(cagri), 1)
        self.assertEqual(secim, GECERLI)
        self.assertEqual(icerik["baslik"], GECERLI)

    def test_yeniden_uretim_de_gecmezse_none(self):
        gecersiz = {"baslik": "Bakın ne oldu!!", "basliklar": [{"metin": "Bakın ne oldu!!"}], "uygun": True}
        icerik, secim = kapilar.baslik_sec(gecersiz, lambda: {"baslik": "Bakın ne oldu!!", "uygun": True},
                                           metin="", maxlen=95)
        self.assertIsNone(secim)

    def test_uygun_olmayan_yeniden_uretim_kabul_edilmez(self):
        gecersiz = {"baslik": "Bakın ne oldu!!", "basliklar": [], "uygun": True}
        _, secim = kapilar.baslik_sec(gecersiz, lambda: {"baslik": GECERLI, "uygun": False}, metin="", maxlen=95)
        self.assertIsNone(secim)


if __name__ == "__main__":
    unittest.main()
