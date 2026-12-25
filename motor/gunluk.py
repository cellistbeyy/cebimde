"""Günde bir kez paylaşılan gönderiler (elektrik, eczane, reels) için tekrar koruması.
Aynı gün ikinci kez tetiklenirse (yedek zamanlayıcı vs.) gönderi yeniden paylaşılmaz.
Elle zorlamak için ZORLA=1."""
import json
import os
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
    # Push doğrulanmazsa hata fırlatır: "paylaşıldı" kaydı yalnızca depoya gerçekten işlendiğinde kalıcıdır
    from gityaz import push_et
    push_et([str(YOL)], f"{ad} paylasildi {bugun()}")
