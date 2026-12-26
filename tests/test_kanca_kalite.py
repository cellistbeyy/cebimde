"""Görev 5: başlık ve Türkçe kalite kapısı (kanca.sorun / en_iyi_gecerli)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import kanca  # noqa: E402


class YanilticiVeAbarti(unittest.TestCase):
    def test_tik_tuzagi_reddedilir(self):
        for b in ("Şok eden görüntüler: Antalya'da deprem", "Bakın ne oldu: Kemer'de yangın",
                  "Herkes bunu konuşuyor: Alanya'da olay"):
            with self.subTest(b=b):
                self.assertIsNotNone(kanca.sorun(b))

    def test_abarti_reddedilir(self):
        self.assertIn("abartılı", kanca.sorun("Felaket kapıda: Alanya'da yangın çıktı"))


class Uzunluk(unittest.TestCase):
    def test_cok_uzun_kesilmeden_reddedilir(self):
        b = "Kepez'de su kesintisi yarın sabah saat dokuzdan öğlene kadar sürecek ve birçok mahalleyi etkileyecek"
        self.assertGreater(len(b), 80)
        self.assertIn("çok uzun", kanca.sorun(b))

    def test_sinir_uzunluk_kabul(self):
        b = "Kepez'de 12 mahallede su kesintisi yarın sabah 09.00'da başlıyor"
        self.assertIsNone(kanca.sorun(b, maxlen=len(b)))          # tam sınırda kabul
        self.assertIn("çok uzun", kanca.sorun(b, maxlen=len(b) - 1))  # bir karakter fazla: red


class Kesik(unittest.TestCase):
    def test_bagla_ile_biten_reddedilir(self):
        self.assertIn("kesik", kanca.sorun("Kepez'de su kesintisi ve"))
        self.assertIn("kesik", kanca.sorun("Konyaaltı'nda yol kapandı ama"))

    def test_uc_nokta_ve_iki_nokta_reddedilir(self):
        self.assertIn("kesik", kanca.sorun("Antalya'da yangın..."))
        self.assertIn("kesik", kanca.sorun("Konyaaltı'nda yol kapandı:"))


class Yazim(unittest.TestCase):
    def test_yanlis_yazim_reddedilir(self):
        self.assertIn("yazım", kanca.sorun("Antalya'da yada yangın çıktı"))
        self.assertIn("yazım", kanca.sorun("Antalya'da bişey oldu"))

    def test_bosluk_ve_noktalama_hatasi(self):
        self.assertIn("boşluk", kanca.sorun("Kemer'de  yangın çıktı"))
        self.assertIn("boşluk", kanca.sorun("Kemer'de yangın çıktı ,"))
        self.assertIn("tekrarlı", kanca.sorun("Kemer'de yangın çıktı!!"))
        self.assertIn("virgül", kanca.sorun("Kemer'de yangın çıktı,hasar var"))


class TurkceKarakter(unittest.TestCase):
    def test_ascii_turkce_reddedilir(self):
        for b, beklenen in (("Antalya'da yagmur uyarisi verildi", "yagmur"),
                            ("Antalya'da sicak hava dalgasi", "sicak"),
                            ("Kemer'de yangin cikti", None),
                            ("Manavgat'ta guzel bir gun", "guzel")):
            with self.subTest(b=b):
                neden = kanca.sorun(b)
                if beklenen:
                    self.assertIn("Türkçe karakter", neden or "")

    def test_dogru_turkce_kabul(self):
        self.assertIsNone(kanca.sorun("Antalya'da yağmur uyarısı verildi"))


class Tekrar(unittest.TestCase):
    def test_ayni_kelime_tekrari_reddedilir(self):
        self.assertIn("tekrar", kanca.sorun("Kemer'de yangın yangın yangın kontrol altında"))


class KaynakRakami(unittest.TestCase):
    def test_kaynakta_olmayan_rakam_reddedilir(self):
        self.assertIn("kaynakta yok", kanca.sorun("Kemer'de 5 hektar yandı", kaynak_metin="Kemer'de yangın çıktı"))

    def test_kaynaktaki_rakam_kabul(self):
        self.assertIsNone(kanca.sorun("Kemer'de 5 hektar yandı", kaynak_metin="Kemer'de 5 hektar alan yandı"))

    def test_ondalik_virgul_kabul(self):
        self.assertIsNone(kanca.sorun("211 araca 10,8 milyon lira ceza", kaynak_metin="10,8 milyon lira ceza, 211 araç"))


class Anlamli(unittest.TestCase):
    def test_ozneasiz_baslik_reddedilir(self):
        self.assertIn("öznesiz", kanca.sorun("21 Aralık 2026'da açıldı"))


class Normal(unittest.TestCase):
    def test_normal_basliklar_kabul(self):
        for b in ("Manavgat'ta yangın: 3 hektar alan etkilendi", "Kepez'de 12 mahallede su yok",
                  "Konyaaltı sahilinde nadir görülen misafir"):
            with self.subTest(b=b):
                self.assertIsNone(kanca.sorun(b))


class EnIyiGecerli(unittest.TestCase):
    def test_gecersizler_elenir_gecerli_secilir(self):
        adaylar = [{"metin": "Şok eden görüntüler: Antalya'da deprem"},
                   {"metin": "Manavgat'ta yangın: 3 hektar alan etkilendi"}]
        self.assertEqual(kanca.en_iyi_gecerli(adaylar), "Manavgat'ta yangın: 3 hektar alan etkilendi")

    def test_hicbiri_gecmezse_none(self):
        self.assertIsNone(kanca.en_iyi_gecerli([{"metin": "Bakın ne oldu!!"}], yedek="Kemer'de yangın ve"))

    def test_yedek_kullanilir(self):
        self.assertEqual(kanca.en_iyi_gecerli([], yedek="Kepez'de su kesintisi yarın 09.00'da"),
                         "Kepez'de su kesintisi yarın 09.00'da")

    def test_puanlama_degismedi(self):
        self.assertEqual(kanca.puan("Kepez'de 12 mahallede su yok"), 75)


if __name__ == "__main__":
    unittest.main()
