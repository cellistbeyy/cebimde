"""AEDAŞ kesinti verisini çeker ve Antalya için ilçe/mahalle bazında özetler."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import requests

API = "https://kesintiapi.ckenerji.com.tr/AEDAS"
ANTALYA_ILCELERI = {
    "AKSEKİ", "AKSU", "ALANYA", "DEMRE", "DÖŞEMEALTI", "ELMALI", "FİNİKE", "GAZİPAŞA",
    "GÜNDOĞMUŞ", "İBRADI", "KAŞ", "KEMER", "KEPEZ", "KONYAALTI", "KORKUTELİ", "KUMLUCA",
    "MANAVGAT", "MURATPAŞA", "SERİK",
}
OTURUM = requests.Session()
OTURUM.headers["User-Agent"] = "Mozilla/5.0 (cebimde bilgi botu)"


def tr_buyuk(s):
    return s.replace("i", "İ").replace("ı", "I").upper()


def tr_baslik(s):
    """'VARSAK KARŞIYAKA' -> 'Varsak Karşıyaka' (Türkçe İ/ı kurallarıyla)."""
    kelimeler = []
    for k in s.strip().split():
        k = k.replace("İ", "i").replace("I", "ı").lower()
        kelimeler.append(k[:1].replace("i", "İ").replace("ı", "I").upper() + k[1:])
    return " ".join(kelimeler)


ALFABE = "abcçdefgğhıijklmnoöprsştuüvwxyz"
KATLA = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


def tr_sira(s):
    s = s.replace("İ", "i").replace("I", "ı").lower()
    return [ALFABE.index(c) if c in ALFABE else 100 + ord(c) for c in s]


def mahalle_temizle(adlar):
    """Boş/çöp kayıtları atar, 'Agullu'/'Ağullu' gibi tekrarları birleştirir."""
    secilen = {}
    for ad in adlar:
        ad = ad.replace("_", " ").strip(" -.,")
        if len(ad) < 2:
            continue
        ad = tr_baslik(ad)
        anahtar = ad.translate(KATLA).lower().replace(" ", "")
        onceki = secilen.get(anahtar)
        turkce = sum(c in "çğıöşüÇĞİÖŞÜ" for c in ad)
        if onceki is None or turkce > sum(c in "çğıöşüÇĞİÖŞÜ" for c in onceki):
            secilen[anahtar] = ad
    return sorted(secilen.values(), key=tr_sira)


def _konum(tm):
    try:
        r = OTURUM.get(f"{API}/GetLocation", params={"tmno": tm}, timeout=20)
        return tm, r.json().get("results", [])
    except Exception:
        return tm, []


def kesintileri_getir(sadece_bildirimli=True):
    veri = OTURUM.get(f"{API}/RetrieveOutages", timeout=60).json().get("Outage", [])
    kesintiler = {}
    for k in veri:
        if sadece_bildirimli and k.get("BILDIRIM_TURU") != "Bildirimli":
            continue
        no = k["OUTAGE_NO"]
        bas = datetime.fromisoformat(k["RPTD_DATE"])
        bit = datetime.fromisoformat(k["EST_REPAIR_TIME"])
        kayit = kesintiler.setdefault(no, {"bas": bas, "bit": bit, "tm": set()})
        kayit["bas"] = min(kayit["bas"], bas)
        kayit["bit"] = max(kayit["bit"], bit)
        if k.get("CBS_TM_NO"):
            kayit["tm"].add(k["CBS_TM_NO"])

    tum_tm = {tm for k in kesintiler.values() for tm in k["tm"]}
    with ThreadPoolExecutor(max_workers=16) as havuz:
        konumlar = dict(havuz.map(_konum, tum_tm))

    ilceler = defaultdict(lambda: {"mahalleler": set(), "bas": None, "bit": None})
    for k in kesintiler.values():
        for tm in k["tm"]:
            for yer in konumlar.get(tm, []):
                ilce = tr_buyuk(yer.get("ilce", "").strip())
                if ilce not in ANTALYA_ILCELERI:
                    continue
                i = ilceler[ilce]
                if yer.get("mahalle"):
                    i["mahalleler"].add(yer["mahalle"])
                i["bas"] = k["bas"] if i["bas"] is None else min(i["bas"], k["bas"])
                i["bit"] = k["bit"] if i["bit"] is None else max(i["bit"], k["bit"])

    sonuc = []
    for ilce, i in ilceler.items():
        mahalleler = mahalle_temizle(i["mahalleler"])
        if not mahalleler:
            continue
        sonuc.append({
            "ilce": tr_baslik(ilce),
            "mahalleler": mahalleler,
            "bas": i["bas"].strftime("%H:%M"),
            "bit": i["bit"].strftime("%H:%M"),
            "saat": f"{i['bas'].strftime('%H:%M')} – {i['bit'].strftime('%H:%M')}",
        })
    # en çok mahalle etkilenen ilçe en üstte
    sonuc.sort(key=lambda x: -len(x["mahalleler"]))
    return sonuc


if __name__ == "__main__":
    import json
    print(json.dumps(kesintileri_getir(), ensure_ascii=False, indent=2))
