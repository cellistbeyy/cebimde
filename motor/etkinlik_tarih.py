"""Etkinlik tarih ve mekân kontrolü (magazin ve haftalık ortak).
Gün bazında karşılaştırır: dünkü, geçen ayki ve aynı ayın geçmiş günlerini de yakalar.
Tarih okunamazsa ya da saat/mekân belirsizse 'belirsiz' döner; çağıran bunu incelemeye alır."""
import re
from datetime import date, timedelta

AYLAR = ["ocak", "şubat", "mart", "nisan", "mayıs", "haziran", "temmuz", "ağustos", "eylül", "ekim", "kasım", "aralık"]
_AY = "(" + "|".join(AYLAR) + ")"
_GUN_AY = re.compile(rf"(\d{{1,2}})(?:\s*[-–]\s*(\d{{1,2}}))?\s+{_AY}(?:\s+(\d{{4}}))?")
_SAYISAL = re.compile(r"(\d{1,2})[./](\d{1,2})[./](\d{4})")
_ISO = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
_SAAT = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def _kucuk(s):
    return (s or "").replace("I", "ı").replace("İ", "i").lower()


def _yil_tahmini(ay, gun, yil, bugun):
    """Yıl yazılmamışsa: bugünden ~6 aydan fazla geride kalan tarih gelecek yıla alınır."""
    if yil is not None:
        return yil
    aday = date(bugun.year, ay, gun)
    if aday < bugun - timedelta(days=183):
        return bugun.year + 1
    return bugun.year


def metinden_aralik(metin, bugun):
    """'26 Aralık 2026', '24-26 Aralık', '25 Aralık - 2 Ocak 2027', '27.12.2026', '2026-12-27'
    -> (başlangıç, bitiş). Okunamazsa None."""
    m = (metin or "").strip()
    if not m:
        return None
    k = _kucuk(m)
    iso = _ISO.search(k)
    if iso:
        d = date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
        return d, d
    sayisal = _SAYISAL.search(k)
    if sayisal:
        d = date(int(sayisal.group(3)), int(sayisal.group(2)), int(sayisal.group(1)))
        return d, d
    tokenler = list(_GUN_AY.finditer(k))
    if not tokenler:
        return None
    try:
        if len(tokenler) >= 2 and not tokenler[1].group(2):
            # '25 aralık - 2 ocak 2027': iki ayrı tarih
            t1, t2 = tokenler[0], tokenler[1]
            ay2 = AYLAR.index(t2.group(3)) + 1
            yil2 = int(t2.group(4)) if t2.group(4) else None
            yil2 = _yil_tahmini(ay2, int(t2.group(1)), yil2, bugun)
            ay1 = AYLAR.index(t1.group(3)) + 1
            yil1 = int(t1.group(4)) if t1.group(4) else yil2
            if t1.group(4) is None and ay1 > ay2:
                yil1 = yil2 - 1
            bas = date(yil1, ay1, int(t1.group(1)))
            son = date(yil2, ay2, int(t2.group(1)))
            return (bas, son) if bas <= son else None
        t = tokenler[0]
        ay = AYLAR.index(t.group(3)) + 1
        yil = _yil_tahmini(ay, int(t.group(1)), int(t.group(4)) if t.group(4) else None, bugun)
        bas = date(yil, ay, int(t.group(1)))
        son = date(yil, ay, int(t.group(2))) if t.group(2) else bas
        return (bas, son) if bas <= son else None
    except (ValueError, IndexError):
        return None   # 31 Şubat gibi geçersiz tarih


def durum(bas, son, bugun, saat="", simdi_saat=""):
    """('uygun' | 'gecmis' | 'belirsiz', neden). Gün bazlı; tek günlük bugünkü etkinlikte saat de bakılır."""
    if bas > son:
        return "belirsiz", "tarih aralığı ters"
    if son < bugun:
        return "gecmis", f"etkinlik bitti ({son:%d.%m.%Y})"
    if saat:
        if not _SAAT.match(saat):
            return "belirsiz", f"saat okunamadı: {saat}"
        if bas == son == bugun and simdi_saat and saat < simdi_saat:
            return "gecmis", f"bugünkü etkinlik saati geçti ({saat})"
    return "uygun", ""


def kontrol_metin(tarih_metni, bugun, saat="", simdi_saat=""):
    """Magazin için: serbest metin tarihi okur, durumu döndürür."""
    aralik = metinden_aralik(tarih_metni, bugun)
    if aralik is None:
        return "belirsiz", f"tarih okunamadı: '{tarih_metni}'"
    return durum(aralik[0], aralik[1], bugun, saat=saat, simdi_saat=simdi_saat)


def antalya_bagi(metin, mekan=""):
    """Metin ya da mekân Antalya'yı (il ya da ilçe adını) açıkça içermeli."""
    from konum import ILCELER
    k = _kucuk(f"{mekan} {metin}")
    if "antalya" in k:
        return True
    return any(re.search(rf"(?<![\wğüşıöçı]){_kucuk(i)}", k) for i in ILCELER)
