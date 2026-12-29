"""
Bugünkü planlı elektrik kesintilerini AEDAŞ'tan çeker, hikâye görsellerini
üretir. Çıktı: cikti/elektrik-YYYY-MM-DD-h*.jpg ve cikti/son-elektrik.json
"""
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aedas import kesintileri_getir  # noqa: E402
import hikaye_sablon  # noqa: E402
import gunluk  # noqa: E402

KOK = Path(__file__).resolve().parent.parent
CIKTI = KOK / "cikti"
DEPO = os.environ.get("GITHUB_REPOSITORY", "cellistbeyy/cebimde")
AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos",
         "Eylül", "Ekim", "Kasım", "Aralık"]
GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]


def main():
    simdi = datetime.now(ZoneInfo("Europe/Istanbul"))
    if gunluk.yapildi("elektrik"):
        (CIKTI / "son-elektrik.json").write_text(json.dumps({"paylas": False, "neden": "bugün zaten paylaşıldı"}), encoding="utf-8")
        print("Bugün zaten paylaşıldı, atlanıyor.")
        return
    tarih_yazi = f"{simdi.day} {AYLAR[simdi.month - 1]} {GUNLER[simdi.weekday()]}"
    kayitlar = kesintileri_getir()
    print(f"{len(kayitlar)} ilçede planlı kesinti bulundu")
    CIKTI.mkdir(exist_ok=True)
    ozet = {"tarih": simdi.strftime("%Y-%m-%d"), "kayit_sayisi": len(kayitlar), "kayitlar": kayitlar}
    if not kayitlar:
        (CIKTI / "son-elektrik.json").write_text(json.dumps({**ozet, "paylas": False}, ensure_ascii=False, indent=2), encoding="utf-8")
        print("Bugün Antalya'da planlı kesinti yok, gönderi üretilmedi.")
        return
    ozet.update(hikaye_sablon.teslim(hikaye_sablon.elektrik(tarih_yazi, kayitlar), CIKTI,
                                     f"elektrik-{simdi:%Y-%m-%d}", DEPO, "elektrik"))
    (CIKTI / "son-elektrik.json").write_text(json.dumps(ozet, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Hikâyeler hazır:", len(ozet["hikayeler"]))


if __name__ == "__main__":
    main()
