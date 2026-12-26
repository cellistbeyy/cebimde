"""Görev 7: etkinlik tarih kontrolü. Gün bazlı; geçmiş etkinlik yayınlanmaz, belirsiz tarih incelemeye düşer."""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import etkinlik_tarih as et  # noqa: E402

BUGUN = date(2026, 12, 26)


class Tarih(unittest.TestCase):
    def test_bugun_uygun(self):
        self.assertEqual(et.kontrol_metin("26 Aralık 2026", BUGUN)[0], "uygun")

    def test_gelecek_uygun(self):
        self.assertEqual(et.kontrol_metin("27 Aralık 2026", BUGUN)[0], "uygun")

    def test_dun_gecmis(self):
        self.assertEqual(et.kontrol_metin("25 Aralık 2026", BUGUN)[0], "gecmis")

    def test_gecen_ay_gecmis(self):
        self.assertEqual(et.kontrol_metin("26 Kasım 2026", BUGUN)[0], "gecmis")

    def test_ayni_ayin_gecmis_gunu_gecmis(self):
        # Eski ay-bazlı kontrol bunu kaçırıyordu
        self.assertEqual(et.kontrol_metin("5 Aralık 2026", BUGUN)[0], "gecmis")

    def test_tarih_yok_belirsiz(self):
        self.assertEqual(et.kontrol_metin("", BUGUN)[0], "belirsiz")
        self.assertEqual(et.kontrol_metin("yakında", BUGUN)[0], "belirsiz")

    def test_gecersiz_tarih_belirsiz(self):
        self.assertEqual(et.kontrol_metin("31 Şubat 2026", BUGUN)[0], "belirsiz")

    def test_baslangic_bitis_devam_eden_uygun(self):
        self.assertEqual(et.kontrol_metin("24-26 Aralık 2026", BUGUN)[0], "uygun")

    def test_baslangic_bitis_bitmis_gecmis(self):
        self.assertEqual(et.kontrol_metin("20-25 Aralık 2026", BUGUN)[0], "gecmis")

    def test_iki_yila_yayilan_aralik(self):
        bas, son = et.metinden_aralik("25 Aralık - 2 Ocak 2027", BUGUN)
        self.assertEqual((bas, son), (date(2026, 12, 25), date(2027, 1, 2)))
        self.assertEqual(et.kontrol_metin("25 Aralık - 2 Ocak 2027", BUGUN)[0], "uygun")

    def test_yil_yazilmamis_gelecek_yil(self):
        self.assertEqual(et.metinden_aralik("15 Ocak", BUGUN)[0], date(2027, 1, 15))

    def test_yil_yazilmamis_bu_yil(self):
        self.assertEqual(et.metinden_aralik("27 Aralık", BUGUN)[0], date(2026, 12, 27))

    def test_sayisal_ve_iso_tarih(self):
        self.assertEqual(et.kontrol_metin("27.12.2026", BUGUN)[0], "uygun")
        self.assertEqual(et.kontrol_metin("2026-12-27", BUGUN)[0], "uygun")
        self.assertEqual(et.kontrol_metin("2026-12-20", BUGUN)[0], "gecmis")


class Saat(unittest.TestCase):
    def test_bugun_saati_gecmis(self):
        self.assertEqual(et.durum(BUGUN, BUGUN, BUGUN, saat="09:00", simdi_saat="10:00")[0], "gecmis")

    def test_bugun_saati_gelecek(self):
        self.assertEqual(et.durum(BUGUN, BUGUN, BUGUN, saat="23:00", simdi_saat="10:00")[0], "uygun")

    def test_saat_formati_belirsiz(self):
        self.assertEqual(et.durum(BUGUN, BUGUN, BUGUN, saat="akşam")[0], "belirsiz")

    def test_devam_eden_aralikta_saat_etkisiz(self):
        # Çok günlü etkinlikte bugünkü saat, etkinliğin bitmediği anlamına gelir
        self.assertEqual(et.durum(date(2026, 12, 24), date(2026, 12, 28), BUGUN, saat="09:00", simdi_saat="10:00")[0],
                         "uygun")


class Mekan(unittest.TestCase):
    def test_antalya_metinde(self):
        self.assertTrue(et.antalya_bagi("Antalya'da konser", ""))

    def test_ilce_mekanda(self):
        self.assertTrue(et.antalya_bagi("Konser", "Konyaaltı Sahili"))

    def test_antalya_disi_reddedilir(self):
        self.assertFalse(et.antalya_bagi("İstanbul'da konser", "Zorlu PSM"))

    def test_mekan_yok_metin_var(self):
        self.assertTrue(et.antalya_bagi("Manavgat'ta festival", ""))


class BotModulleri(unittest.TestCase):
    def test_magazin_ve_haftalik_yuklenir(self):
        import haftalik  # noqa: F401
        import magazin  # noqa: F401
        self.assertFalse(hasattr(magazin, "etkinlik_gecmis"))


if __name__ == "__main__":
    unittest.main()
