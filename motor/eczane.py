"""
Antalya Eczacı Odası'nın resmi sitesinden bu geceki nöbetçi eczaneleri çeker,
hikâye görsellerini üretir. Çıktı: cikti/eczane-YYYY-MM-DD-h*.jpg ve cikti/son-eczane.json
"""
import html
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aedas import tr_baslik, tr_buyuk  # noqa: E402
from elektrik import AYLAR, GUNLER  # noqa: E402
import hikaye_sablon  # noqa: E402
import gunluk  # noqa: E402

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


def main():
    simdi = datetime.now(ZoneInfo("Europe/Istanbul"))
    if gunluk.yapildi("eczane"):
        (CIKTI / "son-eczane.json").write_text(json.dumps({"paylas": False, "neden": "bugün zaten paylaşıldı"}), encoding="utf-8")
        print("Bugün zaten paylaşıldı, atlanıyor.")
        return
    tarih_yazi = f"{simdi.day} {AYLAR[simdi.month - 1]} {GUNLER[simdi.weekday()]}"
    kayitlar = eczaneleri_getir()
    toplam = sum(len(k["eczaneler"]) for k in kayitlar)
    print(f"{len(kayitlar)} ilçede {toplam} nöbetçi eczane")
    CIKTI.mkdir(exist_ok=True)
    sonuc = CIKTI / "son-eczane.json"
    if toplam < 5:
        sonuc.write_text(json.dumps({"paylas": False, "neden": "liste boş/eksik"}), encoding="utf-8")
        print("Liste eksik görünüyor, gönderi üretilmedi.")
        return
    # Merkez ilçeler önce
    sirali = sorted(kayitlar, key=lambda k: MERKEZ.index(k["ilce"]) if k["ilce"] in MERKEZ else 99)
    kareler = hikaye_sablon.eczane(tarih_yazi, simdi.year, sirali, kisa_adres)
    veri = hikaye_sablon.teslim(kareler, CIKTI, f"eczane-{simdi:%Y-%m-%d}", DEPO, "eczane")
    sonuc.write_text(json.dumps({**veri, "kayitlar": sirali}, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Hikâyeler hazır:", len(veri["hikayeler"]))


if __name__ == "__main__":
    main()
