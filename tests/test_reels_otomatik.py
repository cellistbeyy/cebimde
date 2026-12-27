import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import reels  # noqa: E402
import reels_panel  # noqa: E402


class OtomatikReels(unittest.TestCase):
    """Otomatik akışın ses parçaları video çizicinin beklediği sırayla uyuşmalı; panel aynı haberleri almalı."""

    def test_otomatik_akis_ve_panel_listesi(self):
        haberler = [{"baslik": b, "kaynak": "AA", "link": f"l{i}"} for i, b in
                    enumerate(["Kepez'de yeni park açıldı", "Alanya'da fuar başladı", "Serik'te yol yenilendi"])]
        cagri = {}

        def uret(tarih, secilen, fotolar, ses, metinler, cikis, **kw):
            reels.reels_video.sahne_sureleri([s for _, s in ses], len(secilen))   # uyumsuzsa hata
            cagri.update(metinler=metinler, secilen=secilen)
            return 30.0

        with tempfile.TemporaryDirectory() as d:
            kok = Path(d)
            yamalar = [
                mock.patch.object(reels, "otomatik_acik", return_value=True),
                mock.patch.object(reels, "CIKTI", kok), mock.patch.object(reels.gunluk, "yapildi", return_value=False),
                mock.patch.object(reels, "topla", return_value=haberler),
                mock.patch.object(reels.gecmis, "tekrar_bul", return_value=None),
                mock.patch.object(reels.gecmis, "rezerve", return_value={"id": "r"}),
                mock.patch.object(reels.gecmis, "kalp_kontrol"),
                mock.patch.object(reels, "sec", return_value=[0, 1, 2]),
                mock.patch.object(reels, "metni_al", return_value=("https://aa.com.tr/x", "m" * 400)),
                mock.patch.object(reels, "yaz", side_effect=lambda h, m: {"uygun": True, "baslik": h["baslik"],
                                                                         "seslendirme": "Deneme cümlesi."}),
                mock.patch.object(reels, "foto_bul", return_value=None),
                mock.patch.object(reels, "seslendir", side_effect=lambda m: [("x.wav", 2.0)] * len(m)),
                mock.patch.object(reels.reels_video, "uret", side_effect=uret),
            ]
            for y in yamalar:
                y.start()
            try:
                reels.main()
            finally:
                mock.patch.stopall()
            self.assertEqual(len(cagri["metinler"]), 6)
            son = json.loads((kok / "son-reels.json").read_text(encoding="utf-8"))
            self.assertTrue(son["paylas"])
            simdi = datetime.now(reels_panel.TR)
            with mock.patch.object(reels_panel, "CIKTI", kok), mock.patch.object(reels_panel, "MANUEL", kok / "manuel"):
                self.assertTrue(reels_panel.otomatikten(simdi))
                liste = json.loads((reels_panel.klasor(simdi) / "haberler.json").read_text(encoding="utf-8"))
                self.assertEqual([h["baslik"] for h in liste["haberler"]], [h["baslik"] for h in cagri["secilen"]])
                (reels_panel.klasor(simdi) / "haber-0.jpg").write_bytes(b"x")
                self.assertFalse(reels_panel.otomatikten(simdi))   # yükleme başladıysa liste değişmez

    def test_anahtar_kapaliyken_haber_toplanmaz(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            anahtar = Path(d) / "haber-0.jpg"
            with mock.patch.object(reels, "ANAHTAR", anahtar), mock.patch.object(reels, "CIKTI", Path(d)), \
                    mock.patch.object(reels, "topla") as topla:
                self.assertFalse(reels.otomatik_acik())   # dosya yok = kapalı
                Image.new("RGB", (8, 16)).save(anahtar)
                reels.main()
                topla.assert_not_called()
                self.assertFalse(json.loads((Path(d) / "son-reels.json").read_text())["paylas"])
                Image.new("RGB", (16, 8)).save(anahtar)
                self.assertTrue(reels.otomatik_acik())


if __name__ == "__main__":
    unittest.main()
