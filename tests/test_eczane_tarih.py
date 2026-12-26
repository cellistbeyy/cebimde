"""Görev 3: nöbetçi eczane tarih doğrulaması. Sabit HTML örnekleri (gerçek sayfa yapısı
bu oturumdan doğrulanamadı; sayfa yapısı değişirse tarih_bul ayarlanmalı)."""
import sys
import unittest
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import eczane  # noqa: E402

IST = ZoneInfo("Europe/Istanbul")
BUGUN = date(2026, 12, 26)


def sayfa(metin):
    return f"<html><body><h1>Nöbetçi Eczaneler</h1><p>{metin}</p></body></html>"


class TarihBul(unittest.TestCase):
    def test_uzun_tarih_okunur(self):
        self.assertEqual(eczane.tarih_bul(sayfa("26 Aralık 2026 Cumartesi nöbetçi eczaneler")), BUGUN)

    def test_sayisal_tarih_okunur(self):
        self.assertEqual(eczane.tarih_bul(sayfa("Nöbet listesi: 26.12.2026")), BUGUN)
        self.assertEqual(eczane.tarih_bul(sayfa("nöbet 26/12/2026")), BUGUN)
        self.assertEqual(eczane.tarih_bul(sayfa("nöbet 2026-12-26")), BUGUN)

    def test_buyuk_harf_ay_adi(self):
        self.assertEqual(eczane.tarih_bul(sayfa("NÖBET 26 ARALIK 2026")), BUGUN)
        self.assertEqual(eczane.tarih_bul(sayfa("nöbet 5 MAYIS 2026")), date(2026, 5, 5))

    def test_bos_ve_okunamayan_sayfa(self):
        self.assertIsNone(eczane.tarih_bul(""))
        self.assertIsNone(eczane.tarih_bul(None))
        self.assertIsNone(eczane.tarih_bul(sayfa("nöbetçi eczaneler listesi yükleniyor")))

    def test_gecersiz_tarih_okunmaz(self):
        self.assertIsNone(eczane.tarih_bul(sayfa("nöbet 31 Şubat 2026")))

    def test_nobet_yakini_olmayan_tarih_alinmaz(self):
        # 'nöbet' kelimesinden çok uzaktaki tarih nöbet tarihi sayılmaz
        self.assertIsNone(eczane.tarih_bul("<p>Sayfa güncellendi: 26.12.2026</p>" + " x" * 200 + " <p>nöbet</p>"))


class TarihDogrula(unittest.TestCase):
    def test_dogru_tarih_gecer(self):
        self.assertEqual(eczane.tarih_dogrula(BUGUN, BUGUN), (True, "tarih eşleşti"))

    def test_gecmis_tarih_reddedilir(self):
        ok, neden = eczane.tarih_dogrula(date(2026, 12, 25), BUGUN)
        self.assertFalse(ok)
        self.assertIn("eski", neden)

    def test_gelecek_tarih_reddedilir(self):
        ok, neden = eczane.tarih_dogrula(date(2026, 12, 27), BUGUN)
        self.assertFalse(ok)
        self.assertIn("ileride", neden)

    def test_okunamayan_tarih_reddedilir(self):
        ok, neden = eczane.tarih_dogrula(None, BUGUN)
        self.assertFalse(ok)
        self.assertIn("okunamadı", neden)

    def test_gece_yarisi_once_eski_liste_yayinlanmaz(self):
        # Saat 00:05 TR: bugün 27 Aralık; site hâlâ dünün (26) listesini gösteriyor
        bugun = datetime(2026, 12, 27, 0, 5, tzinfo=IST).date()
        ok, _ = eczane.tarih_dogrula(date(2026, 12, 26), bugun)
        self.assertFalse(ok)

    def test_gece_yarisi_sonrasi_guncel_liste_yayinlanir(self):
        bugun = datetime(2026, 12, 27, 0, 5, tzinfo=IST).date()
        ok, _ = eczane.tarih_dogrula(date(2026, 12, 27), bugun)
        self.assertTrue(ok)

    def test_utc_ile_turkiye_gunu_ayni_degil(self):
        # UTC 22:30 = TR 01:30 ertesi gün: karar Türkiye tarihine göre verilmeli
        turkiye_gunu = datetime(2026, 12, 26, 22, 30, tzinfo=ZoneInfo("UTC")).astimezone(IST).date()
        self.assertEqual(turkiye_gunu, date(2026, 12, 27))
        self.assertFalse(eczane.tarih_dogrula(BUGUN, turkiye_gunu)[0])


HTML_LISTE = """
<div class="ilcebas">Muratpaşa</div>
<div class="nesne row nobetciDiv"><a href="tel:02423310000">ÖRNEK ECZANE</a><a href="tel:02423310000">0242 331 00 00</a>
<a class="nadres" href="#">VARLIK MAH. KAZIM KARABEKİR CAD. NO:38/C MURATPAŞA / ANTALYA</a>
<a href="https://maps.google.com/maps?q=36.88,30.70">harita</a></div>
"""


class AyrismaKorunur(unittest.TestCase):
    def test_ad_telefon_adres_korunur(self):
        kayit = eczane.eczaneleri_getir(sayfa("26 Aralık 2026 nöbet") + HTML_LISTE)
        self.assertEqual(kayit[0]["ilce"], "Muratpaşa")
        e = kayit[0]["eczaneler"][0]
        self.assertIn("Örnek", e["ad"])
        self.assertEqual(e["tel"], "0242 331 00 00")
        self.assertIn("KAZIM KARABEKİR", e["adres"])
        self.assertTrue(e["harita"].startswith("https://maps.google.com"))


if __name__ == "__main__":
    unittest.main()
