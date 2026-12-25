"""CI devralma testi. 'rezerve' adımı rezervasyon yapıp süreci kapatır (kalp ref'i lease olarak kalır).
'devral' adımı YENİ bir süreçte ref'i devralır, kalp zincirinin ilerlediğini, ölçümleri ve durdurmayı doğrular."""
import json
import subprocess
import sys
import time
from pathlib import Path

kok = Path.cwd()
sys.path.insert(0, str(kok / "motor"))
import gecmis  # noqa: E402

gecmis.DURUM = kok / "durum"
gecmis.KAYIT_KLASOR = kok / "durum" / "kayitlar"
KIMLIK_DOSYASI = kok / "devral-id.txt"
BASLIK = "Gazipaşa'da devralma testi: 2 hektar alan etkilendi"


def ref_sha(kid):
    r = subprocess.run(["git", "ls-remote", "origin", f"refs/cebimde/kalp/{kid}"], capture_output=True, text=True)
    return r.stdout.split()[0] if r.stdout.strip() else None


if sys.argv[1] == "rezerve":
    sonuc = gecmis.rezerve("haber", BASLIK, "CITEST", link="", ek_basliklar=[BASLIK], basliklar=[BASLIK], kok=kok)
    if not sonuc:
        sys.exit("devralma testi rezervasyonu alınamadı")
    KIMLIK_DOSYASI.write_text(sonuc["id"], encoding="utf-8")
    print("lease ref var:", ref_sha(sonuc["id"]) is not None)
    sys.exit(0)

kid = KIMLIK_DOSYASI.read_text(encoding="utf-8").strip()
rapor = {"kimlik": kid}
once = ref_sha(kid)
rapor["once_ref_var"] = once is not None
t = time.time()
gecmis.kalp_devral(kid, kok=kok)
rapor["devral_sn"] = round(time.time() - t, 2)
yeni = ref_sha(kid)
rapor["zincir_ilerledi"] = bool(once and yeni and subprocess.run(
    ["git", "merge-base", "--is-ancestor", once, yeni]).returncode == 0)
olcum = []
for _ in range(3):
    t = time.time()
    gecmis._kalp_yaz(kid, kok)
    olcum.append(round(time.time() - t, 2))
rapor["kalp_atisi_sn"] = olcum
try:
    gecmis.kalp_devral("yok-kimlik-000000", kok=kok)
    rapor["olmayan_ref_devralinamadi"] = False
except RuntimeError:
    rapor["olmayan_ref_devralinamadi"] = True
gecmis.kalp_durdur(kid, kok=kok)
rapor["durdurma_sonrasi_ref_yok"] = ref_sha(kid) is None
rapor["ok"] = all([rapor["once_ref_var"], rapor["zincir_ilerledi"], rapor["olmayan_ref_devralinamadi"],
                   rapor["durdurma_sonrasi_ref_yok"]])
(kok / "sonuc").mkdir(exist_ok=True)
(kok / "sonuc" / "devral.json").write_text(json.dumps(rapor), encoding="utf-8")
print(json.dumps(rapor))
