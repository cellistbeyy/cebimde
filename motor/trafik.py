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
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gunluk  # noqa: E402
import hikaye  # noqa: E402
from tasarim import BEYAZ, KOK, TURUNCU, W, H, f, sar  # noqa: E402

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
TURLER = {1: ("Kaza", (226, 32, 48)), 6: ("Sıkışıklık", (240, 90, 30)), 7: ("Şerit kapalı", (255, 160, 0)),
          8: ("Yol kapalı", (150, 20, 40)), 9: ("Yol çalışması", (255, 160, 0)), 14: ("Arızalı araç", (240, 90, 30)),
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
        sonuc.append({"tur": kat, "ad": TURLER[kat][0], "renk": TURLER[kat][1], "lon": orta[0], "lat": orta[1],
                      "nereden": p.get("from") or "", "nereye": p.get("to") or "", "aciklama": aciklama,
                      "gecikme": int(p.get("delay") or 0), "uzunluk": int(p.get("length") or 0),
                      "buyukluk": int(p.get("magnitudeOfDelay") or 0), "bitis": p.get("endTime")})
    print(len(sonuc), "olay")
    return sonuc


def onem(o):
    return {8: 100, 1: 90, 7: 60, 9: 55, 3: 80, 11: 80, 14: 50}.get(o["tur"], 30) + o["buyukluk"] * 10 + \
        min(o["gecikme"], 1800) / 60


ANA_YOL = ("cadde", "bulvar", "yolu", "otoyol", "d400", "d650", "d685", "kavşa", "köprü", "çevre", "tünel")


def ana_yol_mu(o):
    metin = f"{o['nereden']} {o['nereye']}".lower()
    return any(k in metin for k in ANA_YOL) or o["gecikme"] >= 180 or o["tur"] in (1, 3, 11)


def yol_adi(o):
    a, b = o["nereden"].strip(), o["nereye"].strip()
    if a and b and a != b:
        return f"{a} – {b}"
    return a or b or "Antalya"


# ---------------------------------------------------------------- görsel
def kart(mod, olaylar, cikis, simdi):
    img = Image.new("RGB", (W, H), (14, 24, 40))
    d = ImageDraw.Draw(img)
    # üst başlık
    sari = (255, 196, 40)
    d.rounded_rectangle((44, 40, 44 + 150, 84), radius=22, fill=sari)
    d.text((44 + 75, 62), "TRAFİK", font=f("Inter-Bold.otf", 26), fill=(20, 20, 30), anchor="mm")
    baslik = "Antalya'da yollar şu an" if mod == "aksam" else "Bugün yollarda neler var?"
    d.text((44, 96), baslik, font=f("Poppins-Bold.ttf", 56), fill=BEYAZ)
    d.text((44, 170), f"{simdi.day} {AYLAR[simdi.month - 1]} {GUNLER[simdi.weekday()]} · saat {simdi:%H:%M}",
           font=f("Inter-SemiBold.otf", 28), fill=(170, 190, 215))
    # logo sağ üst
    yol = KOK / "assets" / "logo-07-yeni.png"
    if yol.exists():
        LG = 112
        lg = Image.open(yol).convert("RGB").resize((LG, LG), Image.LANCZOS)
        m = Image.new("L", (LG, LG), 0)
        ImageDraw.Draw(m).ellipse((0, 0, LG - 1, LG - 1), fill=255)
        d.ellipse((W - 44 - LG - 4, 40, W - 40, 44 + LG + 4), fill=BEYAZ)
        img.paste(lg, (W - 44 - LG - 2, 42), m)

    # harita
    HX, HY, HW, HH = 30, 222, W - 60, 700
    harita, (x0, y0, olcek), taban_kaynak = harita_al(HW, HH)
    taban_var = True
    hm = Image.new("L", (HW, HH), 0)
    ImageDraw.Draw(hm).rounded_rectangle((0, 0, HW - 1, HH - 1), radius=34, fill=255)
    img.paste(harita, (HX, HY), hm)
    d = ImageDraw.Draw(img)
    for ad, lat, lon in SEMTLER:   # büyük semt adları: okuyan nerede olduğunu hemen anlasın
        px, py = piksel(lon, lat)
        sx, sy = HX + (px - x0) * olcek[0], HY + (py - y0) * olcek[1]
        d.text((sx, sy), ad.upper(), font=f("Inter-Bold.otf", 27), fill=(25, 40, 70), anchor="mm",
               stroke_width=5, stroke_fill=(255, 255, 255))

    # numaralı olay işaretleri
    secili, tekil = [], set()
    for o in sorted(olaylar, key=onem, reverse=True):   # aynı yolun iki yönü tek satır olsun
        anahtar = frozenset((o["nereden"], o["nereye"]))
        if anahtar in tekil:
            continue
        tekil.add(anahtar)
        secili.append(o)
        if len(secili) == 4:
            break
    konulan = []
    for i, o in enumerate(secili, 1):
        px, py = piksel(o["lon"], o["lat"])
        gx, gy = HX + (px - x0) * olcek[0], HY + (py - y0) * olcek[1]
        if not (HX + 20 < gx < HX + HW - 20 and HY + 20 < gy < HY + HH - 20):
            continue
        sx, sy, aci = gx, gy, 0.0
        while any((sx - a) ** 2 + (sy - b) ** 2 < 74 ** 2 for a, b in konulan) and aci < 12:
            aci += 0.9
            sx, sy = gx + 80 * math.cos(aci * 2.1), gy - 80 * abs(math.sin(aci * 2.1)) - 10
        konulan.append((sx, sy))
        if (sx, sy) != (gx, gy):
            d.line((gx, gy, sx, sy), fill=BEYAZ, width=5)
            d.ellipse((gx - 9, gy - 9, gx + 9, gy + 9), fill=o["renk"], outline=BEYAZ, width=3)
        r = 30
        d.ellipse((sx - r - 5, sy - r - 5, sx + r + 5, sy + r + 5), fill=BEYAZ)
        d.ellipse((sx - r, sy - r, sx + r, sy + r), fill=o["renk"])
        d.text((sx, sy + 1), str(i), font=f("Poppins-Bold.ttf", 32), fill=BEYAZ, anchor="mm")
    # lejant (harita içinde alt sol)
    lx, ly = HX + 22, HY + HH - 66
    d.rounded_rectangle((lx, ly, lx + 470, ly + 46), radius=23, fill=(255, 255, 255))
    xx = lx + 20
    for ad, renk in (("Akıcı", (30, 170, 80)), ("Yavaş", (255, 150, 0)), ("Sıkışık", (220, 30, 40))):
        d.rounded_rectangle((xx, ly + 17, xx + 34, ly + 29), radius=6, fill=renk)
        d.text((xx + 44, ly + 23), ad, font=f("Inter-Bold.otf", 22), fill=(30, 40, 60), anchor="lm")
        xx += 150
    d.text((HX + HW - 18, HY + HH - 14), ("© TomTom" if taban_kaynak == "tomtom" else "© OpenStreetMap · Trafik © TomTom"), font=f("Inter-Medium.otf", 18), fill=(90, 90, 100), anchor="rd")

    # alt liste
    y = HY + HH + 26
    if not secili:
        d.text((W / 2, y + 90), "Ana yollarda kaza, kapanma ya da çalışma yok",
               font=f("Poppins-Bold.ttf", 36), fill=BEYAZ, anchor="mm")
    satir_h = min(78, (H - 70 - y) // max(1, len(secili)))
    for i, o in enumerate(secili, 1):
        d.ellipse((44, y + 6, 44 + 48, y + 54), fill=o["renk"])
        d.text((68, y + 31), str(i), font=f("Poppins-Bold.ttf", 28), fill=BEYAZ, anchor="mm")
        ust = o["ad"] + (f" · {o['gecikme'] // 60} dk gecikme" if o["gecikme"] >= 120 else "")
        d.text((110, y + 4), ust, font=f("Inter-Bold.otf", 24), fill=(255, 196, 40))
        yl = yol_adi(o)
        yf = f("Poppins-Bold.ttf", 30)
        while d.textlength(yl, font=yf) > W - 160 and len(yl) > 10:
            yl = yl[:-2]
        if yl != yol_adi(o):
            yl = yl.rstrip() + "…"
        d.text((110, y + 32), yl, font=yf, fill=BEYAZ)
        y += satir_h
    d.text((44, H - 40), "Kaynak: TomTom anlık trafik verisi", font=f("Inter-Medium.otf", 22),
           fill=(150, 170, 195), anchor="lm")
    d.text((W - 44, H - 40), "Takip et · @antalyacebimde", font=f("Inter-SemiBold.otf", 22),
           fill=TURUNCU, anchor="rm")
    img.save(cikis, "JPEG", quality=92)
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
        satirlar.append(f"{i}️⃣ {o['ad']}{ek}: {yol_adi(o)}")
        if o["aciklama"] and o["aciklama"].lower() not in (o["ad"].lower(), "kapalı"):
            satirlar.append(f"   {o['aciklama'][:120]}")
    if not secili:
        satirlar.append("✅ Ana yollarda bildirilmiş kaza, kapanma ya da yol çalışması yok.")
    satirlar += ["", "Haritada yeşil akıcı, turuncu yavaş, kırmızı sıkışık yolları gösterir.",
                 "Kaynak: TomTom anlık trafik verisi. Durum dakikalar içinde değişebilir.", "",
                 "Her gün sabah ve akşam trafik durumu burada, takip et 📍", "",
                 "#antalya #antalyatrafik #trafik #antalyahaber #antalyacebimde"]
    cikis.write_text(json.dumps({
        "paylas": True, "dosya": f"cikti/{dosya}", "caption": "\n".join(satirlar),
        "photo_url": f"https://raw.githubusercontent.com/{DEPO}/main/cikti/{dosya}",
        "story_url": hikaye.olustur(CIKTI / dosya, "haber"), "gunluk": f"trafik-{mod}",
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Trafik gönderisi hazır:", dosya, len(secili), "olay")


if __name__ == "__main__":
    main()
