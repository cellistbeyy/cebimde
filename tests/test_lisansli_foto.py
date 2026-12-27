"""Gerçek görsel kaynakları: lisans filtresi, kurum manifestosu, Commons ayrıştırma, kaynak sırası.
Ağa çıkılmaz; yanıtlar ve indirme sabittir."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import foto  # noqa: E402


class LisansFiltresi(unittest.TestCase):
    def test_izinli_lisanslar(self):
        for l in ("CC BY-SA 4.0", "CC BY 2.0", "CC0", "Public domain"):
            self.assertTrue(foto.lisans_izinli(l), l)

    def test_nc_nd_ve_bilinmeyen_reddedilir(self):
        for l in ("CC BY-NC-SA 3.0", "CC BY-ND 4.0", "", "All rights reserved", None):
            self.assertFalse(foto.lisans_izinli(l), repr(l))


class KurumKaynagi(unittest.TestCase):
    def _manifesto(self, kayitlar):
        d = tempfile.mkdtemp()
        yol = Path(d) / "kurum.json"
        yol.write_text(json.dumps({"kayitlar": kayitlar}), encoding="utf-8")
        return yol

    def test_yalnizca_izinli_ve_etiketi_tutan_gorsel_doner(self):
        yol = self._manifesto([
            {"id": "k1", "url": "https://x/1.jpg", "etiketler": ["beach"], "izin": "Büyükşehir, yazılı 2026-12-01", "kredi": "Antalya BB"},
            {"id": "k2", "url": "https://x/2.jpg", "etiketler": ["beach"], "izin": ""},
            {"id": "k3", "url": "https://x/3.jpg", "etiketler": ["concert"], "izin": "org"},
        ])
        with mock.patch.object(foto, "KURUM_LISTE", yol):
            sonuc = list(foto._kurum("antalya beach sunset", set()))
        self.assertEqual([s["id"] for s in sonuc], ["k1"])
        self.assertEqual(sonuc[0]["kredi"], "Antalya BB")

    def test_manifesto_yoksa_bos(self):
        with mock.patch.object(foto, "KURUM_LISTE", Path("/yok/yok.json")):
            self.assertEqual(list(foto._kurum("beach", set())), [])


class CommonsAyristirma(unittest.TestCase):
    YANIT = {"query": {"pages": {
        "1": {"pageid": 1, "index": 1, "imageinfo": [{"mime": "image/jpeg", "width": 2000, "thumburl": "https://u/a.jpg",
              "descriptionurl": "https://c/a", "extmetadata": {"LicenseShortName": {"value": "CC BY-NC 2.0"},
              "Artist": {"value": "A"}}}]},
        "2": {"pageid": 2, "index": 2, "imageinfo": [{"mime": "image/jpeg", "width": 2000, "thumburl": "https://u/b.jpg",
              "descriptionurl": "https://c/b", "extmetadata": {"LicenseShortName": {"value": "CC BY-SA 4.0"},
              "Artist": {"value": "<a href='x'>Ayşe</a>"}}}]},
    }}}

    def test_yalnizca_izinli_lisans_ve_kredi(self):
        cevap = mock.Mock()
        cevap.json.return_value = self.YANIT
        with mock.patch.object(foto.requests, "get", return_value=cevap):
            sonuc = list(foto._commons("antalya beach", set()))
        self.assertEqual([s["id"] for s in sonuc], ["cm-2"])
        self.assertIn("Ayşe", sonuc[0]["kredi"])
        self.assertIn("CC BY-SA 4.0", sonuc[0]["kredi"])
        self.assertIn("https://c/b", sonuc[0]["kredi"])


class KaynakSirasi(unittest.TestCase):
    def test_kurum_once_stok_yok(self):
        cagrilan = []

        def sahte(ad):
            def f(sorgu, kullanilan):
                cagrilan.append(ad)
                return iter([{"id": ad, "url": "https://x", "kredi": ad}]) if ad == "_kurum" else iter([])
            f.__name__ = ad
            return f

        with mock.patch.object(foto, "_kurum", sahte("_kurum")), \
             mock.patch.object(foto, "_commons", sahte("_commons")), \
             mock.patch.object(foto, "_openverse", sahte("_openverse")), \
             mock.patch.object(foto, "_indir", return_value="/tmp/x.jpg"), \
             mock.patch.object(foto, "ahash", return_value=0):
            sonuc = foto.foto_bul(["beach"])
        self.assertEqual(sonuc["id"], "_kurum")
        self.assertEqual(cagrilan, ["_kurum"])   # kurum bulunca diğer kaynaklara gidilmez


if __name__ == "__main__":
    unittest.main()


class OpenverseHizSiniri(unittest.TestCase):
    def test_429_sonrasi_tekrar_denenir(self):
        ilk = mock.Mock(status_code=429)
        ikinci = mock.Mock(status_code=200)
        ikinci.json.return_value = {"results": []}
        with mock.patch.object(foto.requests, "get", side_effect=[ilk, ikinci]) as get, \
             mock.patch.object(foto.time, "sleep") as sleep:
            sonuc = list(foto._openverse("antalya", set()))
        self.assertEqual(sonuc, [])
        self.assertEqual(get.call_count, 2)
        sleep.assert_called_once()
