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
sys.path.insert(0, str(Path(__file__).resolve().parent))


def mod():
    """motor/mod.txt: 'make' = Make ile otomatik paylaş, 'manuel' = paylaşım kutusuna düşür (elle paylaşılır)."""
    try:
        return (KOK / "motor" / "mod.txt").read_text(encoding="utf-8").strip().lower() or "make"
    except OSError:
        return "make"


def manuel_kaydet(veri, dosya):
    """Gönderiyi cikti/manuel/ klasörüne yazar; paylaşım kutusu sayfası buradan okur."""
    import subprocess
    from datetime import datetime
    from zoneinfo import ZoneInfo
    depo = os.environ.get("GITHUB_REPOSITORY", "cellistbeyy/cebimde")
    simdi = datetime.now(ZoneInfo("Europe/Istanbul"))
    tur = Path(dosya).stem.replace("son-", "")
    kayit = {"zaman": simdi.isoformat(timespec="seconds"), "tur": tur, "caption": veri.get("caption", "")}
    if veri.get("tur") == "reel":
        kayit["video"] = f"https://raw.githubusercontent.com/{depo}/main/{veri['dosya']}"
    else:
        kayit["gorsel"] = veri.get("photo_url")
        if veri.get("story_url") and veri.get("story_url") != veri.get("photo_url"):
            kayit["hikaye"] = veri["story_url"]
    klasor = KOK / "cikti" / "manuel"
    klasor.mkdir(parents=True, exist_ok=True)
    yol = klasor / f"{simdi:%Y%m%d-%H%M%S}-{tur}.json"
    yol.write_text(json.dumps(kayit, ensure_ascii=False, indent=1), encoding="utf-8")
    for komut in (["git", "add", str(yol)], ["git", "commit", "-m", f"Paylasim kutusu: {tur}"]):
        subprocess.run(komut, cwd=KOK, capture_output=True)
    for i in range(6):
        if subprocess.run(["git", "pull", "--rebase", "-q"], cwd=KOK, capture_output=True).returncode == 0 and \
                subprocess.run(["git", "push", "-q"], cwd=KOK, capture_output=True).returncode == 0:
            break
        subprocess.run(["git", "rebase", "--abort"], cwd=KOK, capture_output=True)
        time.sleep(5 * (i + 1))
    else:
        sys.exit("Paylaşım kutusuna yazılamadı (git push).")
    print("Paylaşım kutusuna eklendi:", yol.name)


def main(dosya="cikti/son-elektrik.json"):
    veri = json.loads((KOK / dosya).read_text(encoding="utf-8"))
    if not veri.get("paylas"):
        print("Paylaşılacak gönderi yok.")
        return
    if os.environ.get("PAYLAS") != "1":
        print("Deneme modu: gönderi hazır ama Instagram'a yollanmadı.")
        return
    if mod() == "manuel":
        manuel_kaydet(veri, dosya)
        if veri.get("gunluk"):
            import gunluk
            gunluk.isaretle(veri["gunluk"])
        return
    url, anahtar = os.environ.get("MAKE_WEBHOOK_URL"), os.environ.get("MAKE_API_KEY")
    if veri.get("tur") == "reel":
        if not url:
            print("Reels webhook'u (MAKE_REELS_WEBHOOK_URL) henüz eklenmemiş; video hazır ama gönderilmedi.")
            return
        depo = os.environ.get("GITHUB_REPOSITORY", "cellistbeyy/cebimde")
        sha = os.environ.get("COMMIT_SHA", "main")
        # jsDelivr videoyu doğru dosya türüyle (video/mp4) sunar; Instagram bunu ister
        veri["video_url"] = f"https://cdn.jsdelivr.net/gh/{depo}@{sha}/{veri['dosya']}"
        for _ in range(18):
            try:
                if requests.head(veri["video_url"], timeout=30).status_code == 200:
                    break
            except requests.RequestException:
                pass
            time.sleep(10)
        else:
            sys.exit(f"Video adresi açılmadı: {veri['video_url']}")
        basliklar = {"Content-Type": "application/json"}
        if anahtar:
            basliklar["x-make-apikey"] = anahtar
        r = requests.post(url, headers=basliklar, timeout=60, data=json.dumps(
            {"video_url": veri["video_url"], "caption": veri["caption"]}, ensure_ascii=False).encode("utf-8"))
        print("Make yanıtı:", r.status_code, r.text[:200])
        r.raise_for_status()
        if veri.get("gunluk"):
            import gunluk
            gunluk.isaretle(veri["gunluk"])
        return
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
    if veri.get("gunluk"):
        import gunluk
        gunluk.isaretle(veri["gunluk"])


if __name__ == "__main__":
    main(*sys.argv[1:])
