"""
Günlük hava durumu hikâye görseli (1080x1920). Instagram'a gönderilmez; kullanıcı hikâyede kendisi paylaşır.
Veri: Open-Meteo (anahtar gerektirmez). Çıktı: cikti/hava-hikaye.jpg (her gün aynı adres) + tarihli kopya.
Kullanım: python motor/hava.py   (deneme için: python motor/hava.py ornek)
"""
import math
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tasarim import BEYAZ, KOK, TURUNCU, f  # noqa: E402

TR = ZoneInfo("Europe/Istanbul")
CIKTI = KOK / "cikti"
VW, VH = 1080, 1920
LAT, LON = 36.8969, 30.7133
AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim",
         "Kasım", "Aralık"]
GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
SARI = (255, 205, 40)
LACI = (14, 40, 72)


def durum(kod):
    """WMO hava kodu → (Türkçe ad, ikon türü)."""
    if kod == 0:
        return "Açık ve güneşli", "gunes"
    if kod in (1, 2):
        return "Parçalı bulutlu", "parcali"
    if kod == 3:
        return "Kapalı", "bulut"
    if kod in (45, 48):
        return "Sisli", "sis"
    if 51 <= kod <= 57:
        return "Çisenti", "yagmur"
    if 61 <= kod <= 67 or 80 <= kod <= 82:
        return ("Sağanak yağışlı" if kod >= 80 or kod in (65, 67) else "Yağmurlu"), "yagmur"
    if 71 <= kod <= 77 or kod in (85, 86):
        return "Karlı", "kar"
    if kod >= 95:
        return "Gök gürültülü sağanak", "firtina"
    return "Değişken", "parcali"


def veri_al():
    r = requests.get("https://api.open-meteo.com/v1/forecast", timeout=30, params={
        "latitude": LAT, "longitude": LON, "timezone": "Europe/Istanbul", "forecast_days": 1,
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,"
                 "wind_speed_10m_max,sunrise,sunset,uv_index_max",
        "hourly": "temperature_2m,weather_code,precipitation_probability", "wind_speed_unit": "kmh"})
    r.raise_for_status()
    j = r.json()
    d = {k: v[0] for k, v in j["daily"].items()}
    saatlik = []
    for i, t in enumerate(j["hourly"]["time"]):
        s = int(t[11:13])
        if s in (9, 12, 15, 18, 21):
            saatlik.append((s, round(j["hourly"]["temperature_2m"][i]), j["hourly"]["weather_code"][i],
                            j["hourly"]["precipitation_probability"][i] or 0))
    deniz = None
    try:
        m = requests.get("https://marine-api.open-meteo.com/v1/marine", timeout=30, params={
            "latitude": 36.85, "longitude": 30.75, "timezone": "Europe/Istanbul", "forecast_days": 1,
            "hourly": "sea_surface_temperature"}).json()
        vals = [v for v in m["hourly"]["sea_surface_temperature"] if v is not None]
        deniz = round(sum(vals) / len(vals)) if vals else None
    except Exception as e:  # noqa: BLE001
        print("Deniz suyu sıcaklığı alınamadı:", e)
    return {"kod": d["weather_code"], "max": round(d["temperature_2m_max"]), "min": round(d["temperature_2m_min"]),
            "yagis": d["precipitation_probability_max"] or 0, "ruzgar": round(d["wind_speed_10m_max"]),
            "dogus": d["sunrise"][11:16], "batis": d["sunset"][11:16], "uv": round(d["uv_index_max"] or 0),
            "deniz": deniz, "saatlik": saatlik}


# ---------------------------------------------------------------- ikonlar (2x çizilip küçültülür)
def ikon(tur, boyut):
    S = boyut * 2
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    def gunes(cx, cy, r):
        for i in range(8):
            a = i * math.pi / 4
            d.line((cx + math.cos(a) * r * 1.3, cy + math.sin(a) * r * 1.3,
                    cx + math.cos(a) * r * 1.75, cy + math.sin(a) * r * 1.75), fill=SARI, width=int(r * 0.22))
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=SARI)

    def bulut(cx, cy, w, renk=(255, 255, 255)):
        h = w * 0.5
        d.ellipse((cx - w * 0.5, cy - h * 0.1, cx - w * 0.05, cy + h * 0.6), fill=renk)
        d.ellipse((cx - w * 0.28, cy - h * 0.62, cx + w * 0.22, cy + h * 0.45), fill=renk)
        d.ellipse((cx + w * 0.02, cy - h * 0.3, cx + w * 0.5, cy + h * 0.6), fill=renk)
        d.rounded_rectangle((cx - w * 0.5, cy + h * 0.1, cx + w * 0.5, cy + h * 0.6), radius=int(h * 0.25), fill=renk)

    def ay(cx, cy, r):
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(250, 235, 170))
        d.ellipse((cx - r * 0.35, cy - r * 1.05, cx + r * 1.35, cy + r * 0.6), fill=(0, 0, 0, 0))

    if tur == "gunes":
        gunes(S / 2, S / 2, S * 0.24)
    elif tur == "ay":
        ay(S / 2, S / 2, S * 0.3)
    elif tur == "ay_parcali":
        ay(S * 0.62, S * 0.36, S * 0.2)
        bulut(S * 0.45, S * 0.55, S * 0.72)
    elif tur == "parcali":
        gunes(S * 0.62, S * 0.36, S * 0.17)
        bulut(S * 0.45, S * 0.55, S * 0.72)
    elif tur in ("bulut", "sis"):
        bulut(S * 0.6, S * 0.38, S * 0.5, (205, 220, 232))
        bulut(S * 0.45, S * 0.52, S * 0.75)
        if tur == "sis":
            for i in range(3):
                y = S * (0.78 + i * 0.07)
                d.line((S * 0.18, y, S * 0.82, y), fill=(235, 240, 245), width=int(S * 0.03))
    elif tur in ("yagmur", "kar", "firtina"):
        bulut(S * 0.5, S * 0.38, S * 0.8)
        for i in range(4):
            x = S * (0.28 + i * 0.15)
            if tur == "kar":
                r = S * 0.035
                d.ellipse((x - r, S * 0.8 - r, x + r, S * 0.8 + r), fill=BEYAZ)
            elif not (tur == "firtina" and i in (1, 2)):
                d.line((x, S * 0.7, x - S * 0.05, S * 0.88), fill=(120, 200, 255), width=int(S * 0.035))
        if tur == "firtina":
            d.polygon([(S * 0.52, S * 0.62), (S * 0.4, S * 0.8), (S * 0.5, S * 0.8), (S * 0.44, S * 0.96),
                       (S * 0.62, S * 0.74), (S * 0.52, S * 0.74), (S * 0.58, S * 0.62)], fill=SARI)
    return im.resize((boyut, boyut), Image.LANCZOS)


def tavsiye(v):
    if v["yagis"] >= 50:
        return "Şemsiyeni yanına almayı unutma."
    if v["ruzgar"] >= 40:
        return "Rüzgâr sert, sahil yolunda dikkatli ol."
    if v["min"] <= 8:
        return "Sabah ve akşam serin, kalın giyin."
    if v["uv"] >= 7:
        return "Güneş güçlü, güneş kremi sür."
    if v["max"] >= 33:
        return "Çok sıcak, bol su iç ve gölgede kal."
    return "Antalya'da güzel bir gün, keyfini çıkar."


def zemin(tur):
    renkler = {"gunes": ((0, 170, 205), (0, 92, 140)), "parcali": ((0, 150, 190), (12, 70, 120)),
               "bulut": ((70, 120, 160), (24, 52, 86)), "sis": ((90, 125, 150), (30, 55, 80)),
               "yagmur": ((44, 90, 140), (14, 32, 62)), "firtina": ((40, 60, 105), (10, 18, 40)),
               "kar": ((110, 160, 200), (40, 80, 130))}
    c1, c2 = renkler.get(tur, renkler["parcali"])
    g = Image.new("RGB", (1, VH))
    for y in range(VH):
        t = y / VH
        g.putpixel((0, y), tuple(int(c1[i] * (1 - t) + c2[i] * t) for i in range(3)))
    im = g.resize((VW, VH))
    # yumuşak ışık halesi
    hale = Image.new("L", (VW, VH), 0)
    ImageDraw.Draw(hale).ellipse((VW * 0.15, 330, VW * 0.85, 1030), fill=70)
    im.paste((255, 255, 255), (0, 0), hale.filter(ImageFilter.GaussianBlur(120)))
    return im


def gorsel(v, simdi, cikis):
    ad, tur = durum(v["kod"])
    im = zemin(tur)
    d = ImageDraw.Draw(im)
    cx = VW // 2
    # üst: logo + başlık (Instagram üst çubuğunun altında)
    yol = KOK / "assets" / "logo-07-yeni.png"
    if yol.exists():
        LG = 120
        lg = Image.open(yol).convert("RGB").resize((LG, LG), Image.LANCZOS)
        m = Image.new("L", (LG, LG), 0)
        ImageDraw.Draw(m).ellipse((0, 0, LG - 1, LG - 1), fill=255)
        d.ellipse((cx - LG // 2 - 5, 225, cx + LG // 2 + 5, 235 + LG), fill=BEYAZ)
        im.paste(lg, (cx - LG // 2, 230), m)
    ef = f("Inter-Bold.otf", 34)
    etiket = "ANTALYA'DA BUGÜN HAVA"
    ew = d.textlength(etiket, font=ef) + 60
    d.rounded_rectangle((cx - ew / 2, 380, cx + ew / 2, 446), radius=33, fill=TURUNCU)
    d.text((cx, 413), etiket, font=ef, fill=BEYAZ, anchor="mm")
    d.text((cx, 490), f"{simdi.day} {AYLAR[simdi.month - 1]} {GUNLER[simdi.weekday()]}",
           font=f("Inter-SemiBold.otf", 40), fill=(225, 245, 250), anchor="mm")
    # büyük ikon + sıcaklık
    ik = ikon(tur, 330)
    im.paste(ik, (cx - 330 - 10, 560), ik)
    d.text((cx + 20, 600), f"{v['max']}°", font=f("Poppins-Bold.ttf", 210), fill=BEYAZ, anchor="la")
    d.text((cx + 34, 850), f"En düşük {v['min']}°", font=f("Inter-SemiBold.otf", 40), fill=(225, 245, 250))
    d.text((cx, 960), ad, font=f("Poppins-Bold.ttf", 66), fill=BEYAZ, anchor="mm")
    # bilgi kartları
    bilgiler = [("YAĞIŞ", f"%{v['yagis']}"), ("RÜZGÂR", f"{v['ruzgar']} km/sa")]
    bilgiler.append(("DENİZ", f"{v['deniz']}°") if v.get("deniz") is not None else ("UV", str(v["uv"])))
    kw, kh, ky = 300, 150, 1040
    for i, (bas, deger) in enumerate(bilgiler):
        x = 60 + i * (kw + 30)
        d.rounded_rectangle((x, ky, x + kw, ky + kh), radius=32, fill=(255, 255, 255, 255))
        d.text((x + kw / 2, ky + 44), bas, font=f("Inter-Bold.otf", 30), fill=(70, 110, 140), anchor="mm")
        d.text((x + kw / 2, ky + 102), deger, font=f("Poppins-Bold.ttf", 54), fill=LACI, anchor="mm")
    # saatlik şerit
    sy = 1230
    kat = Image.new("RGBA", (VW - 120, 250), (0, 0, 0, 0))
    ImageDraw.Draw(kat).rounded_rectangle((0, 0, VW - 121, 249), radius=36, fill=(0, 0, 0, 70))
    im.paste(kat, (60, sy), kat)
    n = max(1, len(v["saatlik"]))
    adim = (VW - 120) / n
    for i, (s, t, kod, yg) in enumerate(v["saatlik"]):
        x = 60 + adim * i + adim / 2
        d.text((x, sy + 38), f"{s:02d}:00", font=f("Inter-SemiBold.otf", 30), fill=(215, 235, 245), anchor="mm")
        it = durum(kod)[1]
        if s >= int(v["batis"][:2]) + 1:   # gün battıktan sonra güneş yerine ay
            it = {"gunes": "ay", "parcali": "ay_parcali"}.get(it, it)
        mi = ikon(it, 92)
        im.paste(mi, (int(x - 46), sy + 62), mi)
        d.text((x, sy + 196), f"{t}°", font=f("Poppins-Bold.ttf", 46), fill=BEYAZ, anchor="mm")
    # tavsiye + gün doğumu
    d.rounded_rectangle((60, 1510, VW - 60, 1600), radius=45, fill=SARI)
    d.text((cx, 1555), tavsiye(v), font=f("Poppins-Bold.ttf", 38), fill=LACI, anchor="mm")
    d.text((cx, 1650), f"Gün doğumu {v['dogus']}  ·  Gün batımı {v['batis']}",
           font=f("Inter-SemiBold.otf", 32), fill=(215, 235, 245), anchor="mm")
    d.text((cx, 1700), "Her sabah Antalya'nın havası  ·  @antalyacebimde", font=f("Inter-Bold.otf", 30),
           fill=SARI, anchor="mm")
    im.save(cikis, "JPEG", quality=93)


def main():
    simdi = datetime.now(TR)
    CIKTI.mkdir(exist_ok=True)
    if len(sys.argv) > 1 and sys.argv[1] == "ornek":
        v = {"kod": 61, "max": 17, "min": 9, "yagis": 70, "ruzgar": 28, "dogus": "07:52", "batis": "17:31",
             "uv": 2, "deniz": 19, "saatlik": [(9, 12, 3, 40), (12, 16, 61, 70), (15, 17, 80, 60), (18, 14, 2, 20),
                                               (21, 11, 0, 0)]}
    else:
        v = veri_al()
    print("Hava:", v)
    dosya = CIKTI / f"hava-{simdi:%Y%m%d}.jpg"
    gorsel(v, simdi, dosya)
    shutil.copy(dosya, CIKTI / "hava-hikaye.jpg")
    print("Hava hikâyesi hazır:", dosya.name)
    # Paylaşım kutusuna ekle (günde bir kez); iş akışı cikti/ klasörünü depoya kaydediyor
    kutu = CIKTI / "manuel"
    kutu.mkdir(exist_ok=True)
    if not list(kutu.glob(f"{simdi:%Y%m%d}-*-hava.json")) and not (len(sys.argv) > 1 and sys.argv[1] == "ornek"):
        import json
        depo = os.environ.get("GITHUB_REPOSITORY", "cellistbeyy/cebimde")
        (kutu / f"{simdi:%Y%m%d-%H%M%S}-hava.json").write_text(json.dumps({
            "zaman": simdi.isoformat(timespec="seconds"), "tur": "hava", "caption": "",
            "gorsel": f"https://raw.githubusercontent.com/{depo}/main/cikti/{dosya.name}"}, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
