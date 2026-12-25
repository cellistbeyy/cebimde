"""
Antalya Eczacı Odası'nın resmi sitesinden bu geceki nöbetçi eczaneleri çeker,
gönderi görselini ve metnini üretir. Çıktı: cikti/eczane-YYYY-MM-DD.jpg ve cikti/son-eczane.json
"""
import html
import json
import os
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aedas import tr_baslik, tr_buyuk  # noqa: E402
from elektrik import AYLAR, GUNLER, hashtag  # noqa: E402
import hikaye  # noqa: E402
import gunluk  # noqa: E402
from tasarim import eczane_gonderisi  # noqa: E402

KOK = Path(__file__).resolve().parent.parent
CIKTI = KOK / "cikti"
DEPO = os.environ.get("GITHUB_REPOSITORY", "cellistbeyy/cebimde")
KAYNAK_ADRES = "https://www.antalyaeo.org.tr/tr/nobetci-eczaneler"
MERKEZ = ["Muratpaşa", "Kepez", "Konyaaltı", "Aksu", "Döşemealtı"]


def temizle(s):
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def eczaneleri_getir(kaynak_html=None):
    if kaynak_html is None:
        r = requests.get(KAYNAK_ADRES, timeout=40, headers={"User-Agent": "Mozilla/5.0 (cebimde-bot)"})
        r.raise_for_status()
        kaynak_html = r.text
    # İlçe başlıkları ve eczane blokları sayfadaki sırayla
    parcalar = re.split(r'(<div class="ilcebas">.*?</div>)', kaynak_html, flags=re.S)
    ilceler, sira, mevcut = {}, [], None
    for p in parcalar:
        if p.startswith('<div class="ilcebas">'):
            mevcut = temizle(p)
            if mevcut and mevcut not in ilceler:
                ilceler[mevcut] = []
                sira.append(mevcut)
            continue
        if not mevcut:
            continue
        for blok in re.findall(r'class="nesne row nobetciDiv.*?(?=class="nesne row nobetciDiv|class="ilce"|$)', p, flags=re.S):
            linkler = re.findall(r'<a href="tel:([^"]*)">(.*?)</a>', blok, flags=re.S)
            if not linkler:
                continue
            ad = tr_baslik(temizle(linkler[0][1]))
            tel = temizle(linkler[1][1]) if len(linkler) > 1 else ""
            adres_m = re.search(r'class="nadres"[^>]*>(.*?)</a>', blok, flags=re.S)
            harita_m = re.search(r'href="(https://maps\.google\.com/maps\?q=[^"]+)"', blok)
            adres = temizle(adres_m.group(1)) if adres_m else ""
            ilceler[mevcut].append({"ad": ad, "tel": tel, "adres": adres,
                                    "harita": harita_m.group(1) if harita_m else ""})
    return [{"ilce": i, "eczaneler": ilceler[i]} for i in sira if ilceler[i]]


def kisa_adres(adres):
    """'VARLIK MAH.KAZIM KARABEKİR CAD.NO:38/C MURATPAŞA / ANTALYA' -> 'Varlık Mah. Kazım Karabekir Cad. No:38/C'"""
    a = re.sub(r"\s*/\s*ANTALYA\s*$", "", adres, flags=re.I)
    a = re.sub(r"\.(?=\S)", ". ", a)
    a = tr_baslik(a).replace("No:", "No:").replace("Mah.", "Mah.")
    return a[:90].rsplit(" ", 1)[0] + "…" if len(a) > 90 else a


def metin_olustur(aralik, kayitlar):
    satirlar = [f"💊 Antalya nöbetçi eczaneler: {aralik}. Tüm ilçeler, telefon ve adresler aşağıda 👇", "🔖 Kaydet, gece lazım olur. 📩 Ailene, arkadaşına gönder.", ""]
    for k in kayitlar:
        satirlar.append(f"📍 {tr_buyuk(k['ilce'])}")
        for e in k["eczaneler"]:
            satirlar.append(f"• {e['ad']}" + (f" · {e['tel']}" if e['tel'] else "") + f"\n  {kisa_adres(e['adres'])}")
        satirlar.append("")
    satirlar += ["Gitmeden önce telefonla teyit etmeni öneririz.",
                 "Kaynak: Antalya Eczacı Odası"]
    etiketler = ["#antalya", "#nobetcieczane", "#antalyanobetcieczane", "#eczane", "#antalyacebimde"]
    govde = "\n".join(satirlar)
    son = "\n\n⏰ Her akşam güncel nöbetçi eczane listesi burada. Takip et, gece lazım olur 📍\n\n" + " ".join(etiketler)
    if len(govde) + len(son) > 2150:
        # Sığmazsa adresleri çıkar, her eczane tek satır
        satirlar = [f"💊 Antalya nöbetçi eczaneler: {aralik}. Tüm ilçeler ve telefonlar aşağıda 👇", "🔖 Kaydet, gece lazım olur. 📩 Ailene, arkadaşına gönder.", ""]
        for k in kayitlar:
            satirlar.append(f"📍 {tr_buyuk(k['ilce'])}")
            satirlar += [f"• {e['ad']}" + (f" · {e['tel']}" if e["tel"] else "") for e in k["eczaneler"]]
        satirlar += ["", "Adres ve konum için: antalyaeo.org.tr",
                     "Gitmeden önce telefonla teyit etmeni öneririz."]
        govde = "\n".join(satirlar)
    if len(govde) + len(son) > 2150:
        satirlar = [f"💊 Antalya nöbetçi eczaneler: {aralik}.", "🔖 Kaydet, gece lazım olur. 📩 Ailene, arkadaşına gönder.", ""]
        for k in kayitlar:
            satirlar.append(f"📍 {tr_buyuk(k['ilce'])}: " + " | ".join(f"{e['ad']} {e['tel']}" for e in k["eczaneler"]))
        satirlar += ["", "Gitmeden önce telefonla teyit etmeni öneririz. Kaynak: Antalya Eczacı Odası"]
        govde = "\n".join(satirlar)
        if len(govde) + len(son) > 2150:
            govde = govde[: 2150 - len(son) - 30].rsplit("|", 1)[0] + " … (tam liste: antalyaeo.org.tr)"
    return govde + son


def main():
    simdi = datetime.now(ZoneInfo("Europe/Istanbul"))
    if gunluk.yapildi("eczane"):
        (CIKTI / "son-eczane.json").write_text(json.dumps({"paylas": False, "neden": "bugün zaten paylaşıldı"}), encoding="utf-8")
        print("Bugün zaten paylaşıldı, atlanıyor.")
        return
    yarin = simdi + timedelta(days=1)
    tarih_yazi = f"{simdi.day} {AYLAR[simdi.month - 1]} {GUNLER[simdi.weekday()]}"
    aralik = (f"{simdi.day} {AYLAR[simdi.month - 1]} {GUNLER[simdi.weekday()]} akşamından "
              f"{yarin.day} {AYLAR[yarin.month - 1]} {GUNLER[yarin.weekday()]} sabahına kadar")
    kayitlar = eczaneleri_getir()
    toplam = sum(len(k["eczaneler"]) for k in kayitlar)
    print(f"{len(kayitlar)} ilçede {toplam} nöbetçi eczane")
    CIKTI.mkdir(exist_ok=True)
    sonuc = CIKTI / "son-eczane.json"
    if toplam < 5:
        sonuc.write_text(json.dumps({"paylas": False, "neden": "liste boş/eksik"}), encoding="utf-8")
        print("Liste eksik görünüyor, gönderi üretilmedi.")
        return
    # Görselde merkez ilçeler önce
    sirali = sorted(kayitlar, key=lambda k: MERKEZ.index(k["ilce"]) if k["ilce"] in MERKEZ else 99)
    dosya = f"eczane-{simdi.strftime('%Y-%m-%d')}.jpg"
    eczane_gonderisi(f"{simdi.day} {AYLAR[simdi.month - 1]} akşamı – {yarin.day} {AYLAR[yarin.month - 1]} sabahı", sirali, CIKTI / dosya)
    sonuc.write_text(json.dumps({
        "paylas": True, "gunluk": "eczane", "dosya": f"cikti/{dosya}",
        "photo_url": f"https://raw.githubusercontent.com/{DEPO}/main/cikti/{dosya}",
        "story_url": hikaye.olustur(CIKTI / dosya, "genel", baslik="Antalya'da nöbetçi eczaneler", rozet="NÖBETÇİ ECZANE"),
        "caption": metin_olustur(aralik, sirali), "kayitlar": sirali,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Görsel ve metin hazır:", dosya)


if __name__ == "__main__":
    main()
