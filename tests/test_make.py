"""Make gönderim senaryoları: belirsiz yanıt çift paylaşım üretmemeli, hata durumları doğru işaretlenmeli."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import gecmis  # noqa: E402
import paylas  # noqa: E402


class Yanit:
    def __init__(self, kod, metin="OK", veri=None):
        self.status_code, self.text, self._veri = kod, metin, veri

    def json(self):
        if self._veri is None:
            raise ValueError
        return self._veri

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


class MakeTest(unittest.TestCase):
    def setUp(self):
        _kd = mock.patch.object(gecmis, "kalp_durdur")
        _kd.start()
        self.addCleanup(_kd.stop)
        _kdv = mock.patch.object(gecmis, "kalp_devral")  # gerçek heartbeat ref'i olmayan testte devralma atlanır
        _kdv.start()
        self.addCleanup(_kdv.stop)
        self.durum = Path(tempfile.mkdtemp()) / "durum"
        self.durum.mkdir()
        self.p = [mock.patch.object(gecmis, "DURUM", self.durum),
                  mock.patch.object(gecmis, "KAYIT_KLASOR", self.durum / "kayitlar")]
        for p in self.p:
            p.start()
        self.k = gecmis.kaydet("haber", "Antalya'da otelde yangın çıktı")["id"]

    def tearDown(self):
        for p in self.p:
            p.stop()

    def durum_of(self):
        return json.loads((self.durum / "kayitlar" / f"{self.k}.json").read_text(encoding="utf-8"))["durum"]

    def test_zaman_asimi_yeniden_gonderilmez(self):
        with mock.patch.object(paylas.requests, "post", side_effect=requests.Timeout("x")) as post:
            with self.assertRaises(SystemExit):
                paylas._make_gonder("https://make", {}, {"photo_url": "u"}, [self.k])
        self.assertEqual(post.call_count, 1)          # tek gönderim; tekrar yok
        self.assertEqual(self.durum_of(), "pending")  # belirsiz: engellemeye devam eder

    def test_http_4xx_kesin_red_failed_olur(self):
        with mock.patch.object(paylas.requests, "post", return_value=Yanit(400)):
            with self.assertRaises(requests.HTTPError):
                paylas._make_gonder("https://make", {}, {"photo_url": "u"}, [self.k])
        self.assertEqual(self.durum_of(), "failed")

    def test_http_5xx_belirsiz_pending_kalir_yeniden_gonderilmez(self):
        with mock.patch.object(paylas.requests, "post", return_value=Yanit(500)) as post:
            with self.assertRaises(SystemExit):
                paylas._make_gonder("https://make", {}, {"photo_url": "u"}, [self.k])
        self.assertEqual(post.call_count, 1)
        self.assertEqual(self.durum_of(), "pending")

    def test_basarili_yanit_pending_kalir_dogrulanmadan_published_olmaz(self):
        with mock.patch.object(paylas.requests, "post", return_value=Yanit(200, "Accepted")):
            paylas._make_gonder("https://make", {}, {"photo_url": "u"}, [self.k])
        self.assertEqual(self.durum_of(), "pending")

    def test_medya_kimligi_varsa_dogrulama_denenir(self):
        with mock.patch.object(paylas.requests, "post", return_value=Yanit(200, veri={"instagram_id": "42"})), \
             mock.patch("instagram_dogrula.kaydi_dogrula", return_value=(None, "token yok")) as dog:
            paylas._make_gonder("https://make", {}, {"photo_url": "u"}, [self.k])
        dog.assert_called_once_with(self.k)
        self.assertEqual(json.loads((self.durum / "kayitlar" / f"{self.k}.json").read_text())["instagram_id"], "42")

    def test_kimlik_listesi_bos_ise_sorun_yok(self):
        with mock.patch.object(paylas.requests, "post", return_value=Yanit(200, "Accepted")):
            paylas._make_gonder("https://make", {}, {"photo_url": "u"}, [])


if __name__ == "__main__":
    unittest.main()
