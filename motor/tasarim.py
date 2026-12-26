"""Cebimde gönderi şablonları: 1080x1350 (4:5) JPEG üretir."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

KOK = Path(__file__).resolve().parent.parent
FONT = KOK / "fonts"
W, H = 1080, 1350

# Marka sloganı: yazımı tek yerden değiştirmek için
SLOGAN_UST = "Antalya'da yaşıyorsan,"
SLOGAN_ALT = "Antalya cebinde olmalı."

TURKUAZ = (0, 166, 180)
KOYU = (0, 92, 104)
TURUNCU = (255, 138, 0)
BEYAZ = (255, 255, 255)
ACIK = (232, 246, 248)
YAZI = (22, 48, 56)
GRI = (96, 120, 128)


def f(ad, boyut):
    return ImageFont.truetype(str(FONT / ad), boyut)


def yazi_genislik(d, metin, font):
    return d.textlength(metin, font=font)


def sar(d, metin, font, genislik):
    """Metni verilen genişliğe sığacak satırlara böler."""
    satirlar, satir = [], ""
    for kelime in metin.split():
        aday = f"{satir} {kelime}".strip()
        if yazi_genislik(d, aday, font) <= genislik:
            satir = aday
        else:
            if satir:
                satirlar.append(satir)
            satir = kelime
    if satir:
        satirlar.append(satir)
    return satirlar


def imza(img, x, y, plaka="07", yukseklik=64):
    """Sol alt köşeye 'cep logosu + cebimde' imzası çizer."""
    logo = Image.open(KOK / "assets" / f"logo-{plaka}.png").convert("RGB")
    logo = logo.resize((yukseklik, yukseklik), Image.LANCZOS)
    maske = Image.new("L", logo.size, 0)
    ImageDraw.Draw(maske).ellipse((0, 0, yukseklik - 1, yukseklik - 1), fill=255)
    img.paste(logo, (x, y), maske)
    d = ImageDraw.Draw(img)
    font = f("Poppins-Bold.ttf", int(yukseklik * 0.62))
    tx = x + yukseklik + 16
    ty = y + yukseklik // 2
    # "cebımde": noktasız ı yazıp noktasını turuncu çiziyoruz
    on, son = "ceb", "mde"
    d.text((tx, ty), on, font=font, fill=BEYAZ, anchor="lm")
    ix = tx + yazi_genislik(d, on, font)
    d.text((ix, ty), "ı", font=font, fill=BEYAZ, anchor="lm")
    iw = yazi_genislik(d, "ı", font)
    r = yukseklik * 0.075
    cx, cy = ix + iw / 2, ty - yukseklik * 0.34
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=TURUNCU)
    d.text((ix + iw, ty), son, font=font, fill=BEYAZ, anchor="lm")


def kesinti_gonderisi(baslik_tarih, kayitlar, cikis, plaka="07", tur="elektrik", ust=None, kaynak=None):
    """
    baslik_tarih: '21 Aralık Pazartesi'
    kayitlar: [{'ilce': 'Kepez', 'mahalleler': ['Ahatlı', ...], 'saat': '09:00 – 16:00'}, ...]
    """
    img = Image.new("RGB", (W, H), TURKUAZ)
    d = ImageDraw.Draw(img)
    M = 64  # kenar boşluğu

    # Üst başlık
    if ust is None:
        ust = "YARIN ELEKTRİK KESİNTİSİ" if tur == "elektrik" else "YARIN SU KESİNTİSİ"
    if kaynak is None:
        kaynak = "Kaynak: AEDAŞ" if tur == "elektrik" else "Kaynak: ASAT"
    d.rounded_rectangle((M, 70, M + 250, 122), radius=26, fill=TURUNCU)
    d.text((M + 125, 96), "BİLGİLENDİRME", font=f("Inter-Bold.otf", 24), fill=BEYAZ, anchor="mm")
    d.text((M, 150), ust, font=f("Poppins-Bold.ttf", 66), fill=BEYAZ)
    d.text((M, 240), baslik_tarih, font=f("Poppins-Medium.ttf", 44), fill=ACIK)

    # Beyaz kart
    kart_ust, kart_alt = 330, H - 150
    d.rounded_rectangle((M - 16, kart_ust, W - M + 16, kart_alt), radius=36, fill=BEYAZ)

    x0, x1 = M + 24, W - M - 24
    y = kart_ust + 36
    ilce_f = f("Poppins-Bold.ttf", 40)
    saat_f = f("Inter-Bold.otf", 30)
    mah_f = f("Inter-Regular.otf", 29)
    sinir = kart_alt - 150
    gosterilen = 0
    for k in kayitlar:
        mah = ", ".join(k["mahalleler"])
        satirlar = sar(d, mah, mah_f, x1 - x0)
        if len(satirlar) > 2:
            satirlar = satirlar[:2]
            satirlar[-1] = satirlar[-1].rstrip(",") + " …"
        blok = 56 + len(satirlar) * 40 + 28
        if y + blok > sinir:
            break
        d.text((x0, y), k["ilce"], font=ilce_f, fill=YAZI)
        sw = yazi_genislik(d, k["saat"], saat_f) + 36
        d.rounded_rectangle((x1 - sw, y + 4, x1, y + 50), radius=23, fill=ACIK)
        d.text((x1 - sw / 2, y + 27), k["saat"], font=saat_f, fill=KOYU, anchor="mm")
        y += 60
        for s in satirlar:
            d.text((x0, y), s, font=mah_f, fill=GRI)
            y += 40
        y += 14
        d.line((x0, y, x1, y), fill=(220, 232, 235), width=2)
        y += 20
        gosterilen += 1

    kalanlar = [k["ilce"] for k in kayitlar[gosterilen:]]
    not_f = f("Inter-SemiBold.otf", 28)
    if kalanlar:
        satirlar = sar(d, "Ayrıca: " + ", ".join(kalanlar), not_f, x1 - x0)[:2]
        satirlar.append("Tam mahalle listesi açıklamada")
    else:
        satirlar = ["Tam mahalle listesi açıklamada"]
    ny = kart_alt - 40 - len(satirlar) * 40
    for s in satirlar:
        d.text((W / 2, ny), s, font=not_f, fill=TURKUAZ, anchor="mm")
        ny += 40

    # Alt şerit
    imza(img, M, H - 112, plaka=plaka, yukseklik=64)
    d.text((W - M, H - 92), "Her gün burada · Takip et", font=f("Inter-SemiBold.otf", 28), fill=BEYAZ, anchor="ra")
    d.text((W - M, H - 52), kaynak, font=f("Inter-Regular.otf", 24), fill=ACIK, anchor="ra")

    img.save(cikis, "JPEG", quality=90)
    return cikis



def haber_gonderisi(kategori, baslik, ozet, kaynak, cikis, plaka="07", son_dakika=False):
    """Haber kartı: üstte kategori ve büyük başlık, beyaz kartta özet."""
    img = Image.new("RGB", (W, H), TURKUAZ)
    d = ImageDraw.Draw(img)
    M = 64
    kirmizi = (226, 52, 52)
    etiket = "SON DAKİKA" if son_dakika else kategori.replace("i", "İ").replace("ı", "I").upper()
    ef = f("Inter-Bold.otf", 26)
    ew = yazi_genislik(d, etiket, ef) + 48
    d.rounded_rectangle((M, 70, M + ew, 124), radius=27, fill=kirmizi if son_dakika else TURUNCU)
    d.text((M + ew / 2, 97), etiket, font=ef, fill=BEYAZ, anchor="mm")

    # Başlık: 4 satıra sığana kadar küçült
    for boyut in (76, 70, 64, 58, 52):
        bf = f("Poppins-Bold.ttf", boyut)
        satirlar = sar(d, baslik, bf, W - 2 * M)
        if len(satirlar) <= 4:
            break
    satirlar = satirlar[:4]
    y = 160
    for s in satirlar:
        d.text((M, y), s, font=bf, fill=BEYAZ)
        y += int(boyut * 1.22)

    kart_ust = max(y + 40, 520)
    kart_alt = H - 150
    d.rounded_rectangle((M - 16, kart_ust, W - M + 16, kart_alt), radius=36, fill=BEYAZ)
    x0, x1 = M + 24, W - M - 24
    for boyut in (46, 42, 38, 34, 30):
        of = f("Inter-Regular.otf", boyut)
        osat = sar(d, ozet, of, x1 - x0)
        if kart_ust + 50 + len(osat) * boyut * 1.5 <= kart_alt - 90:
            break
    oy = kart_ust + 50
    sinir = kart_alt - 90
    for i, s in enumerate(osat):
        if oy + boyut * 1.5 > sinir:
            break
        d.text((x0, oy), s, font=of, fill=YAZI)
        oy += int(boyut * 1.5)
    d.text((x0, kart_alt - 56), f"Kaynak: {kaynak}", font=f("Inter-Medium.otf", 26), fill=GRI, anchor="lm")

    imza(img, M, H - 112, plaka=plaka, yukseklik=64)
    d.text((W - M, H - 92), "Takip et, gelişmeleri kaçırma", font=f("Inter-SemiBold.otf", 28), fill=BEYAZ, anchor="ra")
    d.text((W - M, H - 52), "Antalya'da bugün ne oluyor?", font=f("Inter-Regular.otf", 24), fill=ACIK, anchor="ra")
    img.save(cikis, "JPEG", quality=90)
    return cikis


KIRMIZI = (200, 16, 30)
KOYU_KIRMIZI = (120, 6, 16)


def _kapla(foto, gen, yuk):
    """Fotoğrafı verilen alana taşırmadan, ortalayarak doldurur."""
    oran = max(gen / foto.width, yuk / foto.height)
    f2 = foto.resize((int(foto.width * oran) + 1, int(foto.height * oran) + 1), Image.LANCZOS)
    x = (f2.width - gen) // 2
    y = max(0, (f2.height - yuk) // 3)
    return f2.crop((x, y, x + gen, y + yuk))


def haber_karti_fotolu(kategori, baslik, ozet, kaynak, cikis, foto=None, temsili=False,
                       plaka="07", son_dakika=False):
    """Kırmızı haber kartı: üstte fotoğraf, fotoğrafın üstünde başlık, altta özet."""
    img = Image.new("RGB", (W, H), KOYU_KIRMIZI)
    FY = 820  # fotoğraf alanı yüksekliği
    if foto:
        fimg = Image.open(foto).convert("RGB")
        img.paste(_kapla(fimg, W, FY), (0, 0))
    else:
        # Fotoğraf yoksa koyu kırmızıdan kırmızıya geçiş
        for yy in range(FY):
            t = yy / FY
            c = tuple(int(KIRMIZI[i] * (1 - t) + KOYU_KIRMIZI[i] * t) for i in range(3))
            ImageDraw.Draw(img).line((0, yy, W, yy), fill=c)
    # Fotoğrafın altını koyulaştıran geçiş
    gecis = Image.new("L", (1, FY))
    for yy in range(FY):
        t = max(0.0, (yy - FY * 0.25) / (FY * 0.75))
        gecis.putpixel((0, yy), int(255 * min(1.0, t ** 1.4)))
    katman = Image.new("RGB", (W, FY), KOYU_KIRMIZI)
    img.paste(katman, (0, 0), gecis.resize((W, FY)))
    # Üstte hafif karartma (etiket okunsun)
    ust = Image.new("L", (1, 220))
    for yy in range(220):
        ust.putpixel((0, yy), int(110 * (1 - yy / 220)))
    img.paste(Image.new("RGB", (W, 220), (0, 0, 0)), (0, 0), ust.resize((W, 220)))

    d = ImageDraw.Draw(img)
    M = 60
    etiket = "SON DAKİKA" if son_dakika else kategori.replace("i", "İ").replace("ı", "I").upper()
    ef = f("Inter-Bold.otf", 28)
    ew = yazi_genislik(d, etiket, ef) + 52
    if son_dakika:
        d.rounded_rectangle((M, 56, M + ew, 114), radius=29, fill=BEYAZ)
        d.ellipse((M + 20, 78, M + 34, 92), fill=KIRMIZI)
        d.text((M + ew / 2 + 10, 85), etiket, font=ef, fill=KIRMIZI, anchor="mm")
    else:
        d.rounded_rectangle((M, 56, M + ew, 114), radius=29, fill=KIRMIZI)
        d.text((M + ew / 2, 85), etiket, font=ef, fill=BEYAZ, anchor="mm")
    # Sağ üstte cep logosu
    logo = Image.open(KOK / "assets" / f"logo-{plaka}.png").convert("RGB").resize((84, 84), Image.LANCZOS)
    maske = Image.new("L", (84, 84), 0)
    ImageDraw.Draw(maske).ellipse((0, 0, 83, 83), fill=255)
    img.paste(logo, (W - M - 84, 43), maske)

    # Başlık: fotoğrafın alt kısmında, 3 satıra sığacak şekilde
    for boyut in (78, 72, 66, 60, 54):
        bf = f("Poppins-Bold.ttf", boyut)
        satirlar = sar(d, baslik, bf, W - 2 * M)
        if len(satirlar) <= 3:
            break
    satirlar = satirlar[:3]
    satir_y = int(boyut * 1.18)
    y = FY - 40 - len(satirlar) * satir_y
    # başlığın solunda kırmızı çizgi
    d.rectangle((M - 24, y + 14, M - 14, y + len(satirlar) * satir_y - 10), fill=KIRMIZI)
    # Başlığa yumuşak gölge: parlak fotoğraflarda da okunsun
    golge = Image.new("L", (W, H), 0)
    gd = ImageDraw.Draw(golge)
    gy = y
    for s in satirlar:
        gd.text((M + 3, gy + 4), s, font=bf, fill=200)
        gy += satir_y
    golge = golge.filter(ImageFilter.GaussianBlur(8))
    img.paste(Image.new("RGB", (W, H), (30, 0, 4)), (0, 0), golge)
    d = ImageDraw.Draw(img)
    d.rectangle((M - 24, y + 14, M - 14, y + len(satirlar) * satir_y - 10), fill=KIRMIZI)
    for s in satirlar:
        d.text((M, y), s, font=bf, fill=BEYAZ)
        y += satir_y
    if temsili and foto:
        d.text((W - M, 150), "Temsili görsel", font=f("Inter-Medium.otf", 22), fill=(235, 235, 235), anchor="ra")

    # Özet
    alt = H - 120
    for boyut in (40, 37, 34, 31, 28):
        of = f("Inter-Regular.otf", boyut)
        osat = sar(d, ozet, of, W - 2 * M)
        if FY + 10 + len(osat) * boyut * 1.45 <= alt - 20:
            break
    oy = FY + 10
    for s in osat:
        if oy + boyut * 1.45 > alt - 20:
            break
        d.text((M, oy), s, font=of, fill=(255, 236, 236))
        oy += int(boyut * 1.45)

    # Alt şerit
    d.rectangle((0, H - 104, W, H), fill=(90, 4, 12))
    imza(img, M, H - 84, plaka=plaka, yukseklik=64)
    d.text((W - M, H - 52), f"Kaynak: {kaynak}", font=f("Inter-Medium.otf", 26), fill=(255, 210, 210), anchor="rm")
    img.save(cikis, "JPEG", quality=90)
    return cikis


def eczane_gonderisi(alt_baslik, kayitlar, cikis, plaka="07"):
    """Nöbetçi eczane kartı. kayitlar: [{'ilce': 'Kepez', 'eczaneler': [{'ad','tel','adres'}]}]"""
    ECZ_KIRMIZI = (214, 32, 48)
    img = Image.new("RGB", (W, H), TURKUAZ)
    d = ImageDraw.Draw(img)
    M = 64
    d.rounded_rectangle((M, 64, M + 56, 120), radius=14, fill=ECZ_KIRMIZI)
    d.text((M + 28, 92), "E", font=f("Poppins-Bold.ttf", 38), fill=BEYAZ, anchor="mm")
    etiket = "NÖBETÇİ ECZANELER"
    ef = f("Inter-Bold.otf", 24)
    ew = yazi_genislik(d, etiket, ef) + 44
    d.rounded_rectangle((M + 72, 66, M + 72 + ew, 118), radius=26, fill=BEYAZ)
    d.text((M + 72 + ew / 2, 92), etiket, font=ef, fill=ECZ_KIRMIZI, anchor="mm")
    d.text((M, 136), "BU GECE AÇIK", font=f("Poppins-Bold.ttf", 62), fill=BEYAZ)
    d.text((M, 218), alt_baslik, font=f("Poppins-Medium.ttf", 34), fill=ACIK)

    kart_ust, kart_alt = 284, H - 140
    d.rounded_rectangle((M - 16, kart_ust, W - M + 16, kart_alt), radius=36, fill=BEYAZ)
    x0, x1 = M + 16, W - M - 16
    ilce_f = f("Poppins-Bold.ttf", 30)
    ad_f = f("Inter-SemiBold.otf", 27)
    tel_f = f("Inter-Medium.otf", 26)
    not_f = f("Inter-SemiBold.otf", 24)

    # Önce altta kaç satırlık not gerektiğini kestirmek için yerleşimi iki kez dene
    def yerlestir(ciz):
        y = kart_ust + 26
        gosterilen = 0
        for k in kayitlar:
            blok = 46 + len(k["eczaneler"]) * 37 + 12
            kalan = [x["ilce"] for x in kayitlar[gosterilen + 1:]]
            not_sat = len(sar(d, "Diğer ilçeler: " + ", ".join(kalan), not_f, x1 - x0)) + 1 if kalan else 1
            if y + blok > kart_alt - 30 - not_sat * 34:
                break
            if ciz:
                d.ellipse((x0, y + 13, x0 + 14, y + 27), fill=ECZ_KIRMIZI)
                d.text((x0 + 24, y), k["ilce"], font=ilce_f, fill=YAZI)
            y += 46
            for e in k["eczaneler"]:
                if ciz:
                    ad = e["ad"]
                    tw = yazi_genislik(d, e["tel"], tel_f) if e["tel"] else 0
                    while yazi_genislik(d, ad, ad_f) > (x1 - x0 - 24) - tw - 20 and len(ad) > 4:
                        ad = ad.rstrip("…")[:-1].rstrip() + "…"
                    d.text((x0 + 24, y), ad, font=ad_f, fill=YAZI)
                    if e["tel"]:
                        d.text((x1, y + 1), e["tel"], font=tel_f, fill=GRI, anchor="ra")
                y += 37
            y += 12
            gosterilen += 1
        return gosterilen

    gosterilen = yerlestir(ciz=True)
    kalanlar = [k["ilce"] for k in kayitlar[gosterilen:]]
    satirlar = sar(d, "Diğer ilçeler: " + ", ".join(kalanlar), not_f, x1 - x0) if kalanlar else []
    satirlar.append("Adresler ve tüm liste açıklamada 👇".replace(" 👇", ""))
    ny = kart_alt - 26 - len(satirlar) * 34 + 17
    d.line((x0, ny - 30, x1, ny - 30), fill=(220, 232, 235), width=2)
    for s_ in satirlar:
        d.text((W / 2, ny), s_, font=not_f, fill=TURKUAZ, anchor="mm")
        ny += 34

    imza(img, M, H - 104, plaka=plaka, yukseklik=60)
    d.text((W - M, H - 86), "Her akşam burada · Takip et", font=f("Inter-SemiBold.otf", 28), fill=BEYAZ, anchor="ra")
    d.text((W - M, H - 48), "Kaynak: Antalya Eczacı Odası", font=f("Inter-Regular.otf", 24), fill=ACIK, anchor="ra")
    img.save(cikis, "JPEG", quality=90)
    return cikis


MOR = (76, 29, 149)
PEMBE = (219, 39, 119)
KOYU_MOR = (40, 12, 78)


def magazin_karti(etiket, baslik, ozet, kaynak, cikis, unlu="", foto=None, plaka="07"):
    """Magazin & Yaşam kartı: pembe-mor; ünlü varsa adı dev yazıyla görselin yıldızı."""
    img = Image.new("RGB", (W, H), KOYU_MOR)
    FY = 760
    if foto:
        img.paste(_kapla(Image.open(foto).convert("RGB"), W, FY), (0, 0))
        # Fotoğrafı mor tona çek (marka rengi, temsili olduğu belli olsun)
        ton = Image.new("RGB", (W, FY), MOR)
        img.paste(Image.blend(img.crop((0, 0, W, FY)), ton, 0.35), (0, 0))
    else:
        for yy in range(FY):
            t = yy / FY
            c = tuple(int(PEMBE[i] * (1 - t) + MOR[i] * t) for i in range(3))
            ImageDraw.Draw(img).line((0, yy, W, yy), fill=c)
    gecis = Image.new("L", (1, FY))
    for yy in range(FY):
        t = max(0.0, (yy - FY * 0.3) / (FY * 0.7))
        gecis.putpixel((0, yy), int(255 * min(1.0, t ** 1.3)))
    img.paste(Image.new("RGB", (W, FY), KOYU_MOR), (0, 0), gecis.resize((W, FY)))
    ust = Image.new("L", (1, 200))
    for yy in range(200):
        ust.putpixel((0, yy), int(120 * (1 - yy / 200)))
    img.paste(Image.new("RGB", (W, 200), (0, 0, 0)), (0, 0), ust.resize((W, 200)))

    d = ImageDraw.Draw(img)
    M = 60
    et = etiket.replace("i", "İ").replace("ı", "I").upper()
    ef = f("Inter-Bold.otf", 28)
    ew = yazi_genislik(d, et, ef) + 52
    d.rounded_rectangle((M, 56, M + ew, 114), radius=29, fill=PEMBE)
    d.text((M + ew / 2, 85), et, font=ef, fill=BEYAZ, anchor="mm")
    logo = Image.open(KOK / "assets" / f"logo-{plaka}.png").convert("RGB").resize((84, 84), Image.LANCZOS)
    maske = Image.new("L", (84, 84), 0)
    ImageDraw.Draw(maske).ellipse((0, 0, 83, 83), fill=255)
    img.paste(logo, (W - M - 84, 43), maske)
    if foto:
        d.text((W - M, 150), "Temsili görsel", font=f("Inter-Medium.otf", 22), fill=(235, 225, 245), anchor="ra")

    # Yerleşim: ünlü adı (dev) + başlık, ya da yalnız başlık (büyük)
    y_alt = FY + 40
    bloklar = []
    if unlu:
        for boyut in (128, 116, 104, 92, 80, 70):
            uf = f("Poppins-Bold.ttf", boyut)
            us = sar(d, unlu.replace("i", "İ").replace("ı", "I").upper(), uf, W - 2 * M)
            if len(us) <= 2:
                break
        bloklar.append((us[:2], uf, int(boyut * 1.02), PEMBE_ACIK))
        for boyut in (46, 42, 38, 34):
            bf = f("Poppins-Bold.ttf", boyut)
            bs = sar(d, baslik, bf, W - 2 * M)
            if len(bs) <= 2:
                break
        bloklar.append((bs[:2], bf, int(boyut * 1.2), BEYAZ))
    else:
        for boyut in (76, 70, 64, 58, 52):
            bf = f("Poppins-Bold.ttf", boyut)
            bs = sar(d, baslik, bf, W - 2 * M)
            if len(bs) <= 3:
                break
        bloklar.append((bs[:3], bf, int(boyut * 1.16), BEYAZ))
    toplam = sum(len(s) * a for s, _, a, _ in bloklar) + 10 * (len(bloklar) - 1)
    y = y_alt - toplam
    golge = Image.new("L", (W, H), 0)
    gd = ImageDraw.Draw(golge)
    gy = y
    for satirlar, font, aralik, _ in bloklar:
        for s_ in satirlar:
            gd.text((M + 3, gy + 4), s_, font=font, fill=190)
            gy += aralik
        gy += 10
    img.paste(Image.new("RGB", (W, H), (20, 0, 30)), (0, 0), golge.filter(ImageFilter.GaussianBlur(9)))
    d = ImageDraw.Draw(img)
    for satirlar, font, aralik, renk in bloklar:
        for s_ in satirlar:
            d.text((M, y), s_, font=font, fill=renk)
            y += aralik
        y += 10

    # Özet
    alt = H - 120
    for boyut in (38, 35, 32, 29, 27):
        of = f("Inter-Regular.otf", boyut)
        osat = sar(d, ozet, of, W - 2 * M)
        if y_alt + 44 + len(osat) * boyut * 1.45 <= alt - 16:
            break
    oy = y_alt + 44
    for s_ in osat:
        if oy + boyut * 1.45 > alt - 16:
            break
        d.text((M, oy), s_, font=of, fill=(240, 228, 250))
        oy += int(boyut * 1.45)

    d.rectangle((0, H - 104, W, H), fill=(30, 8, 58))
    d.rectangle((0, H - 104, W, H - 98), fill=PEMBE)
    imza(img, M, H - 84, plaka=plaka, yukseklik=64)
    d.text((W - M, H - 52), f"Kaynak: {kaynak}", font=f("Inter-Medium.otf", 26), fill=(235, 210, 245), anchor="rm")
    img.save(cikis, "JPEG", quality=90)
    return cikis


PEMBE_ACIK = (255, 170, 214)

if __name__ == "__main__":
    ornek = [
        {"ilce": "Kepez", "mahalleler": ["Ahatlı", "Göksu", "Habibler", "Varsak Karşıyaka"], "saat": "09:00 – 16:00"},
        {"ilce": "Muratpaşa", "mahalleler": ["Fener", "Güzeloba", "Yeşilbahçe"], "saat": "10:00 – 15:30"},
        {"ilce": "Alanya", "mahalleler": ["Kestel", "Mahmutlar", "Oba", "Tosmur", "Cikcilli", "Avsallar", "Konaklı"], "saat": "08:30 – 16:30"},
        {"ilce": "Konyaaltı", "mahalleler": ["Sarısu", "Liman"], "saat": "00:30 – 07:30"},
        {"ilce": "Serik", "mahalleler": ["Belek", "Kadriye"], "saat": "09:30 – 18:00"},
        {"ilce": "Manavgat", "mahalleler": ["Side", "Kızılağaç"], "saat": "09:00 – 16:00"},
        {"ilce": "Kumluca", "mahalleler": ["Göksu"], "saat": "09:00 – 16:00"},
    ]
    kesinti_gonderisi("21 Aralık Pazartesi", ornek, KOK / "ornekler" / "ornek-kesinti.jpg")
    print("tamam")


def _buyuk(s):
    return s.replace("i", "İ").replace("ı", "I").upper()


def haber_karti_v2(spot, baslik, kaynak, cikis, foto=None, temsili=False, plaka="07",
                   son_dakika=False, renk="kirmizi"):
    """Tam ekran fotoğraf + alta doğru marka rengine geçiş + üst başlık (spot) + büyük başlık.
    Görselde özet yok; özet açıklamada."""
    renkler = {"kirmizi": ((120, 8, 22), (176, 18, 34)), "lacivert": ((10, 30, 58), (18, 52, 96))}
    koyu, orta = renkler.get(renk, renkler["kirmizi"])
    img = Image.new("RGB", (W, H), koyu)
    if foto:
        img.paste(_kapla(Image.open(foto).convert("RGB"), W, H), (0, 0))
    else:
        # Fotoğraf yoksa boş kalmasın: halkalı desen + büyük soluk cep logosu
        d0 = ImageDraw.Draw(img)
        cx, cy = W / 2, H * 0.36
        import math
        rmax = math.hypot(W, H) * 0.6
        for r in range(int(rmax), 0, -6):
            t = r / rmax
            d0.ellipse((cx - r, cy - r, cx + r, cy + r),
                       fill=tuple(int(orta[i] * (1 - t) + koyu[i] * t) for i in range(3)))
        desen = Image.new("L", (W, H), 0)
        dd = ImageDraw.Draw(desen)
        for i, r in enumerate(range(140, 900, 70)):
            dd.ellipse((cx - r, cy - r, cx + r, cy + r), outline=34 if i % 2 else 20, width=3)
        img.paste((255, 255, 255), (0, 0), desen)
        cep_yol = KOK / "assets" / f"logo-{plaka}-cep.png"
        if cep_yol.exists():
            cep = Image.open(cep_yol).convert("RGBA")
            cep = cep.crop(cep.getbbox())
            cep.thumbnail((470, 470), Image.LANCZOS)
            a_ = cep.getchannel("A").point(lambda v: int(v * 0.22))
            img.paste(cep.convert("RGB"), (int(cx - cep.width / 2), int(cy - cep.height / 2)), a_)
    d = ImageDraw.Draw(img)
    M, SOL = 64, 104  # SOL: dikey şeridin sağında metin başlangıcı

    # Başlık ölçüsü (önce hesapla, geçişi ona göre başlat)
    gen = W - SOL - M
    for boyut in (84, 78, 72, 66, 60, 56):
        bf = f("Poppins-Bold.ttf", boyut)
        satirlar = sar(d, baslik, bf, gen)
        if len(satirlar) <= 4:
            break
    satirlar = satirlar[:4]
    sy = int(boyut * 1.14)
    alt_bosluk = 112
    baslik_y = H - alt_bosluk - len(satirlar) * sy
    spot_y = baslik_y - 62

    # Geçiş: spotun biraz üstünden başlayıp tamamen marka rengine
    bas = max(int(H * 0.38), spot_y - 330)
    gecis = Image.new("L", (1, H), 0)
    for yy in range(bas, H):
        t = min(1.0, (yy - bas) / (spot_y + 40 - bas))
        gecis.putpixel((0, yy), int(255 * (t ** 1.25) * (0.97 if yy < spot_y + 40 else 1)))
    img.paste(Image.new("RGB", (W, H), koyu), (0, 0), gecis.resize((W, H)))
    # üstte hafif karartma (logo, etiket okunsun)
    ust = Image.new("L", (1, 240))
    for yy in range(240):
        ust.putpixel((0, yy), int(120 * (1 - yy / 240) ** 1.5))
    img.paste(Image.new("RGB", (W, 240), (0, 0, 0)), (0, 0), ust.resize((W, 240)))
    d = ImageDraw.Draw(img)

    # Sol dikey beyaz şerit: konum işareti + ANTALYA CEBİMDE
    sx0, sx1 = 26, 70
    sy0, sy1 = spot_y - 8, H - alt_bosluk + 10
    d.rounded_rectangle((sx0, sy0, sx1, sy1), radius=22, fill=BEYAZ)
    il = {"07": "ANTALYA"}.get(plaka, "")
    yazi = f"{il} CEBİMDE".strip()
    tf = f("Poppins-Bold.ttf", 22)
    tw = int(d.textlength(yazi, font=tf)) + 8
    t_img = Image.new("RGBA", (tw, 34), (0, 0, 0, 0))
    ImageDraw.Draw(t_img).text((4, 17), yazi, font=tf, fill=koyu, anchor="lm")
    t_img = t_img.rotate(90, expand=True)
    orta_x = (sx0 + sx1) // 2
    ty = sy0 + 24
    if ty + t_img.height < sy1 - 46:
        img.paste(t_img, (orta_x - t_img.width // 2, ty), t_img)
    # konum iğnesi (altta)
    px, py = orta_x, sy1 - 30
    d.ellipse((px - 10, py - 16, px + 10, py + 4), fill=TURUNCU)
    d.polygon([(px - 9, py - 2), (px + 9, py - 2), (px, py + 14)], fill=TURUNCU)
    d.ellipse((px - 4, py - 10, px + 4, py - 2), fill=BEYAZ)

    # Spot (üst başlık)
    spot = _buyuk(spot or "")[:48]
    sf = f("Poppins-Bold.ttf", 30)
    if spot:
        d.text((SOL, spot_y + 2), spot, font=sf, fill=(255, 196, 60))
    # Başlık (gölgeli)
    golge = Image.new("L", (W, H), 0)
    gd = ImageDraw.Draw(golge)
    for i, s in enumerate(satirlar):
        gd.text((SOL + 3, baslik_y + i * sy + 4), s, font=bf, fill=170)
    img.paste(Image.new("RGB", (W, H), (0, 0, 0)), (0, 0), golge.filter(ImageFilter.GaussianBlur(7)))
    d = ImageDraw.Draw(img)
    for i, s in enumerate(satirlar):
        d.text((SOL, baslik_y + i * sy), s, font=bf, fill=BEYAZ)

    # Alt satır: kaynak · temsili
    kaynak = kaynak if len(kaynak) <= 26 else kaynak[:25].rstrip() + "…"
    alt = f"Kaynak: {kaynak}"
    if temsili and foto:
        d.text((W - M, 158 if son_dakika else 72), "Temsili görsel", font=f("Inter-Medium.otf", 22),
               fill=(235, 235, 235), anchor="ra")
    d.text((SOL, H - 56), alt, font=f("Inter-Medium.otf", 24), fill=(255, 255, 255, 190), anchor="lm")
    d.text((W - M, H - 56), "Takip et · @antalyacebimde" if plaka == "07" else "", font=f("Inter-SemiBold.otf", 24),
           fill=(255, 196, 60), anchor="rm")

    # Sol üst: yuvarlak logo
    yol = KOK / "assets" / f"logo-{plaka}-yeni.png"
    if not yol.exists():
        yol = KOK / "assets" / f"logo-{plaka}.png"
    LG = 124
    logo = Image.open(yol).convert("RGB").resize((LG, LG), Image.LANCZOS)
    m = Image.new("L", (LG, LG), 0)
    ImageDraw.Draw(m).ellipse((0, 0, LG - 1, LG - 1), fill=255)
    d.ellipse((M - 34, 36, M - 34 + LG + 8, 36 + LG + 8), fill=BEYAZ)
    img.paste(logo, (M - 30, 40), m)
    # Sağ üst: SON DAKİKA
    if son_dakika:
        ef = f("Inter-Bold.otf", 30)
        ew = d.textlength("SON DAKİKA", font=ef) + 70
        d.rounded_rectangle((W - M - ew, 66, W - M, 130), radius=32, fill=(226, 20, 36))
        d.ellipse((W - M - ew + 24, 90, W - M - ew + 40, 106), fill=BEYAZ)
        d.text((W - M - ew / 2 + 14, 98), "SON DAKİKA", font=ef, fill=BEYAZ, anchor="mm")
    img.save(cikis, "JPEG", quality=90)
    return cikis


def son_dakika_karti(baslik, kaynak, cikis, saat="", etiket="TÜRKİYE GENELİ", plaka="07"):
    """Türkiye geneli önemli gelişmeler için fotoğrafsız, kırmızı SON DAKİKA kartı."""
    import math
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    # Işıklı kırmızı zemin: ortası parlak, kenarlar koyu
    cx, cy = W / 2, H * 0.40
    rmax = math.hypot(W, H) * 0.62
    for r in range(int(rmax), 0, -6):
        t = r / rmax
        c = (int(232 - 132 * t), int(28 - 22 * t), int(40 - 28 * t))
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=c)
    # İnce yayın halkaları ve nokta ızgarası (desen)
    desen = Image.new("L", (W, H), 0)
    dd = ImageDraw.Draw(desen)
    for i, r in enumerate(range(120, 900, 70)):
        dd.ellipse((cx - r, cy - r, cx + r, cy + r), outline=38 if i % 2 else 22, width=3)
    for x in range(30, W, 46):
        for y in range(30, H, 46):
            dd.ellipse((x - 2, y - 2, x + 2, y + 2), fill=30)
    img.paste((255, 255, 255), (0, 0), desen.filter(ImageFilter.GaussianBlur(0.6)))
    d = ImageDraw.Draw(img)
    M = 64

    # SON DAKİKA
    sf = f("Poppins-Bold.ttf", 138)
    golge = Image.new("L", (W, H), 0)
    ImageDraw.Draw(golge).text((W / 2 + 6, 372), "SON DAKİKA", font=sf, fill=170, anchor="mm")
    img.paste((60, 0, 6), (0, 0), golge.filter(ImageFilter.GaussianBlur(10)))
    d = ImageDraw.Draw(img)
    d.text((W / 2, 364), "SON DAKİKA", font=sf, fill=BEYAZ, anchor="mm")
    # Canlı nokta + etiket
    ef = f("Inter-Bold.otf", 30)
    ew = d.textlength(etiket, font=ef) + 74
    ex = (W - ew) / 2
    d.rounded_rectangle((ex, 470, ex + ew, 530), radius=30, fill=BEYAZ)
    d.ellipse((ex + 24, 492, ex + 40, 508), fill=(226, 20, 36))
    d.text((ex + 50 + (ew - 74) / 2, 500), etiket, font=ef, fill=(160, 10, 24), anchor="mm")

    # Başlık: beyaz panel içinde koyu kırmızı
    pg = W - 2 * M
    for boyut in (66, 60, 56, 52, 48, 44):
        bf = f("Poppins-Bold.ttf", boyut)
        satirlar = sar(d, baslik, bf, pg - 80)
        if len(satirlar) <= 5:
            break
    satirlar = satirlar[:5]
    sy = int(boyut * 1.2)
    ph = len(satirlar) * sy + 90
    py = 600 + max(0, (560 - ph) // 2)
    gol = Image.new("L", (W, H), 0)
    ImageDraw.Draw(gol).rounded_rectangle((M + 8, py + 16, W - M + 8, py + ph + 16), radius=34, fill=140)
    img.paste((40, 0, 4), (0, 0), gol.filter(ImageFilter.GaussianBlur(18)))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((M, py, W - M, py + ph), radius=34, fill=BEYAZ)
    d.rectangle((M, py + 30, M + 12, py + ph - 30), fill=(226, 20, 36))
    y = py + 45
    for s in satirlar:
        d.text((M + 44, y), s, font=bf, fill=(110, 6, 16))
        y += sy

    # Alt bilgi
    alt = f"Kaynak: {kaynak}" + (f"  ·  {saat}" if saat else "")
    d.text((M, H - 70), alt, font=f("Inter-Medium.otf", 26), fill=(255, 225, 225), anchor="lm")
    d.text((W - M, H - 70), "Takip et · @antalyacebimde" if plaka == "07" else "", font=f("Inter-SemiBold.otf", 26),
           fill=(255, 200, 70), anchor="rm")
    # Logo
    yol = KOK / "assets" / f"logo-{plaka}-yeni.png"
    if not yol.exists():
        yol = KOK / "assets" / f"logo-{plaka}.png"
    LG = 124
    logo = Image.open(yol).convert("RGB").resize((LG, LG), Image.LANCZOS)
    m = Image.new("L", (LG, LG), 0)
    ImageDraw.Draw(m).ellipse((0, 0, LG - 1, LG - 1), fill=255)
    d.ellipse((M - 34, 36, M - 34 + LG + 8, 36 + LG + 8), fill=BEYAZ)
    img.paste(logo, (M - 30, 40), m)
    img.save(cikis, "JPEG", quality=90)
    return cikis


def haftalik_etkinlik_karti(baslik_tarih, etkinlikler, cikis, plaka="07", arka_plan=None):
    """'Bu hafta Antalya'da' listesi. etkinlikler: [{gun:'31', ay:'ARA', gun_adi:'PER', ad, yer, tur}]
    arka_plan: verilirse gerçek fotoğraf kart boyutuna kırpılır ve koyulaştırılır; yoksa gradyan."""
    LAC, LAC2 = (12, 34, 66), (22, 58, 104)
    if arka_plan:
        foto_img = Image.open(arka_plan).convert("RGB")
        olcek = max(W / foto_img.width, H / foto_img.height)
        foto_img = foto_img.resize((int(foto_img.width * olcek) + 1, int(foto_img.height * olcek) + 1), Image.LANCZOS)
        sol, ust_y = (foto_img.width - W) // 2, (foto_img.height - H) // 2
        foto_img = foto_img.crop((sol, ust_y, sol + W, ust_y + H))
        img = Image.blend(foto_img, Image.new("RGB", (W, H), LAC), 0.55)   # metin okunsun diye koyulaştır
    else:
        img = Image.new("RGB", (W, H), LAC)
        for yy in range(H):
            t = yy / H
            ImageDraw.Draw(img).line((0, yy, W, yy), fill=tuple(int(LAC2[i] * (1 - t) + LAC[i] * t) for i in range(3)))
    d = ImageDraw.Draw(img)
    M = 60
    # Logo + başlık
    yol = KOK / "assets" / f"logo-{plaka}-yeni.png"
    if not yol.exists():
        yol = KOK / "assets" / f"logo-{plaka}.png"
    LG = 112
    logo = Image.open(yol).convert("RGB").resize((LG, LG), Image.LANCZOS)
    m = Image.new("L", (LG, LG), 0)
    ImageDraw.Draw(m).ellipse((0, 0, LG - 1, LG - 1), fill=255)
    d.ellipse((M - 4, 46, M + LG + 4, 46 + LG + 8), fill=BEYAZ)
    img.paste(logo, (M, 50), m)
    d.text((M + LG + 30, 62), "ANTALYA'DA", font=f("Poppins-Bold.ttf", 40), fill=TURUNCU)
    d.text((M + LG + 30, 100), "NELER VAR?", font=f("Poppins-Bold.ttf", 64), fill=BEYAZ)
    d.text((W - M, 76), baslik_tarih, font=f("Inter-SemiBold.otf", 28), fill=(190, 210, 235), anchor="ra")
    # Satırlar
    n = max(1, min(len(etkinlikler), 8))
    ust, alt = 210, H - 96
    sh = (alt - ust) // n
    sh = min(sh, 150)
    y = ust + max(0, ((alt - ust) - sh * n) // 2)
    renk = {"Konser": (255, 138, 0), "Stand-up": (255, 92, 120), "Tiyatro": (150, 110, 255),
            "Festival": (0, 190, 170), "Çocuk": (255, 196, 60), "Parti": (255, 92, 120)}
    for e in etkinlikler[:8]:
        kutu_h = sh - 16
        d.rounded_rectangle((M, y, W - M, y + kutu_h), radius=22, fill=(255, 255, 255))
        # Tarih bloğu
        tr = renk.get(e.get("tur", ""), TURKUAZ)
        tw = 116
        d.rounded_rectangle((M, y, M + tw, y + kutu_h), radius=22, fill=tr)
        d.rectangle((M + tw - 22, y, M + tw, y + kutu_h), fill=tr)
        cy = y + kutu_h / 2
        gf = f("Poppins-Bold.ttf", int(min(52, kutu_h * 0.42)))
        af = f("Inter-Bold.otf", int(min(22, kutu_h * 0.19)))
        d.text((M + tw / 2, cy - kutu_h * 0.10), str(e.get("gun", "")), font=gf, fill=BEYAZ, anchor="mm")
        d.text((M + tw / 2, cy + kutu_h * 0.27), f"{e.get('ay', '')} {e.get('gun_adi', '')}".strip(),
               font=af, fill=BEYAZ, anchor="mm")
        # Ad + yer
        tx = M + tw + 28
        gen = W - M - 28 - tx
        for boyut in (36, 33, 30, 28, 26):
            nf = f("Poppins-Bold.ttf", min(boyut, int(kutu_h * 0.30)))
            sat = sar(d, e.get("ad", ""), nf, gen)
            if len(sat) <= 2:
                break
        sat = sat[:2]
        if len(sat) == 2 and d.textlength(sat[1], font=nf) > gen:
            sat[1] = sat[1][:40] + "…"
        satir_h = int(nf.size * 1.18)
        yf = f("Inter-Medium.otf", int(min(24, kutu_h * 0.2)))
        blok = len(sat) * satir_h + int(yf.size * 1.4)
        ty = cy - blok / 2
        for s_ in sat:
            d.text((tx, ty), s_, font=nf, fill=(18, 34, 60))
            ty += satir_h
        yer = e.get("yer", "")
        if e.get("tur"):
            yer = f"{e['tur']}  ·  {yer}" if yer else e["tur"]
        d.text((tx, ty + 4), yer[:60], font=yf, fill=(96, 110, 130))
        y += sh
    d.text((M, H - 52), f"{SLOGAN_UST} {SLOGAN_ALT}", font=f("Inter-SemiBold.otf", 24),
           fill=(255, 200, 80), anchor="lm")
    d.text((W - M, H - 52), "Takip et · @antalyacebimde" if plaka == "07" else "", font=f("Inter-SemiBold.otf", 26),
           fill=TURUNCU, anchor="rm")
    img.save(cikis, "JPEG", quality=90)
    return cikis
