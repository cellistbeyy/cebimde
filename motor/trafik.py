"""
Antalya trafik gönderisi: TomTom'dan anlık trafik akışı (yollar yeşil/turuncu/kırmızı) ve olaylar
(kaza, yol çalışması, kapalı yol) alınır; harita üstünde numaralı işaretlerle gösterilir.
Kullanım: python motor/trafik.py [sabah|aksam]
Çıktı: cikti/trafik-*.jpg ve cikti/son-trafik.json
"""
import io
import json
import math
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gunluk  # noqa: E402
import hikaye  # noqa: E402
from tasarim import BEYAZ, GRI, KOK, KOYU, TURKUAZ, YAZI, W, H, f, sar  # noqa: E402

TR = ZoneInfo("Europe/Istanbul")
CIKTI = KOK / "cikti"
DEPO = os.environ.get("GITHUB_REPOSITORY", "cellistbeyy/cebimde")
ANAHTAR = os.environ.get("TOMTOM_KEY", "")
# Antalya merkez: Konyaaltı (batı) – Lara/Havalimanı (doğu), sahil – Kepez/Varsak (kuzey)
BBOX = (30.585, 36.845, 30.845, 37.005)   # min_lon, min_lat, max_lon, max_lat
Z = 12          # 512 px karo ile ~15 m/piksel
KARO = 512
AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim",
         "Kasım", "Aralık"]
GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
SEMTLER = [("Konyaaltı", 36.868, 30.635), ("Muratpaşa", 36.878, 30.735), ("Kepez", 36.935, 30.700),
           ("Lara", 36.860, 30.800), ("Aksu", 36.950, 30.830), ("Varsak", 36.990, 30.690),
           ("Havalimanı", 36.912, 30.800), ("Döşemealtı yolu", 36.975, 30.615)]
# TomTom iconCategory → (Türkçe ad, renk)
TURLER = {1: ("Kaza", (220, 30, 40)), 6: ("Sıkışıklık", (240, 90, 30)), 7: ("Şerit kapalı", (240, 130, 0)),
          8: ("Yol kapalı", (200, 16, 30)), 9: ("Yol çalışması", (240, 130, 0)), 14: ("Arızalı araç", (240, 90, 30)),
          3: ("Tehlike", (226, 32, 48)), 11: ("Su baskını", (0, 130, 200))}


# ---------------------------------------------------------------- koordinat
def piksel(lon, lat, z=Z):
    n = KARO * 2 ** z
    x = (lon + 180) / 360 * n
    lat_r = math.radians(lat)
    y = (1 - math.log(math.tan(lat_r) + 1 / math.cos(lat_r)) / math.pi) / 2 * n
    return x, y


def harita_al(genislik, yukseklik):
    """Taban harita + trafik akışı katmanı. Taban harita yetkisi yoksa koyu zemin üstüne yalnız yollar."""
    x0, y0 = piksel(BBOX[0], BBOX[3])
    x1, y1 = piksel(BBOX[2], BBOX[1])
    tx0, ty0, tx1, ty1 = int(x0 // KARO), int(y0 // KARO), int(x1 // KARO), int(y1 // KARO)
    tuval_taban = Image.new("RGB", ((tx1 - tx0 + 1) * KARO, (ty1 - ty0 + 1) * KARO), (18, 28, 44))
    tuval_akis = Image.new("RGBA", tuval_taban.size, (0, 0, 0, 0))
    taban_var = True
    for tx in range(tx0, tx1 + 1):
        for ty in range(ty0, ty1 + 1):
            konum = ((tx - tx0) * KARO, (ty - ty0) * KARO)
            if taban_var:
                r = requests.get(f"https://api.tomtom.com/map/1/tile/basic/main/{Z}/{tx}/{ty}.png",
                                 params={"key": ANAHTAR, "tileSize": KARO, "language": "tr-TR"}, timeout=30)
                if r.status_code == 200:
                    tuval_taban.paste(Image.open(io.BytesIO(r.content)).convert("RGB"), konum)
                else:
                    print("Taban harita alınamadı:", r.status_code, r.text[:120])
                    taban_var = False
            if not taban_var:   # yedek: OpenStreetMap (256 px karolar, 4'ü bir 512'lik kare)
                for dx in (0, 1):
                    for dy in (0, 1):
                        r = requests.get(f"https://tile.openstreetmap.org/{Z + 1}/{tx * 2 + dx}/{ty * 2 + dy}.png",
                                         headers={"User-Agent": "cebimde-trafik/1.0 (github.com/cellistbeyy/cebimde)"},
                                         timeout=30)
                        if r.status_code == 200:
                            tuval_taban.paste(Image.open(io.BytesIO(r.content)).convert("RGB").resize((256, 256)),
                                              (konum[0] + dx * 256, konum[1] + dy * 256))
                        else:
                            print("OSM karosu alınamadı:", r.status_code)
            for dx in (0, 1):   # akış: bir üst yakınlaştırma, şehir içi caddeler de görünsün
                for dy in (0, 1):
                    r = requests.get(f"https://api.tomtom.com/traffic/map/4/tile/flow/relative0/{Z + 1}/"
                                     f"{tx * 2 + dx}/{ty * 2 + dy}.png", params={"key": ANAHTAR, "tileSize": 512},
                                     timeout=30)
                    if r.status_code == 200:
                        tuval_akis.paste(Image.open(io.BytesIO(r.content)).convert("RGBA").resize((256, 256), Image.LANCZOS),
                                         (konum[0] + dx * 256, konum[1] + dy * 256))
                    else:
                        print("Trafik karosu alınamadı:", r.status_code, r.text[:400])
    kes = (int(x0 - tx0 * KARO), int(y0 - ty0 * KARO), int(x1 - tx0 * KARO), int(y1 - ty0 * KARO))
    taban = tuval_taban.crop(kes)
    akis = tuval_akis.crop(kes)
    osm = not taban_var
    taban_var = True
    if taban_var:
        # haritayı biraz soldur ki renkli trafik öne çıksın
        taban = Image.blend(taban, Image.new("RGB", taban.size, (235, 238, 242)), 0.25)
    taban = taban.convert("RGBA")
    akis = Image.merge("RGBA", [k.filter(ImageFilter.MaxFilter(3)) if i == 3 else k
                                for i, k in enumerate(akis.split())])
    # akış çizgilerine ince koyu kontur: renkler haritada patlasın
    golge = akis.getchannel("A").filter(ImageFilter.MaxFilter(5))
    taban.paste((20, 20, 30, 255), (0, 0), golge.point(lambda v: int(v * 0.55)))
    taban.alpha_composite(akis)
    olcek = (genislik / taban.width, yukseklik / taban.height)
    taban = taban.resize((genislik, yukseklik), Image.LANCZOS).convert("RGB")
    return taban, (x0, y0, olcek), ("osm" if osm else "tomtom")


# ---------------------------------------------------------------- olaylar
def olaylari_al():
    alanlar = ("{incidents{type,geometry{type,coordinates},properties{iconCategory,magnitudeOfDelay,"
               "events{description,code},startTime,endTime,from,to,length,delay,roadNumbers}}}")
    r = requests.get("https://api.tomtom.com/traffic/services/5/incidentDetails", timeout=30, params={
        "key": ANAHTAR, "bbox": ",".join(map(str, BBOX)), "fields": alanlar, "language": "tr-TR",
        "timeValidityFilter": "present"})
    if r.status_code != 200:
        print("Olaylar alınamadı:", r.status_code, r.text[:200])
        return []
    sonuc = []
    for o in r.json().get("incidents", []):
        p = o.get("properties", {})
        kat = p.get("iconCategory")
        if kat not in TURLER:
            continue
        g = o.get("geometry", {})
        k = g.get("coordinates") or []
        if g.get("type") == "LineString" and k:
            orta = k[len(k) // 2]
        elif g.get("type") == "Point":
            orta = k
        else:
            continue
        aciklama = "; ".join(e.get("description", "") for e in p.get("events", []) if e.get("description"))
        cizgi = k if g.get("type") == "LineString" else [k]
        sonuc.append({"cizgi": cizgi, "tur": kat, "ad": TURLER[kat][0], "renk": TURLER[kat][1], "lon": orta[0], "lat": orta[1],
                      "nereden": p.get("from") or "", "nereye": p.get("to") or "", "aciklama": aciklama,
                      "gecikme": int(p.get("delay") or 0), "uzunluk": int(p.get("length") or 0),
                      "buyukluk": int(p.get("magnitudeOfDelay") or 0), "bitis": p.get("endTime")})
    print(len(sonuc), "olay")
    return sonuc


def onem(o):
    ana = any(k in o["nereden"].lower() for k in ANA_YOL)
    return (40 if ana else 0) + {8: 100, 1: 90, 7: 60, 9: 55, 3: 80, 11: 80, 14: 50}.get(o["tur"], 30) + o["buyukluk"] * 10 + \
        min(o["gecikme"], 1800) / 60


ANA_YOL = ("cadde", "bulvar", "yolu", "otoyol", "d400", "d650", "d685", "kavşa", "köprü", "çevre", "tünel")


def semt_bul(o):
    """Olayın ilçe ve mahallesi: mahalle TomTom'dan, ilçe OpenStreetMap'ten."""
    ilce = mah = ""
    try:
        r = requests.get(f"https://api.tomtom.com/search/2/reverseGeocode/{o['lat']},{o['lon']}.json",
                         params={"key": ANAHTAR, "language": "tr-TR"}, timeout=20)
        a = r.json()["addresses"][0]["address"]
        mah = a.get("municipalitySecondarySubdivision") or a.get("municipalitySubdivision") or ""
    except Exception as e:  # noqa: BLE001
        print("Mahalle bulunamadı:", e)
    try:
        time.sleep(1.1)
        r = requests.get("https://nominatim.openstreetmap.org/reverse", timeout=20, params={
            "lat": o["lat"], "lon": o["lon"], "format": "jsonv2", "zoom": 10, "accept-language": "tr"},
            headers={"User-Agent": "cebimde-trafik/1.0 (github.com/cellistbeyy/cebimde)"})
        ad = r.json().get("address", {})
        ilce = ad.get("town") or ad.get("county") or ad.get("city_district") or ""
    except Exception as e:  # noqa: BLE001
        print("İlçe bulunamadı:", e)
    if mah and not mah.lower().endswith(("mah.", "mahallesi")):
        mah += " Mah."
    return " · ".join(x for x in (ilce, mah) if x and x.lower() != "antalya")


def ana_yol_mu(o):
    metin = f"{o['nereden']} {o['nereye']}".lower()
    return any(k in metin for k in ANA_YOL) or o["gecikme"] >= 180 or o["tur"] in (1, 3, 11)


def yol_adi(o):
    a, b = o["nereden"].strip(), o["nereye"].strip()
    if a and b and a != b:
        return f"{a} – {b}"
    return a or b or "Antalya"


# ---------------------------------------------------------------- görsel
SARI = (255, 196, 40)
ZEMIN = (236, 246, 248)


def _karo(url, params=None, headers=None):
    try:
        r = requests.get(url, params=params, headers=headers, timeout=30)
        if r.status_code == 200:
            return Image.open(io.BytesIO(r.content))
        print("Karo alınamadı:", r.status_code, url.split("?")[0][-60:], r.text[:120])
    except Exception as e:  # noqa: BLE001
        print("Karo hatası:", e)
    return None


_TABAN_YOK = {"tomtom": False}


def harita_parca(merkez_lon, merkez_lat, z, w, h, yesil=True, dikey=0.5):
    """(lon,lat) merkezli w×h piksellik harita: açık taban + trafik renkleri. Ölçek 1:1 (yazılar net)."""
    cx, cy = piksel(merkez_lon, merkez_lat, z)
    x0, y0 = cx - w / 2, cy - h * dikey
    tx0, ty0, tx1, ty1 = int(x0 // KARO), int(y0 // KARO), int((x0 + w) // KARO), int((y0 + h) // KARO)
    taban = Image.new("RGB", ((tx1 - tx0 + 1) * KARO, (ty1 - ty0 + 1) * KARO), (240, 240, 236))
    akis = Image.new("RGBA", taban.size, (0, 0, 0, 0))
    for tx in range(tx0, tx1 + 1):
        for ty in range(ty0, ty1 + 1):
            konum = ((tx - tx0) * KARO, (ty - ty0) * KARO)
            t = None
            if not _TABAN_YOK["tomtom"]:
                t = _karo(f"https://api.tomtom.com/map/1/tile/basic/main/{z}/{tx}/{ty}.png",
                          {"key": ANAHTAR, "tileSize": KARO, "language": "tr-TR"})
                if t is None:
                    _TABAN_YOK["tomtom"] = True
            if t is not None:
                taban.paste(t.convert("RGB"), konum)
            else:
                for dx in (0, 1):
                    for dy in (0, 1):
                        o = _karo(f"https://tile.openstreetmap.org/{z + 1}/{tx * 2 + dx}/{ty * 2 + dy}.png",
                                  headers={"User-Agent": "cebimde-trafik/1.0 (github.com/cellistbeyy/cebimde)"})
                        if o is not None:
                            taban.paste(o.convert("RGB"), (konum[0] + dx * 256, konum[1] + dy * 256))
            a = _karo(f"https://api.tomtom.com/traffic/map/4/tile/flow/relative0/{z}/{tx}/{ty}.png",
                      {"key": ANAHTAR, "tileSize": KARO})
            if a is not None:
                akis.paste(a.convert("RGBA"), konum)
    kes = (int(x0 - tx0 * KARO), int(y0 - ty0 * KARO))
    kes = kes + (kes[0] + w, kes[1] + h)
    taban = taban.crop(kes).convert("RGBA")
    akis = akis.crop(kes)
    if not yesil:   # yakın haritada yalnız yavaş/sıkışık yollar renkli kalsın (Google Maps gibi sade)
        r_, g_, b_, a_ = akis.split()
        yesil_maske = Image.eval(Image.merge("RGB", (r_, g_, b_)).convert("HSV").split()[0],
                                 lambda hue: 255 if 45 <= hue <= 130 else 0)
        a_ = Image.composite(Image.new("L", akis.size, 0), a_, yesil_maske)
        akis = Image.merge("RGBA", (r_, g_, b_, a_))
    akis = Image.merge("RGBA", [k.filter(ImageFilter.MaxFilter(3)) if i == 3 else k for i, k in enumerate(akis.split())])
    taban.alpha_composite(akis)

    def proj(lon, lat):
        px, py = piksel(lon, lat, z)
        return px - x0, py - y0
    return taban.convert("RGB"), proj


def odak(o, w, h):
    """Olayın çizgisini kutuya sığdıran en yakın yakınlaştırma ve merkez."""
    lons = [c[0] for c in o["cizgi"]]
    lats = [c[1] for c in o["cizgi"]]
    mlon, mlat = (min(lons) + max(lons)) / 2, (min(lats) + max(lats)) / 2
    for z in range(16, 11, -1):
        ax, ay = piksel(min(lons), max(lats), z)
        bx, by = piksel(max(lons), min(lats), z)
        if bx - ax < w * 0.6 and by - ay < h * 0.6:
            return mlon, mlat, z
    return mlon, mlat, 12


def yuvarlat(img, kutu, r, kaynak):
    m = Image.new("L", kaynak.size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, kaynak.width - 1, kaynak.height - 1), radius=r, fill=255)
    img.paste(kaynak, kutu[:2], m)


def olay_haritasi(o, no, w, h):
    mlon, mlat, z = odak(o, w, h)
    harita, proj = harita_parca(mlon, mlat, z, w, h, yesil=False, dikey=0.42)
    noktalar = [proj(c[0], c[1]) for c in o["cizgi"]]
    renk = o["renk"]
    # olay alanını yumuşak bir halkayla vurgula: göz hemen oraya gitsin
    xs, ys = [p[0] for p in noktalar], [p[1] for p in noktalar]
    hx, hy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    hr = max(70, (max(max(xs) - min(xs), max(ys) - min(ys))) / 2 + 40)
    halka = Image.new("RGBA", harita.size, (0, 0, 0, 0))
    hd = ImageDraw.Draw(halka)
    hd.ellipse((hx - hr, hy - hr, hx + hr, hy + hr), fill=renk + (55,), outline=renk + (170,), width=4)
    harita = Image.alpha_composite(harita.convert("RGBA"), halka).convert("RGB")
    d = ImageDraw.Draw(harita)
    if len(noktalar) > 1:
        d.line(noktalar, fill=BEYAZ, width=26, joint="curve")
        d.line(noktalar, fill=renk, width=16, joint="curve")
        if o["tur"] == 8:   # kapalı yol: beyaz kesikli çizgi
            for i in range(len(noktalar) - 1):
                (ax, ay), (bx, by) = noktalar[i], noktalar[i + 1]
                uz = math.hypot(bx - ax, by - ay)
                for t in range(0, int(uz), 28):
                    t2 = min(t + 14, uz)
                    d.line((ax + (bx - ax) * t / uz, ay + (by - ay) * t / uz,
                            ax + (bx - ax) * t2 / uz, ay + (by - ay) * t2 / uz), fill=BEYAZ, width=5)
    px, py = noktalar[len(noktalar) // 2]
    # damla işaret
    d.polygon([(px - 22, py - 44), (px + 22, py - 44), (px, py - 6)], fill=renk)
    d.ellipse((px - 34, py - 104, px + 34, py - 36), fill=renk, outline=BEYAZ, width=5)
    d.text((px, py - 70), str(no), font=f("Poppins-Bold.ttf", 36), fill=BEYAZ, anchor="mm")
    return harita


def sehir_haritasi(w, h):
    z = 12
    return harita_parca(30.715, 36.905, z, w, h)[0]


def kart(mod, olaylar, cikis, simdi):
    img = Image.new("RGB", (W, H), ZEMIN)
    d = ImageDraw.Draw(img)
    # üst bant: marka turkuazı
    for y in range(250):
        t = y / 250
        d.line((0, y, W, y), fill=tuple(int(TURKUAZ[i] * (1 - t) + KOYU[i] * t) for i in range(3)))
    d.rounded_rectangle((48, 40, 48 + 176, 86), radius=23, fill=SARI)
    d.text((48 + 88, 63), "🚦 TRAFİK".replace("🚦 ", ""), font=f("Inter-Bold.otf", 27), fill=(30, 30, 30), anchor="mm")
    baslik = "Bu yollara dikkat" if mod == "sabah" else "Şu an trafik nerede?"
    d.text((48, 100), baslik, font=f("Poppins-Bold.ttf", 62), fill=BEYAZ)
    d.text((48, 182), f"{simdi.day} {AYLAR[simdi.month - 1]} {GUNLER[simdi.weekday()]} · saat {simdi:%H:%M}",
           font=f("Inter-SemiBold.otf", 30), fill=(215, 245, 248))
    yol = KOK / "assets" / "logo-07-yeni.png"
    if yol.exists():
        LG = 130
        lg = Image.open(yol).convert("RGB").resize((LG, LG), Image.LANCZOS)
        m = Image.new("L", (LG, LG), 0)
        ImageDraw.Draw(m).ellipse((0, 0, LG - 1, LG - 1), fill=255)
        d.ellipse((W - 48 - LG - 5, 55, W - 43, 60 + LG + 5), fill=BEYAZ)
        img.paste(lg, (W - 48 - LG - 2, 58), m)

    secili, tekil = [], set()
    for o in sorted(olaylar, key=onem, reverse=True):
        anahtar = frozenset((o["nereden"], o["nereye"]))
        if anahtar in tekil:
            continue
        tekil.add(anahtar)
        secili.append(o)
        if len(secili) == 3:
            break

    for o in secili:
        o["semt"] = semt_bul(o)

    def etiket(x, y, o, buyuk):
        yazi = o["ad"].upper() + (f" · {o['gecikme'] // 60} DK" if o["gecikme"] >= 120 else "")
        ft = f("Inter-Bold.otf", 26 if buyuk else 21)
        gw = d.textlength(yazi, font=ft) + 40
        d.rounded_rectangle((x, y, x + gw, y + (46 if buyuk else 38)), radius=23, fill=o["renk"])
        d.text((x + 20, y + (23 if buyuk else 19)), yazi, font=ft, fill=BEYAZ, anchor="lm")

    def satirlar(x, y, o, genislik, buyuk):
        yf = f("Poppins-Bold.ttf", 44 if buyuk else 30)
        ana = o["nereden"] or o["nereye"] or "Antalya"
        for satir in sar(d, ana, yf, genislik)[:1]:
            d.text((x, y), satir, font=yf, fill=YAZI)
            y += 56 if buyuk else 38
        alt = []
        if o.get("semt"):
            alt.append(o["semt"])
        if o["nereye"] and o["nereye"] != ana:
            alt.append(f"{o['nereye']} ile arası")
        if alt:
            ff = f("Inter-SemiBold.otf", 28 if buyuk else 22)
            for satir in sar(d, " · ".join(alt), ff, genislik)[:1]:
                d.text((x, y + 4), satir, font=ff, fill=GRI)

    M = 40
    if not secili:
        harita = sehir_haritasi(W - 2 * M, 760)
        yuvarlat(img, (M, 290), 32, harita)
        d.rounded_rectangle((M, 1080, W - M, 1250), radius=32, fill=BEYAZ)
        d.text((W / 2, 1140), "Ana yollarda sorun yok", font=f("Poppins-Bold.ttf", 50), fill=YAZI, anchor="mm")
        d.text((W / 2, 1200), "Kaza, kapanma ya da yol çalışması bildirilmedi", font=f("Inter-SemiBold.otf", 28),
               fill=GRI, anchor="mm")
    else:
        # ana olay: büyük yakın harita
        ust_h = 500 if len(secili) > 1 else 760
        d.rounded_rectangle((M, 280, W - M, 280 + ust_h + 140), radius=32, fill=BEYAZ)
        harita = olay_haritasi(secili[0], 1, W - 2 * M, ust_h)
        hm = Image.new("L", harita.size, 0)
        ImageDraw.Draw(hm).rounded_rectangle((0, 0, harita.width - 1, harita.height + 40), radius=32, fill=255)
        img.paste(harita, (M, 280), hm)
        etiket(M + 28, 280 + ust_h - 66, secili[0], True)
        satirlar(M + 30, 280 + ust_h + 18, secili[0], W - 2 * M - 60, True)
        # diğerleri: küçük yakın haritalar
        if len(secili) > 1:
            y = 280 + ust_h + 160
            kalan = secili[1:]
            kw = (W - 2 * M - 20 * (len(kalan) - 1)) // len(kalan)
            kh = H - 60 - y
            for i, o in enumerate(kalan):
                x = M + i * (kw + 20)
                d.rounded_rectangle((x, y, x + kw, y + kh), radius=26, fill=BEYAZ)
                mh = kh - 100
                kh_img = olay_haritasi(o, i + 2, kw, mh)
                km = Image.new("L", kh_img.size, 0)
                ImageDraw.Draw(km).rounded_rectangle((0, 0, kw - 1, mh + 30), radius=26, fill=255)
                img.paste(kh_img, (x, y), km)
                etiket(x + 16, y + mh - 52, o, False)
                yf = f("Poppins-Bold.ttf", 28)
                ad = o["nereden"] or o["nereye"] or "Antalya"
                d.text((x + 18, y + mh + 10), sar(d, ad, yf, kw - 36)[0], font=yf, fill=YAZI)
                if o.get("semt"):
                    d.text((x + 18, y + mh + 52), sar(d, o["semt"], f("Inter-SemiBold.otf", 22), kw - 36)[0],
                           font=f("Inter-SemiBold.otf", 22), fill=GRI)
    d.text((M, H - 30), "Kaynak: TomTom anlık trafik", font=f("Inter-Medium.otf", 22), fill=GRI, anchor="lm")
    d.text((W - M, H - 30), "Takip et · @antalyacebimde", font=f("Inter-Bold.otf", 22), fill=KOYU, anchor="rm")
    img.save(cikis, "JPEG", quality=93)
    return secili


def main():
    mod = (sys.argv[1] if len(sys.argv) > 1 else "aksam").strip()
    simdi = datetime.now(TR)
    CIKTI.mkdir(exist_ok=True)
    cikis = CIKTI / "son-trafik.json"
    cikis.write_text(json.dumps({"paylas": False}), encoding="utf-8")
    if not ANAHTAR:
        print("TOMTOM_KEY yok")
        return
    if os.environ.get("ONIZLEME") != "1" and gunluk.yapildi(f"trafik-{mod}"):
        print("Bu trafik gönderisi bugün paylaşıldı.")
        return
    olaylar = [o for o in olaylari_al() if ana_yol_mu(o)]
    print(len(olaylar), "ana yol olayı")
    if mod == "sabah":
        olaylar = [o for o in olaylar if o["tur"] in (7, 8, 9, 1, 3, 11)] or olaylar
    dosya = f"trafik-{mod}-{simdi:%Y%m%d-%H%M}.jpg"
    secili = kart(mod, olaylar, CIKTI / dosya, simdi)
    satirlar = [("🚦 Antalya'da yollar şu an" if mod == "aksam" else "🚧 Bugün Antalya yollarında neler var?")
                + f" ({simdi:%H:%M})",
                "📩 Yola çıkacak birine gönder, o yoldan girmesin.", ""]
    for i, o in enumerate(secili, 1):
        ek = f", {o['gecikme'] // 60} dk gecikme" if o["gecikme"] >= 120 else ""
        yer = f" ({o['semt']})" if o.get("semt") else ""
        satirlar.append(f"{i}️⃣ {o['ad']}{ek}: {yol_adi(o)}{yer}")
        if o["aciklama"] and o["aciklama"].lower() not in (o["ad"].lower(), "kapalı"):
            satirlar.append(f"   {o['aciklama'][:120]}")
    if not secili:
        satirlar.append("✅ Ana yollarda bildirilmiş kaza, kapanma ya da yol çalışması yok.")
    satirlar += ["", "Haritada işaretli yerler kapalı ya da sorunlu yollar; turuncu ve kırmızı çizgiler yavaş ve sıkışık trafiği gösterir.",
                 "Kaynak: TomTom anlık trafik verisi. Durum dakikalar içinde değişebilir.", "",
                 "Her gün sabah ve akşam trafik durumu burada, takip et 📍", "",
                 "#antalya #antalyatrafik #trafik #antalyahaber #antalyacebimde"]
    cikis.write_text(json.dumps({
        "paylas": True, "dosya": f"cikti/{dosya}", "caption": "\n".join(satirlar),
        "photo_url": f"https://raw.githubusercontent.com/{DEPO}/main/cikti/{dosya}",
        "story_url": hikaye.olustur(CIKTI / dosya, "haber", baslik="Antalya trafik ve kapalı yollar", rozet="TRAFİK"), "gunluk": f"trafik-{mod}",
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Trafik gönderisi hazır:", dosya, len(secili), "olay")


if __name__ == "__main__":
    main()
