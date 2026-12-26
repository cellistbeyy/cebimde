"""Görev 4: ilçe doğrulaması. LLM'in ilçesi metinde/başlıkta yoksa iddia edilmez."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import konum  # noqa: E402


class IlceDogrula(unittest.TestCase):
    def test_metinde_belirtilen_ilce_gecer(self):
        self.assertEqual(konum.ilce_dogrula("Kemer", "Kemer'de orman yangını: 5 hektar"), (True, "Kemer metinde geçiyor"))

    def test_metinde_olmayan_ilce_reddedilir(self):
        ok, neden = konum.ilce_dogrula("Manavgat", "Konyaaltı'nda trafik kazası: 2 yaralı")
        self.assertFalse(ok)
        self.assertIn("geçmiyor", neden)

    def test_antalya_disi_ilce_reddedilir(self):
        ok, neden = konum.ilce_dogrula("Mersin", "Mersin'de deprem")
        self.assertFalse(ok)
        self.assertIn("Antalya ilçesi değil", neden)

    def test_belirsiz_konum_iddia_edilmez(self):
        self.assertEqual(konum.ilce_dogrula("", "Antalya'da fuar açıldı"), (True, "ilçe belirtilmedi"))
        self.assertEqual(konum.ilce_dogrula(None, "Antalya'da fuar açıldı"), (True, "ilçe belirtilmedi"))

    def test_mahalle_adi_ilce_yerine_gecmez(self):
        # Lara Muratpaşa'da bir mahalle; metinde yalnız mahalle varsa ilçe tahmin edilmez
        ok, _ = konum.ilce_dogrula("Muratpaşa", "Lara mahallesinde yangın çıktı")
        self.assertFalse(ok)

    def test_birden_fazla_ilce_metinde_secilen_gecer(self):
        metin = "Kemer ve Manavgat'ta orman yangını"
        self.assertTrue(konum.ilce_dogrula("Manavgat", metin)[0])
        self.assertTrue(konum.ilce_dogrula("Kemer", metin)[0])
        self.assertFalse(konum.ilce_dogrula("Serik", metin)[0])

    def test_buyuk_harf_ve_ek_varyantlari(self):
        self.assertTrue(konum.ilce_dogrula("kemer", "KEMER'DE yangın")[0])
        self.assertTrue(konum.ilce_dogrula("MANAVGAT", "Manavgat'ta yangın")[0])
        self.assertTrue(konum.ilce_dogrula("Döşemealtı", "DÖŞEMEALTI'nda yangın")[0])

    def test_benzer_ad_eslesmez(self):
        # 'Kemerburgaz' Kemer ilçesi değil
        self.assertFalse(konum.ilce_dogrula("Kemer", "Kemerburgaz'da trafik kazası")[0])

    def test_baslik_metni_de_kanit(self):
        self.assertTrue(konum.ilce_dogrula("Finike", "Yangın kontrol altına alındı. Finike'de bir ev hasar gördü")[0])


class Kanonik(unittest.TestCase):
    def test_kanonik_yazim(self):
        self.assertEqual(konum.kanonik("KONYAALTI"), "Konyaaltı")
        self.assertEqual(konum.kanonik(" serik "), "Serik")
        self.assertEqual(konum.kanonik("İbradı"), "İbradı")
        self.assertIsNone(konum.kanonik("Mersin"))
        self.assertIsNone(konum.kanonik(""))
        self.assertIsNone(konum.kanonik(None))

    def test_liste_on_dokuz_ilce(self):
        self.assertEqual(len(konum.ILCELER), 19)


if __name__ == "__main__":
    unittest.main()
