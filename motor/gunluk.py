"""Günde bir kez paylaşılan gönderiler (elektrik, eczane, reels) için tekrar koruması.
Aynı gün ikinci kez tetiklenirse (yedek zamanlayıcı vs.) gönderi yeniden paylaşılmaz.
Elle zorlamak için ZORLA=1."""
import json
import os
import subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

YOL = Path(__file__).resolve().parent.parent / "durum" / "gunluk.json"


def bugun():
    return datetime.now(ZoneInfo("Europe/Istanbul")).date().isoformat()


def _oku():
    return json.loads(YOL.read_text(encoding="utf-8")) if YOL.exists() else {}


def yapildi(ad):
    if os.environ.get("ZORLA") == "1":
        return False
    return _oku().get(ad) == bugun()


def isaretle(ad):
    d = _oku()
    d[ad] = bugun()
    YOL.parent.mkdir(exist_ok=True)
    YOL.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    kok = str(YOL.parent.parent)
    for komut in (["git", "add", str(YOL)], ["git", "commit", "-m", f"{ad} paylasildi {bugun()}"]):
        subprocess.run(komut, cwd=kok, capture_output=True)
    import time
    for i in range(5):   # aynı anda çalışan başka bot depoya yazdıysa tekrar dene
        if subprocess.run(["git", "pull", "--rebase", "-q"], cwd=kok, capture_output=True).returncode == 0 and \
                subprocess.run(["git", "push", "-q"], cwd=kok, capture_output=True).returncode == 0:
            break
        subprocess.run(["git", "rebase", "--abort"], cwd=kok, capture_output=True)
        time.sleep(5 * (i + 1))
