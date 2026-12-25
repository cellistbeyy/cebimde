"""Rezervasyon dayanıklılığı: failed yeniden kullanımı, kiralama (heartbeat), çökme, çapraz format.
Uzak depo yerine sıralama simüle edilir (push_et no-op, sira_haritasi = push sırası)."""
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
        self.sira = []   # push sırası: dosya adları

        def push(yollar, mesaj="", deneme=6, kok=None):
            for y in yollar:
                if y.name not in self.sira:
                    self.sira.append(y.name)
            return True

        def harita(kok=None, dal=None):
            return {ad: i for i, ad in enumerate(self.sira)}

        self.patches = [
            mock.patch.object(gecmis, "KAYIT_KLASOR", self.klasor),
            mock.patch.object(gecmis, "DURUM", self.tmp),
            mock.patch.object(gityaz, "push_et", side_effect=push),
            mock.patch.object(gityaz, "sira_haritasi", side_effect=harita),
        ]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)

    def rez(self, baslik, bicim="haber"):
        return gecmis.rezerve(bicim, baslik, "Kaynak", link="", ek_basliklar=[baslik], basliklar=[baslik], kok=self.tmp)

    def kayit(self, kimlik):
        return gecmis._oku(self.klasor / f"{kimlik}.json")

    def geriye(self, kimlik, dakika):
        """Kaydın zaman ve son_kalp alanlarını geriye alır (süre dolumu simülasyonu)."""
        k = self.kayit(kimlik)
        t = (gecmis._simdi() - timedelta(minutes=dakika)).isoformat(timespec="seconds")
        k["zaman"] = t
        k["son_kalp"] = t
        gecmis._yaz(self.klasor / f"{kimlik}.json", k)


class FailedYenidenKullanim(Simule):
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
        # aynı olayın başka yazımı: canlı ve daha erken r2 olduğu için kaybetmeli
        self.assertIsNone(self.rez("Antalya'da deprem sarsıntı 4,1 büyüklüğünde ikinci kaynak"))


class KiralamaVeCokme(Simule):
    def test_canli_islem_suresi_asinca_ikinci_bot_alamaz(self):
        r1 = self.rez("Manavgat'ta yangın: 3 hektar alan etkilendi")
        self.geriye(r1["id"], 60)           # oluşturma 60 dk önce
        gecmis.kalp_at(r1["id"], kok=self.tmp)   # kalp atışı: son_kalp = şimdi
        self.assertIsNone(self.rez("Manavgat'ta yangın: 3 hektar alan etkilendi, mahalle tahliye"))

    def test_kalp_atmayan_islem_25_dakika_sonra_serbest_kalir(self):
        r1 = self.rez("Manavgat'ta yangın: 3 hektar alan etkilendi")
        self.geriye(r1["id"], 26)           # bot çöktü: kalp atışı yok
        self.assertIsNotNone(self.rez("Manavgat'ta yangın: 3 hektar alan etkilendi, mahalle tahliye"))

    def test_kalp_atisi_bitmis_kayitta_etkisiz(self):
        r1 = self.rez("Konyaaltı'nda trafik kazası: 2 yaralı")
        gecmis.durum_guncelle(r1["id"], "pending", not_="Make")
        self.geriye(r1["id"], 500)
        self.assertFalse(gecmis.kalp_at(r1["id"], kok=self.tmp))   # pending kalp atmaz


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
