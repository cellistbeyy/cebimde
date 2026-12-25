"""P0 testleri: ortak yayın geçmişi (tekrar engeli) ve doğrulamalı git yazma.

Çalıştırma: python -m unittest discover -s tests -v
"""
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import gecmis  # noqa: E402
import gityaz  # noqa: E402


def _simdi_iso(saat_once=0):
    return (datetime.now(timezone.utc) - timedelta(hours=saat_once)).isoformat(timespec="seconds")


class GecmisTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.durum = self.tmp / "durum"
        self.durum.mkdir()
        self.p = [
            mock.patch.object(gecmis, "DURUM", self.durum),
            mock.patch.object(gecmis, "YOL", self.durum / "yayin_gecmisi.json"),
        ]
        for p in self.p:
            p.start()

    def tearDown(self):
        for p in self.p:
            p.stop()

    def test_reel_sonrasi_haber_ayni_olay_engellenir(self):
        """Dün Reels'te yayınlanan haber, başka başlıkla normal gönderi olarak gelirse engellenmeli."""
        gecmis.kaydet("reel", "Antalya'da kırmızı bültenle aranan 3 kişi yakalandı", "AA", ["orijinal A"])
        kayit = gecmis.tekrar_bul("Kırmızı bültenle aranan kişiler Antalya'da yakalandı")
        self.assertIsNotNone(kayit)
        self.assertEqual(kayit["format"], "reel")

    def test_haber_sonrasi_turkiye_ayni_olay_engellenir(self):
        gecmis.kaydet("haber", "Antalya'da otelde yangın çıktı", "DHA")
        self.assertIsNotNone(gecmis.tekrar_bul("Antalya'da otelde yangın"))

    def test_farkli_olay_engellenmez(self):
        gecmis.kaydet("haber", "Antalya'da trafik kazası: 2 yaralı", "DHA")
        self.assertIsNone(gecmis.tekrar_bul("Antalya'da kırmızı bülten yakalama"))

    def test_zaman_penceresi_disinda_kalan_engellenmez(self):
        (self.durum / "yayin_gecmisi.json").write_text(json.dumps({"kayitlar": [{
            "id": "x", "format": "haber", "zaman": _simdi_iso(saat_once=80),
            "baslik": "Gazipaşa'da SİT alanında inşaat durduruldu", "orijinal": "", "kaynak": ""}]}), encoding="utf-8")
        self.assertIsNone(gecmis.tekrar_bul("Gazipaşa SİT alanındaki inşaat durduruldu"))
        self.assertIsNotNone(gecmis.tekrar_bul("Gazipaşa SİT alanındaki inşaat durduruldu", saat=100))

    def test_eski_haber_json_kayitlari_da_kontroldedir(self):
        """Ledger'a geçmeden önce yayınlanmış haberler (durum/haber.json) da engel oluşturmalı."""
        (self.durum / "haber.json").write_text(json.dumps({"paylasilan": [{
            "zaman": _simdi_iso(saat_once=2), "baslik": "Konyaaltı'nda sahil düzenlemesi tamamlandı",
            "orijinal": "Konyaaltı sahil düzenlemesi bitti", "kaynak": "X"}]}), encoding="utf-8")
        self.assertIsNotNone(gecmis.tekrar_bul("Konyaaltı sahil düzenlemesi tamamlandı"))

    def test_kaydet_idempotent(self):
        gecmis.kaydet("haber", "Aynı başlık burada", "K")
        gecmis.kaydet("haber", "Aynı başlık burada", "K")
        veri = json.loads((self.durum / "yayin_gecmisi.json").read_text(encoding="utf-8"))
        self.assertEqual(len(veri["kayitlar"]), 1)

    def test_bos_veya_kisa_baslik(self):
        self.assertIsNone(gecmis.tekrar_bul(""))
        self.assertIsNone(gecmis.tekrar_bul("Ve bir"))


class GityazTest(unittest.TestCase):
    def _git(self, cwd, *args):
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout

    def setUp(self):
        base = Path(tempfile.mkdtemp())
        self.remote = base / "remote.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.remote)], check=True)
        self.kok = base / "calisma"
        subprocess.run(["git", "clone", "-q", str(self.remote), str(self.kok)], check=True, capture_output=True)
        self._git(self.kok, "config", "user.name", "test")
        self._git(self.kok, "config", "user.email", "test@example.com")
        (self.kok / "a.txt").write_text("ilk\n")
        self._git(self.kok, "add", "a.txt")
        self._git(self.kok, "commit", "-q", "-m", "ilk")
        self._git(self.kok, "push", "-q", "origin", "main")
        self.p = [mock.patch.object(gityaz, "KOK", self.kok), mock.patch.object(gityaz.time, "sleep")]
        for p in self.p:
            p.start()

    def tearDown(self):
        for p in self.p:
            p.stop()

    def _diger_klon_gonderir(self, dosya, icerik):
        """Başka bir bot (ör. haber) bizden önce depoya yazmış gibi davranır."""
        digeri = Path(tempfile.mkdtemp()) / "digeri"
        subprocess.run(["git", "clone", "-q", str(self.remote), str(digeri)], check=True, capture_output=True)
        self._git(digeri, "config", "user.name", "digeri")
        self._git(digeri, "config", "user.email", "d@example.com")
        (digeri / dosya).write_text(icerik)
        self._git(digeri, "add", dosya)
        self._git(digeri, "commit", "-q", "-m", "diger")
        self._git(digeri, "push", "-q", "origin", "main")

    def test_yerel_degisiklik_geride_kalmissa_rebase_ile_gonderilir(self):
        self._diger_klon_gonderir("b.txt", "diger\n")  # bizim klon geride
        (self.kok / "c.txt").write_text("yeni\n")
        self.assertTrue(gityaz.push_et([str(self.kok / "c.txt")], "test: c"))
        uzak = self._git(self.remote, "log", "--oneline", "main")
        self.assertIn("test: c", uzak)
        self.assertIn("diger", uzak)

    def test_ilk_denemede_push_reddedilirse_yeniden_denenir(self):
        """Pull ile push arasında başka yazar: ilk push reddedilir, ikinci denemede doğrulanır."""
        real = gityaz._git
        sayac = {"push": 0}

        def araya_giren(*args):
            if args[:1] == ("push",) and sayac["push"] == 0:
                sayac["push"] += 1
                self._diger_klon_gonderir("d.txt", "araya giren\n")
            return real(*args)

        (self.kok / "e.txt").write_text("e\n")
        with mock.patch.object(gityaz, "_git", side_effect=araya_giren):
            self.assertTrue(gityaz.push_et([str(self.kok / "e.txt")], "test: e"))
        self.assertIn("test: e", self._git(self.remote, "log", "--oneline", "main"))

    def test_sürekli_basarisizlik_hata_firlatir(self):
        """Uzak depo yoksa başarı sayılmamalı; RuntimeError fırlatmalı."""
        self._git(self.kok, "remote", "set-url", "origin", str(self.kok / "yok.git"))
        (self.kok / "f.txt").write_text("f\n")
        with self.assertRaises(RuntimeError):
            gityaz.push_et([str(self.kok / "f.txt")], "test: f", deneme=2)

    def test_git_kimligi_yoksa_bile_commit_atilir(self):
        """Runner'da kimlik tanımlı değilse commit düşmemeli (gerçek workflow hatası)."""
        self._git(self.kok, "config", "--unset", "user.name")
        self._git(self.kok, "config", "--unset", "user.email")
        (self.kok / "g.txt").write_text("g\n")
        self.assertTrue(gityaz.push_et([str(self.kok / "g.txt")], "test: g"))
        self.assertIn("test: g", self._git(self.remote, "log", "--oneline", "main"))

    def test_degisiklik_yoksa_hata_yok(self):
        self.assertTrue(gityaz.push_et([], "bos"))


if __name__ == "__main__":
    unittest.main()
