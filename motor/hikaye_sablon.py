"""Elektrik, nöbetçi eczane ve kapalı yol HİKAYE görselleri (1080x1920).
Şablonlar (assets/sablon) sayfa sahibinin kendi tasarımlarıdır; yalnız bilgiler üstüne yazılır."""
from pathlib import Path

from PIL import Image, ImageDraw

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
def _eczane_sayfalari(kayitlar, kapasite=7):
    """İlçeleri bölmeden sayfalara yerleştirir; kalabalık ilçe kendi sayfalarını alır."""
    sayfalar, mevcut = [], []
    for k in kayitlar:
        liste = [(k["ilce"], e) for e in k["eczaneler"]]
        if mevcut and len(mevcut) + len(liste) > kapasite:
            sayfalar.append(mevcut)
            mevcut = []
        while len(liste) > kapasite:
            sayfalar.append(liste[:kapasite])
            liste = liste[kapasite:]
        mevcut += liste
    if mevcut:
        sayfalar.append(mevcut)
    return sayfalar


def eczane(tarih_yazi, yil, kayitlar, adres_duzelt=lambda a: a):
    """kayitlar: [{'ilce', 'eczaneler': [{'ad','tel','adres'}]}]"""
    kapak = _ac("eczane-kapak")
    d = ImageDraw.Draw(kapak)
    _yaz(d, 545, 760, tr_buyuk(tarih_yazi), _sigdir(d, tr_buyuk(tarih_yazi), 54, 530), LACIVERT)
    sayfalar = _eczane_sayfalari(kayitlar)
    kareler = [kapak]
    liste_tarih = tr_buyuk(tarih_yazi.rsplit(" ", 1)[0] + f" {yil} " + tarih_yazi.rsplit(" ", 1)[1])
    for n, sayfa in enumerate(sayfalar, 1):
        img = _ac("eczane-liste")
        d = ImageDraw.Draw(img)
        _yaz(d, 505, 451, liste_tarih, _sigdir(d, liste_tarih, 36, 450), LACIVERT)
        ilceler = list(dict.fromkeys(i for i, _ in sayfa))
        baslik = tr_buyuk(" · ".join(ilceler))
        _kutu(d, (245, 500, 697, 568), 34, (214, 45, 30), BEYAZ, 4)
        _yaz(d, 471, 534, baslik, _sigdir(d, baslik, 38, 420), BEYAZ)
        adim = 105
        y = 580 + (7 - len(sayfa)) * adim // 2
        for ilce, e in sayfa:
            h = adim - 8
            orta = y + h / 2
            _kutu(d, (34, y, 908, y + h), 20, BEYAZ)
            _kutu(d, (52, orta - 30, 112, orta + 30), 10, None, KIRMIZI, 5)
            _yaz(d, 82, orta, "E", yf(40), KIRMIZI)
            ad = tr_buyuk(e["ad"]).replace(" ECZANESİ", "").replace(" ECZANE", "")
            fa = yf(23)
            satirlar = _sar(d, ad, fa, 182, 2) + ["ECZANESİ"]
            for i, s in enumerate(satirlar):
                _yaz(d, 128, orta + (i - (len(satirlar) - 1) / 2) * 26, s, _sigdir(d, s, 23, 190), LACIVERT, "lm")
            d.line([p(325, y + 14), p(325, y + h - 14)], fill=(150, 170, 200), width=2)
            d.ellipse(p(342, y + 16, 362, y + 36), fill=TURUNCU)
            d.polygon([p(343, y + 30), p(361, y + 30), p(352, y + 47)], fill=TURUNCU)
            d.ellipse(p(348, y + 22, 356, y + 30), fill=BEYAZ)
            adres = adres_duzelt(e.get("adres", "")).replace("*", "").strip()
            if len(ilceler) > 1:
                adres = f"{ilce}: {adres}"
            boyut = 17
            while boyut > 13 and len(_sar(d, adres, yf(boyut, "Inter-SemiBold.otf"), 290, 9)) > 4:
                boyut -= 1
            fd = yf(boyut, "Inter-SemiBold.otf")
            satirlar = _sar(d, adres, fd, 290, 4)
            for i, s in enumerate(satirlar):
                _yaz(d, 374, orta + (i - (len(satirlar) - 1) / 2) * (boyut + 4), s, fd, LACIVERT, "lm")
            if e.get("tel"):
                _kutu(d, (676, orta - 27, 896, orta + 27), 27, YESIL)
                _yaz(d, 786, orta, e["tel"], _sigdir(d, e["tel"], 24, 200), BEYAZ)
            y += adim
        _rozet(d, n, len(sayfalar))
        kareler.append(img)
    return kareler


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


def _sayfa_no(liste, boy):
    return [liste[i:i + boy] for i in range(0, len(liste), boy)] or [[]]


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

    harita_var = harita is not None and bool(olaylar)
    sayfalar = _sayfa_no(olaylar, 4 if harita_var else 6)
    kareler = [kapak]
    for n, sayfa in enumerate(sayfalar, 1):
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
        y = 515
        if harita_var and n == 1:
            hk = harita.convert("RGB").resize(p(866, 372), Image.LANCZOS)
            maske = Image.new("L", hk.size, 0)
            ImageDraw.Draw(maske).rounded_rectangle((0, 0, hk.width - 1, hk.height - 1), radius=int(26 * S), fill=255)
            img.paste(hk, p(38, y), maske)
            d = ImageDraw.Draw(img)
            y += 392
        if not sayfa:
            _kutu(d, (60, 700, 882, 940), 34, BEYAZ)
            _yaz(d, 471, 790, "Ana yollarda sorun yok", yf(50), LACIVERT)
            _yaz(d, 471, 862, "Kaza, kapanma ya da çalışma bildirilmedi", yf(26, "Inter-SemiBold.otf"), LACIVERT)
        for i, o in enumerate(sayfa):
            no = i + 1 + sum(len(s) for s in sayfalar[:n - 1])
            _kutu(d, (36, y, 906, y + 122), 22, BEYAZ, CAM, 2)
            d.ellipse(p(56, y + 33, 112, y + 89), fill=o["renk"])
            _yaz(d, 84, y + 61, str(no), yf(30), BEYAZ)
            etiket = tr_buyuk(o["ad"]) + (f" · {o['gecikme'] // 60} DK" if o.get("gecikme", 0) >= 120 else "")
            fe = yf(19, "Inter-Bold.otf")
            _kutu(d, (132, y + 12, 162 + d.textlength(etiket, font=fe) / S, y + 46), 17, o["renk"])
            _yaz(d, 147, y + 29, etiket, fe, BEYAZ, "lm")
            yol = o.get("nereden") or o.get("nereye") or "Antalya"
            _yaz(d, 132, y + 70, _sar(d, yol, yf(27), 755, 1)[0], yf(27), LACIVERT, "lm")
            alt = [o.get("semt", "")]
            if o.get("nereye") and o["nereye"] != yol:
                alt.append(f"{o['nereye']} arası")
            fa = yf(19, "Inter-SemiBold.otf")
            metin = " · ".join(x for x in alt if x)
            if metin:
                _yaz(d, 132, y + 102, _sar(d, metin, fa, 755, 1)[0], fa, (80, 100, 135), "lm")
            y += 132
        _kutu(d, (60, 1315, 882, 1383), 34, (8, 40, 94), CAM, 3)
        _yaz(d, 471, 1349, "Durum dakikalar içinde değişebilir. Kaynak: TomTom", yf(24, "Inter-SemiBold.otf"), BEYAZ)
        if len(sayfalar) > 1:
            _rozet(d, n, len(sayfalar))
        else:
            _yaz(d, 849, 1600, "07", yf(32), SARI)
        kareler.append(img)
    return kareler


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
