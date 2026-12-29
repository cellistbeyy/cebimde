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


def manuel_kaydet(veri, dosya, ek_yollar=()):
    """Gönderiyi cikti/manuel/ klasörüne yazar; paylaşım kutusu sayfası buradan okur."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    depo = os.environ.get("GITHUB_REPOSITORY", "cellistbeyy/cebimde")
    simdi = datetime.now(ZoneInfo("Europe/Istanbul"))
    tur = Path(dosya).stem.replace("son-", "")
    kayit = {"zaman": simdi.isoformat(timespec="seconds"), "tur": tur, "caption": veri.get("caption", "")}
    if veri.get("sadece_hikaye"):
        kayit["gorsel"], kayit["hikayeler"] = veri["hikayeler"][0], veri["hikayeler"]
    elif veri.get("tur") == "reel":
        kayit["video"] = f"https://raw.githubusercontent.com/{depo}/main/{veri['dosya']}"
    else:
        kayit["gorsel"] = veri.get("photo_url")
        if veri.get("story_url") and veri.get("story_url") != veri.get("photo_url"):
            kayit["hikaye"] = veri["story_url"]
    klasor = KOK / "cikti" / "manuel"
    klasor.mkdir(parents=True, exist_ok=True)
    yol = klasor / f"{simdi:%Y%m%d-%H%M%S}-{tur}.json"
    yol.write_text(json.dumps(kayit, ensure_ascii=False, indent=1), encoding="utf-8")
    from gityaz import push_et
    try:
        push_et([str(yol), *ek_yollar], f"Paylasim kutusu: {tur}")
    except RuntimeError as e:
        sys.exit(f"Paylaşım kutusuna yazılamadı: {e}")
    print("Paylaşım kutusuna eklendi:", yol.name)


def _medya_kimligi(r):
    try:
        veri = r.json()
    except ValueError:
        return None
    if isinstance(veri, dict):
        for anahtar in ("instagram_id", "media_id", "id"):
            if veri.get(anahtar):
                return str(veri[anahtar])
    return None


def _make_gonder(url, basliklar, govde, kimlikler):
    """Make'e tek seferlik gönderim. Belirsiz sonuçta YENİDEN GÖNDERMEZ (çift paylaşım önlemi).

    Durumlar: 2xx -> pending (Make kabul etti, Instagram'da doğrulanmadı; medya kimliği varsa
    doğrulamaya çalışılır). HTTP hatası -> failed. Zaman aşımı/bağlantı hatası -> pending (belirsiz)."""
    import gecmis
    for k in kimlikler:   # Make sonuçlanana kadar kalp atışı sürsün (haber adımından devralınır)
        try:
            gecmis.kalp_devral(k)
        except Exception as e:
            sys.exit(f"Kalp zinciri devralınamadı ({type(e).__name__}); yayın yapılmadı.")
    try:
        r = requests.post(url, headers=basliklar, timeout=180,
                          data=json.dumps(govde, ensure_ascii=False).encode("utf-8"))
    except requests.RequestException as e:
        for k in kimlikler:
            gecmis.durum_guncelle(k, "pending", not_=f"belirsiz yanıt ({type(e).__name__}); yeniden gönderilmedi")
            gecmis.kalp_durdur(k)
        sys.exit("Make yanıtı belirsiz; çift paylaşım olmasın diye yeniden gönderilmedi.")
    print("Make yanıtı:", r.status_code, r.text[:200])
    if 400 <= r.status_code < 500:
        # Kesin red: istek işlenmedi, güvenle failed.
        for k in kimlikler:
            gecmis.durum_guncelle(k, "failed", not_=f"Make HTTP {r.status_code} (kesin red)")
            gecmis.kalp_durdur(k)
        r.raise_for_status()
    if r.status_code >= 500:
        # Sunucu hatası: Make işlemi yapmış olabilir. Yeniden gönderilmez, pending kalır.
        for k in kimlikler:
            gecmis.durum_guncelle(k, "pending", not_=f"Make HTTP {r.status_code}; sonuç belirsiz, yeniden gönderilmedi")
            gecmis.kalp_durdur(k)
        sys.exit(f"Make sunucu hatası ({r.status_code}); çift paylaşım olmasın diye yeniden gönderilmedi.")
    medya = _medya_kimligi(r)
    for k in kimlikler:
        gecmis.durum_guncelle(k, "pending", not_="Make kabul etti; Instagram doğrulaması bekleniyor",
                              instagram_id=medya)
        gecmis.kalp_durdur(k)   # rezervasyon artık pending: kalp atışı ve ref gereksiz
        if medya:
            import instagram_dogrula
            sonuc, aciklama = instagram_dogrula.kaydi_dogrula(k)
            print("Instagram doğrulama:", sonuc, aciklama)


def main(dosya="cikti/son-elektrik.json"):
    veri = json.loads((KOK / dosya).read_text(encoding="utf-8"))
    if not veri.get("paylas"):
        print("Paylaşılacak gönderi yok.")
        return
    if os.environ.get("PAYLAS") != "1":
        print("Deneme modu: gönderi hazır ama Instagram'a yollanmadı.")
        return
    if veri.get("sadece_hikaye"):   # elektrik, eczane, yollar: yalnız uygulamaya; sahibi hikâyede elle paylaşır
        manuel_kaydet(veri, dosya)
        if veri.get("gunluk"):
            import gunluk
            gunluk.isaretle(veri["gunluk"])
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
        _make_gonder(url, basliklar, {"video_url": veri["video_url"], "caption": veri["caption"]},
                     veri.get("gecmis_idler") or [])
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
    _make_gonder(url, basliklar, {"photo_url": veri["photo_url"], "caption": veri["caption"],
                                  "story_url": veri.get("story_url") or veri["photo_url"]},
                 [veri["gecmis_id"]] if veri.get("gecmis_id") else [])
    if veri.get("gunluk"):
        import gunluk
        gunluk.isaretle(veri["gunluk"])


if __name__ == "__main__":
    main(*sys.argv[1:])
