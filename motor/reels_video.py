"""'Günün 3 Haberi' dikey Reels videosunu (1080x1920, 30 fps) çizer ve seslendirmeyle birleştirir."""
import math
import subprocess
import wave
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from tasarim import KOK, TURKUAZ, KOYU, TURUNCU, BEYAZ, f, imza, sar, yazi_genislik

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


def katman_metin(satirlar, font, renk, aralik, golge=True):
    gen = int(max(yazi_genislik(ImageDraw.Draw(Image.new("L", (1, 1))), s, font) for s in satirlar)) + 20
    yuk = aralik * len(satirlar) + 30
    k = Image.new("RGBA", (gen, yuk), (0, 0, 0, 0))
    if golge:
        g = Image.new("L", (gen, yuk), 0)
        gd = ImageDraw.Draw(g)
        for i, s in enumerate(satirlar):
            gd.text((4, i * aralik + 6), s, font=font, fill=170)
        g = g.filter(ImageFilter.GaussianBlur(8))
        k.paste((0, 0, 0, 255), (0, 0), g)
    d = ImageDraw.Draw(k)
    for i, s in enumerate(satirlar):
        d.text((0, i * aralik), s, font=font, fill=renk)
    return k


def saydam(k, oran):
    if oran >= 0.999:
        return k
    k = k.copy()
    k.putalpha(k.getchannel("A").point(lambda v: int(v * max(0.0, oran))))
    return k


def logo_daire(boyut):
    logo = Image.open(KOK / "assets" / "logo-07.png").convert("RGB").resize((boyut, boyut), Image.LANCZOS)
    m = Image.new("L", (boyut, boyut), 0)
    ImageDraw.Draw(m).ellipse((0, 0, boyut - 1, boyut - 1), fill=255)
    logo.putalpha(m)
    return logo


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
class Giris:
    """Kanca: üstte 'GÜNÜN 3 HABERİ', altta sırayla kayarak gelen 3 haber önizleme kartı."""

    def __init__(self, tarih, sure_sn, haberler, fotolar):
        self.sure = sure_sn
        self.zemin = gecis_zemin(TURKUAZ, KOYU)
        bf = f("Poppins-Bold.ttf", 120)
        self.gunun = katman_metin(["GÜNÜN"], bf, BEYAZ, 140)
        self.uc = katman_metin(["3"], bf, TURUNCU, 140)
        self.haberi = katman_metin(["HABERİ"], bf, BEYAZ, 140)
        self.tarih = katman_metin([tarih + " · Antalya"], f("Poppins-Medium.ttf", 44), (225, 245, 248), 54,
                                  golge=False)
        self.kartlar = [self._kart(i + 1, h, fotolar[i]) for i, h in enumerate(haberler)]

    def _kart(self, no, h, foto):
        W_, H_ = 960, 250
        k = Image.new("RGBA", (W_, H_), (0, 0, 0, 0))
        d = ImageDraw.Draw(k)
        d.rounded_rectangle((0, 0, W_ - 1, H_ - 1), radius=34, fill=(255, 255, 255, 245))
        if foto:
            fimg = Image.open(foto).convert("RGB")
            oran = max(210 / fimg.width, 210 / fimg.height)
            fimg = fimg.resize((int(fimg.width * oran) + 1, int(fimg.height * oran) + 1), Image.LANCZOS)
            x, y = (fimg.width - 210) // 2, (fimg.height - 210) // 2
            fimg = fimg.crop((x, y, x + 210, y + 210))
        else:
            fimg = gecis_zemin(KIRMIZI, KOYU_KIRMIZI).resize((210, 210))
        m = Image.new("L", (210, 210), 0)
        ImageDraw.Draw(m).rounded_rectangle((0, 0, 209, 209), radius=26, fill=255)
        k.paste(fimg, (20, 20), m)
        d.ellipse((150, 150, 222, 222), fill=KIRMIZI)
        d.text((186, 187), str(no), font=f("Poppins-Bold.ttf", 44), fill=BEYAZ, anchor="mm")
        kat = tr_buyuk(h.get("kategori") or "GÜNDEM")
        d.text((260, 34), kat + (f"  ·  {h['ilce']}" if h.get("ilce") else ""), font=f("Inter-Bold.otf", 28),
               fill=KIRMIZI)
        for boyut in (44, 40, 36):
            tf = f("Poppins-Bold.ttf", boyut)
            sat = sar(d, h["baslik"], tf, W_ - 300)
            if len(sat) <= 3:
                break
        y = 80
        for s_ in sat[:3]:
            d.text((260, y), s_, font=tf, fill=(30, 30, 36))
            y += int(boyut * 1.18)
        return k

    def kare(self, t):
        im = self.zemin.copy()
        imza(im, 60, 110, yukseklik=72)
        a = yumusak(t / 0.35)
        x = int(-600 + 660 * a)
        im.paste(self.gunun, (x, 220), self.gunun)
        p = yumusak((t - 0.15) / 0.35)
        if p > 0:
            olcek = 0.5 + 0.5 * p + 0.08 * math.sin(min(1, p) * math.pi)
            uc = self.uc.resize((max(1, int(self.uc.width * olcek)), max(1, int(self.uc.height * olcek))))
            im.paste(uc, (int(60 + self.uc.width / 2 - uc.width / 2), int(360 + self.uc.height / 2 - uc.height / 2)), uc)
        hedef = 60 + self.uc.width + 14
        x2 = int(VW + 40 - (VW + 40 - hedef) * yumusak((t - 0.25) / 0.35))
        im.paste(self.haberi, (x2, 360), self.haberi)
        ta = yumusak((t - 0.5) / 0.4)
        s_ = saydam(self.tarih, ta)
        im.paste(s_, (64, 545), s_)
        for i, k in enumerate(self.kartlar):
            ka = yumusak((t - 0.55 - i * 0.28) / 0.4)
            if ka <= 0:
                continue
            kx = int(60 + (VW) * (1 - ka))
            ky = 680 + i * 280
            kk = saydam(k, ka)
            im.paste(kk, (kx, ky), kk)
        return im


class Haber:
    def __init__(self, sira, toplam, h, foto, sure_sn, ses_metni):
        self.sure, self.sira, self.toplam, self.h = sure_sn, sira, toplam, h
        self.zemin = Image.new("RGB", (VW, VH), KOYU_KIRMIZI)
        bw, bh = int(VW * 1.12), int(FOTO_Y * 1.12)
        if foto:
            fimg = Image.open(foto).convert("RGB")
            oran = max(bw / fimg.width, bh / fimg.height)
            fimg = fimg.resize((int(fimg.width * oran) + 1, int(fimg.height * oran) + 1), Image.LANCZOS)
            x, y = (fimg.width - bw) // 2, (fimg.height - bh) // 3
            self.foto = fimg.crop((x, y, x + bw, y + bh))
            self.foto = Image.blend(self.foto, Image.new("RGB", self.foto.size, KIRMIZI), 0.18)
        else:
            self.foto = gecis_zemin(KIRMIZI, KOYU_KIRMIZI).resize((bw, bh))
        # alt kararma + üst kararma
        ort = Image.new("RGBA", (VW, FOTO_Y), (0, 0, 0, 0))
        g = Image.new("L", (1, FOTO_Y))
        for yy in range(FOTO_Y):
            t = max(0.0, (yy - FOTO_Y * 0.35) / (FOTO_Y * 0.65))
            u = max(0.0, 1 - yy / 260) * 0.55
            g.putpixel((0, yy), int(255 * max(min(1.0, t ** 1.2), u)))
        renk = Image.new("RGBA", (VW, FOTO_Y), KOYU_KIRMIZI + (255,))
        ort.paste(renk, (0, 0), g.resize((VW, FOTO_Y)))
        self.ort = ort
        self.logo = logo_daire(96)
        # rozet: sıra numarası + kategori
        self.rozet = Image.new("RGBA", (700, 110), (0, 0, 0, 0))
        d = ImageDraw.Draw(self.rozet)
        d.ellipse((0, 0, 109, 109), fill=BEYAZ)
        d.text((55, 56), str(sira), font=f("Poppins-Bold.ttf", 66), fill=KIRMIZI, anchor="mm")
        kat = tr_buyuk(h.get("kategori") or "GÜNDEM")
        kf = f("Inter-Bold.otf", 34)
        kw = yazi_genislik(d, kat, kf) + 56
        d.rounded_rectangle((130, 24, 130 + kw, 86), radius=31, fill=KIRMIZI)
        d.text((130 + kw / 2, 55), kat, font=kf, fill=BEYAZ, anchor="mm")
        self.pin = pin_katmani(h["ilce"]) if h.get("ilce") else None
        for boyut in (74, 68, 62, 56):
            bf = f("Poppins-Bold.ttf", boyut)
            sat = sar(ImageDraw.Draw(self.zemin), h["baslik"], bf, VW - 140)
            if len(sat) <= 3:
                break
        self.baslik = katman_metin(sat[:3], bf, BEYAZ, int(boyut * 1.15))
        self.kaynak = katman_metin([f"Kaynak: {h['kaynak']}" + ("  ·  Temsili görsel" if foto else "")],
                                   f("Inter-Medium.otf", 30), (255, 205, 210), 40, golge=False)
        # altyazı parçaları (kelime zamanlaması harf sayısına göre yaklaşık)
        kelimeler = ses_metni.split()
        self.parcalar, parca = [], []
        for k in kelimeler:
            parca.append(k)
            if len(" ".join(parca)) > 18 or k.endswith((".", "?", "!")) or (k.endswith(",") and len(parca) >= 2):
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
        self.alt_font = f("Poppins-Bold.ttf", 60)
        # vurgu kartı: haberin en çarpıcı bilgisi (ör. "10,8 milyon TL" / "kesilen ceza")
        v = h.get("vurgu") or {}
        self.vurgu = None
        if v.get("deger"):
            self.vurgu = self._vurgu_karti(str(v["deger"]), str(v.get("etiket") or ""))
        else:  # yedek: boşluk kalmasın
            self.vurgu = self._vurgu_karti(h.get("ilce") or "Antalya", f"{(h.get('kategori') or 'Gündem').lower()} haberi")

    def _vurgu_karti(self, deger, etiket):
        W_, H_ = 960, 250
        k = Image.new("RGBA", (W_, H_), (0, 0, 0, 0))
        d = ImageDraw.Draw(k)
        d.rounded_rectangle((0, 0, W_ - 1, H_ - 1), radius=34, fill=(255, 255, 255, 250))
        d.rounded_rectangle((0, 0, 22, H_ - 1), radius=10, fill=KIRMIZI)
        for boyut in (104, 92, 80, 68, 58):
            df = f("Poppins-Bold.ttf", boyut)
            if yazi_genislik(d, tr_buyuk(deger), df) <= W_ - 100:
                break
        d.text((56, 30), tr_buyuk(deger), font=df, fill=KIRMIZI)
        if etiket:
            d.text((58, 40 + int(boyut * 1.15)), etiket, font=f("Inter-SemiBold.otf", 40), fill=(70, 70, 80))
        return k

    def kare(self, t):
        im = self.zemin.copy()
        p = t / self.sure
        z = 1.0 + 0.12 * p
        bw, bh = self.foto.size
        cw, ch = bw / z, bh / z
        x0, y0 = (bw - cw) / 2, (bh - ch) / 2
        im.paste(self.foto.resize((VW, FOTO_Y), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch)), (0, 0))
        im.paste(self.ort, (0, 0), self.ort)
        d = ImageDraw.Draw(im)
        # hikaye tarzı ilerleme çubukları
        gen = (VW - 80 - 16 * (self.toplam - 1)) / self.toplam
        for i in range(self.toplam):
            x = 40 + i * (gen + 16)
            d.rounded_rectangle((x, 36, x + gen, 46), radius=5, fill=(120, 60, 66))
            dolu = 1.0 if i + 1 < self.sira else (min(1.0, p) if i + 1 == self.sira else 0)
            if dolu > 0:
                d.rounded_rectangle((x, 36, x + gen * dolu, 46), radius=5, fill=BEYAZ)
        im.paste(self.rozet, (50, 80), self.rozet)
        im.paste(self.logo, (VW - 50 - 96, 87), self.logo)
        # pin ve başlık
        if self.pin:
            px = int(-self.pin.width + (50 + self.pin.width) * yumusak((t - 0.15) / 0.4))
            im.paste(self.pin, (px, FOTO_Y - self.baslik.height + 40 - 110), self.pin)
        a = yumusak(t / 0.45)
        by = int(FOTO_Y - self.baslik.height + 40 + 60 * (1 - a))
        b = saydam(self.baslik, a)
        im.paste(b, (65, by), b)
        # altyazı
        for p_i, kz in enumerate(self.zaman):
            if kz[0][0] <= t < (self.zaman[p_i + 1][0][0] if p_i + 1 < len(self.zaman) else self.sure):
                self._altyazi(d, self.parcalar[p_i], kz, t)
                break
        im.paste(self.kaynak, (65, FOTO_Y + 60), self.kaynak)
        if self.vurgu:
            va = yumusak((t - 0.7) / 0.45)
            if va > 0:
                vk = saydam(self.vurgu, va)
                im.paste(vk, (60, int(1130 + 80 * (1 - va))), vk)
        return im

    def _altyazi(self, d, kelimeler, kz, t):
        font = self.alt_font
        bosluk = yazi_genislik(d, " ", font)
        genislikler = [yazi_genislik(d, k, font) for k in kelimeler]
        satirlar, sat, sw = [], [], 0
        for i, w in enumerate(genislikler):
            if sat and sw + bosluk + w > VW - 260:
                satirlar.append(sat)
                sat, sw = [], 0
            sw += (bosluk if sat else 0) + w
            sat.append(i)
        satirlar.append(sat)
        y = 1420 if self.vurgu else 1200
        kutu_y2 = y + 88 * len(satirlar) + 10
        d.rounded_rectangle((70, y - 18, VW - 170, kutu_y2), radius=28, fill=(60, 4, 12))
        for s in satirlar:
            toplam = sum(genislikler[i] for i in s) + bosluk * (len(s) - 1)
            x = (VW - 100 - toplam) / 2
            for i in s:
                aktif = kz[i][0] <= t
                d.text((x + 3, y + 4), kelimeler[i], font=font, fill=(40, 0, 6))
                d.text((x, y), kelimeler[i], font=font, fill=SARI if aktif else BEYAZ)
                x += genislikler[i] + bosluk
            y += 88


class Kapanis:
    def __init__(self, sure_sn):
        self.sure = sure_sn
        self.zemin = gecis_zemin(TURKUAZ, KOYU)
        self.logo = logo_daire(340)
        self.yazi = katman_metin(["Takip et,", "Antalya'yı kaçırma"], f("Poppins-Bold.ttf", 84), BEYAZ, 100)
        self.alt = katman_metin(["Her akşam günün 3 haberi burada"], f("Inter-SemiBold.otf", 44), (225, 245, 248), 56,
                                golge=False)
        self.kul = katman_metin(["@antalyacebimde"], f("Poppins-Bold.ttf", 56), TURUNCU, 66, golge=False)

    def kare(self, t):
        im = self.zemin.copy()
        p = yumusak(t / 0.5)
        olcek = 0.5 + 0.5 * p
        lg = self.logo.resize((int(340 * olcek), int(340 * olcek)))
        im.paste(lg, (int(540 - lg.width / 2), int(620 - lg.height / 2)), lg)
        a = yumusak((t - 0.3) / 0.5)
        for k, y in ((self.yazi, 900), (self.kul, 1150), (self.alt, 1260)):
            s = saydam(k, a)
            im.paste(s, (int(540 - k.width / 2), y + int(40 * (1 - a))), s)
        imza(im, 360, 1560, yukseklik=80)
        return im


# ---------------------------------------------------------------- üretim
def ses_birlestir(parcalar, cikis):
    """Parçaları tek tek temizler (baş/son tıslama ve tık sesleri), aralara sessizlik koyup birleştirir."""
    import numpy as np
    tum = []
    for yol, _ in parcalar:
        with wave.open(yol) as w:
            x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32)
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


def uret(tarih, haberler, fotolar, ses_parcalari, ses_metinleri, cikis):
    cikis = Path(cikis)
    sessiz = cikis.with_suffix(".sessiz.mp4")
    ses = cikis.with_suffix(".wav")
    muzik_yolu = cikis.with_suffix(".muzik.wav")
    sureler = ses_birlestir(ses_parcalari, str(ses))   # temizlenmiş gerçek süreler
    sahneler = [Giris(tarih, sureler[0] + PAD, haberler, fotolar)]
    for i, h in enumerate(haberler):
        sahneler.append(Haber(i + 1, len(haberler), h, fotolar[i], sureler[i + 1] + PAD, ses_metinleri[i + 1]))
    sahneler.append(Kapanis(sureler[-1] + PAD + 0.6))
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{VW}x{VH}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                          "-crf", "24", "-pix_fmt", "yuv420p", str(sessiz)], stdin=subprocess.PIPE)
    kare_sayisi = 0
    for s in sahneler:
        n = int(round(s.sure * FPS))
        for i in range(n):
            p.stdin.write(s.kare(i / FPS).convert("RGB").tobytes())
            kare_sayisi += 1
    p.stdin.close()
    p.wait()
    import muzik
    muzik.uret(kare_sayisi / FPS + 1, muzik_yolu)
    # Ses: hafif gürültü temizliği + seviye; müzik çok kısık ve konuşurken daha da kısılıyor (ducking)
    filtre = ("[1:a]aresample=48000,highpass=f=70,afftdn=nf=-28,dynaudnorm=f=150:g=9,"
              "aformat=channel_layouts=stereo,asplit=2[ses][yan];"
              "[2:a]volume=0.16[muz];"
              "[muz][yan]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=350[muzk];"
              "[ses][muzk]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(sessiz), "-i", str(ses), "-i", str(muzik_yolu),
                    "-filter_complex", filtre, "-map", "0:v", "-map", "[a]",
                    "-c:v", "copy", "-c:a", "aac", "-ar", "48000", "-b:a", "128k", "-shortest",
                    "-movflags", "+faststart", str(cikis)], check=True)
    for gecici in (sessiz, ses, muzik_yolu):
        gecici.unlink(missing_ok=True)
    print(f"Video hazır: {cikis} ({kare_sayisi / FPS:.1f} sn)")
    return kare_sayisi / FPS
