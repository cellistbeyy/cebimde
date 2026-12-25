"""Her sabah 'Günaydın Antalya' videosu: Pexels'ten (ücretsiz, ticari kullanıma açık) gün doğumu
görüntüsü bulur, sabah olduğunu Gemini ile doğrular, 9:16 kırpar, yazı ekler ve paylaşım kutusuna bırakır.
Kutu manuel paylaşılır; otomatik Instagram gönderimi yapılmaz."""
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paylas import manuel_kaydet, KOK  # noqa: E402

FONT = KOK / "fonts" / "Poppins-Bold.ttf"
DURUM = KOK / "durum" / "gunaydin.json"
SORGULAR = ["sunrise sea palm trees", "sunrise mediterranean sea", "sunrise beach palm"]


def bugun():
    return datetime.now(ZoneInfo("Europe/Istanbul")).date().isoformat()


def zaten_paylasildi():
    try:
        return json.loads(DURUM.read_text(encoding="utf-8")).get("tarih") == bugun()
    except Exception:
        return False


def pixabay_videolar():
    anahtar = os.environ.get("PIXABAY_KEY", "").strip()
    if not anahtar:
        return
    for sorgu in SORGULAR:
        r = requests.get("https://pixabay.com/api/videos/", timeout=20,
                         params={"key": anahtar, "q": sorgu, "safesearch": "true", "per_page": 15, "lang": "en"})
        r.raise_for_status()
        for v in r.json().get("hits", []):
            kalite = v.get("videos", {}).get("large") or v.get("videos", {}).get("medium") or {}
            if not kalite.get("url") or kalite.get("height", 0) < 720:
                continue
            yield {"id": f"pixabay-{v['id']}", "url": kalite["url"], "kredi": v.get("user", "Pixabay")}


def aday_videolar():
    anahtar = os.environ.get("PEXELS_KEY", "").strip()
    if not anahtar:
        print("PEXELS_KEY yok, Pixabay videoları denenecek")
        yield from pixabay_videolar()
        return
    for sorgu in SORGULAR:
        r = requests.get("https://api.pexels.com/videos/search", headers={"Authorization": anahtar},
                         params={"query": sorgu, "per_page": 15, "orientation": "portrait", "size": "large"},
                         timeout=20)
        r.raise_for_status()
        for v in r.json().get("videos", []):
            dosyalar = [f for f in v.get("video_files", []) if f.get("height", 0) >= 1280 and f.get("file_type") == "video/mp4"]
            if not dosyalar:
                continue
            en = min(dosyalar, key=lambda f: abs(f["height"] - 1920))
            yield {"id": f"pexels-{v['id']}", "url": en["link"], "kredi": v.get("user", {}).get("name", "Pexels")}


def kare_al(video, cikti):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "2", "-i", video, "-frames:v", "1", cikti], check=True)
    return cikti


def sabah_mi(kare):
    from gemini import json_uret
    istem = """Bu karede gün doğumu ya da sabah ışığı görünüyor mu? Gece, öğle ya da akşam ise hayır.
Ayrıca kadraj içinde okunabilir yazı, logo, marka ya da insan yüzü varsa hayır.
JSON: {"sabah": true/false, "neden": "kısa açıklama"}"""
    c = json_uret(istem, sicaklik=0.0, resim=kare)
    return bool(c.get("sabah")), c.get("neden", "")


def hazirla(url, cikti):
    indir = tempfile.mktemp(suffix=".mp4")
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        with open(indir, "wb") as f:
            for parca in r.iter_content(1 << 16):
                f.write(parca)
    metin = "Günaydın Antalya"
    filtre = (f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
              f"drawbox=x=0:y=1080:w=1080:h=300:color=black@0.35:t=fill,"
              f"drawtext=fontfile={FONT}:text='{metin}':fontcolor=white:fontsize=96:x=(w-text_w)/2:y=1190:"
              f"borderw=4:bordercolor=black@0.5")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", indir, "-t", "8", "-an",
                    "-vf", filtre, "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart", cikti], check=True)
    os.remove(indir)
    return cikti


def main():
    if zaten_paylasildi():
        print("Bugünkü günaydın videosu zaten hazırlandı.")
        return
    for aday in aday_videolar():
        tmp = tempfile.mktemp(suffix=".mp4")
        try:
            with requests.get(aday["url"], stream=True, timeout=60) as r:
                r.raise_for_status()
                with open(tmp, "wb") as f:
                    for parca in r.iter_content(1 << 16):
                        f.write(parca)
            kare = kare_al(tmp, tempfile.mktemp(suffix=".jpg"))
            uygun, neden = sabah_mi(kare)
            if not uygun:
                print(f"Sabah değil, atlandı ({aday['id']}): {neden}")
                continue
        except Exception as e:
            print("Aday hatası:", aday["id"], e)
            continue
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        cikti = KOK / "cikti" / f"son-gunaydin-{bugun().replace('-', '')}.mp4"
        cikti.parent.mkdir(parents=True, exist_ok=True)
        hazirla(aday["url"], str(cikti))
        kaynak = "Pexels" if aday["id"].startswith("pexels") else "Pixabay"
        caption = ("☀️ Günaydın Antalya!\n\nHer sabah Antalya'dan bir kare. Takip et, güne güzel başla.\n\n"
                   f"Video: {aday['kredi']} / {kaynak}\n\n#günaydın #antalya #antalyacebimde #gündoğumu")
        manuel_kaydet({"tur": "reel", "dosya": str(cikti.relative_to(KOK)), "caption": caption}, "cikti/son-gunaydin.mp4",
                 ek_yollar=[str(cikti)])  # video de depoya girmeli; yoksa kutudaki link kırık olur
        DURUM.parent.mkdir(parents=True, exist_ok=True)
        DURUM.write_text(json.dumps({"tarih": bugun(), "video": aday["id"]}), encoding="utf-8")
        print("Günaydın videosu kutuya bırakıldı:", aday["id"])
        return
    print("Uygun sabah videosu bulunamadı.")


if __name__ == "__main__":
    main()
