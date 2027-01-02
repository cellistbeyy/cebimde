"""Elektrik, nöbetçi eczane ve kapalı yol HİKAYE görselleri (1080x1920).
Şablonlar (assets/sablon) sayfa sahibinin kendi tasarımlarıdır; yalnız bilgiler üstüne yazılır."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from aedas import tr_buyuk
from tasarim import KOK, f

SABLON = KOK / "assets" / "sablon"
S = 1080 / 941          # ölçüler özgün tasarım (941 px) üzerinden verilir
LACIVERT, BEYAZ, SARI = (10, 32, 70), (255, 255, 255), (255, 212, 0)
TURUNCU, KIRMIZI, YESIL, CAM = (240, 92, 20), (214, 28, 40), (10, 112, 124), (80, 200, 245)


def p(*v):
    return tuple(int(round(x * S)) for x in v)


def yf(boyut, ad="Poppins-Bold.ttf"):
    return f(ad, int(round(boyut * S)))


def _ac(ad):
    return Image.open(SABLON / f"{ad}.jpg").convert("RGB")


def _sigdir(d, metin, boyut, genislik, ad="Poppins-Bold.ttf", en_az=14):
    while boyut > en_az and d.textlength(metin, font=yf(boyut, ad)) > genislik * S:
        boyut -= 1
    return yf(boyut, ad)


def _yaz(d, x, y, metin, font, renk, capa="mm", **kw):
    d.text(p(x, y), metin, font=font, fill=renk, anchor=capa, **kw)


def _kutu(d, kutu, r, renk=None, kenar=None, kalin=0):
    d.rounded_rectangle(p(*kutu), radius=int(r * S), fill=renk, outline=kenar, width=int(kalin * S))


def _sar(d, metin, font, genislik, en_fazla, sonek=" …"):
    satirlar, satir = [], ""
    for k in metin.split():
        aday = f"{satir} {k}".strip()
        if d.textlength(aday, font=font) <= genislik * S:
            satir = aday
            continue
        satirlar.append(satir)
        satir = k
    satirlar.append(satir)
    if len(satirlar) > en_fazla:
        son = satirlar[en_fazla - 1].rstrip(" ,")
        while son and d.textlength(son + sonek, font=font) > genislik * S:
            son = son.rsplit(" ", 1)[0].rstrip(" ,") if " " in son else ""
        satirlar = satirlar[:en_fazla - 1] + [son + sonek]
    return satirlar


def _rozet(d, sayfa, toplam):
    d.ellipse(p(804, 1563, 895, 1638), fill=(8, 36, 84))
    _yaz(d, 848, 1598, f"{sayfa}/{toplam}", yf(36), BEYAZ)


# ---------------------------------------------------------------- elektrik
def elektrik(tarih_yazi, kayitlar):
    kapak = _ac("elektrik-kapak")
    d = ImageDraw.Draw(kapak)
    _yaz(d, 530, 877, tr_buyuk(tarih_yazi), _sigdir(d, tr_buyuk(tarih_yazi), 52, 440), LACIVERT)
    sayfalar = [kayitlar[i:i + 11] for i in range(0, len(kayitlar), 11)]
    kareler = [kapak]
    for n, sayfa in enumerate(sayfalar, 1):
        img = _ac("elektrik-liste")
        d = ImageDraw.Draw(img)
        _yaz(d, 512, 449, tr_buyuk(tarih_yazi), _sigdir(d, tr_buyuk(tarih_yazi), 34, 300), LACIVERT)
        adim = min(66, 590 // len(sayfa))
        y = 577 + (590 - adim * len(sayfa)) // 2
        for k in sayfa:
            h = adim - 7
            orta = y + h / 2
            _kutu(d, (36, y, 906, y + h), 20, BEYAZ, CAM, 2)
            _kutu(d, (38, y + 2, 270, y + h - 2), 18, (8, 46, 100))
            d.ellipse(p(58, orta - 13, 76, orta + 5), fill=TURUNCU)
            d.polygon([p(59, orta), p(75, orta), p(67, orta + 15)], fill=TURUNCU)
            d.ellipse(p(63, orta - 8, 71, orta), fill=BEYAZ)
            _yaz(d, 92, orta, k["ilce"], _sigdir(d, k["ilce"], 26, 165), BEYAZ, "lm")
            d.ellipse(p(286, orta - 13, 312, orta + 13), outline=TURUNCU, width=int(3 * S))
            d.line([p(299, orta - 7), p(299, orta), p(305, orta + 3)], fill=TURUNCU, width=int(3 * S))
            _yaz(d, 322, orta, f"{k['bas']} – {k['bit']}", yf(24), LACIVERT, "lm")
            d.line([p(532, y + 10), p(532, y + h - 10)], fill=(120, 150, 190), width=2)
            ff = yf(19, "Inter-SemiBold.otf")
            satirlar = _sar(d, ", ".join(k["mahalleler"]), ff, 340, 2, " ve diğerleri")
            for i, s in enumerate(satirlar):
                _yaz(d, 550, orta + (i - (len(satirlar) - 1) / 2) * 23, s, ff, LACIVERT, "lm")
            y += adim
        if len(sayfalar) > 1:
            _rozet(d, n, len(sayfalar))
        kareler.append(img)
    return kareler


# ---------------------------------------------------------------- eczane
def eczane(tarih_yazi, yil, kayitlar, adres_duzelt=lambda a: a):
    """kayitlar: [{'ilce', 'eczaneler': [{'ad','tel','adres'}]}]"""
    kapak = _ac("eczane-kapak")
    d = ImageDraw.Draw(kapak)
    _yaz(d, 545, 760, tr_buyuk(tarih_yazi), _sigdir(d, tr_buyuk(tarih_yazi), 54, 530), LACIVERT)
    liste_tarih = tr_buyuk(tarih_yazi.rsplit(" ", 1)[0] + f" {yil} " + tarih_yazi.rsplit(" ", 1)[1])
    liste = _eczane_liste(liste_tarih, kayitlar, adres_duzelt)
    return [kapak, liste]


def _eczane_zemin():
    """Liste şablonunun başlığını küçültüp sade lacivert zemine yerleştirir (liste için yer açılır)."""
    sablon = _ac("eczane-liste")
    ust, alt = sablon.getpixel(p(20, 60)), sablon.getpixel(p(20, 560))
    boy = sablon.height
    serit = Image.new("RGB", (1, boy))
    for y in range(boy):
        o = y / (boy - 1)
        serit.putpixel((0, y), tuple(int(a + (b - a) * o) for a, b in zip(ust, alt)))
    img = serit.resize(sablon.size)
    bas = sablon.crop((0, 0, sablon.width, p(405)[0])).resize(p(565, 243), Image.LANCZOS)
    maske = Image.new("L", bas.size, 0)
    kenar = p(30)[0]
    ImageDraw.Draw(maske).rectangle((kenar, -kenar, bas.width - kenar, bas.height - kenar), fill=255)
    img.paste(bas, p((941 - 565) / 2, 0), maske.filter(ImageFilter.GaussianBlur(kenar / 2)))
    return img


def _eczane_liste(liste_tarih, kayitlar, adres_duzelt):
    """Bütün nöbetçi eczaneler tek görselde, iki sütun."""
    img = _eczane_zemin()
    d = ImageDraw.Draw(img)
    _kutu(d, (225, 244, 716, 290), 23, BEYAZ, (255, 176, 30), 3)
    _yaz(d, 470, 267, liste_tarih, _sigdir(d, liste_tarih, 27, 450), LACIVERT)
    ust, dip, bas_h = 302, 1622, 30
    toplam = sum(len(k["eczaneler"]) for k in kayitlar)
    # satır yüksekliği: her şey iki sütuna sığacak kadar
    h = min(100, (2 * (dip - ust) - bas_h * (len(kayitlar) + 1)) / max(toplam, 1) - 1)
    olcek = min(1.0, h / 58)
    x, y, gen = 18, ust, 448

    def baslik(ilce, devam=False):
        nonlocal y
        metin = tr_buyuk(ilce) + (" (DEVAM)" if devam else "")
        _kutu(d, (x, y + 3, x + gen, y + bas_h - 2), 12, (214, 45, 30))
        _yaz(d, x + gen / 2, y + bas_h / 2, metin, yf(18), BEYAZ)
        y += bas_h

    for k in kayitlar:
        if x == 18 and y + bas_h + h > dip:
            x, y = 475, ust
        baslik(k["ilce"])
        for e in k["eczaneler"]:
            if x == 18 and y + h > dip:
                x, y = 475, ust
                baslik(k["ilce"], True)
            _kutu(d, (x, y + 1, x + gen, y + h - 2), 10, BEYAZ)
            ad = tr_buyuk(e["ad"]).replace(" ECZANESİ", "").replace(" ECZANE", "")
            tel = e.get("tel", "")
            ft = yf(17 * olcek)
            tel_gen = d.textlength(tel, font=ft) / S
            satir = 17 * olcek
            adres = adres_duzelt(e.get("adres", "")).replace("*", "").strip()
            fd = yf(13.5 * olcek, "Inter-SemiBold.otf")
            satirlar = _sar(d, adres, fd, gen - 16, 2) if adres else []
            orta = y + (h - 1) / 2
            bas_y = orta - satir * len(satirlar) / 2
            _yaz(d, x + 8, bas_y, ad, _sigdir(d, ad, 17 * olcek, gen - tel_gen - 28), KIRMIZI, "lm")
            _yaz(d, x + gen - 8, bas_y, tel, ft, YESIL, "rm")
            for i, s in enumerate(satirlar):
                _yaz(d, x + 8, bas_y + (i + 1) * satir, s, fd, LACIVERT, "lm")
            y += h
    _yaz(d, 470, 1646, "Yola çıkmadan önce telefonla teyit edin.", yf(20, "Inter-SemiBold.otf"), BEYAZ)
    return img


# ---------------------------------------------------------------- kapalı yollar
def _egik_yazi(img, x, y, metin, boyut, renk):
    """Kapaktaki kalın, eğik başlık yazısı (merkez x,y)."""
    font = yf(boyut)
    g = int(ImageDraw.Draw(img).textlength(metin, font=font) + 200)
    h = int(boyut * S * 1.9)
    kat = Image.new("RGBA", (g, h), (0, 0, 0, 0))
    ImageDraw.Draw(kat).text((g // 2, h // 2), metin, font=font, fill=renk, anchor="mm",
                             stroke_width=4, stroke_fill=(6, 24, 58))
    kat = kat.transform(kat.size, Image.AFFINE, (1, 0.16, -0.16 * h / 2, 0, 1, 0), Image.BICUBIC)
    img.paste(kat, (int(x * S - g / 2), int(y * S - h / 2)), kat)


def _bariyer(d, x, y, r):
    """Kırmızı 'yol kapalı' levhası."""
    d.ellipse(p(x - r - 8, y - r - 8, x + r + 8, y + r + 8), fill=BEYAZ)
    d.ellipse(p(x - r, y - r, x + r, y + r), fill=KIRMIZI)
    _kutu(d, (x - r * .62, y - r * .17, x + r * .62, y + r * .17), 5, BEYAZ)


def yollar(tarih_yazi, saat, olaylar, harita=None):
    """olaylar: [{'ad','renk','nereden','nereye','semt','gecikme'}]; harita: en önemli olayın harita görseli."""
    buyuk_tarih = tr_buyuk(tarih_yazi)
    kapak = _ac("yol-kapak")
    d = ImageDraw.Draw(kapak)
    _kutu(d, (80, 430, 880, 800), 34, (8, 40, 94), CAM, 5)
    _bariyer(d, 470, 430, 62)
    _egik_yazi(kapak, 480, 550, "ANTALYA'DA", 80, BEYAZ)
    _egik_yazi(kapak, 480, 648, "KAPALI VE", 92, SARI)
    _egik_yazi(kapak, 480, 745, "SORUNLU YOLLAR", 76, SARI)
    d = ImageDraw.Draw(kapak)
    _kutu(d, (150, 840, 790, 940), 50, BEYAZ, (255, 176, 30), 5)
    _yaz(d, 470, 890, buyuk_tarih, _sigdir(d, buyuk_tarih, 52, 560), LACIVERT)
    _yaz(d, 470, 992, f"Saat {saat} itibarıyla kaza, çalışma ve kapalı yollar", yf(30, "Inter-SemiBold.otf"), BEYAZ)
    _kutu(d, (140, 1055, 800, 1195), 70, KIRMIZI, BEYAZ, 5)
    _yaz(d, 470, 1096, "YOLA ÇIKMADAN", yf(36), BEYAZ)
    _yaz(d, 470, 1152, "ROTANA BAK »", yf(52), SARI)
    _kutu(d, (60, 1315, 882, 1383), 34, (8, 40, 94), CAM, 3)
    _yaz(d, 471, 1349, "Güncel yol durumu için bizi takip et!", yf(28, "Inter-SemiBold.otf"), BEYAZ)
    _yaz(d, 849, 1600, "07", yf(32), SARI)

    img = _ac("yol-liste")
    d = ImageDraw.Draw(img)
    _kutu(d, (130, 205, 812, 400), 30, (8, 40, 94), CAM, 5)
    _bariyer(d, 130, 300, 44)
    _egik_yazi(img, 496, 262, "KAPALI VE", 58, BEYAZ)
    _egik_yazi(img, 496, 345, "SORUNLU YOLLAR", 54, SARI)
    d = ImageDraw.Draw(img)
    _kutu(d, (195, 420, 747, 486), 33, BEYAZ, (255, 176, 30), 4)
    ust = f"{buyuk_tarih} · {saat}"
    _yaz(d, 471, 453, ust, _sigdir(d, ust, 34, 510), LACIVERT)
    y, dip = 505, 1458
    if harita is not None and olaylar:
        boy = 250 if len(olaylar) > 6 else 340
        hk = ImageOps.fit(harita.convert("RGB"), p(866, boy), Image.LANCZOS)
        maske = Image.new("L", hk.size, 0)
        ImageDraw.Draw(maske).rounded_rectangle((0, 0, hk.width - 1, hk.height - 1), radius=int(26 * S), fill=255)
        img.paste(hk, p(38, y), maske)
        d = ImageDraw.Draw(img)
        y += boy + 10
    if not olaylar:
        _kutu(d, (60, 700, 882, 940), 34, BEYAZ)
        _yaz(d, 471, 790, "Ana yollarda sorun yok", yf(50), LACIVERT)
        _yaz(d, 471, 862, "Kaza, kapanma ya da çalışma bildirilmedi", yf(26, "Inter-SemiBold.otf"), LACIVERT)
    # bütün olaylar tek görselde: satır aralığı sayıya göre ayarlanır
    adim = min(112, (dip - y) // max(len(olaylar), 1))
    for no, o in enumerate(olaylar, 1):
        h = adim - 7
        orta = y + h / 2
        _kutu(d, (36, y, 906, y + h), 18, BEYAZ, CAM, 2)
        d.ellipse(p(52, orta - 25, 102, orta + 25), fill=o["renk"])
        _yaz(d, 77, orta, str(no), yf(27), BEYAZ)
        etiket = tr_buyuk(o["ad"]) + (f" · {o['gecikme'] // 60} DK" if o.get("gecikme", 0) >= 120 else "")
        fe = yf(16, "Inter-Bold.otf")
        sol = 884 - d.textlength(etiket, font=fe) / S - 24
        _kutu(d, (sol, orta - 30, 884, orta - 2), 14, o["renk"])
        _yaz(d, sol + 12, orta - 16, etiket, fe, BEYAZ, "lm")
        yol = o.get("nereden") or o.get("nereye") or "Antalya"
        alt = [o.get("semt", "")]
        if o.get("nereye") and o["nereye"] != yol:
            alt.append(f"{o['nereye']} arası")
        metin = " · ".join(x for x in alt if x)
        fy = yf(28)
        _yaz(d, 120, orta - (15 if metin else 0), _sar(d, yol, fy, sol - 134, 1)[0], fy, LACIVERT, "lm")
        if metin:
            fa = yf(20, "Inter-SemiBold.otf")
            _yaz(d, 120, orta + 19, _sar(d, metin, fa, 760, 1)[0], fa, (80, 100, 135), "lm")
        y += adim
    _kutu(d, (60, 1465, 882, 1525), 30, (8, 40, 94), CAM, 3)
    _yaz(d, 471, 1495, "Durum dakikalar içinde değişebilir. Kaynak: TomTom", yf(24, "Inter-SemiBold.otf"), BEYAZ)
    _yaz(d, 849, 1600, "07", yf(32), SARI)
    return [kapak, img]


def teslim(kareler, klasor, onek, depo, gunluk_adi):
    """Hikâyeleri kaydeder; paylas.py bunları yalnız uygulamaya düşürür (Instagram'a göndermez)."""
    dosyalar = kaydet(kareler, klasor, onek)
    return {"paylas": True, "sadece_hikaye": True, "gunluk": gunluk_adi, "dosya": dosyalar[0],
            "hikayeler": [f"https://raw.githubusercontent.com/{depo}/main/{y}" for y in dosyalar]}


def kaydet(kareler, klasor, onek):
    """Kareleri cikti/ altına yazar; göreli yolları döndürür."""
    klasor = Path(klasor)
    klasor.mkdir(exist_ok=True)
    yollar_ = []
    for n, img in enumerate(kareler, 1):
        ad = f"{onek}-h{n}.jpg"
        img.save(klasor / ad, "JPEG", quality=91)
        yollar_.append(f"cikti/{ad}")
    return yollar_
