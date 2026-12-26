"""Türkiye akışı (sahte veriyle): fotoğrafsız gönderi çıkmaz; fotoğraf aranırken olay sorgusu kullanılır;
yayın geçmişinde tekrar varsa üretilmez; başarılı üretimde kayıt önce 'reserved' yazılır (pending, Make'e gönderimde atanır)."""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import gecmis  # noqa: E402
import turkiye  # noqa: E402

SAAT = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)


def _yerel_rezerve(bicim, baslik, kaynak="", link="", ek_basliklar=(), basliklar=None, kok=None):
    """Test için: uzak depoya push etmeden aynı tekrar kontrolünü yapıp yerel rezervasyon yazar."""
    if gecmis.tekrar_bul(*(basliklar or [baslik]), link=link):
        return None
    return gecmis.kaydet(bicim, baslik, kaynak, link=link, ek_basliklar=ek_basliklar, durum="reserved")


class Sabit(datetime):
    @classmethod
    def now(cls, tz=None):
        return SAAT.astimezone(tz) if tz else SAAT


def haber(baslik, no):
    return {"id": f"h{no}", "baslik": baslik, "kaynak": f"Kaynak{no}", "link": f"https://ornek.com/{no}",
            "zaman": SAAT, "goruldu": False}


class TurkiyeAkisiTest(unittest.TestCase):
    BASLIK = "Antalya'da deprem: 4,1 büyüklüğünde sarsıntı"

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.durum = self.tmp / "durum"
        self.durum.mkdir()
        self.cikti = self.tmp / "cikti"
        self.cikti.mkdir()
        self.haberler = [haber(self.BASLIK, 1), haber("Antalya'da deprem sarsıntı 4,1 büyüklüğünde ikinci kaynak", 2)]
        self.p = [
            mock.patch.object(gecmis, "DURUM", self.durum),
            mock.patch.object(gecmis, "KAYIT_KLASOR", self.durum / "kayitlar"),
            mock.patch.object(gecmis, "rezerve", new=_yerel_rezerve),
            mock.patch.object(turkiye, "DURUM", self.durum),
            mock.patch.object(turkiye, "CIKTI", self.cikti),
            mock.patch.object(turkiye, "datetime", Sabit),
            mock.patch.object(turkiye, "topla", return_value=self.haberler),
            mock.patch.object(turkiye, "sec", return_value={"secim": 0, "puan": 9, "ayni_olay": [1]}),
            mock.patch.object(turkiye, "metni_al", return_value=("https://www.aa.com.tr/haber/1", "Antalya'da deprem: 4,1 büyüklüğünde sarsıntı meydana geldi. " * 8)),
            mock.patch.object(turkiye, "yaz", return_value={"uygun": True, "baslik": self.BASLIK, "ozet": "Özet"}),
            mock.patch.object(turkiye.hikaye, "olustur", return_value="https://raw/x-hikaye.jpg"),
            mock.patch.object(turkiye, "haber_karti_v2"),
            mock.patch.object(turkiye, "gorsel_kontrolcusu", return_value=lambda *a: True),
        ]
        self.mocks = {}
        for p in self.p:
            m = p.start()
            self.mocks[p.attribute] = m

    def tearDown(self):
        for p in self.p:
            p.stop()

    def sonuc(self):
        yol = self.cikti / "son-turkiye.json"
        return json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else None

    def test_fotografsiz_gonderi_cikmaz(self):
        with mock.patch.object(turkiye, "foto_bul", return_value=None):
            turkiye.main()
        self.assertFalse(self.sonuc()["paylas"])
        self.assertEqual(self.mocks["haber_karti_v2"].call_count, 0)
        # fotoğrafsız: kayıt en fazla failed olur, hiçbir engelleyici (reserved/pending/published) kalmaz
        for yol in (self.durum / "kayitlar").glob("*.json") if (self.durum / "kayitlar").exists() else []:
            self.assertEqual(json.loads(yol.read_text(encoding="utf-8"))["durum"], "failed")

    def test_foto_aramasi_olay_sorgusu_kullanir(self):
        with mock.patch.object(turkiye, "foto_bul", return_value={"id": "f1", "yol": str(self.tmp / "f.jpg"), "kredi": "Görsel: X"}) as fb:
            turkiye.main()
        sorgular = fb.call_args[0][0]
        self.assertNotIn("Turkey news", sorgular)
        self.assertTrue(any("earthquake" in q for q in sorgular), sorgular)
        self.assertEqual(self.mocks["haber_karti_v2"].call_count, 1)
        self.assertTrue(self.sonuc()["paylas"])

    def test_basarili_uretimde_kayit_pending_ve_gecmis_id_var(self):
        with mock.patch.object(turkiye, "foto_bul", return_value={"id": "f1", "yol": str(self.tmp / "f.jpg"), "kredi": "Görsel: X"}):
            turkiye.main()
        s = self.sonuc()
        self.assertIn("gecmis_id", s)
        kayit = json.loads((self.durum / "kayitlar" / f"{s['gecmis_id']}.json").read_text(encoding="utf-8"))
        self.assertEqual(kayit["durum"], "reserved")
        self.assertEqual(kayit["format"], "turkiye")

    def test_gecmiste_varsa_uretilmez(self):
        gecmis.kaydet("haber", "Antalya'da deprem: 4,1 büyüklüğünde sarsıntı", "Eski", link="https://eski/1")
        with mock.patch.object(turkiye, "foto_bul", return_value={"id": "f1", "yol": str(self.tmp / "f.jpg"), "kredi": "K"}):
            turkiye.main()
        self.assertEqual(self.mocks["haber_karti_v2"].call_count, 0)
        self.assertFalse(self.sonuc()["paylas"])


if __name__ == "__main__":
    unittest.main()
