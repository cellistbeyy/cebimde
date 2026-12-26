"""Türkiye geneli SON DAKİKA botu: yalnızca gerçekten önemli, ülke çapındaki gelişmeleri
fotoğrafsız kırmızı kartla paylaşır. Çok seçici: günde en fazla 2, aralarında en az 3 saat,
en az 2 farklı kaynakta geçmeyen haber paylaşılmaz."""
import html
import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import quote

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hikaye  # noqa: E402
from gemini import json_uret  # noqa: E402
from haber import CIKTI, DEPO, DURUM, TR, kaynak_adi, kimlik, metni_al  # noqa: E402
import gecmis  # noqa: E402
import kapilar  # noqa: E402
import olay  # noqa: E402
from tasarim import haber_karti_v2  # noqa: E402
from foto import foto_bul, gorsel_kontrolcusu  # noqa: E402

GUNLUK_SINIR = int(os.environ.get("TURKIYE_GUNLUK_SINIR", "2"))
ARALIK_DK = 180
TAZELIK_DK = 150
ANAHTAR = (r"deprem|büyüklüğünde|hayatını kaybet|yaşamını yitir|öldü|vefat|patlama|saldırı|terör|sel felaketi|"
           r"orman yangını|okullar tatil|asgari ücret|resmi tatil|çığ|tahliye|afad")
KAYNAKLAR = [
    "https://news.google.com/rss?hl=tr&gl=TR&ceid=TR:tr",
    "https://news.google.com/rss/search?q=" + quote("son dakika when:3h") + "&hl=tr&gl=TR&ceid=TR:tr",
    "https://news.google.com/rss/search?q=" + quote("deprem AFAD when:3h") + "&hl=tr&gl=TR&ceid=TR:tr",
]


def durum_oku():
    yol = DURUM / "turkiye.json"
    if yol.exists():
        return json.loads(yol.read_text(encoding="utf-8"))
    return {"gorulen": {}, "paylasilan": []}


def durum_yaz(d):
    DURUM.mkdir(exist_ok=True)
    sinir = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    d["gorulen"] = {k: v for k, v in d["gorulen"].items() if v > sinir}
    d["paylasilan"] = d["paylasilan"][-40:]
    (DURUM / "turkiye.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def topla(gorulen):
    simdi = datetime.now(timezone.utc)
    sonuc, idler = [], set()
    for url in KAYNAKLAR:
        try:
            r = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            kok = ET.fromstring(r.content)
        except Exception as e:
            print("RSS hatası:", e)
            continue
        for item in kok.iter("item"):
            baslik = html.unescape(item.findtext("title", ""))
            ham = item.findtext("source", "").strip()
            if ham and baslik.endswith(f" - {ham}"):
                baslik = baslik[: -len(ham) - 3]
            try:
                zaman = parsedate_to_datetime(item.findtext("pubDate"))
            except Exception:
                continue
            if simdi - zaman > timedelta(minutes=TAZELIK_DK):
                continue
            k = kimlik(baslik)
            if k in idler:
                continue
            idler.add(k)
            sonuc.append({"id": k, "baslik": baslik, "kaynak": kaynak_adi(ham, item.find("source")),
                          "link": item.findtext("link", ""), "zaman": zaman, "goruldu": k in gorulen})
    sonuc.sort(key=lambda h: h["zaman"], reverse=True)
    return sonuc[:120]


def sec(haberler, onceki):
    liste = "\n".join(f"{i}. [{h['zaman'].astimezone(TR):%H:%M}] {h['baslik']} ({h['kaynak']})"
                      for i, h in enumerate(haberler))
    once = "\n".join(f"- {p['baslik']}" for p in onceki[-10:]) or "(yok)"
    istem = f"""Sen "Antalya Cebimde" Instagram sayfasının SON DAKİKA editörüsün. Sayfa Antalya odaklı;
Türkiye geneli haberleri YALNIZCA herkesi ilgilendiren, gerçekten önemli bir gelişme olduğunda paylaşır.
Çok seçici ol: çoğu zaman doğru cevap "hiçbiri"dir. Emin değilsen paylaşma.

PAYLAŞILABİLİR (hepsi şart: son 2 saatte oldu, resmî ya da çok sayıda kaynakta doğrulanmış):
- Türkiye'de 5.0 ve üzeri deprem; can kaybına yol açan büyük afet (sel, büyük yangın, çığ)
- Terör saldırısı ya da çok sayıda can kaybına yol açan büyük kaza
- Ülke çapında herkesi doğrudan etkileyen resmî karar: okulların tatil edilmesi, asgari ücretin açıklanması,
  resmî tatil/köprü kararı, ülke çapında yasak ya da zorunluluk, büyük çaplı akaryakıt/elektrik/doğalgaz zammı
- Herkesin tanıdığı ulusal bir isimin vefatı
- Antalya'yı doğrudan etkileyen ulusal karar

KESİNLİKLE PAYLAŞMA:
- Siyasi açıklama, tartışma, parti haberi, seçim anketi, mahkeme/dava, tutuklama, iddia
- Antalya'da geçen yerel olaylar (onları başka botumuz paylaşıyor)
- Spor, magazin, ekonomi yorumu, borsa/dolar, hava durumu tahmini, yurt dışı olaylar
- 5.0'ın altındaki depremler, tek kişinin öldüğü kazalar, asayiş haberleri
- Tek bir kaynakta geçen, doğrulanmamış haberler
- Daha önce paylaşılanlarla aynı olay

Daha önce paylaşılanlar:
{once}

Son 2,5 saatin başlıkları:
{liste}

JSON döndür:
{{"secim": numara ya da null,
 "puan": 1-10 (10 = herkesin hemen bilmesi gereken),
 "ayni_olay": [aynı olayı veren diğer başlıkların numaraları],
 "gerekce": "kısa"}}"""
    return json_uret(istem, sicaklik=0.1, hafif=True)


def yaz(h, metin, kaynaklar):
    istem = f"""Aşağıdaki son dakika haberini Instagram için yaz. Yalnızca metinde ve başlıklarda yazan bilgileri kullan,
yorum katma, abartma, tahmin yürütme. Sade ve resmî dil.

Başlıklar ({len(kaynaklar)} kaynak): {' | '.join(kaynaklar)}
Haber metni:
{(metin or '')[:4000]}

JSON: {{"baslik": "kart üzerindeki başlık, en fazla 85 karakter, olayı net söylesin (ör. 'Van Muradiye'de 5.4 büyüklüğünde deprem')",
 "ozet": "1-2 cümle, en fazla 260 karakter, en önemli doğrulanmış bilgi",
 "etiket": "deprem / afet / karar / vefat / kaza / gundem içinden biri",
 "uygun": true/false (metin olayı doğrulamıyorsa ya da içerik başlıkla çelişiyorsa false)}}"""
    return json_uret(istem, sicaklik=0.2)


def main():
    simdi = datetime.now(TR)
    CIKTI.mkdir(exist_ok=True)
    cikis = CIKTI / "son-turkiye.json"
    cikis.write_text(json.dumps({"paylas": False}), encoding="utf-8")
    onizleme = os.environ.get("ONIZLEME") == "1"
    durum = durum_oku()
    bugun = simdi.date().isoformat()
    if not onizleme:
        if not (7 <= simdi.hour <= 23):
            print("Gece saatleri; paylaşılmıyor.")
            return
        if sum(p["zaman"].startswith(bugun) for p in durum["paylasilan"]) >= GUNLUK_SINIR:
            print("Günlük son dakika sınırı doldu.")
            return
        son = max((datetime.fromisoformat(p["zaman"]) for p in durum["paylasilan"]), default=None)
        if son and (simdi - son).total_seconds() / 60 < ARALIK_DK:
            print("Son paylaşımdan bu yana 3 saat geçmedi.")
            return

    haberler = topla(durum["gorulen"])
    print(len(haberler), "başlık")
    if not haberler:
        return
    # Ortak geçmiş: haber/Reels'te son 72 saatte yayınlanmış olayları bu tura alma
    acik = []
    for h in haberler:
        kayit = gecmis.tekrar_bul(h["baslik"], link=h.get("link"))
        if kayit:
            gecmis.yazdir_engel(kayit, h["baslik"])
        else:
            acik.append(h)
    haberler = acik
    if not haberler:
        if not onizleme:
            durum_yaz(durum)
        return
    # Gemini kotasını korumak için: yeni başlıklarda önemli olay işareti yoksa hiç sorma
    yeni = [h for h in haberler if not h["goruldu"]]
    if not onizleme and not any(re.search(ANAHTAR, h["baslik"].lower()) for h in yeni):
        print("Yeni başlıklarda önemli olay işareti yok.")
        for h in haberler:
            durum["gorulen"].setdefault(h["id"], datetime.now(timezone.utc).isoformat())
        durum_yaz(durum)
        return
    from haber import durum_oku as haber_durum_oku
    haber_onceki = [p for p in haber_durum_oku()["paylasilan"] if p["zaman"] > (simdi - timedelta(hours=12)).isoformat()]
    s = sec(haberler, durum["paylasilan"] + haber_onceki)
    print("Seçim:", s)
    damga = datetime.now(timezone.utc).isoformat()
    for h in haberler:   # bu turda görülenleri bir daha değerlendirme
        durum["gorulen"].setdefault(h["id"], damga)
    no = s.get("secim")
    if not isinstance(no, int) or not 0 <= no < len(haberler) or (s.get("puan") or 0) < 8:
        print("Paylaşılacak kadar önemli bir gelişme yok.")
        if not onizleme:
            durum_yaz(durum)
        return
    h = haberler[no]
    ayni = [haberler[i] for i in (s.get("ayni_olay") or []) if isinstance(i, int) and 0 <= i < len(haberler)]
    buyukler = ("Anadolu Ajansı", "AA", "TRT Haber", "CNN Türk", "NTV", "Habertürk", "Sabah", "Hürriyet",
                "Milliyet", "Sözcü", "DHA", "İHA", "AFAD")
    tum = {h["kaynak"]} | {x["kaynak"] for x in ayni}
    kaynaklar = sorted(tum, key=lambda k: (not any(b.lower() in k.lower() for b in buyukler), k != h["kaynak"], k))
    if len(kaynaklar) < 2:
        print("Tek kaynakta geçiyor, doğrulanmadı; paylaşılmıyor:", h["baslik"])
        if not onizleme:
            durum_yaz(durum)
        return
    adres, metin = metni_al(h["link"])
    gecerli_kaynak, neden_kaynak = kapilar.yayinci_kapisi(adres)
    if not gecerli_kaynak:   # yayıncı doğrulanamadı: yayınlanmaz, incelemeye düşer
        if not onizleme:
            gecmis.incelemeye_al("turkiye", h["baslik"], h.get("kaynak", ""), h.get("link", ""),
                                 neden=neden_kaynak)
        print("Kaynak doğrulanamadı, incelemeye alındı:", neden_kaynak)
        if not onizleme:
            durum_yaz(durum)
        return
    icerik = yaz(h, metin, [h["baslik"]] + [x["baslik"] for x in ayni][:5])
    if not icerik.get("uygun", True) or not icerik.get("baslik"):
        print("Metin doğrulamadı, paylaşılmıyor.")
        if not onizleme:
            durum_yaz(durum)
        return
    icerik, secim = kapilar.baslik_sec(icerik, lambda: yaz(h, metin, [h["baslik"]] + [x["baslik"] for x in ayni][:5]),
                                       metin, maxlen=95)
    if secim is None:   # başlık kalite kapısını geçemedi: incelemeye düşer
        if not onizleme:
            gecmis.incelemeye_al("turkiye", h["baslik"], h.get("kaynak", ""), h.get("link", ""),
                                 neden="başlık kalite kapısını geçemedi")
        print("Başlık uygun değil, incelemeye alındı:", h["baslik"])
        if not onizleme:
            durum_yaz(durum)
        return
    icerik["baslik"] = secim
    baslik = icerik["baslik"][:95]
    kayit = gecmis.rezerve("turkiye", baslik, h.get("kaynak", ""),
                           link=h.get("link", ""), ek_basliklar=[h["baslik"]], basliklar=[baslik, h["baslik"]])
    if not kayit:   # başka bot aynı olayı önce rezerve etti ya da rezervasyon gönderilemedi
        print("Rezervasyon alınamadı, atlandı:", baslik)
        if not onizleme:
            durum_yaz(durum)
        return
    dosya = f"turkiye-{simdi:%Y%m%d-%H%M}.jpg"
    foto = foto_bul(olay.sorgu(baslik), durum.get("fotolar", []),
                    kontrol=gorsel_kontrolcusu(baslik, "ciddi"), en_fazla_kontrol=4)
    if not foto:   # fotoğrafsız gönderi paylaşılmaz
        print("Uygun fotoğraf bulunamadı, fotoğrafsız paylaşılmadı:", baslik)
        gecmis.durum_guncelle(kayit["id"], "failed", not_="fotoğraf bulunamadı")
        if not onizleme:
            durum_yaz(durum)
        return
    durum.setdefault("fotolar", []).append(foto["id"])
    durum["fotolar"] = durum["fotolar"][-200:]
    haber_karti_v2("SON DAKİKA", baslik, h["kaynak"], CIKTI / dosya, foto=foto["yol"], temsili=True,
                   son_dakika=True, renk="kirmizi")
    et = {"deprem": "#deprem", "afet": "#afet", "karar": "#gundem", "vefat": "#gundem",
          "kaza": "#gundem", "gundem": "#gundem"}.get(icerik.get("etiket", ""), "#gundem")
    etiketler = ["#sondakika", "#turkiye", et, "#antalya", "#antalyacebimde"]
    caption = (f"🔴 SON DAKİKA · {baslik}\n\n{icerik.get('ozet', '')}\n\n"
               f"Kaynak: {', '.join(kaynaklar[:3])}\n" + (f"{foto['kredi']} (temsili)\n" if foto else "") + "\nGelişmeleri takip ediyoruz. Haberdar olmak için takip et 📍\n\n" + " ".join(etiketler))
    gecmis.kalp_kontrol()   # kalp atışı kesildiyse yayın durdurulur
    cikis.write_text(json.dumps({
        "paylas": True, "gecmis_id": kayit["id"], "dosya": f"cikti/{dosya}", "caption": caption,
        "photo_url": f"https://raw.githubusercontent.com/{DEPO}/main/cikti/{dosya}",
        "story_url": hikaye.olustur(CIKTI / dosya, "haber"),
        "orijinal_baslik": h["baslik"],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Gönderi hazır:", baslik, "| kaynaklar:", kaynaklar)
    if not onizleme:
        durum["paylasilan"].append({"zaman": simdi.isoformat(), "baslik": baslik})
        durum_yaz(durum)


if __name__ == "__main__":
    main()
