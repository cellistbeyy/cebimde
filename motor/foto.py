"""Habere uygun, kullanım izni olan (lisanslı) temsili fotoğraf bulur.

Sıra:
1. Pixabay (PIXABAY_KEY varsa) - ücretsiz, ticari kullanım serbest
2. Pexels (PEXELS_KEY varsa) - ücretsiz, ticari kullanım serbest, kalite yüksek
3. Openverse (anahtarsız) - Wikimedia/Flickr'daki ticari kullanıma açık CC görseller
Haber sitelerinin kendi fotoğrafları telif nedeniyle KULLANILMAZ.
"""
import os
import tempfile

import requests

UA = {"User-Agent": "cebimde-bot/1.0 (github.com/cellistbeyy/cebimde)"}


def _indir(url):
    r = requests.get(url, headers=UA, timeout=30)
    r.raise_for_status()
    if len(r.content) < 15000:
        raise ValueError("görsel çok küçük")
    yol = tempfile.mktemp(suffix=".jpg")
    with open(yol, "wb") as f:
        f.write(r.content)
    return yol


def _pexels(sorgu, kullanilan):
    anahtar = os.environ.get("PEXELS_KEY", "").strip()
    if not anahtar:
        return None
    r = requests.get("https://api.pexels.com/v1/search", headers={"Authorization": anahtar},
                     params={"query": sorgu, "per_page": 15, "orientation": "landscape"}, timeout=20)
    r.raise_for_status()
    for p in r.json().get("photos", []):
        pid = f"pexels-{p['id']}"
        if pid in kullanilan or p.get("width", 0) < 1200:
            continue
        return {"id": pid, "yol": _indir(p["src"]["large2x"]),
                "kredi": f"Görsel: {p.get('photographer', 'Pexels')} / Pexels"}
    return None


def _pixabay(sorgu, kullanilan):
    anahtar = os.environ.get("PIXABAY_KEY", "").strip()
    if not anahtar:
        return None
    r = requests.get("https://pixabay.com/api/", timeout=20, params={
        "key": anahtar, "q": sorgu, "image_type": "photo", "orientation": "horizontal",
        "safesearch": "true", "per_page": 20, "min_width": 1200, "lang": "en"})
    r.raise_for_status()
    for p in r.json().get("hits", []):
        pid = f"pixabay-{p['id']}"
        if pid in kullanilan:
            continue
        return {"id": pid, "yol": _indir(p["largeImageURL"]),
                "kredi": f"Görsel: {p.get('user', 'Pixabay')} / Pixabay"}
    return None


def _openverse(sorgu, kullanilan):
    r = requests.get("https://api.openverse.org/v1/images/", headers=UA, timeout=20, params={
        "q": sorgu, "license_type": "commercial", "mature": "false",
        "size": "large", "page_size": 20, "extension": "jpg"})
    r.raise_for_status()
    for g in r.json().get("results", []):
        gid = f"ov-{g['id']}"
        if gid in kullanilan or (g.get("width") or 0) < 1000:
            continue
        # İlgisiz sonuçları ele: arama kelimelerinin çoğu başlıkta/etiketlerde geçmeli
        metin = (g.get("title") or "").lower() + " " + " ".join(
            (t.get("name") or "").lower() for t in (g.get("tags") or []))
        kelimeler = [k for k in sorgu.lower().split() if len(k) > 2]
        if sum(k in metin for k in kelimeler) < max(1, len(kelimeler) - 1):
            continue
        if (g.get("provider") or "") in ("thegetty", "rawpixel", "smithsonian", "met", "europeana"):
            continue  # arşiv/müze görselleri haberle uyuşmuyor
        try:
            yol = _indir(g["url"])
        except Exception:
            continue
        lisans = f"CC {g.get('license', '').upper()}".strip()
        return {"id": gid, "yol": yol,
                "kredi": f"Görsel: {g.get('creator') or 'bilinmiyor'} / {g.get('source', 'Openverse')} ({lisans})"}
    return None


def foto_bul(sorgular, kullanilan=()):
    """sorgular: en özelden genele İngilizce arama kelimeleri listesi."""
    kullanilan = set(kullanilan)
    for sorgu in sorgular:
        for kaynak in (_pixabay, _pexels, _openverse):
            try:
                sonuc = kaynak(sorgu, kullanilan)
            except Exception as e:  # bir kaynak çökerse diğerini dene
                print(f"Foto kaynağı hata ({kaynak.__name__}, {sorgu}):", e)
                continue
            if sonuc:
                print(f"Foto bulundu ({sorgu}):", sonuc["kredi"])
                return sonuc
    print("Uygun foto bulunamadı, fotoğrafsız tasarım kullanılacak")
    return None
