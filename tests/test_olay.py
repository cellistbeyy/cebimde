"""Olay eşleştirme testleri: Türkçe haber başlıkları, pozitif ve negatif çiftler."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import olay  # noqa: E402

# Aynı olay, farklı kelimelerle (yeniden yazılmış başlıklar)
AYNI_OLAY = [
    ("Antalya'da kırmızı bültenle aranan 3 kişi yakalandı", "Kırmızı bültenle aranan kişiler Antalya'da yakalandı"),
    ("Antalya'da otelde yangın çıktı", "Antalya'da otelde yangın"),
    ("Gazipaşa'da SİT alanında inşaat durduruldu", "Gazipaşa SİT alanındaki inşaat durduruldu"),
    ("Alanya'da kazada 2 kişi yaralandı", "Alanya'da kaza: 2 kişi yaralandı"),
    ("Antalya'da 19 ilçeye sarı kodlu uyarı verildi", "Antalya'da 19 ilçe için sarı kodlu yağış uyarısı"),
    ("Konyaaltı sahilinde kaza yaralı", "Konyaaltı sahilinde kaza: yaralı var"),
    ("Kepez'de yangın söndürüldü", "Kepez'deki yangın söndürüldü"),
    ("Muratpaşa'da sahil yolunda trafik kazası", "Muratpaşa sahil yolunda trafik kazası oldu"),
    ("Manavgat'ta orman yangını kontrol altına alındı", "Manavgat'taki orman yangını kontrol altına alındı"),
]

# Farklı olaylar; kelime örtüşmesi olsa bile çelişen tür, ilçe, sayı veya tarih var
FARKLI_OLAY = [
    ("Antalya'da trafik kazası: 2 yaralı", "Antalya'da kırmızı bülten yakalama"),
    ("Konyaaltı'nda kaza yaralı", "Konyaaltı'nda kaza ölü"),
    ("Kumluca açıklarında 2,1 büyüklüğünde deprem", "Finike açıklarında 2 büyüklüğünde deprem"),
    ("Alanya'da 2 kişi yaralandı", "Alanya'da 5 kişi yaralandı"),
    ("Kepez'de yangın çıktı", "Muratpaşa'da yangın çıktı"),
    ("Antalya'da 3 kişi yakalandı", "Antalya'da 3 kişi kazada yaralandı"),
    ("Antalya'da yeni otel açıldı", "Antalya'da yeni havalimanı açıldı"),
    ("Serik'te 24 Aralık'ta sel uyarısı", "Serik'te 25 Aralık'ta sel uyarısı"),
    ("Kemer'de elektrik kesintisi", "Kemer'de yangın"),
    ("Alanya'da deprem: 3,4 büyüklüğünde", "Alanya'da deprem: 4,1 büyüklüğünde"),
    ("Antalya'da sahilde gözaltı", "Antalya'da sahilde kaza"),
]


class OlayTest(unittest.TestCase):
    def test_ayni_olay_pozitif(self):
        # Eşleşen çiftler 'ayni' veya düşük güvenli 'inceleme' olabilir; çelişki ('farkli') olmamalı.
        for a, b in AYNI_OLAY:
            with self.subTest(a=a, b=b):
                self.assertNotEqual(olay.guven(a, b), "farkli", f"eşleşmeliydi: {a} | {b}")

    def test_ilcesiz_baslik_kesin_engellemez(self):
        # Bir tarafta ilçe yoksa kesin eşleşme olmaz: otomatik engellenmez (inceleme)
        self.assertEqual(olay.guven("Kemer'de orman yangını: 5 hektar", "Orman yangını: 5 hektar alan etkilendi"), "inceleme")
        self.assertFalse(olay.ayni_olay("Kemer'de orman yangını: 5 hektar", "Orman yangını: 5 hektar alan etkilendi"))

    def test_farkli_ilceler_hep_farkli(self):
        self.assertEqual(olay.guven("Kemer'de orman yangını: 5 hektar", "Manavgat'ta orman yangını: 5 hektar"), "farkli")
        self.assertEqual(olay.guven("Alanya'da trafik kazası: 2 yaralı", "Kemer'de trafik kazası: 2 yaralı"), "farkli")
        self.assertEqual(olay.guven("Kemer'de orman yangını: 5 hektar", "Orman yangını: 9 hektar"), "farkli")

    def test_kesin_eslesme_ayni(self):
        self.assertEqual(olay.guven("Kemer'de orman yangını: 5 hektar", "Kemer'deki orman yangını 5 hektar alan etkilendi"), "ayni")

    def test_farkli_olay_negatif(self):
        for a, b in FARKLI_OLAY:
            with self.subTest(a=a, b=b):
                self.assertFalse(olay.ayni_olay(a, b), f"eşleşmemeliydi: {a} | {b}")

    def test_ayni_kaynak_baglantisi_tek_basina_yeterli(self):
        self.assertTrue(olay.ayni_olay("Tamamen alakasız bir başlık", "Başka bir başlık",
                                       "https://x.com/a/1?utm=2", "http://www.x.com/a/1/"))

    def test_bos_ve_kisa_basliklar(self):
        self.assertFalse(olay.ayni_olay("", "Antalya'da yangın"))
        self.assertFalse(olay.ayni_olay("Ve bir", "Ve bir daha"))

    def test_ilce_ve_tur_cikarimi(self):
        self.assertEqual(olay.ilceler("Gazipaşa'da SİT alanı"), {"gazipaşa"})
        self.assertEqual(olay.olay_turleri("Kırmızı bülten yakalandı"), {"gozalti"})
        self.assertEqual(olay.sayilar("2,1 büyüklüğünde 2023 yılında 5 kişi"), {"2.1", "5"})

    def test_sorgu_ilce_ve_tur_icerir(self):
        s = olay.sorgu("Kepez'de yangın: 2 yaralı")
        self.assertIn("Kepez Antalya fire", s)
        self.assertNotIn("Turkey news", s)


if __name__ == "__main__":
    unittest.main()


class OlayIkinciSenaryolar(unittest.TestCase):
    def test_farkli_tarih_ayni_ilce_farkli_olay(self):
        self.assertEqual(olay.guven("Kemer'de orman yangını 5 Ocak", "Kemer'de orman yangını 6 Ocak"), "farkli")

    def test_farkli_ilce_ayni_metin_farkli_olay(self):
        self.assertEqual(olay.guven("Manavgat'ta yangın: 3 hektar alan etkilendi",
                                    "Serik'te yangın: 3 hektar alan etkilendi"), "farkli")

    def test_ayni_olay_farkli_baslik_ayni_link_ayni(self):
        self.assertEqual(olay.guven("Kemer'de orman yangını 5 hektar", "Kemer orman yangınında 5 hektar alan yandı",
                                    "https://kaynak.com/haber/77", "https://kaynak.com/haber/77/"), "ayni")

    def test_ayni_olay_farkli_kaynak_ilce_tarih_ayni(self):
        self.assertEqual(olay.guven("Kemer'de orman yangını: 5 hektar alan etkilendi",
                                    "Kemer'de orman yangını 5 hektar alanı etkiledi"), "ayni")

    def test_ilcesiz_farkli_kelime_engellenmez(self):
        self.assertEqual(olay.guven("Antalya'da deprem: 4,1 büyüklüğünde sarsıntı",
                                    "Antalya'da deprem sarsıntı 4,1 büyüklüğünde ikinci kaynak"), "inceleme")
