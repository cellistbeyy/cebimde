"""CI yarışı: bir rezervasyon denemesi yapar, sonucu sonuc/<cift>-<uye>.json dosyasına yazar."""
import json
import sys
from pathlib import Path

kok = Path(sys.argv[1])
cift, uye, beklenen, bicim, baslik = sys.argv[2:7]
sys.path.insert(0, str(kok / "motor"))
import gecmis  # noqa: E402

gecmis.DURUM = kok / "durum"
gecmis.KAYIT_KLASOR = kok / "durum" / "kayitlar"
sonuc = gecmis.rezerve(bicim, baslik, "CITEST", link="", ek_basliklar=[baslik], basliklar=[baslik], kok=kok)
if sonuc:
    gecmis.kalp_durdur(sonuc["id"], kok=kok)   # test bitti: kendi lease ref'ini bırakma
cikti = kok / "sonuc"
cikti.mkdir(exist_ok=True)
kayit = {"cift": cift, "uye": uye, "beklenen": beklenen, "bicim": bicim, "baslik": baslik,
         "sonuc": "OK" if sonuc else "NONE", "kimlik": sonuc["id"] if sonuc else None}
(cikti / f"{cift}-{uye}.json").write_text(json.dumps(kayit, ensure_ascii=False), encoding="utf-8")
print(kayit["sonuc"], cift, uye)
