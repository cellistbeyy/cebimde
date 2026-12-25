"""Kayıt defteri testleri: durumlar, pencere, idempotency, eski kayıtlar, Instagram doğrulaması."""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import gecmis  # noqa: E402
import instagram_dogrula  # noqa: E402


def _once(saat):
    return (datetime.now(timezone.utc) - timedelta(hours=saat)).isoformat(timespec="seconds")


class LedgerTest(unittest.TestCase):
    def setUp(self):
        self.durum = Path(tempfile.mkdtemp()) / "durum"
        self.durum.mkdir()
        self.p = [mock.patch.object(gecmis, "DURUM", self.durum),
                  mock.patch.object(gecmis, "KAYIT_KLASOR", self.durum / "kayitlar")]
        for p in self.p:
            p.start()

    def tearDown(self):
        for p in self.p:
            p.stop()

    def test_reel_sonrasi_haber_engellenir(self):
        gecmis.kaydet("reel", "Antalya'da kırmızı bültenle aranan 3 kişi yakalandı", "AA")
        k = gecmis.tekrar_bul("Kırmızı bültenle aranan kişiler Antalya'da yakalandı")
        self.assertIsNotNone(k)
        self.assertEqual(k["format"], "reel")

    def test_pending_engeller_failed_engellemez(self):
        k = gecmis.kaydet("haber", "Antalya'da otelde yangın çıktı")
        self.assertIsNotNone(gecmis.tekrar_bul("Antalya'da otelde yangın"))
        gecmis.durum_guncelle(k["id"], "failed", "Make 500")
        self.assertIsNone(gecmis.tekrar_bul("Antalya'da otelde yangın"))

    def test_published_engeller(self):
        k = gecmis.kaydet("haber", "Serik'te sel uyarısı verildi")
        gecmis.durum_guncelle(k["id"], "published", instagram_id="123")
        self.assertIsNotNone(gecmis.tekrar_bul("Serik'te sel uyarısı"))

    def test_idempotent_ayni_kimlik(self):
        a = gecmis.kaydet("haber", "Aynı başlık burada")
        b = gecmis.kaydet("haber", "Aynı başlık burada")
        self.assertEqual(a["id"], b["id"])
        self.assertEqual(len(list((self.durum / "kayitlar").glob("*.json"))), 1)

    def test_failed_kaydi_yeniden_kaydedilebilir(self):
        k = gecmis.kaydet("haber", "Yeniden denenecek başlık")
        gecmis.durum_guncelle(k["id"], "failed")
        k2 = gecmis.kaydet("haber", "Yeniden denenecek başlık")
        self.assertEqual(k2["durum"], "pending")

    def test_gecersiz_durum_reddedilir(self):
        k = gecmis.kaydet("haber", "Bir başlık burada")
        with self.assertRaises(ValueError):
            gecmis.durum_guncelle(k["id"], "yayinlandi")

    def test_pencere_disinda_engellemez(self):
        (self.durum / "kayitlar").mkdir(exist_ok=True)
        (self.durum / "kayitlar" / "x.json").write_text(json.dumps({
            "id": "x", "format": "haber", "zaman": _once(80), "baslik": "Gazipaşa'da SİT alanında inşaat durduruldu",
            "orijinal": "", "kaynak": "", "link": "", "durum": "pending"}), encoding="utf-8")
        self.assertIsNone(gecmis.tekrar_bul("Gazipaşa SİT alanındaki inşaat durduruldu"))
        self.assertIsNotNone(gecmis.tekrar_bul("Gazipaşa SİT alanındaki inşaat durduruldu", saat=100))

    def test_eski_haber_json_kayitlari_engeller(self):
        (self.durum / "haber.json").write_text(json.dumps({"paylasilan": [{
            "zaman": _once(2), "baslik": "Konyaaltı'nda sahil düzenlemesi tamamlandı",
            "orijinal": "Konyaaltı sahil düzenlemesi bitti", "kaynak": "X"}]}), encoding="utf-8")
        self.assertIsNotNone(gecmis.tekrar_bul("Konyaaltı sahil düzenlemesi tamamlandı"))

    def test_link_eslesmesi(self):
        gecmis.kaydet("haber", "Tamamen farklı bir başlık metni", link="https://ornek.com/haber/9")
        self.assertIsNotNone(gecmis.tekrar_bul("Bambaşka hiç ilgisiz yazı", link="https://ornek.com/haber/9/"))

    def test_haric_id(self):
        k = gecmis.kaydet("haber", "Kendi kaydını engellemesin yangın")
        self.assertIsNone(gecmis.tekrar_bul("Kendi kaydını engellemesin yangın", haric_id=k["id"]))


class InstagramDogrulaTest(unittest.TestCase):
    class Yanit:
        def __init__(self, kod, veri=None):
            self.status_code = kod
            self._veri = veri

        def json(self):
            if self._veri is None:
                raise ValueError
            return self._veri

    class Oturum:
        def __init__(self, yanit=None, hata=None):
            self.yanit, self.hata = yanit, hata

        def get(self, *a, **k):
            if self.hata:
                raise self.hata
            return self.yanit

    def test_token_yoksa_karar_yok(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            self.assertEqual(instagram_dogrula.dogrula("1", token=None)[0], None)

    def test_eslesen_medya_dogrulanir(self):
        s = self.Oturum(self.Yanit(200, {"id": "17895", "permalink": "https://instagram.com/p/x"}))
        self.assertIs(instagram_dogrula.dogrula("17895", token="t", oturum=s)[0], True)

    def test_bulunamadi_kesin_degil(self):
        s = self.Oturum(self.Yanit(404))
        self.assertIs(instagram_dogrula.dogrula("17895", token="t", oturum=s)[0], False)

    def test_gecici_hata_karar_vermez(self):
        s = self.Oturum(self.Yanit(500))
        self.assertIsNone(instagram_dogrula.dogrula("17895", token="t", oturum=s)[0])

    def test_token_izin_hatasi_bulunamadi_sayilmaz(self):
        # 400 + OAuthException (token/izin): medya bulunamadı DEĞİL, karar yok
        hata = {"error": {"type": "OAuthException", "code": 190, "message": "token gecersiz"}}
        s = self.Oturum(self.Yanit(400, hata))
        self.assertIsNone(instagram_dogrula.dogrula("17895", token="t", oturum=s)[0])

    def test_nesne_yok_hatasi_bulunamadi_sayilir(self):
        hata = {"error": {"type": "GraphMethodException", "code": 100, "error_subcode": 33,
                          "message": "nesne yok"}}
        s = self.Oturum(self.Yanit(400, hata))
        self.assertIs(instagram_dogrula.dogrula("17895", token="t", oturum=s)[0], False)

    def test_ag_hatasi_karar_vermez(self):
        import requests
        s = self.Oturum(hata=requests.ConnectionError("x"))
        self.assertIsNone(instagram_dogrula.dogrula("17895", token="t", oturum=s)[0])

    def test_pending_kayit_dogrulanmadan_published_olmaz(self):
        d = Path(tempfile.mkdtemp()) / "durum"
        with mock.patch.object(gecmis, "DURUM", d), mock.patch.object(gecmis, "KAYIT_KLASOR", d / "kayitlar"):
            k = gecmis.kaydet("haber", "Doğrulanmamış bir yangın haberi")
            gecmis.durum_guncelle(k["id"], "pending", instagram_id="555")
            sonuc, _ = instagram_dogrula.kaydi_dogrula(k["id"], token="t",
                                                      oturum=InstagramDogrulaTest.Oturum(InstagramDogrulaTest.Yanit(404)))
            self.assertFalse(sonuc)
            self.assertEqual(gecmis._oku(d / "kayitlar" / f"{k['id']}.json")["durum"], "pending")


if __name__ == "__main__":
    unittest.main()
