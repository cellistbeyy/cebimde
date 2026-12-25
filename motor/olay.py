"""Haber başlıklarından olay parmak izi çıkarır ve iki başlığın aynı olay olup olmadığına karar verir.

Eski yaklaşım yalnızca kök kelime örtüşmesine bakıyordu; bu, aynı tür farklı olayları
(ör. aynı ilçede iki kaza, farklı sayılarda kişi) yanlışlıkla engelliyordu. Burada ayrıca:
  - olay türü (deprem, yangın, kaza, gözaltı, yağış, trafik ...)
  - ilçe (Antalya'nın 19 ilçesi)
  - sayısal değerler (kişi sayısı, büyüklük ...)
  - tarih (gün + ay)
  - kaynak bağlantısı
değerlendirilir. Birinde bilgi varsa ve diğerinde çelişen bilgi varsa olaylar farklıdır.
"""
import re

ILCELER = {
    "akseki", "aksu", "alanya", "demre", "döşemealtı", "elmalı", "finike", "gazipaşa", "gündoğmuş",
    "ibradı", "kaş", "kemer", "kepez", "konyaaltı", "korkuteli", "kumluca", "manavgat", "muratpaşa", "serik",
}

# tür adı -> (başlıkta aranan kök/ifadeler, Türkçe görsel sorgusu için İngilizce karşılık)
OLAY_TURLERI = {
    "deprem": (["deprem", "sarsıntı"], "earthquake"),
    "yangin": (["yangın", "alev alev"], "fire"),
    "kaza": (["kaza", "çarpıştı", "çarpış", "devrildi", "devrilen"], "traffic accident"),
    "yaralanma": (["yaralan", "yaralı"], "injured ambulance"),
    "gozalti": (["yakalan", "gözaltı", "tutukl", "operasyon", "bülten"], "police arrest"),
    "yagis": (["yağış", "yağmur", "sağanak", "fırtına", "sel ", "dolu", "uyarı"], "heavy rain storm"),
    "trafik": (["trafik", "yol kapan", "kapalı yol", "kapandı"], "traffic road"),
    "elektrik": (["elektrik kesint", "elektrikler kesil"], "power outage"),
}

AYLAR = ["ocak", "şubat", "mart", "nisan", "mayıs", "haziran", "temmuz", "ağustos", "eylül", "ekim", "kasım", "aralık"]

DURAK = {
    "antalya", "ile", "için", "icin", "bir", "bu", "daha", "gibi", "sonra", "kadar", "ancak", "olarak", "ise",
    "her", "çok", "cok", "ama", "ve", "veya", "ya", "ne", "şu", "su", "olan", "olduğu", "oldu", "yeni", "son",
    "dakika", "haber", "türkiye", "turkiye", "yer", "yerde", "sonrası", "nedeniyle",
}


def normalize(metin):
    s = (metin or "").replace("İ", "i").replace("I", "ı").lower()
    return re.sub(r"[’'`]", "", s)


def olay_turleri(metin):
    s = normalize(metin)
    return {tur for tur, (kokler, _) in OLAY_TURLERI.items() if any(k in s for k in kokler)}


def ilceler(metin):
    s = normalize(metin)
    return {i for i in ILCELER if re.search(rf"\b{i}", s)}


def sayilar(metin):
    """Yıl benzeri (2020-2035) değerleri atlar; virgülü noktaya çevirir (2,1 -> 2.1)."""
    out = set()
    for m in re.findall(r"\d+(?:[.,]\d+)?", normalize(metin)):
        v = m.replace(",", ".")
        try:
            n = float(v)
        except ValueError:
            continue
        if 2020 <= n <= 2035 and "." not in v:
            continue
        out.add(v)
    return out


def tarihler(metin):
    s = normalize(metin)
    return {(int(g), ay) for g, ay in re.findall(r"(\d{1,2})\s+(ocak|şubat|mart|nisan|mayıs|haziran|temmuz|ağustos|eylül|ekim|kasım|aralık)", s)}


def kokler(metin):
    kume = set()
    for t in re.findall(r"[a-zçğıöşü0-9]+", normalize(metin)):
        if len(t) < 3 or t in DURAK or t.isdigit():
            continue
        kume.add(t[:5])
    return kume


def link_normal(link):
    s = (link or "").strip().lower()
    s = re.sub(r"^https?://(www\.)?", "", s)
    return s.split("?")[0].rstrip("/")


def guven(a, b, link_a=None, link_b=None):
    """Üç seviye: 'ayni' (kesin eşleşme, otomatik engeller), 'farkli' (çelişki var),
    'inceleme' (eşleşme güveni düşük: ilçe/sayı/tür eksik ya da zayıf benzerlik; otomatik engellemez)."""
    if link_a and link_b and link_normal(link_a) == link_normal(link_b):
        return "ayni"
    na_, nb_ = normalize(a), normalize(b)
    if na_ and na_ == nb_:  # birebir aynı başlık: aynı metin tekrar yayınlanmamalı (ilçesiz olsa da)
        return "ayni"
    ta, tb = olay_turleri(a), olay_turleri(b)
    if ta and tb and not (ta & tb):
        return "farkli"
    ia, ib = ilceler(a), ilceler(b)
    if ia and ib and not (ia & ib):
        return "farkli"
    na, nb = sayilar(a), sayilar(b)
    if na and nb and not (na & nb):
        return "farkli"
    da, db = tarihler(a), tarihler(b)
    if da and db and da != db:
        return "farkli"
    ka, kb = kokler(a), kokler(b)
    ortak = ka & kb
    if len(ortak) < 3:
        return "farkli"
    jaccard = len(ortak) / len(ka | kb)
    if jaccard < 0.35:
        return "farkli"
    # Kesin eşleşme için ayırt edici üç bilgi de iki tarafta olmalı: ilçe, sayı ve olay türü
    # kesin: ilçe iki tarafta da var, tür ve sayı çelişmiyor, kök benzerliği güçlü
    kesin = bool(ia and ib and jaccard >= 0.5)
    return "ayni" if kesin else "inceleme"


def ayni_olay(a, b, link_a=None, link_b=None):
    """Yalnızca kesin eşleşmede True. Çelişki ya da düşük güvenli eşleşmede False (engellemez)."""
    return guven(a, b, link_a, link_b) == "ayni"


def sorgu(baslik):
    """Başlığa göre görsel arama ifadeleri: ilçe + olay türü (İngilizce), en özelden genele."""
    ilce_l = sorted(ilceler(baslik))
    turler = sorted(olay_turleri(baslik))
    ing = [OLAY_TURLERI[t][1] for t in turler]
    sonuc = []
    for i in ilce_l[:1]:
        for e in ing[:1]:
            sonuc.append(f"{i.title()} Antalya {e}")
    for e in ing:
        sonuc.append(f"Antalya {e}")
    sonuc.append("Antalya city")
    return list(dict.fromkeys(sonuc))
