"""Test yardımcısı: bir git kopyasında gecmis.rezerve çağırıp OK/NONE yazar."""
import sys
from pathlib import Path

kok = Path(sys.argv[1])
baslik = sys.argv[2]
sys.path.insert(0, str(kok / "motor"))
import gecmis  # noqa: E402

gecmis.DURUM = kok / "durum"
gecmis.KAYIT_KLASOR = kok / "durum" / "kayitlar"
sonuc = gecmis.rezerve("haber", baslik, "Test Kaynak", link="", ek_basliklar=[baslik],
                       basliklar=[baslik], kok=kok)
print("OK" if sonuc else "NONE")
