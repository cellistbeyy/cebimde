"""Ortak yayın geçmişi: haber, Türkiye son dakika ve Reels aynı olayı ikinci kez yayınlamasın diye.

Haber ve Türkiye botları ayrı durum dosyaları tutuyordu; Reels hiçbirine bakmıyordu.
Bu modül tek bir kayıt defteri (durum/yayin_gecmisi.json) ile bunları birbirine bağlar.
Ayrıca eski durum dosyalarındaki (durum/haber.json, durum/turkiye.json) kayıtları da
kontrole dahil eder, böylece mevcut geçmiş kaybolmaz.

Eşleşme: başlık normalize edilip anlamlı kelimelerin ilk 5 harfine indirgenir
(Türkçe çekim eklerine karşı kaba bir kök). İki başlık en az 3 ortak kök ve
yüksek Jaccard / örtüşme oranı ile aynı olay sayılır.
"""
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
DURUM = KOK / "durum"
YOL = DURUM / "yayin_gecmisi.json"
PENCERE_SAAT = 72
MAX_KAYIT = 2000
JACCARD_ESIK = 0.45
ORTUSME_ESIK = 0.75
MIN_ORTAK = 3

DURAK = {
    "antalya", "ile", "için", "icin", "bir", "bu", "daha", "gibi", "sonra", "kadar", "ancak",
    "olarak", "ise", "her", "çok", "cok", "ama", "ve", "veya", "ya", "ne", "şu", "su", "olan",
    "olduğu", "oldu", "yeni", "son", "dakika", "haber", "türkiye", "turkiye",
}


def _simdi():
    return datetime.now(timezone.utc)


def _zaman(metin):
    try:
        t = datetime.fromisoformat(metin)
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def kumele(baslik):
    """Başlığı karşılaştırma kümesine çevirir (kök kelimeler)."""
    s = (baslik or "").replace("İ", "i").replace("I", "ı").lower()
    s = re.sub(r"[’'`]", "", s)
    kokler = set()
    for t in re.findall(r"[a-zçğıöşü0-9]+", s):
        if len(t) < 3 or t in DURAK or t.isdigit():
            continue
        kokler.add(t[:5])
    return kokler


def benzer_mi(a, b):
    ortak = a & b
    if len(ortak) < MIN_ORTAK:
        return False
    jaccard = len(ortak) / len(a | b)
    ortusme = len(ortak) / min(len(a), len(b))
    return jaccard >= JACCARD_ESIK or ortusme >= ORTUSME_ESIK


def _oku_json(yol):
    if not yol.exists():
        return None
    try:
        return json.loads(yol.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _kayitlar():
    """Ledger kayıtları + eski durum dosyalarındaki paylaşılan haberler (geriye dönük uyum)."""
    kayitlar = []
    veri = _oku_json(YOL)
    if isinstance(veri, dict):
        kayitlar += veri.get("kayitlar", [])
    for ad, bicim in (("haber.json", "haber"), ("turkiye.json", "turkiye")):
        eski = _oku_json(DURUM / ad) or {}
        for p in eski.get("paylasilan", []):
            kayitlar.append({"format": bicim, "zaman": p.get("zaman"), "baslik": p.get("baslik", ""),
                             "orijinal": p.get("orijinal", ""), "kaynak": p.get("kaynak", "")})
    return kayitlar


def tekrar_bul(*basliklar, saat=PENCERE_SAAT):
    """Verilen başlıklardan biri son `saat` içinde yayınlanmış bir olaya benziyorsa o kaydı döndürür."""
    sinir = _simdi() - timedelta(hours=saat)
    adaylar = [kumele(b) for b in basliklar if b]
    adaylar = [k for k in adaylar if k]
    if not adaylar:
        return None
    for kayit in _kayitlar():
        zaman = _zaman(kayit.get("zaman") or "")
        if zaman is None or zaman < sinir:
            continue
        eski = [kumele(kayit.get("baslik", "")), kumele(kayit.get("orijinal", ""))]
        for yeni in adaylar:
            for e in eski:
                if e and benzer_mi(yeni, e):
                    return kayit
    return None


def kaydet(bicim, baslik, kaynak="", ek_basliklar=()):
    """Başarıyla üretilen bir gönderiyi ledger'a yazar. Kimlik: biçim + başlık (idempotent)."""
    kimlik = hashlib.sha1(f"{bicim}|{baslik}".encode("utf-8")).hexdigest()[:16]
    kayit = {"id": kimlik, "format": bicim, "zaman": _simdi().isoformat(timespec="seconds"),
             "baslik": baslik, "orijinal": " | ".join(ek_basliklar)[:300], "kaynak": kaynak}
    veri = _oku_json(YOL) or {}
    kayitlar = [k for k in veri.get("kayitlar", []) if k.get("id") != kimlik]
    kayitlar.append(kayit)
    kayitlar = kayitlar[-MAX_KAYIT:]
    DURUM.mkdir(exist_ok=True)
    YOL.write_text(json.dumps({"kayitlar": kayitlar}, ensure_ascii=False, indent=1), encoding="utf-8")
    return kayit


def yazdir_engel(kayit, baslik):
    print(f"Tekrar engellendi: '{baslik}' ~ {kayit.get('format')} {kayit.get('zaman', '')[:16]} "
          f"'{kayit.get('baslik', '')[:60]}'")
