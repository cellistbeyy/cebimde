"""Gönderi görselinden 1080x1920 Instagram hikayesi üretir."""
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from tasarim import BEYAZ, TURKUAZ, f, imza

SW, SH = 1080, 1920
DEPO = os.environ.get("GITHUB_REPOSITORY", "cellistbeyy/cebimde")


def olustur(gonderi_yolu, tur="genel", plaka="07"):
    """gonderi_yolu: cikti/xxx.jpg -> cikti/xxx-hikaye.jpg; ham (raw) adresini döndürür."""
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
