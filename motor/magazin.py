"""
Antalya Magazin & Yaşam botu: Antalya'daki ünlü, konser, festival, yeni mekân ve ilginç olay
haberlerini toplar, Gemini ile en eğlencelisini seçip kendi cümleleriyle yazar.
Ünlü fotoğrafı KULLANILMAZ (telif); ünlünün adı dev yazıyla görselin yıldızıdır,
arkada konuya uygun lisanslı temsili stok fotoğraf durur.
Çıktı: cikti/magazin-*.jpg ve cikti/son-magazin.json  |  Durum: durum/magazin.json
"""
import html
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import quote

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hikaye  # noqa: E402
from foto import foto_bul, gorsel_kontrolcusu  # noqa: E402
import kanca  # noqa: E402
import kapilar  # noqa: E402
import etkinlik_tarih  # noqa: E402
import gecmis  # noqa: E402
from gemini import json_uret  # noqa: E402
from haber import CIKTI, DEPO, DURUM, TR, etiket, kaynak_adi, kimlik, metni_al  # noqa: E402
from haber import durum_oku as haber_durum_oku, durum_yaz as haber_durum_yaz  # noqa: E402
from tasarim import magazin_karti  # noqa: E402

GUNLUK_SINIR = int(os.environ.get("MAGAZIN_GUNLUK_SINIR", "1"))
ARALIK_DK = 360
YAYIN_SAATLERI = (10, 23)
EN_DUSUK_PUAN = 8
BUYUK_ACIK_ALANLAR = ["Cumhuriyet Meydanı", "Beach Park", "Konyaaltı Sahili", "Konyaaltı Plajı"]
ETIKETLER = ["Magazin", "Konser", "Festival", "Stand-up", "Tiyatro", "Yeni Mekân", "Etkinlik", "Sanat", "İlginç"]
SORGULAR = [
    # Ünlüler
    "Antalya ünlü", "Antalya görüntülendi", "Antalya tatil ünlü", "Antalya'dan paylaştı",
    # Yaklaşan etkinlikler (haber olmasa da duyuru)
    "Antalya stand up", "Antalya gösteri bilet", "Antalya konser", "Antalya konser verecek",
    "Antalya sahne alacak", "Antalya'ya geliyor", "Antalya tiyatro", "Antalya festival",
    "Antalya etkinlik", "Antalya Kültür Merkezi", "Antalya organizasyon",
    # Mekânlar
    "Antalya açıldı mekan", "Antalya yeni açılan",
]


def durum_oku():
    yol = DURUM / "magazin.json"
    if yol.exists():
        return json.loads(yol.read_text(encoding="utf-8"))
    return {"gorulen": {}, "paylasilan": []}


def durum_yaz(d):
    DURUM.mkdir(exist_ok=True)
    sinir = (datetime.now(timezone.utc) - timedelta(days=4)).isoformat()
    d["gorulen"] = {k: v for k, v in d["gorulen"].items() if v > sinir}
    d["paylasilan"] = d["paylasilan"][-60:]
    (DURUM / "magazin.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def topla(gorulen):
    simdi = datetime.now(timezone.utc)
    goruldu, haberler = set(), []
    for sorgu in SORGULAR:
        url = f"https://news.google.com/rss/search?q={quote(sorgu + ' when:4d')}&hl=tr&gl=TR&ceid=TR:tr"
        try:
            r = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            kok = ET.fromstring(r.content)
        except Exception as e:
            print("RSS hatası:", sorgu, e)
            continue
        for item in kok.iter("item"):
            baslik = html.unescape(item.findtext("title", ""))
            ham = item.findtext("source", "").strip()
            if ham and baslik.endswith(f" - {ham}"):
                baslik = baslik[: -len(ham) - 3]
            kaynak = kaynak_adi(ham, item.find("source"))
            try:
                zaman = parsedate_to_datetime(item.findtext("pubDate"))
            except Exception:
                continue
            if simdi - zaman > timedelta(hours=96):
                continue
            k = kimlik(baslik)
            if k in gorulen or k in goruldu:
                continue
            goruldu.add(k)
            haberler.append({"id": k, "baslik": baslik, "kaynak": kaynak,
                             "link": item.findtext("link", ""), "zaman": zaman.isoformat()})
    haberler.sort(key=lambda h: h["zaman"], reverse=True)
    return haberler[:90]


def sec(haberler, onceki):
    liste = "\n".join(f"{i}. {h['baslik']} ({h['kaynak']})" for i, h in enumerate(haberler))
    once = "\n".join(f"- {p['baslik']}" for p in onceki[-15:]) or "(yok)"
    istem = f"""Sen "Antalya Cebimde" Instagram sayfasının MAGAZİN editörüsün. Çok seçici ol: sayfa yoğun paylaşım sevmez, takipçi kaybettirmemek önceliktir. Sadece GERÇEKTEN ÖNEMLİ magazin haberlerini seç. Emin değilsen ELE.

SEÇ (yalnızca bunlar):
- Antalya'da verilecek büyük bir konser ya da festival (tanınmış sanatçı, tarihi ve yeri belli)
- Antalya'daki ya da Antalya'ya gelen tanınmış ünlülerle ilgili, Antalya'yı konu alan gelişmeler (ör. ünlünün Antalya'da bir etkinliği, Antalya'da görüntülenmesi)

ELE (bunlar magazin olarak seçilmez):
- Yeni açılan restoran, kafe, mekân duyuruları ve yılbaşı programları gibi işletme tanıtımları
- Küçük etkinlikler, sergiler, tiyatro ve gösteri duyuruları (tanınmış sanatçı değilse)
- Rekorlar, doğa olayları, sevimli hikâyeler, genel yerel haberler
- Suç, kaza, ölüm, yaralanma, yangın, hastalık, siyaset, dava haberleri
- Ünlülerin özel hayatı hakkında dedikodu, ilişki iddiası, vücut/kilo yorumu
- Çocukları ya da tanınmamış sıradan kişileri konu alan haberler
- Şikâyet, hizmet aksaklığı, belediye/kurum duyuruları, ekonomi, trafik
- Antalya ile ilgisi zayıf haberler, reklam/tanıtım yazıları
- Tarihi geçmiş etkinlikler ve daha önce paylaşılanlarla aynı olay

Puan (1-10): yalnızca 8 ve üstü gönderilebilir. Büyük bir ünlü ya da büyük konser için 9-10 ver. Emin değilsen 7 ve altı ver.

Daha önce paylaşılanlar:
{once}

Başlıklar:
{liste}

JSON döndür: {{"secimler": [{{"no": sayı, "puan": sayı}}], "elenenler": [sayılar]}}
"secimler" en iyi 3 haberi puan sırasıyla içersin; uygun yoksa boş liste."""
    return json_uret(istem, hafif=True)


def yaz(haber, metin):
    istem = f"""Sen "Antalya Cebimde" Instagram sayfası için MAGAZİN & YAŞAM gönderisi yazıyorsun. Ton: samimi, merak uyandıran, hafif esprili; ama tamamen doğru.

Kesin kurallar:
- Yalnızca metinde açıkça yazan bilgileri kullan; uydurma, abartma, tahmin etme.
- Cümleleri kopyalama; kendi cümlelerinle yaz.
- Özel hayat dedikodusu, ilişki iddiası, vücut/görünüş yorumu YAPMA.
- Tanınmış olmayan kişilerin ve çocukların adını yazma.
- Metin bu başlığın haberini içermiyorsa, bir ürün ya da işletme reklamıysa, suç/kaza/ölüm içeriyorsa ya da dedikoduya dayanıyorsa "uygun": false ver. Konser, gösteri, festival, tiyatro DUYURULARI reklam sayılmaz; uygundur.
- Etkinlik duyurusunda tarih, saat, mekân ve biletin nereden alınacağı metinde yazıyorsa mutlaka 'etkinlik' alanına yaz; yazmıyorsa boş bırak, uydurma.

{kanca.KURALLAR}
Başlık için şu kalıplardan habere uyan 3 FARKLI tanesiyle 3 aday yaz:
{kanca.FORMULLER}

Başlık: {haber['baslik']}
Kaynak: {haber['kaynak']}
Metin:
{metin[:6000]}

JSON döndür:
{{"uygun": true/false,
 "unlu": "haberin merkezindeki TANINMIŞ kişinin adı soyadı (sanatçı, sporcu, oyuncu vb.); yoksa boş",
 "unlu_instagram": "metinde @ile ya da instagram.com/ ile AÇIKÇA geçen Instagram kullanıcı adı (@ olmadan); metinde yoksa boş — ASLA tahmin etme",
 "basliklar": [{{"formul": "kalıp adı", "metin": "en fazla 65 karakter"}}, {{"formul": "...", "metin": "..."}}, {{"formul": "...", "metin": "..."}}],
 "baslik": "adaylardan en iyisi",
 "ozet": "2-3 cümle, en fazla 260 karakter",
 "etkinlik": {{"tarih": "metinde yazıyorsa (ör. 9 Ocak Cuma)", "saat": "", "mekan": "", "bilet": "biletin satıldığı yer, ör. Bubilet"}},
 "etiket": "{'/'.join(ETIKETLER)} içinden biri",
 "gorsel": ["TEMSİLİ stok fotoğraf için 3 İngilizce arama ifadesi, en özelden genele, 2-4 kelime; sahne/mekân/nesne anlat (ör. 'concert crowd lights', 'red carpet event', 'beach sunset antalya'); KİŞİ ADI YAZMA"]}}"""
    return json_uret(istem, sicaklik=0.5, hafif=True)


def instagram_dogrula(kullanici, metin):
    if not kullanici:
        return ""
    k = kullanici.strip().lstrip("@").strip("/")
    if not re.fullmatch(r"[A-Za-z0-9._]{2,30}", k):
        return ""
    desen = rf"(@{re.escape(k)}\b|instagram\.com/{re.escape(k)}\b)"
    return k if re.search(desen, metin, flags=re.I) else ""


AYLAR = ["ocak", "şubat", "mart", "nisan", "mayıs", "haziran", "temmuz", "ağustos", "eylül", "ekim", "kasım", "aralık"]


def main():
    CIKTI.mkdir(exist_ok=True)
    sonuc_yolu = CIKTI / "son-magazin.json"
    sonuc_yolu.write_text(json.dumps({"paylas": False}), encoding="utf-8")
    if not os.environ.get("GEMINI_KEY"):
        print("GEMINI_KEY yok.")
        return
    simdi = datetime.now(TR)
    onizleme = os.environ.get("ONIZLEME") == "1"
    durum = durum_oku()
    if not onizleme:
        if not (YAYIN_SAATLERI[0] <= simdi.hour < YAYIN_SAATLERI[1]):
            print("Yayın saatleri dışında.")
            return
        bugunku = [p for p in durum["paylasilan"] if p["zaman"].startswith(simdi.date().isoformat())]
        if len(bugunku) >= GUNLUK_SINIR:
            print("Günlük magazin sınırı doldu.")
            return
        son = max((datetime.fromisoformat(p["zaman"]) for p in durum["paylasilan"]), default=None)
        if son and (simdi - son).total_seconds() / 60 < ARALIK_DK:
            print("Son magazin gönderisinden bu yana yeterli süre geçmedi.")
            return
    else:
        print("ÖNİZLEME: sınırlar atlanıyor, durum kaydedilmeyecek.")

    haber_durum = haber_durum_oku()
    haberler = topla({**durum["gorulen"], **haber_durum["gorulen"]})
    print(f"{len(haberler)} aday başlık")
    if not haberler:
        return
    secim = sec(haberler, durum["paylasilan"])
    damga = datetime.now(timezone.utc).isoformat()
    for no in secim.get("elenenler", []):
        if isinstance(no, int) and 0 <= no < len(haberler):
            durum["gorulen"][haberler[no]["id"]] = damga

    for s in secim.get("secimler", []):
        no = s.get("no")
        if not isinstance(no, int) or not 0 <= no < len(haberler) or s.get("puan", 0) < EN_DUSUK_PUAN:
            continue
        h = haberler[no]
        adres, metin = metni_al(h["link"])
        durum["gorulen"][h["id"]] = damga
        if not metin or len(metin) < 300:
            print("Metin alınamadı:", h["baslik"])
            continue
        gecerli_kaynak, neden_kaynak = kapilar.yayinci_kapisi(adres)
        if not gecerli_kaynak:   # yayıncı doğrulanamadı: yayınlanmaz, incelemeye düşer
            gecmis.incelemeye_al("magazin", h["baslik"], h.get("kaynak", ""), h.get("link", ""), neden=neden_kaynak)
            print("Kaynak doğrulanamadı, incelemeye alındı:", neden_kaynak)
            continue
        icerik = yaz(h, metin)
        if not icerik.get("uygun"):
            print("Uygun bulunmadı:", h["baslik"])
            continue
        # Etkinlik gönderisinde tarih ve mekân metinde açıkça yoksa yayınlama (uydurma riskine karşı)
        etk_on = icerik.get("etkinlik") if isinstance(icerik.get("etkinlik"), dict) else {}
        etkinlik_mi = bool(re.search(r"konser|stand.?up|gösteri|festival|bilet|sahne|tiyatro|etkinlik",
                                     (icerik.get("baslik", "") + " " + icerik.get("ozet", "")), flags=re.I))
        # Tarih her etkinlikte zorunlu. Mekân ise ya yazılmış olmalı ya da metinde açık açık
        # büyük açık hava alanı geçmeli (sahne kurulan meydan/sahil gibi).
        acik_mekan = any(m.lower() in metin.lower() for m in BUYUK_ACIK_ALANLAR)
        if etkinlik_mi:
            simdi_tr = datetime.now(TR)
            d_e, n_e = etkinlik_tarih.kontrol_metin(etk_on.get("tarih", ""), simdi_tr.date(),
                                                    saat=etk_on.get("saat") or "", simdi_saat=simdi_tr.strftime("%H:%M"))
            if d_e == "gecmis":
                print("Etkinlik geçmiş, atlandı:", h["baslik"], "-", n_e)
                continue
            if d_e == "belirsiz":   # tarih/saat okunamıyor: yayınlanmaz, incelemeye düşer
                gecmis.incelemeye_al("magazin", h["baslik"], h.get("kaynak", ""), h.get("link", ""),
                                     neden=f"tarih/saat belirsiz: {n_e}")
                print("Etkinlik tarihi belirsiz, incelemeye alındı:", h["baslik"])
                continue
            if not etkinlik_tarih.antalya_bagi(metin, etk_on.get("mekan", "")):
                print("Antalya bağlantısı yok, atlandı:", h["baslik"])
                continue
        if etkinlik_mi and not (etk_on.get("tarih") and (etk_on.get("mekan") or acik_mekan)):
            print("Etkinlik bilgisi eksik (tarih/mekân), atlandı:", h["baslik"])
            continue
        if etkinlik_mi and not etk_on.get("mekan") and acik_mekan:
            etk_on["mekan"] = next(m for m in BUYUK_ACIK_ALANLAR if m.lower() in metin.lower())
            icerik["etkinlik"] = etk_on
        icerik["baslik"] = kanca.en_iyi(icerik.get("basliklar"), icerik.get("baslik", ""))[:80]
        if not kanca.anlamli(icerik["baslik"]):   # öznesiz/eksik başlık çıkarsa haberin kendi başlığını kullan
            icerik["baslik"] = h["baslik"][:80]
        unlu = (icerik.get("unlu") or "").strip()
        insta = instagram_dogrula(icerik.get("unlu_instagram"), metin)
        et = icerik.get("etiket") if icerik.get("etiket") in ETIKETLER else "Magazin"
        sorgular = [q for q in (icerik.get("gorsel") or []) if isinstance(q, str) and q.strip()]
        sorgular.append("Antalya city night")
        foto = foto_bul(sorgular, durum.get("fotolar", []), kontrol=gorsel_kontrolcusu(icerik["baslik"], "notr"))
        if not foto:   # fotoğrafsız gönderi paylaşılmaz
            print("Uygun fotoğraf bulunamadı, fotoğrafsız paylaşılmadı:", icerik["baslik"])
            continue
        dosya = f"magazin-{simdi.strftime('%Y%m%d-%H%M')}.jpg"
        magazin_karti(et, icerik["baslik"], icerik["ozet"], h["kaynak"], CIKTI / dosya,
                      unlu=unlu, foto=foto["yol"] if foto else None)
        if foto:
            durum.setdefault("fotolar", []).append(foto["id"])
            durum["fotolar"] = durum["fotolar"][-200:]
        etiketler = ["#antalya", "#antalyamagazin", "#magazin", "#antalyacebimde", etiket(et)]
        if unlu:
            etiketler.append(etiket(unlu))
        etiketler = kanca.etiket_sinirla(etiketler)
        satirlar = [f"✨ {icerik['baslik']}", "", icerik["ozet"], ""]
        etk = icerik.get("etkinlik") if isinstance(icerik.get("etkinlik"), dict) else {}
        bilgi = []
        if etk.get("tarih"):
            bilgi.append(f"🗓 {etk['tarih']}" + (f", {etk['saat']}" if etk.get("saat") else ""))
        if etk.get("mekan"):
            bilgi.append(f"📍 {etk['mekan']}")
        if etk.get("bilet"):
            bilgi.append(f"🎟 Biletler: {etk['bilet']}")
        if bilgi:
            satirlar += bilgi + [""]
        if insta:
            satirlar += [f"📸 Paylaşımları için: @{insta}", ""]
        satirlar += [f"Kaynak: {h['kaynak']}"]
        if foto:
            satirlar += [f"{foto['kredi']} (temsili)"]
        satirlar += ["", "Antalya'daki konser, gösteri ve etkinlikleri kaçırma, takip et ✨", "", " ".join(etiketler)]
        sonuc_yolu.write_text(json.dumps({
            "paylas": True, "dosya": f"cikti/{dosya}", "caption": "\n".join(satirlar),
            "photo_url": f"https://raw.githubusercontent.com/{DEPO}/main/cikti/{dosya}",
            "story_url": hikaye.olustur(CIKTI / dosya, "magazin"),
            "kaynak_adres": adres, "orijinal_baslik": h["baslik"], "unlu": unlu, "instagram": insta,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        durum["paylasilan"].append({"zaman": simdi.isoformat(), "baslik": icerik["baslik"]})
        print("Magazin gönderisi hazır:", icerik["baslik"], "| ünlü:", unlu or "-", "| ig:", insta or "-")
        if not onizleme:
            # Aynı haberi haber botu da ayrıca paylaşmasın
            haber_durum["gorulen"][h["id"]] = damga
            haber_durum_yaz(haber_durum)
        break
    if not onizleme:
        durum_yaz(durum)


if __name__ == "__main__":
    main()
