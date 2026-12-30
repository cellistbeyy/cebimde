"""'Günün 3 Haberi' dikey Reels videosunu (1080x1920, 30 fps) çizer ve seslendirmeyle birleştirir."""
import json
import math
import re
import subprocess
import wave
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageChops

from tasarim import KOK, TURKUAZ, KOYU, TURUNCU, BEYAZ, f, imza, sar, yazi_genislik, SLOGAN_UST, SLOGAN_ALT

VW, VH, FPS = 1080, 1920, 30
KIRMIZI = (200, 16, 30)
KOYU_KIRMIZI = (110, 6, 16)
SARI = (255, 214, 0)
PAD = 0.45          # her sahnenin sesinden sonra bırakılan sessizlik (sn)
FOTO_Y = 1000       # fotoğraf alanının yüksekliği


def yumusak(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def tr_buyuk(s):
    return s.replace("i", "İ").replace("ı", "I").upper()


def katman_metin(satirlar, font, renk, aralik, golge=True, ortala=False):
    olc = ImageDraw.Draw(Image.new("L", (1, 1)))
    gen = int(max(yazi_genislik(olc, s, font) for s in satirlar)) + 20
    xs = [int((gen - 20 - yazi_genislik(olc, s, font)) / 2) if ortala else 0 for s in satirlar]
    yuk = aralik * len(satirlar) + 30
    k = Image.new("RGBA", (gen, yuk), (0, 0, 0, 0))
    if golge:
        g = Image.new("L", (gen, yuk), 0)
        gd = ImageDraw.Draw(g)
        for i, s in enumerate(satirlar):
            gd.text((xs[i] + 4, i * aralik + 6), s, font=font, fill=170)
        g = g.filter(ImageFilter.GaussianBlur(8))
        k.paste((0, 0, 0, 255), (0, 0), g)
    d = ImageDraw.Draw(k)
    for i, s in enumerate(satirlar):
        d.text((xs[i], i * aralik), s, font=font, fill=renk)
    return k


def saydam(k, oran):
    if oran >= 0.999:
        return k
    k = k.copy()
    k.putalpha(k.getchannel("A").point(lambda v: int(v * max(0.0, oran))))
    return k


def logo_daire(boyut):
    yol = KOK / "assets" / "logo-07-yeni.png"
    if not yol.exists():
        yol = KOK / "assets" / "logo-07.png"
    logo = Image.open(yol).convert("RGB").resize((boyut, boyut), Image.LANCZOS)
    m = Image.new("L", (boyut, boyut), 0)
    ImageDraw.Draw(m).ellipse((0, 0, boyut - 1, boyut - 1), fill=255)
    logo.putalpha(m)
    return logo


def _bos_zemin(bw, bh):
    """Fotoğraf bulunamazsa düz kırmızı yerine halkalı desen + soluk cep logosu."""
    import math
    im = gecis_zemin(KIRMIZI, KOYU_KIRMIZI).resize((bw, bh))
    d = ImageDraw.Draw(im)
    desen = Image.new("L", (bw, bh), 0)
    dd = ImageDraw.Draw(desen)
    cx, cy = bw / 2, bh * 0.36
    for i, r in enumerate(range(160, int(math.hypot(bw, bh)), 80)):
        dd.ellipse((cx - r, cy - r, cx + r, cy + r), outline=36 if i % 2 else 22, width=4)
    im.paste((255, 255, 255), (0, 0), desen)
    yol = KOK / "assets" / "logo-07-cep.png"
    if yol.exists():
        cep = Image.open(yol).convert("RGBA")
        cep = cep.crop(cep.getbbox())
        cep.thumbnail((int(bw * 0.5), int(bw * 0.5)), Image.LANCZOS)
        a_ = cep.getchannel("A").point(lambda v: int(v * 0.22))
        im.paste(cep.convert("RGB"), (int(cx - cep.width / 2), int(cy - cep.height / 2)), a_)
    return im


def gecis_zemin(c1, c2):
    z = Image.new("RGB", (1, VH))
    for y in range(VH):
        t = y / VH
        z.putpixel((0, y), tuple(int(c1[i] * (1 - t) + c2[i] * t) for i in range(3)))
    return z.resize((VW, VH))


def pin_katmani(ilce):
    font = f("Poppins-Bold.ttf", 44)
    gen = int(yazi_genislik(ImageDraw.Draw(Image.new("L", (1, 1))), ilce, font)) + 120
    k = Image.new("RGBA", (gen, 84), (0, 0, 0, 0))
    d = ImageDraw.Draw(k)
    d.rounded_rectangle((0, 0, gen - 1, 83), radius=42, fill=BEYAZ)
    # damla şeklinde konum pini
    d.ellipse((22, 14, 62, 54), fill=KIRMIZI)
    d.polygon([(25, 42), (59, 42), (42, 72)], fill=KIRMIZI)
    d.ellipse((35, 27, 49, 41), fill=BEYAZ)
    d.text((80, 42), ilce, font=font, fill=KOYU_KIRMIZI, anchor="lm")
    return k


# ---------------------------------------------------------------- sahneler
# Instagram Reels güvenli alanı: üstte ~230 px (başlık çubuğu), altta 1440'tan sonrası (açıklama, ses
# şeridi) ve sağdaki ~230 px (beğeni/yorum düğmeleri) arayüzün altında kalır. Yazılar bu kutunun içinde.
SZ_UST, SZ_ALT, SZ_SOL, SZ_SAG = 240, 1470, 70, VW - 120
SZ_GEN = SZ_SAG - SZ_SOL
# Panelden bir habere birden fazla fotoğraf: tek dosyada alt alta dizilmiş kareler (1242x2208 x adet)
KARE_G, KARE_Y = 1242, 2208
GECIS_SN = 0.3
GORSEL_DEGISIM_SN = 3.0   # görüntü yaklaşık her 3 sn'de değişir (izleyici sabit karede kaçıyor)


def gorsel_sayisi(sure):
    """Haber süresine göre görsel vuruşu sayısı: ~3 sn'de bir değişim, en az 3 vuruş."""
    return max(3, round(sure / GORSEL_DEGISIM_SN))


def serit_ac(yol, klasor):
    """Panelden gelen şeridi ayrı fotoğraflara böler; tek fotoğrafsa yolu olduğu gibi döndürür."""
    with Image.open(yol) as im:
        adet = im.height // KARE_Y
        if im.width != KARE_G or im.height % KARE_Y or adet < 2:
            return [str(yol)]
        parcalar = []
        for i in range(adet):
            hedef = Path(klasor) / f"{Path(yol).stem}-{i}.jpg"
            im.crop((0, i * KARE_Y, KARE_G, (i + 1) * KARE_Y)).convert("RGB").save(hedef, quality=92)
            parcalar.append(str(hedef))
    return parcalar


def kapla(img, gen, yuk):
    oran = max(gen / img.width, yuk / img.height)
    img = img.resize((int(img.width * oran) + 1, int(img.height * oran) + 1), Image.LANCZOS)
    x, y = (img.width - gen) // 2, (img.height - yuk) // 3
    return img.crop((x, y, x + gen, y + yuk))


def kart(no, h, foto, gen=SZ_GEN, yuk=220):
    k = Image.new("RGBA", (gen, yuk), (0, 0, 0, 0))
    d = ImageDraw.Draw(k)
    d.rounded_rectangle((0, 0, gen - 1, yuk - 1), radius=30, fill=(255, 255, 255, 245))
    ks = yuk - 36
    fimg = kapla(Image.open(foto).convert("RGB"), ks, ks) if foto else gecis_zemin(KIRMIZI, KOYU_KIRMIZI).resize((ks, ks))
    m = Image.new("L", (ks, ks), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, ks - 1, ks - 1), radius=22, fill=255)
    k.paste(fimg, (18, 18), m)
    d.ellipse((ks - 44, ks - 44, ks + 20, ks + 20), fill=KIRMIZI)
    d.text((ks - 12, ks - 12), str(no), font=f("Poppins-Bold.ttf", 38), fill=BEYAZ, anchor="mm")
    tx = ks + 44
    kat = tr_buyuk(h.get("kategori") or "GÜNDEM") + (f" · {h['ilce']}" if h.get("ilce") else "")
    d.text((tx, 28), kat, font=f("Inter-Bold.otf", 26), fill=KIRMIZI)
    for boyut in (40, 36, 32):
        tf = f("Poppins-Bold.ttf", boyut)
        sat = sar(d, h["baslik"], tf, gen - tx - 24)
        if len(sat) <= 3:
            break
    y = 68
    for s_ in sat[:3]:
        d.text((tx, y), s_, font=tf, fill=(30, 30, 36))
        y += int(boyut * 1.16)
    return k


class Giris:
    """İlk ekran (kanca). Kelimeler sesle birlikte tek tek vurur, fotoğraf her vuruşta yaklaşır, bantlar akar.
    İlk karede yazının tamamı görünür (Reels kapağı / profil ızgarası boş kalmasın). Yazı alt yarıdadır: kapağın
    üst kısmındaki görsel açık kalır."""

    def __init__(self, tarih, sure_sn, haberler, fotolar, ekran_kancasi):
        from PIL import ImageEnhance
        self.sure = sure_sn
        bw, bh = int(VW * 1.3), int(VH * 1.3)
        foto = fotolar[0] if fotolar else None
        if foto:
            z = kapla(Image.open(foto).convert("RGB"), bw, bh)
            z = ImageEnhance.Color(ImageEnhance.Contrast(z).enhance(1.18)).enhance(1.3)
        else:
            z = _bos_zemin(bw, bh)
        g = Image.new("L", (1, bh))
        for yy in range(bh):   # yazının olduğu alt yarı koyu, üst açık
            g.putpixel((0, yy), int(255 * (0.05 + 0.72 * min(1.0, max(0.0, (yy / bh - 0.45) / 0.2)))))
        self.zemin = Image.composite(Image.new("RGB", (bw, bh), (24, 0, 6)), z, g.resize((bw, bh)))
        # kelimeler: satırlara bölünür, her biri ayrı hazır görsel (düz ve vurgulu)
        d = ImageDraw.Draw(Image.new("L", (1, 1)))
        metin = tr_buyuk(ekran_kancasi)
        for boyut in (138, 126, 114, 102, 90, 78):
            kf = f("Poppins-Bold.ttf", boyut)
            sat = sar(d, metin, kf, SZ_GEN - 60)
            if len(sat) <= 4 and all(yazi_genislik(d, x, kf) <= SZ_GEN - 30 for x in sat):
                break
        sat = sat[:4]
        yuk = int(boyut * 1.22)
        ust = 1430 - yuk * len(sat)
        bosluk = yazi_genislik(d, " ", kf)
        self.kelimeler = []   # (merkez x, merkez y, düz, vurgulu)
        for i, satir in enumerate(sat):
            ks = satir.split()
            en = [yazi_genislik(d, k, kf) for k in ks]
            x = VW / 2 - (sum(en) + bosluk * (len(ks) - 1)) / 2
            for k, w in zip(ks, en):
                duz = Image.new("RGBA", (int(w) + 48, yuk + 8), (0, 0, 0, 0))
                dd = ImageDraw.Draw(duz)
                dd.text((duz.width / 2, duz.height / 2), k, font=kf, fill=BEYAZ, anchor="mm", stroke_width=6, stroke_fill=(20, 0, 4))
                vur = Image.new("RGBA", duz.size, (0, 0, 0, 0))
                dv = ImageDraw.Draw(vur)
                dv.rounded_rectangle((8, 6, duz.width - 9, duz.height - 7), radius=22, fill=SARI)
                dv.text((vur.width / 2, vur.height / 2), k, font=kf, fill=(60, 0, 8), anchor="mm")
                self.kelimeler.append((int(x + w / 2), int(ust + i * yuk + yuk / 2), duz, vur))
                x += w + bosluk
        # kelime zamanları: konuşma süresine harf sayısıyla dağıtılır
        agirlik = [len(k) + 2 for k in metin.split()][:len(self.kelimeler)]
        konusma, an = max(0.8, sure_sn - PAD - 0.15), 0.08
        self.zamanlar = []
        for w in agirlik:
            self.zamanlar.append(an)
            an += konusma * w / sum(agirlik)
        self.ust_y = ust
        # damga ve bantlar
        ef = f("Poppins-Bold.ttf", 58)
        etiket = "ANTALYA'DA BUGÜN"
        ew = int(yazi_genislik(d, etiket, ef)) + 90
        self.damga = Image.new("RGBA", (ew, 116), (0, 0, 0, 0))
        dd = ImageDraw.Draw(self.damga)
        dd.rounded_rectangle((0, 0, ew - 1, 115), radius=20, fill=KIRMIZI, outline=BEYAZ, width=7)
        dd.text((ew / 2, 60), etiket, font=ef, fill=BEYAZ, anchor="mm")
        bf = f("Poppins-Bold.ttf", 42)
        birim = f"GÜNÜN 3 HABERİ  •  {tr_buyuk(tarih)}  •  "
        self.birim_g = int(yazi_genislik(d, birim, bf))
        self.bant = Image.new("RGBA", (self.birim_g * 3 + VW, 84), SARI + (255,))
        dd = ImageDraw.Draw(self.bant)
        for k in range((self.bant.width // self.birim_g) + 1):
            dd.text((k * self.birim_g, 44), birim, font=bf, fill=(60, 4, 12), anchor="lm")

    def kare(self, t):
        bw, bh = self.zemin.size
        gecen = [z for z in self.zamanlar if z <= t]
        son = gecen[-1] if gecen else 0.0
        vurus = max(0.0, 1 - (t - son) / 0.16)   # her kelimede kısa darbe
        ac = max(0.0, 1 - t / 0.35)              # açılışta hızlı geri çekilme
        z = 1.04 + 0.12 * min(1.0, t / max(0.5, self.sure)) + 0.05 * vurus + 0.14 * ac
        cw, ch = bw / z, bh / z
        x0 = (bw - cw) / 2 + math.sin(t * 90) * 14 * vurus
        y0 = (bh - ch) / 2 + math.cos(t * 110) * 14 * vurus
        x0, y0 = max(0, min(bw - cw, x0)), max(0, min(bh - ch, y0))
        im = self.zemin.resize((VW, VH), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))
        d = ImageDraw.Draw(im, "RGBA")
        # yanıp sönen kırmızı çerçeve
        alfa = int(120 + 110 * abs(math.sin(t * 7)))
        d.rectangle((0, 0, VW - 1, VH - 1), outline=(235, 20, 40, alfa), width=18)
        # ışık süpürmesi
        sx = int((t * 1500) % (VW * 2.4)) - 500
        d.polygon([(sx, 0), (sx + 130, 0), (sx - 330, VH), (sx - 460, VH)], fill=(255, 255, 255, 26))
        # damga: çarparak iner, nabız gibi atar
        q = min(1.0, t / 0.22)
        o = (2.2 - 1.2 * yumusak(q)) * (1 + 0.04 * math.sin(t * 11))
        dm = self.damga.resize((int(self.damga.width * o), int(self.damga.height * o)), Image.BILINEAR)
        dm = dm.rotate(4, resample=Image.BICUBIC, expand=True)
        dy = self.ust_y - 100
        im.paste(dm, (VW // 2 - dm.width // 2, dy - dm.height // 2), dm)
        # kelimeler
        aktif = len(gecen) - 1
        for i, (x, y, duz, vur) in enumerate(self.kelimeler):
            kat, olcek = duz, 1.0
            if i == aktif and t < self.zamanlar[-1] + 0.6:
                kat = vur
                u = min(1.0, (t - self.zamanlar[i]) / 0.18)
                olcek = 1.55 - 0.55 * yumusak(u) if t > 0.15 else 1.0
            if olcek != 1.0:
                kat = kat.resize((int(kat.width * olcek), int(kat.height * olcek)), Image.BILINEAR)
            im.paste(kat, (x - kat.width // 2, y - kat.height // 2), kat)
        # alt bant
        x = int((t * 460) % self.birim_g)
        parca = self.bant.crop((x, 0, x + VW + 160, 84)).rotate(-2.5, resample=Image.BICUBIC, expand=True)
        im.paste(parca, (VW // 2 - parca.width // 2, 1545 - parca.height // 2), parca)
        if t > 0.03 and t < 0.12:   # açılış parlaması (ilk kare temiz kalır)
            im = Image.blend(im, Image.new("RGB", im.size, BEYAZ), 0.45)
        return im


class Tanitim:
    """"Günün 3 haberi" cümlesinin ekranı: dönen ışınlar, kayan bantlar, dev "3" ve yelpaze gibi çarpan fotoğraf kartları."""

    CIKIS_SN = 0.28   # sonda ilk haberin kartı ekranı doldurur (habere geçiş)

    def __init__(self, sure_sn, haberler, fotolar):
        self.sure = sure_sn
        n = len(haberler)
        self.zemin = gecis_zemin((214, 18, 34), (60, 2, 10))
        ara = max(0.34, min(0.55, (sure_sn - 0.9) / max(1, n)))
        self.vuruslar = [0.45 + i * ara for i in range(n)]   # kartların çarptığı anlar
        self.kartlar, self.tam = [], None
        for i, h in enumerate(haberler):
            foto = fotolar[i] if i < len(fotolar) else None
            if isinstance(foto, (list, tuple)):
                foto = foto[0] if foto else None
            ham = Image.open(foto).convert("RGB") if foto else Image.new("RGB", (600, 900), (40, 6, 12))
            if i == 0:
                self.tam = kapla(ham, VW, VH)
            g, y = 430, 640
            kart = Image.new("RGBA", (g, y), (255, 255, 255, 255))
            kart.paste(kapla(ham, g - 28, y - 130), (14, 14))
            d = ImageDraw.Draw(kart)
            yer = tr_buyuk(h.get("ilce") or h.get("kategori") or "Antalya")
            for boyut in (54, 48, 42, 36, 30):
                yf = f("Poppins-Bold.ttf", boyut)
                if yazi_genislik(d, yer, yf) <= g - 40:
                    break
            d.text((g // 2, y - 60), yer, font=yf, fill=(120, 6, 18), anchor="mm")
            d.ellipse((24, 24, 140, 140), fill=SARI, outline=BEYAZ, width=7)
            d.text((82, 85), str(i + 1), font=f("Poppins-Bold.ttf", 76), fill=(60, 4, 12), anchor="mm")
            self.kartlar.append(kart)
        # dev rakam (gölgeli) ve yazılar
        sf = f("Poppins-Bold.ttf", 520)
        self.uc = Image.new("RGBA", (520, 620), (0, 0, 0, 0))
        d = ImageDraw.Draw(self.uc)
        for k in range(18, 0, -3):
            d.text((260 + k, 310 + k), str(n), font=sf, fill=(70, 0, 8, 255), anchor="mm")
        d.text((260, 310), str(n), font=sf, fill=SARI, anchor="mm", stroke_width=8, stroke_fill=BEYAZ)
        self.ust = katman_metin(["GÜNÜN"], f("Poppins-Bold.ttf", 120), BEYAZ, 130, ortala=True)
        self.alt = katman_metin(["HABERİ"], f("Poppins-Bold.ttf", 120), BEYAZ, 130, ortala=True)
        # kayan bantlar
        bf = f("Poppins-Bold.ttf", 46)
        birim = "ANTALYA GÜNDEMİ  •  SON GELİŞMELER  •  "
        self.birim_g = int(yazi_genislik(ImageDraw.Draw(Image.new("L", (1, 1))), birim, bf))
        self.bant = Image.new("RGBA", (self.birim_g * 3 + VW, 92), SARI + (255,))
        d = ImageDraw.Draw(self.bant)
        for k in range((self.bant.width // self.birim_g) + 1):
            d.text((k * self.birim_g, 48), birim, font=bf, fill=(60, 4, 12), anchor="lm")

    def _bant(self, im, t, y, yon, aci):
        x = int((t * 420) % self.birim_g)
        if yon < 0:
            x = self.birim_g - x
        parca = self.bant.crop((x, 0, x + VW + 160, 92)).rotate(aci, resample=Image.BICUBIC, expand=True)
        im.paste(parca, (VW // 2 - parca.width // 2, y - parca.height // 2), parca)

    def kare(self, t):
        im = self.zemin.copy()
        cx = VW // 2
        d = ImageDraw.Draw(im, "RGBA")
        for i in range(16):   # dönen ışınlar
            a = i * math.pi / 8 + t * 0.55
            d.polygon([(cx, 700), (cx + math.cos(a) * 1900, 700 + math.sin(a) * 1900),
                       (cx + math.cos(a + 0.17) * 1900, 700 + math.sin(a + 0.17) * 1900)], fill=(255, 120, 90, 42))
        for i in range(34):   # yükselen ışık tanecikleri
            x = (i * 317) % VW
            y = VH - ((t * (260 + (i % 5) * 90) + i * 233) % VH)
            r = 4 + i % 4 * 2
            d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 214, 90, 120))
        for v in [0.08] + self.vuruslar:   # her çarpmada şok halkası
            q = (t - v) / 0.45
            if 0 <= q < 1:
                r = 80 + q * 900
                d.ellipse((cx - r, 700 - r, cx + r, 700 + r), outline=(255, 255, 255, int(190 * (1 - q))), width=int(22 * (1 - q)) + 3)
        # dev rakam: büyükten çarparak iner, sonra nefes alır
        q = min(1.0, t / 0.22)
        olcek = (2.6 - 1.6 * yumusak(q)) * (1 + 0.025 * math.sin(t * 9))
        uc = self.uc.resize((int(520 * olcek * 0.82), int(620 * olcek * 0.82)), Image.BILINEAR)
        im.paste(uc, (cx - uc.width // 2, 660 - uc.height // 2), uc)
        a = yumusak((t - 0.12) / 0.25)
        if a > 0:
            im.paste(self.ust, (cx - self.ust.width // 2 - int((1 - a) * 700), 300), saydam(self.ust, a))
            im.paste(self.alt, (cx - self.alt.width // 2 + int((1 - a) * 700), 880), saydam(self.alt, a))
        self._bant(im, t, 170, 1, 3)
        # fotoğraf kartları: aşağıdan dönerek gelip yelpaze olur
        n = len(self.kartlar)
        for i, (kart, v) in enumerate(zip(self.kartlar, self.vuruslar)):
            q = (t - v + 0.18) / 0.3
            if q <= 0:
                continue
            q = min(1.0, q)
            e = 1 + 2.7 * (q - 1) ** 3 + 1.7 * (q - 1) ** 2   # hafif taşıp oturur
            sira = i - (n - 1) / 2
            x = cx + sira * 345
            y = 1400 + abs(sira) * 45 + (1 - e) * 900
            aci = -sira * 9 + (1 - e) * (40 if i % 2 else -40) + math.sin(t * 3 + i) * 1.2
            k = kart.resize((int(kart.width * 0.8), int(kart.height * 0.8)), Image.BILINEAR)
            k = k.rotate(aci, resample=Image.BICUBIC, expand=True)
            golge = Image.new("RGBA", k.size, (0, 0, 0, 0))
            golge.putalpha(k.getchannel("A").point(lambda u: int(u * 0.45)))
            im.paste(golge, (int(x - k.width / 2) + 18, int(y - k.height / 2) + 24), golge)
            im.paste(k, (int(x - k.width / 2), int(y - k.height / 2)), k)
        self._bant(im, t, 1790, -1, -3)
        for v in self.vuruslar:   # çarpma: sarsıntı ve kısa parlama
            u = t - v - 0.08
            if 0 <= u < 0.18:
                kuvvet = 1 - u / 0.18
                buyuk = im.resize((VW + 60, VH + 106), Image.BILINEAR)
                dx, dy = int(math.sin(u * 110) * 24 * kuvvet), int(math.cos(u * 130) * 24 * kuvvet)
                im = buyuk.crop((30 + dx, 53 + dy, 30 + dx + VW, 53 + dy + VH))
                if u < 0.07:
                    im = Image.blend(im, Image.new("RGB", im.size, BEYAZ), 0.22)
        u = (t - (self.sure - self.CIKIS_SN)) / self.CIKIS_SN
        if u > 0 and self.tam:   # ilk haberin fotoğrafı büyüyerek ekranı kaplar
            e = min(1.0, u) ** 2
            g, y = int(VW * (0.2 + 0.8 * e)), int(VH * (0.2 + 0.8 * e))
            im.paste(self.tam.resize((g, y), Image.BILINEAR), (cx - g // 2, int(1400 + (VH / 2 - 1400) * e) - y // 2))
        return im


def el_gorseli():
    """Bitiş düğmesindeki beyaz eli (koyu çerçeveli) ayırır; parmak ucu sol üsttedir."""
    ham = Image.open(KOK / "assets" / "bitis" / "buton.png").convert("RGBA").crop((780, 185, 935, 330))
    r, g, b, a = ham.split()
    koyu = ImageChops.multiply(ImageChops.multiply(r.point(lambda v: 255 if v < 90 else 0), g.point(lambda v: 255 if v < 90 else 0)),
                               a.point(lambda v: 255 if v > 150 else 0))
    # çerçevenin dışını köşeden boya; geri kalan (çerçeve + iç) eldir
    dolu = Image.new("L", (koyu.width + 2, koyu.height + 2), 0)
    dolu.paste(koyu, (1, 1))
    ImageDraw.floodfill(dolu, (0, 0), 128)
    maske = dolu.point(lambda v: 0 if v == 128 else 255).crop((1, 1, koyu.width + 1, koyu.height + 1))
    el = ham.copy()
    el.putalpha(maske.filter(ImageFilter.GaussianBlur(0.6)))
    el = el.crop(maske.getbbox())
    return el.resize((el.width * 4, el.height * 4), Image.LANCZOS)


class TakipTanitim:
    """Tanıtım cümlesi: önce parmak "Takip Et"e basar ("hazırsın!"), sonra günün 3 haberi kartları gelir."""

    def __init__(self, sure_sn, haberler, fotolar):
        self.sure = sure_sn
        self.gecis = max(1.3, min(2.3, sure_sn * 0.55))          # kartlara geçiş anı
        self.bas = min(0.85, self.gecis * 0.45)                  # parmağın bastığı an
        self.devam = Tanitim(sure_sn - self.gecis, haberler, fotolar)
        self.CIKIS_SN = self.devam.CIKIS_SN
        self.vuruslar = [self.gecis + v for v in self.devam.vuruslar]
        self.zemin = self.devam.zemin
        self.el = el_gorseli().resize((380, 355), Image.LANCZOS)
        bas_f = f("Poppins-Bold.ttf", 66)
        self.ust = katman_metin(["SAYFAMIZI", "TAKİP ETTİYSEN"], f("Poppins-Bold.ttf", 92), BEYAZ, 112, ortala=True)
        self.alt = katman_metin(["HAZIRSIN!"], f("Poppins-Bold.ttf", 150), SARI, 180, ortala=True)
        self.once = self._dugme("TAKİP ET", (255, 122, 0), f("Poppins-Bold.ttf", 100))
        self.sonra = self._dugme("TAKİP EDİLİYOR", (22, 163, 74), bas_f, tik=True)

    @staticmethod
    def _dugme(yazi, renk, font, tik=False):
        g, y = 760, 220
        k = Image.new("RGBA", (g + 40, y + 50), (0, 0, 0, 0))
        golge = Image.new("L", k.size, 0)
        ImageDraw.Draw(golge).rounded_rectangle((20, 38, 20 + g, 38 + y), y // 2, fill=150)
        k.paste((0, 0, 0, 255), (0, 0), golge.filter(ImageFilter.GaussianBlur(12)))
        d = ImageDraw.Draw(k)
        d.rounded_rectangle((20, 15, 20 + g, 15 + y), y // 2, fill=renk, outline=BEYAZ, width=10)
        cx, cy = 20 + g // 2, 15 + y // 2
        if tik:
            gen = yazi_genislik(d, yazi, font)
            x = cx - (gen + 90) / 2
            d.line([(x, cy), (x + 24, cy + 24), (x + 66, cy - 28)], fill=BEYAZ, width=16, joint="curve")
            d.text((x + 90, cy), yazi, font=font, fill=BEYAZ, anchor="lm")
        else:
            d.text((cx, cy), yazi, font=font, fill=BEYAZ, anchor="mm")
        return k

    def anlar(self):
        """Tıklama ve geçiş sesleri (sahne başına göre saniye)."""
        return [(self.bas, "vurus"), (self.bas + 0.45, "vinlama"), (self.gecis - 0.12, "vinlama")]

    def _giris(self, t):
        im = self.zemin.copy()
        d = ImageDraw.Draw(im, "RGBA")
        cx, cy = VW // 2, 1000
        for i in range(16):
            a = i * math.pi / 8 + t * 0.55
            d.polygon([(cx, cy), (cx + math.cos(a) * 1900, cy + math.sin(a) * 1900),
                       (cx + math.cos(a + 0.17) * 1900, cy + math.sin(a + 0.17) * 1900)], fill=(255, 120, 90, 42))
        u = t - self.bas
        if u < 0:   # basılmadan önce dikkat çeken nabız halkaları
            for i in range(2):
                q = (t * 1.8 + i * 0.5) % 1.0
                gx, gy = 390 + q * 130, 115 + q * 130
                d.rounded_rectangle((cx - gx, cy - gy, cx + gx, cy + gy), int(gy), outline=(255, 214, 0, int(200 * (1 - q))), width=8)
        else:       # basış: şok halkaları ve konfeti
            for gec in (0.0, 0.12):
                q = (u - gec) / 0.5
                if 0 <= q < 1:
                    r = 120 + q * 800
                    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(255, 255, 255, int(220 * (1 - q))), width=int(26 * (1 - q)) + 3)
            for i in range(60):
                a = i * 2.39996
                hiz = 420 + (i * 97) % 620
                x = cx + math.cos(a) * hiz * u
                y = cy + math.sin(a) * hiz * u + 900 * u * u
                c = (SARI, BEYAZ, (255, 122, 0), TURKUAZ)[i % 4]
                if u < 1.2:
                    d.regular_polygon((x, y, 12 + i % 3 * 5), 4, rotation=int(u * 500 + i * 40), fill=c)
        a = yumusak(t / 0.25)
        im.paste(self.ust, (cx - self.ust.width // 2, 430 - int((1 - a) * 260)), saydam(self.ust, a))
        dugme = self.once if u < 0.08 else self.sonra
        olcek = yumusak(t / 0.22) * 0.4 + 0.6
        if u < 0:
            olcek *= 1 + 0.035 * math.sin(t * 11)
        elif u < 0.16:
            olcek *= 1 - 0.13 * math.sin(math.pi * u / 0.16)     # düğme içeri çöker
        elif u < 0.36:
            olcek *= 1 + 0.09 * math.sin(math.pi * (u - 0.16) / 0.2)
        k = dugme.resize((int(dugme.width * olcek), int(dugme.height * olcek)), Image.BILINEAR)
        im.paste(k, (cx - k.width // 2, cy - k.height // 2), k)
        q = (u - 0.4) / 0.2
        if q > 0:
            q = min(1.0, q)
            o = 2.0 - yumusak(q)
            h = self.alt.resize((int(self.alt.width * o), int(self.alt.height * o)), Image.BILINEAR)
            h = h.rotate(4, resample=Image.BICUBIC, expand=True)
            im.paste(h, (cx - h.width // 2, 1540 - h.height // 2), saydam(h, q))
        # el: sağ alttan gelir, basar, geri çekilir
        hedef = (cx + 95, cy + 25)   # parmak ucunun değdiği yer
        if u < 0:
            e = yumusak((t - 0.15) / max(0.2, self.bas - 0.2))
            x, y = hedef[0] + (1 - e) * 560, hedef[1] + (1 - e) * 820
        else:
            c = yumusak((u - 0.3) / 0.35)
            x, y = hedef[0] + c * 200, hedef[1] + c * 40
        boy = 1 - 0.1 * math.sin(math.pi * u / 0.16) if 0 <= u < 0.16 else 1.0
        el = self.el.resize((int(self.el.width * boy), int(self.el.height * boy)), Image.BILINEAR)
        ux, uy = int(el.width * 0.17), int(el.height * 0.05)   # görseldeki parmak ucu
        im.paste(el, (int(x) - ux, int(y) - uy), el)
        return im

    def kare(self, t):
        if t < self.gecis:
            im = self._giris(t)
            q = (t - (self.gecis - 0.14)) / 0.14
            return Image.blend(im, Image.new("RGB", im.size, BEYAZ), 0.55 * q) if q > 0 else im
        return self.devam.kare(t - self.gecis)


def efekt_ekle(ses_yolu, anlar):
    """Seslendirme dosyasına açılış efektleri karıştırır. anlar: [(saniye, 'vinlama'|'vurus'), ...]"""
    import numpy as np
    with wave.open(str(ses_yolu)) as w:
        oran = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32)
    r = np.random.default_rng(3)
    for an, tur in anlar:
        if tur == "vurus":
            u = np.arange(int(oran * 0.4)) / oran
            e = (np.sin(2 * np.pi * (110 * u - 90 * u ** 2)) * np.exp(-u * 9)
                 + 0.35 * r.standard_normal(len(u)) * np.exp(-u * 45)) * 9000
        else:
            u = np.arange(int(oran * 0.32)) / oran
            g = np.convolve(r.standard_normal(len(u)), np.ones(6) / 6, "same")
            e = g * np.sin(np.pi * u / u[-1]) ** 3 * 9000
        b = max(0, int(an * oran))
        e = e[: max(0, len(x) - b)]
        x[b:b + len(e)] += e
    with wave.open(str(ses_yolu), "wb") as o:
        o.setnchannels(1)
        o.setsampwidth(2)
        o.setframerate(oran)
        o.writeframes(np.clip(x, -32768, 32767).astype("<i2").tobytes())


def ilerleme_ciz(d, sira, p, adet):
    """Üstteki hikâye çizgileri: `sira` (1'den başlar) dolmakta olan çizgi, p onun doluluk oranı."""
    gen = (SZ_GEN - 12 * (adet - 1)) / adet
    for i in range(adet):
        x = SZ_SOL + i * (gen + 12)
        d.rounded_rectangle((x, SZ_UST, x + gen, SZ_UST + 9), radius=5, fill=(150, 90, 96))
        dolu = 1.0 if i + 1 < sira else (max(0.0, min(1.0, p)) if i + 1 == sira else 0)
        if dolu * gen >= 10:
            d.rounded_rectangle((x, SZ_UST, x + gen * dolu, SZ_UST + 9), radius=5, fill=BEYAZ)


class Haber:
    def __init__(self, sira, toplam, h, fotolar, sure_sn, ses_metni):
        self.sure, self.sira, self.toplam, self.h = sure_sn, sira, toplam, h
        self.esit = False
        fotolar = [x for x in (fotolar or []) if x]
        bw, bh = int(VW * 1.15), int(VH * 1.15)
        if fotolar:
            from PIL import ImageEnhance
            def _canli(x):   # fotoğraf soluk durmasın: biraz kontrast ve renk
                im_ = kapla(Image.open(x).convert("RGB"), bw, bh)
                im_ = ImageEnhance.Contrast(im_).enhance(1.12)
                im_ = ImageEnhance.Color(im_).enhance(1.18)
                return Image.blend(im_, Image.new("RGB", (bw, bh), KIRMIZI), 0.05)
            self.gorseller = [_canli(x) for x in fotolar]
            # kullanıcının seçtiği birden fazla fotoğraf: her biri bir kez, süre eşit bölünür
            self.esit = bool(h.get("esit")) and len(fotolar) > 1
            while not self.esit and len(self.gorseller) < 3:   # 3'ten az bulunduysa aynı görsel farklı hareketle tekrar
                self.gorseller.append(self.gorseller[len(self.gorseller) % len(fotolar)])
        else:
            self.gorseller = [_bos_zemin(bw, bh)]
        d = ImageDraw.Draw(Image.new("L", (1, 1)))
        # rozet
        self.rozet = Image.new("RGBA", (SZ_GEN, 84), (0, 0, 0, 0))
        rd = ImageDraw.Draw(self.rozet)
        rd.rounded_rectangle((0, 0, 150, 83), radius=42, fill=BEYAZ)
        rd.text((75, 43), f"{sira}/{toplam}", font=f("Poppins-Bold.ttf", 48), fill=KIRMIZI, anchor="mm")
        kat = tr_buyuk(h.get("kategori") or "GÜNDEM")
        kf = f("Inter-Bold.otf", 30)
        kw = yazi_genislik(rd, kat, kf) + 48
        rd.rounded_rectangle((166, 14, 166 + kw, 70), radius=28, fill=KIRMIZI)
        rd.text((166 + kw / 2, 42), kat, font=kf, fill=BEYAZ, anchor="mm")
        self.pin = pin_katmani(h["ilce"]) if h.get("ilce") else None
        for boyut in (66, 60, 56, 52):
            bf = f("Poppins-Bold.ttf", boyut)
            sat = sar(d, h["baslik"], bf, SZ_GEN)
            if len(sat) <= 3:
                break
        self.baslik = katman_metin(sat[:3], bf, BEYAZ, int(boyut * 1.14))
        self.kaynak = katman_metin([f"Kaynak: {h['kaynak']}" + ("  ·  Temsili görsel" if fotolar and h.get("temsili", True) else "")],
                                   f("Inter-Medium.otf", 28), (255, 205, 210), 36, golge=False)
        v = h.get("vurgu") or {}
        self.vurgu = self._vurgu_karti(str(v["deger"]), str(v.get("etiket") or "")) if v.get("deger") else None
        # dikey yerleşim: güvenli alanın altından yukarı doğru (altyazı -> vurgu -> kaynak -> başlık)
        self.y_alt = SZ_ALT - 10 - 2 * 78 - 6
        y = self.y_alt - 34
        if self.vurgu:
            self.y_vurgu = y - self.vurgu.height
            y = self.y_vurgu - 16
        self.y_kaynak = y - 34
        self.y_baslik = self.y_kaynak - self.baslik.height + 6
        # altyazı parçaları
        kelimeler = ses_metni.split()
        self.parcalar, parca = [], []
        for k in kelimeler:
            parca.append(k)
            if len(" ".join(parca)) > 16 or k.endswith((".", "?", "!")) or (k.endswith(",") and len(parca) >= 2):
                self.parcalar.append(parca)
                parca = []
        if parca:
            self.parcalar.append(parca)
        toplam_harf = sum(len(k) + 1 for k in kelimeler)
        konusma = max(0.5, sure_sn - PAD)
        self.zaman, an = [], 0.0
        for p in self.parcalar:
            kz = []
            for k in p:
                dt = konusma * (len(k) + 1) / toplam_harf
                kz.append((an, an + dt))
                an += dt
            self.zaman.append(kz)
        self.alt_font = f("Poppins-Bold.ttf", 54)
        # karartma: üst şerit hafif, başlığın biraz üstünden aşağısı koyu (yazılar okunsun, fotoğraf üstte görünsün)
        bas = max(SZ_UST + 200, self.y_baslik - (110 if self.pin else 0) - 40)
        son = SZ_ALT + 20
        g = Image.new("L", (1, VH))
        for yy in range(VH):
            if yy < SZ_UST + 120:
                a = 0.40 * (1 - yy / (SZ_UST + 120))
            elif yy < son:
                a = 0.72 * min(1.0, max(0.0, (yy - bas) / 300))
            else:   # yazı bloğunun altında fotoğraf yine görünsün (boş koyu alan kalmasın)
                a = 0.66 - 0.30 * min(1.0, (yy - son) / 240)
            g.putpixel((0, yy), int(255 * min(0.95, a)))
        self.ort = Image.new("RGBA", (VW, VH), KOYU_KIRMIZI + (255,))
        self.ort.putalpha(g.resize((VW, VH)))

    def _vurgu_karti(self, deger, etiket):
        W_, H_ = SZ_GEN, 190
        k = Image.new("RGBA", (W_, H_), (0, 0, 0, 0))
        d = ImageDraw.Draw(k)
        d.rounded_rectangle((0, 0, W_ - 1, H_ - 1), radius=30, fill=(255, 255, 255, 250))
        d.rounded_rectangle((0, 0, 20, H_ - 1), radius=10, fill=KIRMIZI)
        for boyut in (88, 78, 68, 58, 50):
            df = f("Poppins-Bold.ttf", boyut)
            if yazi_genislik(d, tr_buyuk(deger), df) <= W_ - 80:
                break
        d.text((48, 22), tr_buyuk(deger), font=df, fill=KIRMIZI)
        if etiket:
            d.text((50, 30 + int(boyut * 1.12)), etiket[:40], font=f("Inter-SemiBold.otf", 36), fill=(70, 70, 80))
        return k

    def _arka(self, t):
        # her ~3 sn'de bir görsel değişir (haber süresi 9 sn'den uzunsa görsel sayısı artar)
        n = len(self.gorseller) if self.esit else gorsel_sayisi(self.sure)
        VURUS = self.sure / n
        vurus = min(n - 1, int(t // VURUS))
        gecen = t - vurus * VURUS
        kare = self._hareket(vurus, gecen / VURUS)
        if not self.esit:
            return kare, gecen < 0.12 and vurus > 0
        if vurus > 0 and gecen < GECIS_SN:   # yeni fotoğraf sağdan/soldan kayarak gelir
            x = int(VW * (1 - yumusak(gecen / GECIS_SN)))
            alt = self._hareket(vurus - 1, 1.0)
            alt.paste(kare, (x if vurus % 2 else -x, 0))
            return alt, False
        return kare, False

    def _hareket(self, vurus, yerel):
        img = self.gorseller[vurus % len(self.gorseller)]
        bw, bh = img.size
        # her vuruşta farklı hareket: yakınlaş / uzaklaş / yana kay
        if vurus % 3 == 0:
            z, dx = 1.0 + 0.10 * yerel, 0.0
        elif vurus % 3 == 1:
            z, dx = 1.10 - 0.08 * yerel, 0.0
        else:
            z, dx = 1.06, (yerel - 0.5) * 0.08
        cw, ch = bw / z, bh / z
        x0 = (bw - cw) / 2 + dx * bw
        y0 = (bh - ch) / 2
        x0 = max(0, min(bw - cw, x0))
        return img.resize((VW, VH), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))

    def kare(self, t):
        arka, flas = self._arka(t)
        im = arka.copy()
        im.paste(self.ort, (0, 0), self.ort)
        if flas:  # vuruş geçişinde kısa beyaz parlama
            im = Image.blend(im, Image.new("RGB", (VW, VH), BEYAZ), 0.35)
        d = ImageDraw.Draw(im)
        # haber sayısından bir fazla çizgi: sonuncusu bitiş ekranı için, izleyici onu da beklesin
        ilerleme_ciz(d, self.sira, t / self.sure, self.toplam + 1)
        im.paste(self.rozet, (SZ_SOL, SZ_UST + 28), self.rozet)
        if self.pin:
            px = int(SZ_SOL - 400 * (1 - yumusak(t / 0.35)))
            im.paste(self.pin, (px, self.y_baslik - 104), self.pin)
        a = yumusak(t / 0.35)
        b = saydam(self.baslik, max(0.25, a))
        im.paste(b, (SZ_SOL, int(self.y_baslik + 40 * (1 - a))), b)
        im.paste(self.kaynak, (SZ_SOL, self.y_kaynak), self.kaynak)
        va = yumusak((t - 0.4) / 0.4)
        if va > 0 and self.vurgu:
            vk = saydam(self.vurgu, va)
            im.paste(vk, (SZ_SOL, int(self.y_vurgu + 60 * (1 - va))), vk)
        d = ImageDraw.Draw(im)
        for p_i, kz in enumerate(self.zaman):
            if kz[0][0] <= t < (self.zaman[p_i + 1][0][0] if p_i + 1 < len(self.zaman) else self.sure):
                self._altyazi(d, self.parcalar[p_i], kz, t)
                break
        return im

    def _altyazi(self, d, kelimeler, kz, t):
        font = self.alt_font
        bosluk = yazi_genislik(d, " ", font)
        genislikler = [yazi_genislik(d, k, font) for k in kelimeler]
        satirlar, sat, sw = [], [], 0
        for i, w in enumerate(genislikler):
            if sat and sw + bosluk + w > SZ_GEN - 50:
                satirlar.append(sat)
                sat, sw = [], 0
            sw += (bosluk if sat else 0) + w
            sat.append(i)
        satirlar.append(sat)
        satirlar = satirlar[:2]
        y = self.y_alt
        d.rounded_rectangle((SZ_SOL, y - 16, SZ_SAG, y + 78 * len(satirlar) + 6), radius=26, fill=(60, 4, 12))
        for s in satirlar:
            toplam = sum(genislikler[i] for i in s) + bosluk * (len(s) - 1)
            x = SZ_SOL + (SZ_GEN - toplam) / 2
            for i in s:
                aktif = kz[i][0] <= t
                d.text((x + 3, y + 4), kelimeler[i], font=font, fill=(40, 0, 6))
                d.text((x, y), kelimeler[i], font=font, fill=SARI if aktif else BEYAZ)
                x += genislikler[i] + bosluk
            y += 78


def yayli(q):
    """Hedefi hafifçe aşıp oturan yay hareketi (0 → 1)."""
    if q <= 0:
        return 0.0
    if q >= 1:
        return 1.0
    return 1 - math.exp(-6.5 * q) * math.cos(8.5 * q) * (1 - q)


def yuvarlak_maske(g, y, r):
    """Kenarı pürüzsüz yuvarlak köşeli maske (4 kat çizilip küçültülür)."""
    m = Image.new("L", (g * 4, y * 4), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, g * 4 - 1, y * 4 - 1), r * 4, fill=255)
    return m.resize((g, y), Image.LANCZOS)


def golgeli(k, bulanik=22, kayma=18, koyuluk=0.6):
    """Katmanın altına yumuşak gölge ekler; dönen görsel her yanda `pay` kadar büyür."""
    pay = bulanik * 2 + kayma
    z = Image.new("RGBA", (k.width + 2 * pay, k.height + 2 * pay), (0, 0, 0, 0))
    a = Image.new("L", z.size, 0)
    a.paste(k.getchannel("A").point(lambda v: int(v * koyuluk)), (pay, pay + kayma))
    z.putalpha(a.filter(ImageFilter.GaussianBlur(bulanik)))
    z.alpha_composite(k, (pay, pay))
    return z


def gecisli(g, y, ust, alt):
    z = Image.new("RGB", (1, y))
    for i in range(y):
        o = i / max(1, y - 1)
        z.putpixel((0, i), tuple(int(ust[j] * (1 - o) + alt[j] * o) for j in range(3)))
    return z.resize((g, y))


class Kapanis:
    """Bitiş: "Düşünceni merak ediyoruz", sırayla öne çıkan 3 haber, yazılan yorum kutusu ve "Takip Et"."""

    KART_G, KART_Y = 940, 210
    MERKEZ_Y = (660, 890, 1120)
    YORUM_Y = 1308
    BUTON_Y = 1520
    SECIM = 1.0         # kartların sırayla öne çıkmaya başladığı an
    ADIM = 0.55         # bir karttan ötekine geçiş
    BUTON = 1.15        # takip düğmesinin gelişi
    BAS = 2.05          # parmağın ilk basışı
    TEKRAR = 0.9

    def __init__(self, sure_sn, haberler, fotolar):
        self.sure = sure_sn
        n = len(haberler)
        hamlar = []
        for i in range(n):
            foto = fotolar[i] if i < len(fotolar) else None
            if isinstance(foto, (list, tuple)):
                foto = foto[0] if foto else None
            hamlar.append(Image.open(foto).convert("RGB") if foto else gecisli(900, 900, (60, 80, 130), (20, 20, 40)))
        # arka plan: her haberin bulanık, lacivert karartılmış fotoğrafı
        lacivert = Image.new("RGB", (VW // 4, VH // 4), (6, 14, 36))
        self.fonlar = [Image.blend(kapla(h, VW // 4, VH // 4).filter(ImageFilter.GaussianBlur(9)), lacivert, 0.66)
                       for h in hamlar]
        golge = Image.linear_gradient("L").resize((VW, VH))      # alta doğru koyulaşma
        self.karartma = Image.new("RGBA", (VW, VH), (3, 8, 22, 0))
        self.karartma.putalpha(golge.point(lambda v: int(v * 0.75)))
        self.fotolar = [kapla(h, int(self.KART_G * 1.14), int(self.KART_Y * 1.14)) for h in hamlar]
        perde = Image.linear_gradient("L").rotate(-90, expand=True).resize((self.KART_G, self.KART_Y))
        self.perde = Image.new("RGBA", (self.KART_G, self.KART_Y), (4, 10, 28, 0))
        self.perde.putalpha(perde.point(lambda v: int(min(245, v * 1.55))))   # solda koyu, sağda saydam
        self.maske = yuvarlak_maske(self.KART_G, self.KART_Y, 42)
        self.yazilar = [self._yazi(i, h) for i, h in enumerate(haberler)]
        # başlık: harf harf yükselen "DÜŞÜNCENİ", altında altın renkli "MERAK EDİYORUZ"
        bf = f("Poppins-Bold.ttf", 84)
        olc = ImageDraw.Draw(Image.new("L", (1, 1)))
        ust = "DÜŞÜNCENİ"
        bas = VW / 2 - olc.textlength(ust, font=bf) / 2
        self.harfler = []
        for i, h in enumerate(ust):
            g = int(olc.textlength(h, font=bf))
            k = Image.new("RGBA", (g + 24, 130), (0, 0, 0, 0))
            ImageDraw.Draw(k).text((12, 10), h, font=bf, fill=BEYAZ)
            self.harfler.append((golgeli(k, 9, 6, 0.8), bas + olc.textlength(ust[:i], font=bf) + g / 2))
        vf = f("Poppins-Bold.ttf", 104)
        yazi = "MERAK EDİYORUZ"
        kutu = olc.textbbox((0, 0), yazi, font=vf)
        g, y = kutu[2] + 20, kutu[3] + 20
        harf = Image.new("L", (g, y), 0)
        ImageDraw.Draw(harf).text((10, 0), yazi, font=vf, fill=255)
        sari = gecisli(g, y, (255, 244, 130), (255, 164, 0)).convert("RGBA")
        sari.putalpha(harf)
        self.vurgu = golgeli(sari, 16, 10, 0.75)
        # takip düğmesi: geçişli dolgu
        g, y = 700, 188
        dugme = gecisli(g, y, (255, 134, 20), (232, 40, 40)).convert("RGBA")
        d = ImageDraw.Draw(dugme)
        d.text((g // 2, y // 2), "TAKİP ET", font=f("Poppins-Bold.ttf", 96), fill=BEYAZ, anchor="mm")
        d.rounded_rectangle((3, 3, g - 4, y - 4), y // 2 - 3, outline=(255, 255, 255, 150), width=5)
        dugme.putalpha(yuvarlak_maske(g, y, y // 2))
        self.dugme = dugme
        hale = Image.new("L", (g + 240, y + 240), 0)
        ImageDraw.Draw(hale).rounded_rectangle((120, 120, 120 + g, 120 + y), y // 2, fill=255)
        self.hale = hale.filter(ImageFilter.GaussianBlur(48))
        self.el = golgeli(el_gorseli().resize((290, 271), Image.LANCZOS), 14, 16, 0.55)
        self.el_pay = 14 * 2 + 16
        nokta = Image.new("L", (64, 64), 0)
        ImageDraw.Draw(nokta).ellipse((12, 12, 52, 52), fill=255)
        self.nokta = nokta.filter(ImageFilter.GaussianBlur(9))

    def _yazi(self, i, h):
        g, y = self.KART_G, self.KART_Y
        k = Image.new("RGBA", (g, y), (0, 0, 0, 0))
        d = ImageDraw.Draw(k)
        d.text((76, y // 2), str(i + 1), font=f("Poppins-Bold.ttf", 112), fill=SARI, anchor="mm")
        d.line([(148, 40), (148, y - 40)], fill=(255, 255, 255, 80), width=4)
        yer = tr_buyuk(h.get("ilce") or h.get("kategori") or "Antalya")
        ef = f("Poppins-Bold.ttf", 28)
        d.rounded_rectangle((180, 24, 180 + d.textlength(yer, font=ef) + 36, 68), 22, fill=(226, 24, 40))
        d.text((198, 46), yer, font=ef, fill=BEYAZ, anchor="lm")
        yf = f("Poppins-Bold.ttf", 38)
        satirlar = sar(d, h.get("baslik") or "", yf, 700)
        if len(satirlar) > 2:
            satirlar = [satirlar[0], satirlar[1].rstrip(" ,;:") + "…"]
            while d.textlength(satirlar[1], font=yf) > 700 and len(satirlar[1]) > 2:
                satirlar[1] = satirlar[1][:-2].rstrip() + "…"
        ilk = 112 if len(satirlar) == 2 else 137
        for n, satir in enumerate(satirlar):
            d.text((180, ilk + n * 52), satir, font=yf, fill=BEYAZ, anchor="lm", stroke_width=1, stroke_fill=(4, 10, 28))
        return k

    def _yorum_kutusu(self, t):
        """Kendi kendine yazılan yorum satırı ve gönder düğmesi."""
        g, y = 860, 116
        k = Image.new("RGBA", (g, y), (0, 0, 0, 0))
        d = ImageDraw.Draw(k)
        d.rounded_rectangle((0, 0, g - 1, y - 1), y // 2, fill=(255, 255, 255, 250))
        yf = f("Poppins-Bold.ttf", 44)
        metin = "Yorumlara yaz…"
        gorunen = metin[:max(0, int((t - self.SECIM - 0.15) * 17))]
        d.text((56, y // 2), gorunen, font=yf, fill=(10, 22, 48), anchor="lm")
        if int(t * 3) % 2 == 0 or len(gorunen) < len(metin):
            x = 62 + d.textlength(gorunen, font=yf)
            d.rectangle((x, 30, x + 5, y - 30), fill=(226, 24, 40))
        hazir = len(gorunen) == len(metin)
        r = 46 + (3 * math.sin(t * 9) if hazir else 0)
        mx, my = g - 62, y // 2
        d.ellipse((mx - r, my - r, mx + r, my + r), fill=(226, 24, 40) if hazir else (160, 170, 190))
        d.polygon([(mx - 20, my - 22), (mx + 26, my), (mx - 20, my + 22), (mx - 10, my)], fill=BEYAZ)
        return golgeli(k, 14, 10, 0.5)

    def anlar(self):
        """Ses efektlerinin saniyeleri (sahne başına göre)."""
        n = len(self.fotolar)
        gelis = [(0.0, "vinlama"), (0.3, "vurus")] + [(0.3 + i * 0.14, "vinlama") for i in range(n)]
        secim = [(self.SECIM + i * self.ADIM, "vinlama") for i in range(1, int((self.sure - self.SECIM) / self.ADIM))]
        tiklar = [(self.BAS + i * self.TEKRAR, "vurus") for i in range(int(max(0, self.sure - self.BAS) / self.TEKRAR) + 1)]
        return gelis + [a for a in secim if a[0] < self.BAS] + tiklar

    def _agirliklar(self, t):
        """Her kartın o anki "seçilmişlik" oranı; geçişler yumuşaktır."""
        n = len(self.fotolar)
        agirlik = [0.0] * n
        if t < self.SECIM:
            return agirlik
        k = int((t - self.SECIM) / self.ADIM)
        o = yumusak((t - self.SECIM - k * self.ADIM) / 0.22)
        agirlik[k % n] += o
        if k:
            agirlik[(k - 1) % n] += 1 - o
        return agirlik

    @staticmethod
    def _koy(im, k, cx, cy, olcek=1.0, alfa=1.0):
        if alfa <= 0.01 or olcek <= 0.02:
            return
        if abs(olcek - 1) > 0.002:
            k = k.resize((max(1, int(k.width * olcek)), max(1, int(k.height * olcek))), Image.BICUBIC)
        im.paste(k, (int(cx - k.width / 2), int(cy - k.height / 2)), saydam(k, alfa))

    def _fon(self, t, agirlik):
        fon = self.fonlar[0]
        toplam = agirlik[0]
        for i in range(1, len(self.fonlar)):
            toplam += agirlik[i]
            if agirlik[i] > 0:
                fon = Image.blend(fon, self.fonlar[i], agirlik[i] / toplam)
        yak = 1.14 - 0.1 * min(1.0, t / max(self.sure, 0.1))
        g, y = fon.width / yak, fon.height / yak
        x0, y0 = (fon.width - g) / 2, (fon.height - y) / 2
        im = fon.resize((VW, VH), Image.BICUBIC, box=(x0, y0, x0 + g, y0 + y)).convert("RGBA")
        im.alpha_composite(self.karartma)
        for i in range(22):   # yumuşak ışık tanecikleri
            x = (i * 353) % VW + 30 * math.sin(t * 1.3 + i)
            y = VH - ((t * (90 + (i % 5) * 45) + i * 271) % (VH + 100))
            boy = 26 + i % 5 * 14
            im.paste((255, 205, 110), (int(x), int(y)), self.nokta.resize((boy, boy)).point(lambda v: v * (70 + i % 3 * 30) // 255))
        return im

    def _ciz(self, t):
        agirlik = self._agirliklar(t)
        im = self._fon(t, agirlik)
        cx = VW // 2
        # başlık
        for i, (k, x) in enumerate(self.harfler):
            q = (t - i * 0.035) / 0.45
            self._koy(im, k, x, 330 + (1 - yayli(q)) * 70, 1.0, yumusak(q * 2))
        q = (t - 0.3) / 0.6
        if q > 0:
            self._koy(im, self.vurgu, cx, 440, 1.45 - 0.45 * yayli(q), yumusak(q * 3))
            ciz = yumusak((t - 0.65) / 0.4)
            if ciz > 0:
                d = ImageDraw.Draw(im, "RGBA")
                d.rounded_rectangle((cx - 300 * ciz, 514, cx + 300 * ciz, 524), 6, fill=(226, 24, 40))
        # kartlar
        sira = sorted(range(len(self.fotolar)), key=lambda i: agirlik[i])
        secili_var = min(1.0, sum(agirlik))
        for i in sira:
            q = (t - 0.35 - i * 0.13) / 0.6
            if q <= 0:
                continue
            e = yayli(q)
            w = agirlik[i]
            k = self.fotolar[i]
            yak = (t * 0.05 + 0.3 * i) % 1.0   # fotoğraf kart içinde yavaşça kayar
            ox, oy = int((k.width - self.KART_G) * yak), int((k.height - self.KART_Y) * (1 - yak))
            kart = k.crop((ox, oy, ox + self.KART_G, oy + self.KART_Y)).convert("RGBA")
            kart.alpha_composite(self.perde)
            los = secili_var * (1 - w)
            if los > 0.01:   # yalnız fotoğraf kararır, yazı net kalır
                kart.alpha_composite(Image.new("RGBA", kart.size, (6, 12, 32, int(90 * los))))
            kart.alpha_composite(self.yazilar[i])
            d = ImageDraw.Draw(kart)
            d.rounded_rectangle((1, 1, self.KART_G - 2, self.KART_Y - 2), 41, outline=(255, 255, 255, 70), width=3)
            if w > 0.01:
                d.rounded_rectangle((3, 3, self.KART_G - 4, self.KART_Y - 4), 40, outline=(255, 205, 40, int(255 * w)), width=9)
                px = -200 + (self.KART_G + 400) * yumusak(((t - self.SECIM) % self.ADIM) / 0.45)   # parlama şeridi
                isik = Image.new("RGBA", kart.size, (0, 0, 0, 0))
                ImageDraw.Draw(isik).polygon([(px, 0), (px + 70, 0), (px - 30, self.KART_Y), (px - 100, self.KART_Y)],
                                             fill=(255, 255, 255, int(60 * w)))
                kart.alpha_composite(isik)
            kart.putalpha(self.maske)
            self._koy(im, golgeli(kart, 18, 14, 0.55), cx, self.MERKEZ_Y[i] + (1 - e) * 260,
                      0.86 + 0.14 * e + 0.025 * w, yumusak(q * 2.2))
        q = (t - self.SECIM) / 0.5
        if q > 0:
            self._koy(im, self._yorum_kutusu(t), cx, self.YORUM_Y, 0.7 + 0.3 * yayli(q), yumusak(q * 2.5))
        u = t - self.BUTON
        if u > 0:
            gecti = (t - self.BAS) % self.TEKRAR if t >= self.BAS else 9.0
            olcek = (0.4 + 0.6 * yayli(u / 0.6)) * (1 + 0.022 * math.sin(t * 6.5))
            if gecti < 0.2:
                olcek *= 1 - 0.1 * math.sin(math.pi * gecti / 0.2)
            alfa = yumusak(u / 0.2)
            nabiz = (0.55 + 0.25 * math.sin(t * 6.5)) * alfa
            im.paste((255, 92, 30), (cx - self.hale.width // 2, self.BUTON_Y - self.hale.height // 2),
                     self.hale.point(lambda v: int(v * nabiz)))
            if gecti < 0.6:   # basışta yayılan halka
                q = gecti / 0.6
                pay = 60 * yumusak(q)
                halka = Image.new("RGBA", (1080, 520), (0, 0, 0, 0))
                ImageDraw.Draw(halka).rounded_rectangle((540 - 350 - pay, 260 - 94 - pay, 540 + 350 + pay, 260 + 94 + pay),
                                                        int(94 + pay), outline=(255, 214, 90, int(230 * (1 - q))), width=int(12 * (1 - q)) + 2)
                im.alpha_composite(halka, (0, self.BUTON_Y - 260))
            k = self.dugme.copy()
            px = -250 + 1200 * (((t - self.BUTON) % 1.3) / 0.6)
            isik = Image.new("RGBA", k.size, (0, 0, 0, 0))
            ImageDraw.Draw(isik).polygon([(px, 0), (px + 90, 0), (px + 10, k.height), (px - 80, k.height)], fill=(255, 255, 255, 95))
            k.alpha_composite(isik.filter(ImageFilter.GaussianBlur(10)))
            k.putalpha(self.dugme.getchannel("A"))
            self._koy(im, golgeli(k, 16, 16, 0.6), cx, self.BUTON_Y, olcek, alfa)
            gel = yumusak((t - self.BAS + 0.55) / 0.55)
            if gel > 0:   # parmak gelir, düğmeye basıp kalkar
                kalk = math.sin(math.pi * gecti / self.TEKRAR) if gecti < 9 else 0.0
                boy = 1 - 0.08 * math.sin(math.pi * gecti / 0.2) if gecti < 0.2 else 1.0
                x = cx + 245 + (1 - gel) * 640 + kalk * 55
                y = self.BUTON_Y + 8 + (1 - gel) * 420 + kalk * 62
                el = self.el if boy == 1.0 else self.el.resize((int(self.el.width * boy), int(self.el.height * boy)), Image.BICUBIC)
                pay = self.el_pay * boy
                im.paste(el, (int(x - pay - 290 * boy * 0.17), int(y - pay - 271 * boy * 0.05)), el)
        return im.convert("RGB")

    def kare(self, t):
        im = self._ciz(t)
        adet = len(self.fotolar) + 1
        ilerleme_ciz(ImageDraw.Draw(im), adet, t / self.sure, adet)   # son çizgi bitiş ekranında dolar
        return im


def ses_birlestir(parcalar, cikis):
    """Parçaları tek tek temizler (baş/son tıslama ve tık sesleri), aralara sessizlik koyup birleştirir."""
    import numpy as np
    tum = []
    for yol, _ in parcalar:
        with wave.open(yol) as w:
            x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32)
        if x.size == 0:
            raise ValueError("boş ses parçası (seslendirme üretilemedi)")
        # baştaki/sondaki çok sessiz kısımları kırp (nefes/tıslama)
        esik = 0.02 * max(1.0, np.abs(x).max())
        dolu = np.where(np.abs(x) > esik)[0]
        if len(dolu):
            x = x[max(0, dolu[0] - 1200): dolu[-1] + 2400]
        # yumuşak giriş/çıkış: parça geçişlerinde 'çıt' sesi olmasın
        g = min(len(x) // 4, int(24000 * 0.03))
        c = min(len(x) // 4, int(24000 * 0.08))
        if g:
            x[:g] *= np.linspace(0, 1, g)
        if c:
            x[-c:] *= np.linspace(1, 0, c)
        tum.append(x)
        tum.append(np.zeros(int(24000 * PAD), dtype=np.float32))
    y = np.concatenate(tum)
    with wave.open(cikis, "wb") as o:
        o.setnchannels(1)
        o.setsampwidth(2)
        o.setframerate(24000)
        o.writeframes(np.clip(y, -32768, 32767).astype("<i2").tobytes())
    return [len(tum[2 * k]) / 24000 for k in range(len(parcalar))]


def kare_bos_mu(img, esik=2.0):
    """Neredeyse tek renk (boş) kare mi? Parlaklık sapması çok düşükse boş sayılır."""
    from PIL import ImageStat
    return ImageStat.Stat(img.convert("L")).stddev[0] < esik


def ses_gecerli(sureler, min_sn=0.5):
    """Her seslendirme parçası gerçekten dolu olmalı; boş ya da çok kısa parça videoyu bozar."""
    if not sureler:
        return False, "ses parçası yok"
    for i, s in enumerate(sureler):
        if s < min_sn:
            return False, f"{i + 1}. ses parçası boş ya da çok kısa ({s:.2f} sn)"
    return True, "ok"


def probe_ayikla(metin, beklenen):
    """ffprobe JSON çıktısından: video ve ses akışı var mı, süre beklenene yakın mı."""
    try:
        veri = json.loads(metin)
    except (TypeError, ValueError):
        return False, "ffprobe çıktısı okunamadı"
    akislar = veri.get("streams", [])
    if not any(a.get("codec_type") == "video" for a in akislar):
        return False, "video akışı yok"
    if not any(a.get("codec_type") == "audio" for a in akislar):
        return False, "ses akışı yok"
    try:
        sure = float((veri.get("format") or {}).get("duration") or 0)
    except (TypeError, ValueError):
        return False, "süre okunamadı"
    tol = max(1.0, 0.05 * beklenen)
    if abs(sure - beklenen) > tol:
        return False, f"süre uyuşmuyor: {sure:.1f} sn, beklenen {beklenen:.1f} sn"
    return True, "ok"


def video_dogrula(yol, beklenen):
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(yol)],
                           capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        return False, f"ffprobe çalışmadı: {e}"
    if r.returncode != 0:
        return False, "ffprobe hata verdi (video bozuk olabilir)"
    return probe_ayikla(r.stdout, beklenen)


def sahne_sureleri(sureler, n_haber):
    """Seslendirme parçaları: [kanca, tanıtım, haber_1 .. haber_n, kapanış_slogan].
    Dönüş: (giriş süresi = kanca + tanıtım, her haberin süresi, kapanış slogan süresi).
    Kapanış logosu yalnızca son haberin sesi bittikten sonra gelir."""
    beklenen = 2 + n_haber + 1
    if len(sureler) != beklenen:
        raise ValueError(f"ses parçası sayısı {len(sureler)}, beklenen {beklenen}")
    giris = sureler[0] + sureler[1]
    haberler = list(sureler[2:2 + n_haber])
    return giris, haberler, sureler[-1]


def etkili_sona(haberler):
    """En etkili haber sona gider: rakamlı vurgusu olan ve puanı yüksek olan. Sıra dışarıdan (ilk → son) okunur."""
    import kanca

    def anahtar(h):
        vurgu = (h.get("vurgu") or {}).get("deger", "") if isinstance(h.get("vurgu"), dict) else ""
        return (bool(re.search(r"\d", vurgu)), kanca.puan(h.get("baslik", "")))
    return sorted(haberler, key=anahtar)


def uret(tarih, haberler, fotolar, ses_parcalari, ses_metinleri, cikis, ekran_kancasi="", kapak_foto=None):
    cikis = Path(cikis)
    sessiz = cikis.with_suffix(".sessiz.mp4")
    ses = cikis.with_suffix(".wav")
    muzik_yolu = cikis.with_suffix(".muzik.wav")
    sureler = ses_birlestir(ses_parcalari, str(ses))   # temizlenmiş gerçek süreler
    ok, neden = ses_gecerli(sureler)
    if not ok:
        raise RuntimeError(f"ses üretilemedi: {neden}")
    kapak = [f[0] if isinstance(f, (list, tuple)) and f else (f if not isinstance(f, (list, tuple)) else None)
             for f in fotolar]
    if kapak_foto:   # kapak (hook) için ayrı yüklenen fotoğraf
        kapak = [kapak_foto]
    giris_sn, haber_sn, kapanis_sn = sahne_sureleri(sureler, len(haberler))
    # ses: kanca + boşluk + tanıtım + boşluk; her cümlenin kendi ekranı var
    sahneler = [Giris(tarih, sureler[0] + PAD, haberler, kapak, ekran_kancasi or "Antalya'da bugün"),
                TakipTanitim(sureler[1] + PAD, haberler, fotolar)]
    for i, h in enumerate(haberler):
        fl = fotolar[i] if isinstance(fotolar[i], (list, tuple)) else [fotolar[i]]
        sahneler.append(Haber(i + 1, len(haberler), h, fl, haber_sn[i] + PAD, ses_metinleri[i + 2]))
    sahneler.append(Kapanis(max(4.8, kapanis_sn + PAD + 0.8), haberler, fotolar))
    t0, tanitim = sahneler[0].sure, sahneler[1]
    bitis_bas = sum(s.sure for s in sahneler[:-1])
    efekt_ekle(ses, [(0.0, "vurus")] + [(z, "vurus") for z in sahneler[0].zamanlar[2::3]]
               + [(t0 - 0.2, "vinlama"), (t0 + 0.12, "vurus")]
               + [(t0 + v - 0.18, "vinlama") for v in tanitim.vuruslar]
               + [(t0 + v + 0.08, "vurus") for v in tanitim.vuruslar]
               + [(t0 + tanitim.sure - tanitim.CIKIS_SN, "vinlama")]
               + [(t0 + v, tur) for v, tur in tanitim.anlar()]
               + [(bitis_bas + an, tur) for an, tur in sahneler[-1].anlar()])
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{VW}x{VH}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                          "-crf", "24", "-pix_fmt", "yuv420p", str(sessiz)], stdin=subprocess.PIPE)
    kare_sayisi = 0
    bos_ust_uste = 0
    for s in sahneler:
        n = int(round(s.sure * FPS))
        for i in range(n):
            img = s.kare(i / FPS).convert("RGB")
            if kare_sayisi % 5 == 0:   # her 5 karede bir örnek: 0,5 sn üst üste boş kare = bozuk video
                bos_ust_uste = bos_ust_uste + 5 if kare_bos_mu(img) else 0
                if bos_ust_uste >= 15:
                    p.stdin.close()
                    p.wait()
                    raise RuntimeError("boş kare tespit edildi (0,5 sn üst üste tek renk)")
            p.stdin.write(img.tobytes())
            kare_sayisi += 1
    p.stdin.close()
    p.wait()
    # Fon müziği yok (istek üzerine); yalnız temizlenmiş seslendirme
    # Ses işlenmeden, ilk videodaki gibi doğal bırakılır (gürültü azaltma/sıkıştırma sesi yapay yapıyordu)
    sure = kare_sayisi / FPS
    muzik = KOK / "assets" / "muzik" / "just-breaking.mp3"
    girdi = ["-i", str(sessiz), "-i", str(ses)]
    if muzik.exists():
        # Fon müziği: video boyunca döngü, sesin ~10 dB altında; spiker konuşurken biraz kısılır, sonda yavaşça biter.
        # Seslendirmenin kendisine işlem yapılmaz (doğal kalsın).
        girdi += ["-stream_loop", "-1", "-i", str(muzik)]
        filtre = ("[1:a]aresample=48000,aformat=channel_layouts=stereo,apad,asplit=2[v][sc];"
                  "[2:a]aresample=48000,aformat=channel_layouts=stereo,"
                  # müziğin kendi vuruşlarını (efekt gibi duyulan patlamaları) bastır, sonra seviyeyi yükselt
                  "acompressor=threshold=-26dB:ratio=6:attack=5:release=250:makeup=4,volume=0.2[m];"
                  "[m][sc]sidechaincompress=threshold=0.05:ratio=4:attack=10:release=400[md];"
                  f"[md]afade=t=in:d=0.3,afade=t=out:st={max(0.0, sure - 1.5):.2f}:d=1.5[mf];"
                  "[v][mf]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.97[a]")
    else:
        filtre = "[1:a]aresample=48000,aformat=channel_layouts=stereo,alimiter=limit=0.97[a]"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *girdi,
                    "-filter_complex", filtre, "-map", "0:v", "-map", "[a]",
                    "-c:v", "copy", "-c:a", "aac", "-ar", "48000", "-b:a", "128k", "-shortest",
                    "-movflags", "+faststart", str(cikis)], check=True)
    for gecici in (sessiz, ses, muzik_yolu):
        gecici.unlink(missing_ok=True)
    ok, neden = video_dogrula(cikis, kare_sayisi / FPS)   # bozuk ya da sessiz video yayınlanmaz
    if not ok:
        raise RuntimeError(f"video doğrulanamadı: {neden}")
    print(f"Video hazır: {cikis} ({kare_sayisi / FPS:.1f} sn)")
    return kare_sayisi / FPS
