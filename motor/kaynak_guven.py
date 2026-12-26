"""Kaynak güvenilirliği: haberin gerçek yayıncı adresi kategori listesinde mi?
Liste motor/kaynaklar.json dosyasında. Listede olmayan kaynak 'bilinmeyen' döner; otomatik
güvenilir sayılmaz. Adres okunamıyorsa 'gecersiz'."""
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

LISTE_DOSYASI = Path(__file__).resolve().parent / "kaynaklar.json"
_ALAN = re.compile(r"[a-z0-9-]+(\.[a-z0-9-]+)+")


def liste_yukle(yol=LISTE_DOSYASI):
    veri = json.loads(Path(yol).read_text(encoding="utf-8"))
    return {kat: [a.lower().strip() for a in alanlar]
            for kat, alanlar in veri.items() if not kat.startswith("_")}


def alan_adi(url):
    """URL'den küçük harfli alan adı. Şema, www, port, sondaki nokta ve şemasız adresleri kabul eder.
    Okunamayan adreste None."""
    if not isinstance(url, str) or not url.strip():
        return None
    s = url.strip()
    if s.startswith("//"):
        s = "https:" + s
    if not re.match(r"^https?://", s, re.IGNORECASE):
        s = "https://" + s
    try:
        host = urlsplit(s).hostname
    except ValueError:
        return None
    if not host:
        return None
    host = host.lower().rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    return host if _ALAN.fullmatch(host) else None


def degerlendir(url, liste=None):
    """(durum, kategori). durum: 'guvenilir' | 'bilinmeyen' | 'gecersiz'.
    Eşleşme tam alan adı ya da alt alan adıdır: 'aa.com.tr.evil.net' eşleşmez."""
    host = alan_adi(url)
    if host is None:
        return "gecersiz", None
    for kategori, alanlar in (liste if liste is not None else liste_yukle()).items():
        for alan in alanlar:
            if host == alan or host.endswith("." + alan):
                return "guvenilir", kategori
    return "bilinmeyen", None
