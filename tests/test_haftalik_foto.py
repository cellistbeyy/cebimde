"""Haftalık kart: gerçek fotoğraf arka planı ve fotoğraf zorunluluğu. Ağa çıkılmaz."""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import haftalik  # noqa: E402
import tasarim  # noqa: E402
from PIL import Image  # noqa: E402

KART = [{"gun": f"{d:02d}", "ay": "ARA", "gun_adi": "CUM", "ad": f"Etkinlik {d}", "yer": "Antalya", "tur": "Konser"}
        for d in range(27, 32)]


class ArkaPlanliKart(unittest.TestCase):
    def test_fotograf_arka_planli_kart_boyutu(self):
        d = Path(tempfile.mkdtemp())
        foto = d / "foto.jpg"
        Image.new("RGB", (1600, 900), (200, 120, 40)).save(foto)
        cikis = d / "kart.jpg"
        tasarim.haftalik_etkinlik_karti("27–31 ARALIK", KART, cikis, arka_plan=str(foto))
        with Image.open(cikis) as im:
            self.assertEqual(im.size, (tasarim.W, tasarim.H))

    def test_arka_plansiz_kart_hala_uretilir(self):
        d = Path(tempfile.mkdtemp())
        cikis = d / "kart.jpg"
        tasarim.haftalik_etkinlik_karti("27–31 ARALIK", KART, cikis)
        self.assertTrue(cikis.exists())


class FotografZorunlulugu(unittest.TestCase):
    def test_foto_yoksa_haftalik_paylasilmaz(self):
        d = Path(tempfile.mkdtemp())
        cikis = d / "son-haftalik.json"
        yarin = (datetime.now(haftalik.TR) + timedelta(days=1)).date().isoformat()
        etkinlikler = [{"tarih": yarin, "ad": f"Konser {i}", "yer": "Antalya Expo", "saat": "20:00",
                        "tur": "Konser", "kaynak": "biletino", "link": "https://biletino.com/tr/e-x/a"}
                       for i in range(6)]
        with mock.patch.object(haftalik, "CIKTI", d), \
             mock.patch.object(haftalik, "gunluk", mock.Mock(yapildi=lambda _: False)), \
             mock.patch.object(haftalik, "biletino", return_value=""), \
             mock.patch.object(haftalik, "haber_basliklari", return_value=[]), \
             mock.patch.object(haftalik, "cikar", return_value={"etkinlikler": etkinlikler}), \
             mock.patch.object(haftalik, "foto_bul", return_value=None), \
             mock.patch.object(haftalik, "haftalik_etkinlik_karti") as kart:
            haftalik.main()
        kart.assert_not_called()
        self.assertFalse(json.loads((d / "son-haftalik.json").read_text(encoding="utf-8")).get("paylas"))


if __name__ == "__main__":
    unittest.main()
