import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import reels_panel as p  # noqa: E402

HABERLER = [{"baslik": f"Başlık {i}", "seslendirme": f"Metin {i}.", "kaynak": "AA", "ilce": "", "vurgu": {},
             "orijinal": f"Orijinal {i}", "temsili": False} for i in range(1, 4)]
AKSAM = datetime(2026, 12, 27, 19, 5, tzinfo=p.TR)


class Panel(unittest.TestCase):
    def setUp(self):
        gecici = tempfile.TemporaryDirectory()
        self.addCleanup(gecici.cleanup)
        kok = Path(gecici.name)
        for ad, deger in (("CIKTI", kok), ("MANUEL", kok / "manuel")):
            y = mock.patch.object(p, ad, deger)
            y.start()
            self.addCleanup(y.stop)
        self.klasor = p.klasor(AKSAM)

    def liste(self):
        p._yaz_json(self.klasor / "haberler.json", {"tarih": "20261227", "kanca": "Başlık 3", "haberler": HABERLER})

    def foto(self, adet=4, ton=10):
        from PIL import Image
        for i in range(adet):
            Image.new("RGB", (40, 60), (ton, i * 50, 0)).save(self.klasor / f"haber-{i}.jpg")

    def test_18den_once_liste_hazirlanmaz(self):
        with mock.patch.object(p, "haberleri_sec") as sec:
            self.assertFalse(p.hazirla(AKSAM.replace(hour=17)))
            sec.assert_not_called()

    def test_liste_bir_kez_hazirlanir_kanca_son_haber(self):
        with mock.patch.object(p, "haberleri_sec", return_value=HABERLER) as sec:
            self.assertTrue(p.hazirla(AKSAM))
            self.assertFalse(p.hazirla(AKSAM))
            self.assertEqual(sec.call_count, 1)
        self.assertEqual(json.loads((self.klasor / "haberler.json").read_text())["kanca"], "Başlık 3!")

    def test_eksik_fotografla_uretilmez(self):
        self.liste()
        self.foto(3)
        with mock.patch.object(p, "seslendir") as ses:
            self.assertFalse(p.uret(AKSAM))
            ses.assert_not_called()

    def test_uretim_kapak_ayri_tekrar_uretmez_degisince_uretir(self):
        self.liste()
        self.foto()
        with mock.patch.object(p, "seslendir", return_value=[]), mock.patch.object(p.reels_video, "uret") as uret:
            self.assertTrue(p.uret(AKSAM))
            self.assertFalse(p.uret(AKSAM))
            self.assertEqual(uret.call_count, 1)
            kw = uret.call_args.kwargs
            self.assertTrue(kw["kapak_foto"].endswith("haber-0.jpg"))
            self.assertEqual([Path(f[0]).name for f in uret.call_args.args[2]], ["haber-1.jpg", "haber-2.jpg", "haber-3.jpg"])
            self.foto(ton=200)
            self.assertTrue(p.uret(AKSAM.replace(minute=30)))
        kayitlar = sorted((p.MANUEL).glob("*-reels.json"))
        self.assertEqual(len(kayitlar), 2)
        self.assertNotIn("Temsili", json.loads(kayitlar[0].read_text())["caption"])

    def test_ses_alinamazsa_hata_yazilir(self):
        self.liste()
        self.foto()
        with mock.patch.object(p, "seslendir", side_effect=p.SesYok("kota")):
            p.uret(AKSAM)
        self.assertEqual(p._oku_json(self.klasor / "durum.json")["durum"], "hata")
        self.assertEqual(list(p.MANUEL.glob("*-reels.json")), [])


if __name__ == "__main__":
    unittest.main()
