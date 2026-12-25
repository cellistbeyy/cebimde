"""Rezervasyon dayanıklılığı: kalp atışı (lease), süre dolumu, çökme, failed yeniden kullanımı,
çapraz format. Uzak depo yerine: push sırası simülasyonu ve sahte kalp atışları."""
import shutil
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import gecmis  # noqa: E402
import gityaz  # noqa: E402


class Simule(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.klasor = self.tmp / "kayitlar"
        self.klasor.mkdir(parents=True)
        self.sira = []            # push sırası (kazanan belirleme)
        self.kalpler = {}         # deneme -> son kalp zamanı (sahte uzak ref)
        self.kalp_hata = False    # True: kalp push'u başarısız

        def push(yollar, mesaj="", deneme=6, kok=None):
            for y in yollar:
                if y.name not in self.sira:
                    self.sira.append(y.name)
            return True

        def harita(kok=None, dal=None):
            return {ad: i for i, ad in enumerate(self.sira)}

        def kalp_yaz(deneme, kok):
            if self.kalp_hata:
                raise RuntimeError("ref push başarısız (sahte)")
            if deneme not in gecmis._sahip:
                raise PermissionError("sahip değil")
            self.kalpler[deneme] = gecmis._simdi()

        def kalp_son(deneme, kok=None):
            return self.kalpler.get(deneme)

        self.patches = [
            mock.patch.object(gecmis, "KAYIT_KLASOR", self.klasor),
            mock.patch.object(gecmis, "DURUM", self.tmp),
            mock.patch.object(gecmis, "KALP_ARALIK_SN", 10 ** 6),   # arka plan thread'i test sırasında vurmasın
            mock.patch.object(gecmis, "_kalp_yaz", side_effect=kalp_yaz),
            mock.patch.object(gecmis, "_kalp_son_zamani", side_effect=kalp_son),
            mock.patch.object(gityaz, "push_et", side_effect=push),
            mock.patch.object(gityaz, "sira_haritasi", side_effect=harita),
            mock.patch.object(gityaz, "_git", return_value=mock.Mock(returncode=0, stdout="", stderr="")),
        ]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self._temizle)

    def _temizle(self):
        for d in list(gecmis._kalp_thr):
            gecmis._kalp_thr[d][0].set()
        gecmis._kalp_thr.clear()
        gecmis._sahip.clear()
        gecmis._kalp_sha.clear()
        del gecmis._kalp_hata[:]

    def rez(self, baslik, bicim="haber"):
        return gecmis.rezerve(bicim, baslik, "Kaynak", link="", ek_basliklar=[baslik],
                              basliklar=[baslik], kok=self.tmp)

    def kayit(self, kimlik):
        return gecmis._oku(self.klasor / f"{kimlik}.json")

    def zaman_geriye(self, kimlik, dakika):
        k = self.kayit(kimlik)
        k["zaman"] = (gecmis._simdi() - timedelta(minutes=dakika)).isoformat(timespec="seconds")
        gecmis._yaz(self.klasor / f"{kimlik}.json", k)

    def kalp_geriye(self, kimlik, dakika):
        self.kalpler[kimlik] = gecmis._simdi() - timedelta(minutes=dakika)


class FailedVeSira(Simule):
    def test_failed_sonra_ayni_haber_yeniden_rezerve_edilebilir(self):
        r1 = self.rez("Antalya'da deprem: 4,1 büyüklüğünde sarsıntı")
        gecmis.durum_guncelle(r1["id"], "failed", not_="Make 4xx")
        r2 = self.rez("Antalya'da deprem: 4,1 büyüklüğünde sarsıntı")
        self.assertIsNotNone(r2)
        self.assertNotEqual(r1["id"], r2["id"])

    def test_eski_failed_yeni_denemenin_sirasini_etkilemez(self):
        r1 = self.rez("Antalya'da deprem: 4,1 büyüklüğünde sarsıntı")
        gecmis.durum_guncelle(r1["id"], "failed", not_="x")
        r2 = self.rez("Antalya'da deprem: 4,1 büyüklüğünde sarsıntı")
        self.assertIsNotNone(r2)
        # ilçesiz farklı kelime: engellenmez (inceleme); yalnızca eski failed kayıt yüzünden de değil
        self.assertIsNotNone(self.rez("Antalya'da deprem sarsıntı 4,1 büyüklüğünde ikinci kaynak"))


class Kiralama(Simule):
    def test_25_dakikayi_asan_canli_islemde_ikinci_bot_alamaz(self):
        r1 = self.rez("Manavgat'ta yangın: 3 hektar alan etkilendi")
        self.zaman_geriye(r1["id"], 60)          # işlem 60 dk önce başladı
        self.kalp_geriye(r1["id"], 4)            # ama kalp atışı 4 dk önce: hâlâ canlı
        self.assertIsNone(self.rez("Manavgat'ta yangın: 3 hektar alan etkilendi, mahalle tahliye"))

    def test_kalp_atmayan_islem_25_dakika_sonra_serbest_kalir(self):
        r1 = self.rez("Manavgat'ta yangın: 3 hektar alan etkilendi")
        self.zaman_geriye(r1["id"], 60)
        self.kalp_geriye(r1["id"], 26)           # son kalp 26 dk önce: süre doldu
        self.assertIsNotNone(self.rez("Manavgat'ta yangın: 3 hektar alan etkilendi, mahalle tahliye"))

    def test_bot_cokunce_rezervasyon_serbest_kalir(self):
        r1 = self.rez("Konyaaltı'nda trafik kazası: 2 yaralı")
        self.zaman_geriye(r1["id"], 30)          # oluşturma 30 dk önce
        self.kalp_geriye(r1["id"], 28)           # son kalp 28 dk önce, sonra çöktü
        self.assertIsNotNone(self.rez("Konyaaltı'nda trafik kazası: 2 yaralı, yol kapandı"))

    def test_ilk_kalp_basarisizsa_rezerve_alinmaz_ve_failed_olur(self):
        self.kalp_hata = True
        self.assertIsNone(self.rez("Kemer'de deniz kazası: 1 kurtarıldı"))
        self.assertEqual(self.kayit(next(p.stem for p in self.klasor.glob("*.json")))["durum"], "failed")

    def test_kalp_hatasi_yayini_durdurur(self):
        self.assertIsNotNone(self.rez("Serik'te su kesintisi: 6 saat"))
        gecmis._kalp_hata.append("deneme: RuntimeError")   # arka plan thread'inin bildirdiği hata
        with self.assertRaises(SystemExit):
            gecmis.kalp_kontrol()

    def test_normal_tamamlanmada_kalp_durur(self):
        r1 = self.rez("Döşemealtı'nda yangın: 2 hektar")
        gecmis.durum_guncelle(r1["id"], "pending", not_="Make")
        gecmis.kalp_durdur(r1["id"], kok=self.tmp)
        self.assertNotIn(r1["id"], gecmis._sahip)
        self.assertNotIn(r1["id"], gecmis._kalp_thr)
        gecmis.kalp_kontrol()   # hata yoksa sessiz geçer


class CaprazFormat(Simule):
    def test_haber_ve_reels_ayni_olayi_engeller(self):
        self.assertIsNotNone(self.rez("Alanya'da orman yangını: 5 hektar", bicim="haber"))
        self.assertIsNone(self.rez("Alanya'da orman yangını: 5 hektar", bicim="reel"))

    def test_turkiye_ve_haber_ayni_olayi_engeller(self):
        self.assertIsNotNone(self.rez("Serik'te elektrik kesintisi: 6 saat", bicim="turkiye"))
        self.assertIsNone(self.rez("Serik'te elektrik kesintisi: 6 saat", bicim="haber"))

    def test_farkli_olaylar_engellemez(self):
        self.assertIsNotNone(self.rez("Kemer'de trafik kazası: 1 ölü", bicim="haber"))
        self.assertIsNotNone(self.rez("Döşemealtı'nda yangın: 2 hektar", bicim="reel"))


if __name__ == "__main__":
    unittest.main()


class KalpDevral(unittest.TestCase):
    def test_ref_yoksa_devralinamaz_yayin_yapilmaz(self):
        from unittest import mock
        sahte = mock.Mock(returncode=1, stdout="")
        with mock.patch.object(gityaz, "fetch_kalp_refleri", return_value=True), \
             mock.patch.object(gityaz, "_git", return_value=sahte):
            with self.assertRaises(RuntimeError):
                gecmis.kalp_devral("yok-deneme")


class RefYasam(unittest.TestCase):
    def test_sahip_olunmayan_ref_silinmez(self):
        with mock.patch.object(gityaz, "_git") as g:
            gecmis.kalp_durdur("baskasinin-denemesi")
            g.assert_not_called()

    def test_failed_durum_sahip_olunan_kalbi_durdurur(self):
        with mock.patch.object(gecmis, "kalp_durdur") as d:
            gecmis._sahip.add("x-1")
            try:
                with mock.patch.object(gecmis, "KAYIT_KLASOR", Path(tempfile.mkdtemp())):
                    gecmis._yaz(gecmis.KAYIT_KLASOR / "x-1.json", {"id": "x-1", "durum": "reserved"})
                    gecmis.durum_guncelle("x-1", "failed", "test")
            finally:
                gecmis._sahip.discard("x-1")
            d.assert_called_once_with("x-1")

    def test_kalp_temizle_yalnizca_bayat_refleri_siler(self):
        from datetime import datetime, timedelta, timezone
        eski = int((datetime.now(timezone.utc) - timedelta(minutes=120)).timestamp())
        taze = int((datetime.now(timezone.utc) - timedelta(minutes=5)).timestamp())
        ls = mock.Mock(returncode=0, stdout="sha-eski\trefs/cebimde/kalp/a\nsha-taze\trefs/cebimde/kalp/b\n")

        def fake(kok, *args):
            if args[0] == "ls-remote":
                return ls
            if args[0] == "log":
                return mock.Mock(returncode=0, stdout=str(eski if args[-1] == "sha-eski" else taze))
            return mock.Mock(returncode=0, stdout="")
        with mock.patch.object(gityaz, "_git", side_effect=fake) as g:
            silinen = gecmis.kalp_temizle()
        self.assertEqual(silinen, ["refs/cebimde/kalp/a"])
        sil = [c.args for c in g.call_args_list if c.args[1:2] == ("push",)]
        self.assertEqual(len(sil), 1)
        self.assertIn(":refs/cebimde/kalp/a", sil[0])
