"""Gönderi görselinden 1080x1920 Instagram hikayesi üretir."""
import math
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from tasarim import BEYAZ, TURKUAZ, KOK, YAZI, f, imza, sar, yazi_genislik

SW, SH = 1080, 1920
DEPO = os.environ.get("GITHUB_REPOSITORY", "cellistbeyy/cebimde")


CTA = "Detaylar ve güncel gelişmeler için profilimize göz at!"
SARI = (255, 196, 0)
KIRMIZI_ROZET = (200, 16, 30)


def _dikey_degrade(boyut, ust, alt):
    from PIL import Image as _I
    w, h = boyut
    g = _I.new("RGB", (w, h))
    px = g.load()
    for y in range(h):
        t = y / (h - 1)
        c = tuple(int(ust[i] + (alt[i] - ust[i]) * t) for i in range(3))
        for x in range(w):
            px[x, y] = c
    return g


def tanitim_olustur(gonderi_yolu, baslik, rozet="HABER", kategori=None, tur="haber", plaka="07"):
    """Gönderiyi tanıtan hikaye kartı: rozet, başlık, sarı kategori şeridi ve profile yönlendirme.
    Arka planda gönderinin bulanık hali kullanılır. Çıktı: cikti/xxx-hikaye.jpg. Ham (raw) adresini döndürür."""
    gonderi_yolu = Path(gonderi_yolu)
    arka = _dikey_degrade((SW, SH), (8, 26, 44), (0, 92, 104))
    try:
        post = Image.open(gonderi_yolu).convert("RGB")
        kapak = post.resize((SW, SH), Image.LANCZOS).filter(ImageFilter.GaussianBlur(30))
        arka = Image.blend(arka, kapak, 0.3)
    except OSError:
        pass
    d = ImageDraw.Draw(arka)
    imza(arka, 70, 70, plaka=plaka, yukseklik=84)

    # Rozet (kırmızı) ve kategori şeridi (sarı)
    rf = f("Poppins-Bold.ttf", 50)
    rw = yazi_genislik(d, rozet, rf) + 80
    d.rounded_rectangle(((SW - rw) / 2, 330, (SW + rw) / 2, 410), radius=40, fill=KIRMIZI_ROZET)
    d.text((SW / 2, 370), rozet, font=rf, fill=BEYAZ, anchor="mm")
    if kategori:
        kf = f("Inter-Bold.otf", 46)
        kw = min(yazi_genislik(d, kategori.upper(), kf) + 90, SW - 120)
        d.rounded_rectangle(((SW - kw) / 2, 445, (SW + kw) / 2, 527), radius=24, fill=SARI)
        d.text((SW / 2, 486), kategori.upper(), font=kf, fill=YAZI, anchor="mm")

    # Başlık: sığana kadar küçülterek ortalanır
    boy = 110
    while boy > 60:
        bf = f("Poppins-Bold.ttf", boy)
        satirlar = sar(d, baslik, bf, 900)
        if len(satirlar) <= 6:
            break
        boy -= 6
    satir_y = 640
    for satir in satirlar:
        d.text((SW / 2, satir_y), satir, font=bf, fill=BEYAZ, anchor="mm")
        satir_y += int(boy * 1.12)

    # Profile yönlendirme butonu
    cf = f("Poppins-Bold.ttf", 44)
    cta_satir = sar(d, CTA, cf, 640)
    cy = 1420
    yukseklik = 80 + 56 * len(cta_satir)
    d.rounded_rectangle((80, cy, SW - 80, cy + yukseklik), radius=yukseklik // 2, fill=BEYAZ)
    d.ellipse((120, cy + yukseklik / 2 - 46, 212, cy + yukseklik / 2 + 46), fill=TURKUAZ)
    oy = cy + yukseklik / 2
    d.line([(144, oy), (190, oy)], fill=BEYAZ, width=12)
    d.polygon([(200, oy), (176, oy - 22), (176, oy + 22)], fill=BEYAZ)
    for i, satir in enumerate(cta_satir):
        d.text((260, cy + 40 + i * 56 + 28), satir, font=cf, fill=YAZI, anchor="lm")

    # Alt dalga ve hesap adı
    dalga = [(0, 1700)] + [(x, 1700 + int(28 * math.sin(x / 110))) for x in range(0, SW + 1, 20)] + [(SW, SH), (0, SH)]
    d.polygon(dalga, fill=TURKUAZ)
    d.text((SW / 2, 1820), "@antalyacebimde", font=f("Inter-Medium.otf", 40), fill=BEYAZ, anchor="mm")

    cikis = gonderi_yolu.with_name(gonderi_yolu.stem + "-hikaye.jpg")
    arka.save(cikis, "JPEG", quality=90)
    return f"https://raw.githubusercontent.com/{DEPO}/main/cikti/{cikis.name}"


def olustur(gonderi_yolu, tur="genel", plaka="07", baslik=None, rozet="HABER", kategori=None):
    """gonderi_yolu: cikti/xxx.jpg -> cikti/xxx-hikaye.jpg; ham (raw) adresini döndürür.
    baslik verilirse gönderiyi tanıtan kart (başlık + profile yönlendirme) üretilir."""
    if baslik:
        return tanitim_olustur(gonderi_yolu, baslik, rozet=rozet, kategori=kategori, tur=tur, plaka=plaka)
    gonderi_yolu = Path(gonderi_yolu)
    post = Image.open(gonderi_yolu).convert("RGB")
    # Arka plan: gönderinin bulanık, koyulaştırılmış hali
    arka = post.resize((SW, int(post.height * SW / post.width) * 2 // 1), Image.LANCZOS)
    arka = arka.resize((SW, SH), Image.LANCZOS).filter(ImageFilter.GaussianBlur(40))
    renk = {"haber": (90, 4, 12), "magazin": (50, 14, 96)}.get(tur, tuple(int(c * 0.55) for c in TURKUAZ))
    arka = Image.blend(arka, Image.new("RGB", (SW, SH), renk), 0.55)

    # Gönderiyi ortaya, gölgeli ve yuvarlatılmış köşeli yerleştir
    gen = 940
    yuk = int(post.height * gen / post.width)
    post = post.resize((gen, yuk), Image.LANCZOS)
    x, y = (SW - gen) // 2, (SH - yuk) // 2 + 20
    golge = Image.new("L", (SW, SH), 0)
    ImageDraw.Draw(golge).rounded_rectangle((x + 6, y + 16, x + gen + 6, y + yuk + 16), radius=34, fill=170)
    arka.paste(Image.new("RGB", (SW, SH), (0, 0, 0)), (0, 0), golge.filter(ImageFilter.GaussianBlur(22)))
    maske = Image.new("L", (gen, yuk), 0)
    ImageDraw.Draw(maske).rounded_rectangle((0, 0, gen - 1, yuk - 1), radius=34, fill=255)
    arka.paste(post, (x, y), maske)

    d = ImageDraw.Draw(arka)
    imza(arka, 70, 120, plaka=plaka, yukseklik=72)
    etiket = "YENİ GÖNDERİ"
    ef = f("Inter-Bold.otf", 28)
    ew = d.textlength(etiket, font=ef) + 48
    d.rounded_rectangle((SW - 70 - ew, 128, SW - 70, 184), radius=28, fill=BEYAZ)
    d.text((SW - 70 - ew / 2, 156), etiket, font=ef, fill={"haber": (200, 16, 30), "magazin": (219, 39, 119)}.get(tur, TURKUAZ), anchor="mm")
    d.text((SW / 2, y + yuk + 110), "Detaylar profilde", font=f("Poppins-Bold.ttf", 44), fill=BEYAZ, anchor="mm")
    d.text((SW / 2, y + yuk + 168), "@antalyacebimde", font=f("Inter-Medium.otf", 32), fill=(235, 235, 235), anchor="mm")

    cikis = gonderi_yolu.with_name(gonderi_yolu.stem + "-hikaye.jpg")
    arka.save(cikis, "JPEG", quality=90)
    return f"https://raw.githubusercontent.com/{DEPO}/main/cikti/{cikis.name}"
