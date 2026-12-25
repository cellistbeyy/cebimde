"""CI temizliği: CITEST kayıtlarını ve bu kayıtlara ait kalp ref'lerini siler, verilen ref'leri de siler.
Yalnızca CITEST işaretli kayıtlara dokunur; diğer kayıt ve ref'ler korunur."""
import argparse
import json
import os
import subprocess
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--ref", action="append", default=[])
a = ap.parse_args()
kok = Path.cwd()
kdir = kok / "durum" / "kayitlar"
kimlikler = set(a.ref)
if kdir.exists():
    for p in kdir.glob("*.json"):
        try:
            k = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if k.get("kaynak") == "CITEST":
            kimlikler.add(p.stem)
            p.unlink()
for kid in sorted(kimlikler):
    subprocess.run(["git", "push", "-q", "origin", f":refs/cebimde/kalp/{kid}"], check=False)
    print("ref silme denendi:", kid)
durum = subprocess.run(["git", "status", "--porcelain", "durum"], capture_output=True, text=True).stdout
if durum.strip():
    br = os.environ.get("GITHUB_REF_NAME", "fix/p0-yayin-gecmisi-ve-git-yazma")
    subprocess.run(["git", "add", "-A", "durum"], check=True)
    subprocess.run(["git", "-c", "user.name=cebimde-bot", "-c", "user.email=bot@cebimde.local", "commit", "-q",
                    "-m", "CI temizligi: CITEST kayitlari kaldirildi"], check=True)
    subprocess.run(["git", "pull", "-q", "--rebase", "origin", br], check=True)
    subprocess.run(["git", "push", "-q", "origin", f"HEAD:{br}"], check=True)
    print("temizlik commit'i gonderildi")
else:
    print("temizlenecek CITEST kaydi yok")
