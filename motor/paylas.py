"""
Hazırlanan gönderiyi Make webhook'una yollar; Make de Instagram'da paylaşır.
Gizli değişkenler: MAKE_WEBHOOK_URL, MAKE_API_KEY (GitHub Secrets).
PAYLAS=1 değilse hiçbir şey göndermez (deneme modu).
"""
import json
import os
import sys
import time
from pathlib import Path
import requests

KOK = Path(__file__).resolve().parent.parent


def main(dosya="cikti/son-elektrik.json"):
    veri = json.loads((KOK / dosya).read_text(encoding="utf-8"))
    if not veri.get("paylas"):
        print("Paylaşılacak gönderi yok.")
        return
    if os.environ.get("PAYLAS") != "1":
        print("Deneme modu: gönderi hazır ama Instagram'a yollanmadı.")
        return
    url, anahtar = os.environ.get("MAKE_WEBHOOK_URL"), os.environ.get("MAKE_API_KEY")
    if not url:
        sys.exit("MAKE_WEBHOOK_URL tanımlı değil (GitHub Secrets).")

    # Görselin GitHub'da yayına girmesini bekle
    for adres in [veri["photo_url"]] + ([veri["story_url"]] if veri.get("story_url") else []):
        for _ in range(12):
            r = requests.head(adres, timeout=20)
            if r.status_code == 200:
                break
            time.sleep(10)
        else:
            sys.exit(f"Görsel adresi açılmadı: {adres}")

    basliklar = {"Content-Type": "application/json"}
    if anahtar:
        basliklar["x-make-apikey"] = anahtar
    r = requests.post(url, headers=basliklar, timeout=60,
                      data=json.dumps({"photo_url": veri["photo_url"], "caption": veri["caption"],
                                 "story_url": veri.get("story_url") or veri["photo_url"]}, ensure_ascii=False).encode("utf-8"))
    print("Make yanıtı:", r.status_code, r.text[:200])
    r.raise_for_status()


if __name__ == "__main__":
    main(*sys.argv[1:])
