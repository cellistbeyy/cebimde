"""Habere uygun, kullanım izni olan (lisanslı) temsili fotoğraf bulur.

Sıra:
1. Pixabay (PIXABAY_KEY varsa) - ücretsiz, ticari kullanım serbest
2. Pexels (PEXELS_KEY varsa) - ücretsiz, ticari kullanım serbest, kalite yüksek
3. Openverse (anahtarsız) - Wikimedia/Flickr'daki ticari kullanıma açık CC görseller
Haber sitelerinin kendi fotoğrafları telif nedeniyle KULLANILMAZ.
"""
import json
import os
import re
import tempfile
import time
from pathlib import Path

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


YASAK_ETIKET = ("figure", "figurine", "toy", "cartoon", "funny", "humor", "comic", "clown", "doll",
                "caricature", "fantasy", "3d", "render", "illustration", "lego", "miniature", "joke")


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
        alt = (p.get("alt") or "").lower()
        if any(y in alt for y in YASAK_ETIKET):
            continue
        yield {"id": pid, "url": p["src"]["large2x"],
               "kredi": f"Görsel: {p.get('photographer', 'Pexels')} / Pexels"}


def _pixabay(sorgu, kullanilan):
    anahtar = os.environ.get("PIXABAY_KEY", "").strip()
    if not anahtar:
        return
    r = requests.get("https://pixabay.com/api/", timeout=20, params={
        "key": anahtar, "q": sorgu, "image_type": "photo", "orientation": "horizontal",
        "safesearch": "true", "per_page": 20, "min_width": 1200, "lang": "en"})
    r.raise_for_status()
    for p in r.json().get("hits", []):
        pid = f"pixabay-{p['id']}"
        if pid in kullanilan:
            continue
        etiket = (p.get("tags") or "").lower()
        if any(y in etiket for y in YASAK_ETIKET):
            continue
        yield {"id": pid, "url": p["largeImageURL"],
               "kredi": f"Görsel: {p.get('user', 'Pixabay')} / Pixabay"}


def _openverse(sorgu, kullanilan):
    # 429 (hız sınırı): kısa bekleyip en fazla 3 kez dene
    for deneme in range(3):
        r = requests.get("https://api.openverse.org/v1/images/", headers=UA, timeout=20, params={
            "q": sorgu, "license_type": "commercial", "mature": "false",
            "size": "large", "page_size": 20, "extension": "jpg"})
        if r.status_code == 429 and deneme < 2:
            time.sleep(4 * (deneme + 1))
            continue
        r.raise_for_status()
        break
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
        if any(y in metin for y in YASAK_ETIKET):
            continue
        lisans = f"CC {g.get('license', '').upper()}".strip()
        yield {"id": gid, "url": g["url"],
               "kredi": f"Görsel: {g.get('creator') or 'bilinmiyor'} / {g.get('source', 'Openverse')} ({lisans})"}


KURUM_LISTE = Path(__file__).resolve().parent / "kurum_fotolari.json"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"


def lisans_izinli(lisans):
    """Yeniden kullanıma izin veren lisanslar: CC0, kamu malı, CC BY ve CC BY-SA.
    NC (ticari olmayan) ve ND (türetilemez) lisanslar reddedilir; bilinmeyen lisans da reddedilir."""
    if not isinstance(lisans, str) or not lisans.strip():
        return False
    s = lisans.strip().lower()
    if any(t in s for t in ("-nc", " nc", "-nd", " nd")):
        return False
    return s.startswith(("cc0", "public domain", "pdm", "cc by"))


def _kurum(sorgu, kullanilan):
    """Kurum/organizatör görselleri: yalnızca manifestoda izni yazılı olanlar, etiketle eşleşirse."""
    try:
        kayitlar = json.loads(KURUM_LISTE.read_text(encoding="utf-8")).get("kayitlar", [])
    except (OSError, ValueError):
        return
    kelimeler = {k for k in sorgu.lower().split() if len(k) > 2}
    for k in kayitlar:
        if not k.get("izin") or k.get("id") in kullanilan or not k.get("url"):
            continue
        if kelimeler & {e.lower() for e in k.get("etiketler", [])}:
            yield {"id": k["id"], "url": k["url"], "kredi": k.get("kredi") or f"Kaynak: {k.get('kurum', 'kurum')}"}


def _commons(sorgu, kullanilan):
    """Wikimedia Commons: lisansı izinli, fotoğraf (jpg/png) sonuçları. Kredi: fotoğrafçı + lisans."""
    r = requests.get(COMMONS_API, headers=UA, timeout=20, params={
        "action": "query", "generator": "search", "gsrsearch": f"{sorgu} filetype:bitmap",
        "gsrnamespace": 6, "gsrlimit": 15, "prop": "imageinfo", "iiprop": "url|extmetadata|mime|size",
        "iiurlwidth": 1280, "format": "json"})
    r.raise_for_status()
    sayfalar = (r.json().get("query") or {}).get("pages") or {}
    for p in sorted(sayfalar.values(), key=lambda x: x.get("index", 0)):
        bilgi = (p.get("imageinfo") or [{}])[0]
        gid = f"cm-{p.get('pageid')}"
        if gid in kullanilan or bilgi.get("mime") not in ("image/jpeg", "image/png"):
            continue
        meta = bilgi.get("extmetadata") or {}
        lisans = (meta.get("LicenseShortName") or {}).get("value", "")
        if not lisans_izinli(lisans):
            continue
        if (bilgi.get("width") or 0) < 1000 and (bilgi.get("thumbwidth") or 1280) < 1000:
            continue
        yazar = re.sub(r"<[^>]+>", "", (meta.get("Artist") or {}).get("value", "")).strip() or "bilinmiyor"
        url = bilgi.get("thumburl") or bilgi.get("url")
        if not url:
            continue
        yield {"id": gid, "url": url,
               "kredi": f"Görsel: {yazar} / Wikimedia Commons ({lisans}) — {bilgi.get('descriptionurl', '')}"}


def ahash(yol):
    """8x8 ortalama hash (64 bit). Aynı görselin farklı kaynaktan gelen kopyalarını yakalamak için.
    Bozuk ya da görsel olmayan dosyada hata verir; çağıran aday olarak atlar."""
    from PIL import Image
    im = Image.open(yol).convert("L").resize((8, 8), Image.LANCZOS)
    px = list(im.get_flattened_data()) if hasattr(im, "get_flattened_data") else list(im.getdata())
    ort = sum(px) / len(px)
    return sum(1 << i for i, p in enumerate(px) if p >= ort)


HASH_ESIK = 5   # 64 bitten en fazla bu kadar fark: aynı görsel sayılır (sezgisel)


def benzer_mi(a, b, esik=HASH_ESIK):
    return bin(a ^ b).count("1") <= esik


def foto_bul(sorgular, kullanilan=(), kontrol=None, en_fazla_kontrol=5, kullanilan_hash=None):
    """sorgular: en özelden genele İngilizce arama kelimeleri listesi.
    kontrol(yol) -> (uygun_mu, neden): verilirse her aday fotoğraf indirildikten sonra
    yapay zekâya gösterilir; uygun bulunmayan atlanır."""
    kullanilan = set(kullanilan)
    hashler = list(kullanilan_hash or [])   # daha önce kullanılan görsellerin içerik hash'leri
    denenen = 0
    for sorgu in sorgular:
        for kaynak in (_kurum, _commons, _openverse):   # temsili stok (Pixabay/Pexels) kaldırıldı
            try:
                adaylar = list(kaynak(sorgu, kullanilan) or [])[:3]
            except Exception as e:  # bir kaynak çökerse diğerini dene
                print(f"Foto kaynağı hata ({kaynak.__name__}, {sorgu}):", e)
                continue
            for aday in adaylar:
                try:
                    yol = _indir(aday["url"])
                    h = ahash(yol)
                except Exception:   # indirilemeyen ya da bozuk/görsel olmayan dosya
                    continue
                if any(benzer_mi(h, x) for x in hashler):   # farklı kaynaktan aynı görsel
                    print(f"Tekrar eden görsel atlandı ({sorgu}): {aday['id']}")
                    kullanilan.add(aday["id"])
                    continue
                if kontrol:
                    if denenen >= en_fazla_kontrol:
                        print("Kontrol sınırı doldu, fotoğrafsız tasarım kullanılacak")
                        return None
                    denenen += 1
                    try:
                        uygun, neden = kontrol(yol)
                    except Exception as e:
                        print("Görsel kontrolü yapılamadı, aday atlandı:", e)
                        continue
                    if not uygun:
                        print(f"Foto reddedildi ({sorgu}): {neden}")
                        kullanilan.add(aday["id"])
                        continue
                print(f"Foto bulundu ({sorgu}):", aday["kredi"])
                return {"id": aday["id"], "yol": yol, "kredi": aday["kredi"], "hash": h}
    print("Uygun foto bulunamadı, fotoğrafsız tasarım kullanılacak")
    return None


def gorsel_kontrolcusu(baslik, ton="notr"):
    """Gemini ile fotoğrafın habere uygunluğunu denetleyen fonksiyon döndürür."""
    from gemini import json_uret

    def kontrol(yol):
        istem = f"""Bir Antalya yerel haber sayfası bu fotoğrafı şu haberin TEMSİLİ görseli olarak kullanacak.
Haber başlığı: {baslik}
Haberin tonu: {ton} (trajik = ölüm/ağır yaralanma/çocuk mağdur; ciddi = suç, kaza, afet, hastalık; notr; olumlu)

Fotoğrafı dikkatle incele. Şunlardan BİRİ varsa uygun DEĞİL:
- Oyuncak, figür, biblo, maket, çizim, karikatür, 3D görsel, yapay/kurgusal sahne
- Trajik veya ciddi haberde: gülen, poz veren, eğlenen insanlar; komik, şakacı, renkli-neşeli hava
- Kan, ceset, yaralı, şiddet ya da rahatsız edici ayrıntı
- Yakın plan, tanınabilir yüz (gerçek kişiyle karıştırılabilir)
- Belirgin yazı, logo, marka, filigran ya da başka bir ülkeye ait belirgin işaret (yabancı plaka, yabancı polis yazısı)
- Haberde geçmeyen bir hasarı ya da felaketi ima eden sahne (ör. hasar bildirilmeyen bir deprem haberinde enkaz, yıkıntı, yıkılmış bina; can kaybı olmayan olayda tabut, cenaze)
- Haberin konusuyla açıkça ilgisiz
- Gökyüzü, yıldız, gece gökyüzü, uzay, bulut, güneş ya da soyut ışık/bokeh görseli: haberin konusu bunlarla ilgili değilse KESİNLİKLE uygun değil
- Kaza haberinde araç, yol ve kaza ile ilgili bir sahne (ya da en azından trafik/yol) yoksa uygun değil; yangın haberinde yangın, suç haberinde polis/olay yeri (ağırbaşlı) yoksa uygun değil
- Fotoğraf, haberin asıl konusunu (olay türünü ve yeri) gösteremiyorsa uygun değil; emin değilsen uygun değil de
Saygılı, sade ve haberin ciddiyetine uygun gerçek bir fotoğrafsa uygundur.

JSON: {{"uygun": true/false, "neden": "kısa açıklama"}}"""
        cevap = json_uret(istem, sicaklik=0.0, resim=yol)  # hafif model yanlış fotoğrafı geçiriyordu; tam model kullanılır
        return bool(cevap.get("uygun")), cevap.get("neden", "")
    return kontrol
