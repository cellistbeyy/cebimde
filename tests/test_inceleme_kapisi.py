"""Görev 1: tekrar haber ve inceleme kapısı.
Kesin tekrar (ayni) engellenir; düşük güvenli eşleşme (inceleme) yayınlanmaz ve kayıt
'inceleme' durumuna alınır; farklı ilçe ve yeni haber yayınlanır. P0 rezervasyonu ve kalp
atışı simülasyonu (dayanıklılık testinin yardımcı sınıfı) değişmeden kullanılır."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import gecmis  # noqa: E402
from test_rezerve_dayaniklilik import Simule  # noqa: E402


class Inceleme(Simule):
    def rez_link(self, baslik, link=""):
        return gecmis.rezerve("haber", baslik, "Kaynak", link=link, ek_basliklar=[baslik],
                              basliklar=[baslik], kok=self.tmp)

    def durumlar(self):
        return [json.loads(p.read_text(encoding="utf-8"))["durum"] for p in self.klasor.glob("*.json")]

    def test_ayni_haber_yeniden_gelirse_engellenir(self):
        r1 = self.rez("Antalya'da deprem: 4,1 büyüklüğünde sarsıntı")
        gecmis.durum_guncelle(r1["id"], "published", instagram_id="1")
        self.assertIsNone(self.rez("Antalya'da deprem: 4,1 büyüklüğünde sarsıntı"))

    def test_baslik_degisse_ayni_link_engellenir(self):
        r1 = self.rez_link("Manavgat'ta yangın: 3 hektar alan etkilendi", link="https://x.test/a?utm=1")
        self.assertIsNotNone(r1)
        self.assertIsNone(self.rez_link("Manavgat yangını 3 hektar, mahalle tahliye edildi",
                                        link="https://x.test/a"))

    def test_ilcesiz_supheli_eslesme_yayinlanmaz_ve_incelemeye_alinir(self):
        self.assertIsNotNone(self.rez("Kemer'de orman yangını: 5 hektar alan etkilendi"))
        self.assertIsNone(self.rez("Orman yangını: 5 hektar alan etkilendi"))
        self.assertIn("inceleme", self.durumlar())

    def test_inceleme_kaydi_diger_haberleri_engellemez(self):
        self.assertIsNotNone(self.rez("Kemer'de orman yangını: 5 hektar alan etkilendi"))
        self.assertIsNone(self.rez("Orman yangını: 5 hektar alan etkilendi"))
        self.assertIsNotNone(self.rez("Konyaaltı'nda trafik kazası: 2 yaralı"))

    def test_farkli_ilcede_benzer_olay_yayinlanir(self):
        self.assertIsNotNone(self.rez("Kemer'de orman yangını: 5 hektar alan etkilendi"))
        self.assertIsNotNone(self.rez("Manavgat'ta orman yangını: 5 hektar alan etkilendi"))

    def test_yeni_normal_haber_yayinlanir(self):
        self.assertIsNotNone(self.rez("Alanya'da fuar açıldı, ziyaretçiler akın etti"))
        self.assertNotIn("inceleme", self.durumlar())


if __name__ == "__main__":
    unittest.main()
