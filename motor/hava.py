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
from PIL import Image, ImageDraw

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
        "latitude": LAT, "longitude": LON, "timezone": "Europe/Istanbul", "forecast_days": 6,
        "daily": "apparent_temperature_max,wind_direction_10m_dominant,relative_humidity_2m_mean,weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,"
                 "wind_speed_10m_max,sunrise,sunset,uv_index_max",
        "hourly": "temperature_2m,weather_code,precipitation_probability", "wind_speed_unit": "kmh"})
    r.raise_for_status()
    j = r.json()
    d = {k: v[0] for k, v in j["daily"].items()}
    gd = j["daily"]
    sonraki = [(datetime.fromisoformat(gd["time"][i]).weekday(), gd["weather_code"][i],
                round(gd["temperature_2m_max"][i]), round(gd["temperature_2m_min"][i]))
               for i in range(1, len(gd["time"]))]
    saatlik = []
    for i, t in enumerate(j["hourly"]["time"][:24]):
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
            "deniz": deniz, "saatlik": saatlik, "sonraki": sonraki,
            "hissedilen": round(d["apparent_temperature_max"]), "nem": round(d["relative_humidity_2m_mean"]),
            "yon": d["wind_direction_10m_dominant"]}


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
        # alta doğru hafif gölge: bulut düz görünmesin
        ust, alt = int(cy - h * 0.62), int(cy + h * 0.6) + 1
        kutu = (int(cx - w * 0.5), ust, int(cx + w * 0.5) + 1, alt)
        parca = im.crop(kutu)
        gecis = Image.linear_gradient("L").resize(parca.size).point(lambda a: a * 2 // 5)
        golge = Image.new("RGBA", parca.size, (120, 150, 190, 255))
        yeni_ = Image.composite(golge, parca, gecis)
        yeni_.putalpha(parca.getchannel("A"))
        beyaz_mi = parca.convert("RGB").convert("L").point(lambda a: 255 if a > 190 else 0)
        im.paste(yeni_, kutu[:2], beyaz_mi)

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


KISA_GUN = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]
YONLER = ["Kuzey", "Kuzeydoğu", "Doğu", "Güneydoğu", "Güney", "Güneybatı", "Batı", "Kuzeybatı"]
PANEL, CIZGI, ACIK = (10, 52, 88, 218), (110, 205, 250, 255), (215, 238, 250)


def zemin(tur, simdi):
    """O günün havasına uyan sayfa sahibi tasarımı (assets/sablon/hava-*.jpg)."""
    ad = {"kar": "bulut"}.get(tur, tur)
    if ad == "firtina" and simdi.toordinal() % 2:
        ad = "firtina2"
    return Image.open(KOK / "assets" / "sablon" / f"hava-{ad}.jpg").convert("RGBA")


def gorsel(v, simdi, cikis):
    ad, tur = durum(v["kod"])
    im = zemin(tur, simdi)
    kat = Image.new("RGBA", im.size, (0, 0, 0, 0))
    k = ImageDraw.Draw(kat)
    k.rounded_rectangle((40, 300, 1040, 1420), radius=74, fill=PANEL, outline=CIZGI, width=5)
    im.alpha_composite(kat)
    kat = Image.new("RGBA", im.size, (0, 0, 0, 0))   # iç kutular ayrı katman: paneli delmesin
    k = ImageDraw.Draw(kat)
    for kutu in ((76, 872, 1004, 1016), (76, 1034, 1004, 1168), (76, 1186, 1004, 1390)):
        k.rounded_rectangle(kutu, radius=48, fill=(255, 255, 255, 22), outline=(150, 220, 255, 120), width=3)
    im.alpha_composite(kat)
    d = ImageDraw.Draw(im)

    def yaz(x, y, metin, boyut, renk=BEYAZ, ad_="Poppins-Bold.ttf", capa="mm"):
        d.text((x, y), metin, font=f(ad_, boyut), fill=renk, anchor=capa)

    def ince(x, y, metin, boyut, capa="mm", renk=ACIK):
        yaz(x, y, metin, boyut, renk, "Inter-SemiBold.otf", capa)

    def koy(im_ikon, x, y):
        im.alpha_composite(im_ikon, (int(x), int(y)))

    # tarih ve şehir
    tarih = f"{simdi.day:02d} {AYLAR[simdi.month - 1]} {GUNLER[simdi.weekday()]}"
    tw = d.textlength(tarih, font=f("Poppins-Bold.ttf", 40))
    d.rounded_rectangle((80, 338, 80 + tw + 70, 418), radius=40, outline=CIZGI, width=3)
    yaz(115, 378, tarih, 40, capa="lm")
    d.rounded_rectangle((748, 338, 1000, 418), radius=40, outline=CIZGI, width=3)
    d.ellipse((778, 358, 806, 386), fill=TURUNCU)
    d.polygon([(779, 378), (805, 378), (792, 400)], fill=TURUNCU)
    d.ellipse((787, 367, 797, 377), fill=BEYAZ)
    yaz(900, 378, "Antalya", 40)
    # büyük ikon + sıcaklık
    koy(ikon(tur, 400), 90, 445)
    d.line((535, 470, 535, 830), fill=(190, 225, 245), width=3)
    yaz(780, 565, f"{v['max']}°C", 170)
    kisa = ad if len(ad) <= 16 else {"firtina": "Fırtınalı"}.get(tur, ad)
    boyut = 70
    while d.textlength(kisa, font=f("Poppins-Bold.ttf", boyut)) > 440:
        boyut -= 2
    yaz(780, 710, kisa, boyut)
    d.line((630, 765, 930, 765), fill=SARI, width=8)
    ince(780, 815, f"Hissedilen: {v['hissedilen']}°C", 38)
    # en yüksek / en düşük / yağış
    for i, (bas, deger, renk) in enumerate((("En Yüksek", f"{v['max']}°C", (255, 165, 40)),
                                            ("En Düşük", f"{v['min']}°C", (90, 205, 255)),
                                            ("Yağış İhtimali", f"%{v['yagis']}", (90, 205, 255)))):
        x = 100 + i * 304
        if i < 2:
            d.rounded_rectangle((x + 14, 902, x + 36, 968), radius=11, outline=renk, width=5)
            d.ellipse((x + 6, 946, x + 44, 984), fill=renk)
            d.line((x + 25, 925, x + 25, 958), fill=renk, width=8)
        else:
            d.polygon([(x + 25, 904), (x + 4, 950), (x + 46, 950)], fill=renk)
            d.ellipse((x + 3, 932, x + 47, 978), fill=renk)
        ince(x + 66, 916, bas, 28, "lm")
        yaz(x + 66, 968, deger, 52, capa="lm")
        if i:
            d.line((x - 20, 900, x - 20, 990), fill=(150, 200, 230), width=2)
    # rüzgâr ve nem
    for y, uz in ((1070, 56), (1098, 72), (1126, 44)):
        d.line((130, y, 130 + uz, y), fill=(90, 205, 255), width=8)
        d.ellipse((130 + uz - 9, y - 9, 130 + uz + 9, y + 9), fill=(90, 205, 255))
    ince(235, 1076, "Rüzgâr", 30, "lm")
    yaz(235, 1128, f"{YONLER[int((v['yon'] + 22.5) // 45) % 8]} {v['ruzgar']} km/sa", 42, capa="lm")
    d.line((650, 1060, 650, 1142), fill=(150, 200, 230), width=2)
    d.polygon([(715, 1058), (688, 1112), (742, 1112)], fill=(90, 205, 255))
    d.ellipse((686, 1090, 744, 1146), fill=(90, 205, 255))
    yaz(715, 1118, "%", 30, LACI)
    ince(775, 1076, "Nem", 30, "lm")
    yaz(775, 1128, f"%{v['nem']}", 48, capa="lm")
    # sonraki 5 gün
    for i, (gun, kod, en_yuksek, en_dusuk) in enumerate(v["sonraki"][:5]):
        x = 76 + 928 / 5 * (i + .5)
        yaz(x, 1224, KISA_GUN[gun], 36)
        koy(ikon(durum(kod)[1], 100), x - 50, 1246)
        ust = f"{en_yuksek}°"
        alt = f" / {en_dusuk}°"
        fu, fa = f("Poppins-Bold.ttf", 34), f("Inter-SemiBold.otf", 30)
        bas = x - (d.textlength(ust, font=fu) + d.textlength(alt, font=fa)) / 2
        d.text((bas, 1360), ust, font=fu, fill=BEYAZ, anchor="lm")
        d.text((bas + d.textlength(ust, font=fu), 1360), alt, font=fa, fill=ACIK, anchor="lm")
        if i:
            d.line((76 + 928 / 5 * i, 1215, 76 + 928 / 5 * i, 1362), fill=(255, 170, 40), width=2)
    im.convert("RGB").save(cikis, "JPEG", quality=93)


def main():
    simdi = datetime.now(TR)
    CIKTI.mkdir(exist_ok=True)
    if len(sys.argv) > 1 and sys.argv[1] == "ornek":
        v = {"kod": 61, "max": 17, "min": 9, "yagis": 70, "ruzgar": 28, "dogus": "07:52", "batis": "17:31",
             "uv": 2, "deniz": 19, "saatlik": [(9, 12, 3, 40), (12, 16, 61, 70), (15, 17, 80, 60), (18, 14, 2, 20),
                                               (21, 11, 0, 0)],
             "hissedilen": 16, "nem": 78, "yon": 10,
             "sonraki": [(6, 61, 17, 12), (0, 2, 18, 11), (1, 2, 19, 11), (2, 0, 20, 12), (3, 95, 16, 10)]}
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
    if not (len(sys.argv) > 1 and sys.argv[1] == "ornek"):   # uygulamada yalnız bugünün havası kalsın
        for eski in [*kutu.glob("*-hava.json"), *CIKTI.glob("hava-2*.jpg")]:
            if f"{simdi:%Y%m%d}" not in eski.name:
                eski.unlink()
    if not list(kutu.glob(f"{simdi:%Y%m%d}-*-hava.json")) and not (len(sys.argv) > 1 and sys.argv[1] == "ornek"):
        import json
        depo = os.environ.get("GITHUB_REPOSITORY", "cellistbeyy/cebimde")
        (kutu / f"{simdi:%Y%m%d-%H%M%S}-hava.json").write_text(json.dumps({
            "zaman": simdi.isoformat(timespec="seconds"), "tur": "hava", "caption": "",
            "gorsel": f"https://raw.githubusercontent.com/{depo}/main/cikti/{dosya.name}"}, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
