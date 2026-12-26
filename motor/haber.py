"""
Antalya haber botu: Google Haberler'den yeni Antalya haberlerini toplar, Gemini ile
en önemlisini seçer, haberi kendi cümleleriyle yeniden yazdırır ve gönderi üretir.
Çıktı: cikti/haber-*.jpg ve cikti/son-haber.json  |  Durum: durum/haber.json
"""
import hashlib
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
from zoneinfo import ZoneInfo

import requests
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gemini import json_uret  # noqa: E402
import hikaye  # noqa: E402
from tasarim import haber_karti_v2  # noqa: E402
from foto import foto_bul, gorsel_kontrolcusu  # noqa: E402
import kanca  # noqa: E402
import gecmis  # noqa: E402
import kaynak_guven  # noqa: E402
import konum  # noqa: E402

KOK = Path(__file__).resolve().parent.parent
CIKTI, DURUM = KOK / "cikti", KOK / "durum"
DEPO = os.environ.get("GITHUB_REPOSITORY", "cellistbeyy/cebimde")
TR = ZoneInfo("Europe/Istanbul")
RSS = "https://news.google.com/rss/search?q=Antalya%20when:1d&hl=tr&gl=TR&ceid=TR:tr"

GUNLUK_SINIR = int(os.environ.get("HABER_GUNLUK_SINIR", "8"))
ARALIK_DK = 110          # iki haber arası en az süre
SON_DAKIKA_ARALIK_DK = 30
ACIL = (r"son dakika|yangın|deprem|sel |kaza|öldü|hayatını kaybet|yaralı|patlama|kapandı|kapatıldı|tahliye|"
        r"fırtına|hortum|kayıp|arama kurtarma|çöktü|uyarı")
YAYIN_SAATLERI = (8, 23)  # 08:00 - 22:59 arası paylaşım
EN_DUSUK_PUAN = 6
KATEGORILER = ["Gündem", "Trafik", "Ulaşım", "Hava", "Ekonomi", "Turizm", "Eğitim", "Sağlık",
               "Etkinlik", "Spor", "Belediye", "Asayiş", "Kültür"]
from konum import ILCELER  # noqa: E402  (tek kaynak: konum.py)


def kaynak_adi(ad, eleman=None):
    """Kaynak adı bazen çıplak adres geliyor (https://www.site.com/); okunur ada çevir."""
    ad = (ad or "").strip()
    if not ad and eleman is not None:
        ad = eleman.get("url", "")
    if ad.startswith("http") or ad.startswith("www.") or ("." in ad and " " not in ad):
        alan = re.sub(r"^https?://", "", ad).split("/")[0]
        alan = re.sub(r"^www\.", "", alan).split(".")[0]
        return alan.replace("-", " ").title() if alan else ad
    return ad


def kimlik(baslik):
    sade = re.sub(r"[^a-z0-9çğıöşü]+", "", baslik.lower())
    return hashlib.sha1(sade.encode()).hexdigest()[:16]


def durum_oku():
    yol = DURUM / "haber.json"
    if yol.exists():
        return json.loads(yol.read_text(encoding="utf-8"))
    return {"gorulen": {}, "paylasilan": []}


def durum_yaz(d):
    DURUM.mkdir(exist_ok=True)
    sinir = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
    d["gorulen"] = {k: v for k, v in d["gorulen"].items() if v > sinir}
    d["paylasilan"] = d["paylasilan"][-60:]
    (DURUM / "haber.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def haberleri_topla(gorulen, saat=8, rss=None):
    for deneme in range(3):
        r = requests.get(rss or RSS, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
        if r.status_code < 500:
            break
        time.sleep(10 * (deneme + 1))
    r.raise_for_status()
    kok = ET.fromstring(r.content)
    simdi = datetime.now(timezone.utc)
    haberler = []
    for item in kok.iter("item"):
        baslik = html.unescape(item.findtext("title", ""))
        ham = item.findtext("source", "").strip()
        if ham and baslik.endswith(f" - {ham}"):
            baslik = baslik[: -len(ham) - 3]
        kaynak = kaynak_adi(ham, item.find("source"))
        baslik = re.sub(r"\s*\|\s*(Son dakika.*|.*haberleri.*)$", "", baslik, flags=re.I).strip()
        try:
            zaman = parsedate_to_datetime(item.findtext("pubDate"))
        except Exception:
            continue
        if simdi - zaman > timedelta(hours=saat):
            continue
        k = kimlik(baslik)
        if k in gorulen:
            continue
        haberler.append({"id": k, "baslik": baslik, "kaynak": kaynak, "link": item.findtext("link", ""),
                         "zaman": zaman.isoformat()})
    haberler.sort(key=lambda h: h["zaman"], reverse=True)
    return haberler[:40]


def sec(haberler, son_paylasilanlar):
    liste = "\n".join(f"{i}. {h['baslik']} ({h['kaynak']})" for i, h in enumerate(haberler))
    onceki = "\n".join(f"- {p['baslik']}" for p in son_paylasilanlar[-12:]) or "(yok)"
    istem = f"""Sen "Antalya Cebimde" adlı yerel Instagram haber sayfasının editörüsün. Okurlar Antalya'da yaşayan sıradan insanlar.
Aşağıdaki yeni haber başlıklarını değerlendir.

Kurallar:
- Sadece doğrudan Antalya'yı ya da Antalya'da yaşayanları ilgilendiren haberleri seç. Antalya sadece geçen ulusal/dış haberleri, reklam ve tanıtım yazılarını, burç/magazin dedikodusunu, köşe yazılarını ele.
- Başlıkta yer yazmıyorsa (ör. "Saat 15.40'ta 5.4 büyüklüğünde deprem") olayın Antalya'da geçtiğini varsayma; Antalya'da olduğu açık değilse seçme.
- Türkiye geneli büyük gelişmeleri (Antalya dışındaki depremler, ulusal kararlar) seçme; onları ayrı SON DAKİKA botumuz paylaşıyor.
- Aynı olayı anlatan birden fazla başlık varsa yalnız birini seç.
- Planlı elektrik kesintisi ve nöbetçi eczane duyurularını SEÇME; bunlar için her gün ayrı gönderimiz var.
- Daha önce paylaşılan haberlerle aynı olayı anlatanları seçme.
- Puan (1-10): yerel önem, kaç kişiyi ilgilendirdiği, merak uyandırması, yeniliği.
- son_dakika: yalnızca şu an gelişen, çok sayıda kişiyi ilgilendiren acil olaylar için true (büyük yangın, deprem, sel, ana yolun aniden kapanması gibi). Belediye duyurusu, güzergah/hat değişikliği, planlı çalışma, toplantı, açılış, ihale, istatistik SON DAKİKA DEĞİLDİR.

Daha önce paylaşılanlar:
{onceki}

Yeni başlıklar:
{liste}

JSON döndür: {{"secimler": [{{"no": sayı, "puan": sayı, "son_dakika": true/false}}], "elenenler": [sayılar]}}
"secimler" en iyi 3 haberi puan sırasıyla içersin; uygun haber yoksa boş liste ver."""
    return json_uret(istem, hafif=True)


def metni_al(link):
    """Google Haberler bağlantısını gerçek adrese çevirip haber metnini çıkarır."""
    try:
        from googlenewsdecoder import gnewsdecoder
        import trafilatura
        sonuc = gnewsdecoder(link, interval=1)
        if not (sonuc.get("status") or sonuc.get("success")):
            print("  adres çözülemedi:", str(sonuc.get("message", sonuc))[:200])
            return None, None
        adres = sonuc["decoded_url"]
        sayfa = trafilatura.fetch_url(adres)
        if not sayfa:
            print("  sayfa indirilemedi:", adres)
            return adres, None
        metin = trafilatura.extract(sayfa, include_comments=False, include_tables=False)
        print(f"  metin: {len(metin or '')} karakter <- {adres}")
        return adres, metin
    except Exception as e:
        print("Metin alınamadı:", e)
        return None, None


def yaz(haber, metin):
    istem = f"""Sen "Antalya Cebimde" Instagram sayfası için haber yazıyorsun. Aşağıdaki haber metnini kullanarak Instagram kartı için içerik hazırla.

Kesin kurallar:
- Yalnızca metinde açıkça yazan bilgileri kullan. Tahmin, yorum, abartı ekleme. Rakam, yer ve saatleri metindeki gibi aktar.
- Cümleleri kaynaktan kopyalama; tamamen kendi cümlelerinle, sade ve tarafsız bir dille yeniden yaz.
- Olaya karışan sıradan kişilerin (mağdur, şüpheli, yaralı, ölen, tanık) adını ve soyadını yazma; yaş, meslek ya da "bir kişi" gibi ifadeler kullan. Kamu görevlilerinin (vali, başkan vb.) adı yazılabilir.
- Suç haberlerinde kişileri suçlu ilan etme; "şüpheli", "iddiaya göre", "gözaltına alındı" gibi ifadeler kullan.
- Kanlı/korkutucu ayrıntı verme.
- Metin bu başlığın haberini içermiyorsa, bir reklam/tanıtım yazısıysa ya da bilgiler belirsizse "uygun": false ver.

{kanca.KURALLAR}
Başlık için şu kalıplardan haberin gerçeğine uyan 3 FARKLI tanesiyle 3 aday yaz:
{kanca.FORMULLER}
Olay Antalya il sınırları dışında geçiyorsa (metinde yer Van, İzmir vb. ise) "uygun": false ver. Başlıkta olayın geçtiği yer (ilçe/mahalle) MUTLAKA yazsın; okur başlığa bakınca nerede olduğunu anlamalı.
Şikâyet, sorun ve talep haberlerinde başlık sorunu ve talebi anlatsın (ör. 'Kaleiçi Yat Limanı'nda fare sorunu: Esnaf ilaçlama istiyor'); olayı komikleştirme, mizahi ya da tuhaf ayrıntıyı başlığa taşıma.
Özetin ilk cümlesi en önemli bilgiyi versin (Instagram açıklamada ilk ~125 karakter görünüyor).

Başlık: {haber['baslik']}
Kaynak: {haber['kaynak']}
Haber metni:
{metin[:6000]}

JSON döndür:
{{"uygun": true/false,
 "basliklar": [{{"formul": "kalıp adı", "metin": "en fazla 65 karakter"}}, {{"formul": "...", "metin": "..."}}, {{"formul": "...", "metin": "..."}}],
 "baslik": "adaylardan en iyisi",
 "ton": "trajik (ölüm, ağır yaralı, çocuk mağdur) / ciddi (suç, kaza, afet, hastalık) / notr / olumlu",
 "spot": "başlığın üstünde duracak 2-4 kelimelik vurucu üst başlık, başlığı tekrar etmesin (ör. 'Gazipaşa'da acı kaza', 'Sahilde yeni dönem', 'Kiracılara kötü haber')",
 "ozet": "2-3 cümle, en fazla 320 karakter. Somut bilgi ver; 'ilgili birimden', 'detaylı bilgi için' gibi boş ifadeler yazma",
 "detaylar": ["Okurun işine yarayacak TÜM somut bilgiler, metinde ne varsa: hat/otobüs numaraları ve yeni güzergahları, kapanan yol/sokak adları, mahalleler, tarih ve saatler, telefon numaraları, adresler, ücretler, başvuru tarihleri. Her madde tek satır, en fazla 120 karakter, en fazla 14 madde. Metinde böyle bilgi yoksa boş liste. Asla uydurma, yalnızca metinde yazanı yaz."],
 "kategori": "{'/'.join(KATEGORILER)} kategorilerinden biri",
 "ilce": "haberin geçtiği Antalya ilçesi ({', '.join(ILCELER)}) ya da boş",
 "gorsel": ["habere uyan TEMSİLİ stok fotoğraf için 3 İngilizce arama ifadesi, en özelden genele; her biri 2-4 kelime. Somut, fotoğraflanabilir nesne/mekan yaz (ör. 'police car night', 'earthquake rubble', 'firefighters fire truck', 'turkish lira banknotes', 'beach umbrellas sunny'). Kişi adı, marka, kan, ceset, yaralı yazma. Trajik ve ciddi haberlerde yalnızca ağırbaşlı, insansız sahneler seç (ör. 'emergency lights bokeh', 'road traffic night blur', 'traffic cones road', 'hospital corridor', 'empty road night'); üzerinde yazı/amblem olabilecek ambulans, polis aracı, otobüs gibi araçları ARAMA, çünkü stok fotoğraflardakiler yabancı ülke yazılı çıkıyor; asla komik, neşeli, oyuncak/figür çağrıştıran ifade yazma. Son ifade her zaman genel olsun (ör. 'Antalya city')."]}}"""
    return json_uret(istem, sicaklik=0.4, hafif=True)


def etiket(s):
    return "#" + s.translate(str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")).replace(" ", "").lower()


def main():
    if not os.environ.get("GEMINI_KEY"):
        print("GEMINI_KEY henüz eklenmemiş; haber botu bekliyor.")
        (CIKTI).mkdir(exist_ok=True)
        (CIKTI / "son-haber.json").write_text(json.dumps({"paylas": False}), encoding="utf-8")
        return
    simdi = datetime.now(TR)
    durum = durum_oku()
    CIKTI.mkdir(exist_ok=True)
    sonuc_yolu = CIKTI / "son-haber.json"
    sonuc_yolu.write_text(json.dumps({"paylas": False}), encoding="utf-8")

    onizleme = os.environ.get("ONIZLEME") == "1"
    if onizleme:
        print("ÖNİZLEME: sınırlar atlanıyor, durum kaydedilmeyecek.")
    if not onizleme and not (YAYIN_SAATLERI[0] <= simdi.hour < YAYIN_SAATLERI[1]):
        print("Yayın saatleri dışında.")
        return
    bugun = simdi.date().isoformat()
    bugunku = [p for p in durum["paylasilan"] if p["zaman"].startswith(bugun)]
    if not onizleme and len(bugunku) >= GUNLUK_SINIR:
        print("Günlük haber sınırına ulaşıldı.")
        return
    son = max((datetime.fromisoformat(p["zaman"]) for p in durum["paylasilan"]), default=None)
    gecen_dk = (simdi - son).total_seconds() / 60 if son else 10_000
    if onizleme or os.environ.get("ZORLA_BASLIK", "").strip():
        gecen_dk = 10_000
    if gecen_dk < SON_DAKIKA_ARALIK_DK:
        print(f"Son haberden bu yana {gecen_dk:.0f} dk geçti, bekleniyor.")
        return

    zorla = os.environ.get("ZORLA_BASLIK", "").strip()
    if zorla:
        # Silinen bir gönderiyi yeniden üret: o haberi "görülmedi" yap, seçimi atla
        k = kimlik(zorla)
        durum["gorulen"].pop(k, None)
        durum["paylasilan"] = [p for p in durum["paylasilan"] if kimlik(p.get("orijinal", "")) != k
                               and kimlik(p["baslik"]) != k]
        ara = f"https://news.google.com/rss/search?q={quote(zorla)}&hl=tr&gl=TR&ceid=TR:tr"
        haberler = [h for h in haberleri_topla(durum["gorulen"], saat=72, rss=ara) if h["id"] == k]
        print("Zorla yeniden üretilecek:", zorla, "| bulundu:", len(haberler))
        if not haberler:
            return
        gecen_dk = 10_000
        secim = {"secimler": [{"no": 0, "puan": 10, "son_dakika": False}], "elenenler": []}
    else:
        haberler = haberleri_topla(durum["gorulen"])
        # Haber, Türkiye ve Reels botları aynı ortak geçmişe bakar: yakın zamanda yayınlanmış olayı atla
        yeni_liste = []
        for h in haberler:
            kayit = gecmis.tekrar_bul(h["baslik"], link=h.get("link"))
            if kayit:
                gecmis.yazdir_engel(kayit, h["baslik"])
                durum["gorulen"][h["id"]] = datetime.now(timezone.utc).isoformat()
            else:
                yeni_liste.append(h)
        haberler = yeni_liste
        print(f"{len(haberler)} yeni haber başlığı")
        if not haberler:
            return
        # Aralık dolmadıysa yalnızca acil görünen başlık varsa yapay zekâya sor (kota tasarrufu)
        if gecen_dk < ARALIK_DK and not any(re.search(ACIL, h["baslik"].lower()) for h in haberler):
            print(f"Son haberden bu yana {gecen_dk:.0f} dk geçti, acil başlık yok; sonraki turda bakılacak.")
            return
        tr_yol = DURUM / "turkiye.json"
        tr_onceki = json.loads(tr_yol.read_text(encoding="utf-8")).get("paylasilan", []) if tr_yol.exists() else []
        secim = sec(haberler, durum["paylasilan"] + tr_onceki[-5:])
    damga = datetime.now(timezone.utc).isoformat()
    for no in secim.get("elenenler", []):
        if isinstance(no, int) and 0 <= no < len(haberler):
            durum["gorulen"][haberler[no]["id"]] = damga

    for s in secim.get("secimler", []):
        if not isinstance(s, dict):   # bazı modeller yalnızca numara listesi döndürüyor
            s = {"no": s, "puan": EN_DUSUK_PUAN}
        no = s.get("no")
        try:
            no = int(no)
        except (TypeError, ValueError):
            continue
        if not isinstance(no, int) or not 0 <= no < len(haberler) or s.get("puan", 0) < EN_DUSUK_PUAN:
            continue
        son_dakika = bool(s.get("son_dakika")) and s.get("puan", 0) >= 9
        if gecen_dk < ARALIK_DK and not son_dakika:
            print("Aralık dolmadı ve son dakika değil; sonraki turda tekrar değerlendirilecek.")
            break
        h = haberler[no]
        adres, metin = metni_al(h["link"])
        durum["gorulen"][h["id"]] = damga
        if not metin or len(metin) < 300:
            print("Metin alınamadı, atlandı:", h["baslik"])
            continue
        durum_kaynak, kategori_kaynak = kaynak_guven.degerlendir(adres)
        if durum_kaynak != "guvenilir":   # listede olmayan kaynak otomatik yayınlanmaz; incelemeye düşer
            gecmis.incelemeye_al("haber", h["baslik"], h["kaynak"], h.get("link", ""),
                                 neden=f"kaynak {durum_kaynak}: {adres or 'adres çözülemedi'}")
            print("Kaynak listede değil, incelemeye alındı:", adres or h["kaynak"])
            continue
        icerik = yaz(h, metin)
        if not icerik.get("uygun"):
            print("Uygun bulunmadı, atlandı:", h["baslik"])
            continue
        # Başlık kalite kapısı: kesik, abartılı, yazım/Türkçe karakter hatalı, tekrarlı, kaynakta
        # olmayan rakamlı ya da öznesiz başlıklar reddedilir. Hiçbiri geçmezse bir kez yeniden üretilir.
        secim = kanca.en_iyi_gecerli(icerik.get("basliklar"), icerik.get("baslik", ""), kaynak_metin=metin)
        if secim is None:
            print("Başlık kalite kapısını geçemedi, yeniden üretiliyor:", h["baslik"])
            yeni = yaz(h, metin)
            if yeni.get("uygun"):
                icerik = yeni
                secim = kanca.en_iyi_gecerli(icerik.get("basliklar"), icerik.get("baslik", ""), kaynak_metin=metin)
        if secim is None:
            gecmis.incelemeye_al("haber", h["baslik"], h["kaynak"], h.get("link", ""),
                                 neden="başlık kalite kapısını geçemedi")
            print("Başlık uygun değil, incelemeye alındı:", h["baslik"])
            continue
        icerik["baslik"] = secim
        gecerli_ilce, neden_ilce = konum.ilce_dogrula(icerik.get("ilce"), f"{metin} {h['baslik']}")
        if not gecerli_ilce:   # ilçe iddiası kaynakta yoksa ilçesiz de yayınlanmaz; incelemeye düşer
            gecmis.incelemeye_al("haber", h["baslik"], h["kaynak"], h.get("link", ""),
                                 neden=f"ilçe doğrulanamadı: {neden_ilce}")
            print("İlçe doğrulanamadı, incelemeye alındı:", neden_ilce)
            continue
        icerik["ilce"] = konum.kanonik(icerik.get("ilce")) or ""   # ilçesiz haber: hashtag eklenmez
        # Yayın öncesi son kontrol: üretim sırasında başka bir bot aynı olayı yayınlamış olabilir
        kayit = gecmis.rezerve("haber", icerik["baslik"], h["kaynak"], link=h.get("link", ""),
                               ek_basliklar=[h["baslik"]], basliklar=[icerik["baslik"], h["baslik"]])
        if not kayit:   # başka bir bot aynı olayı önce rezerve etti ya da rezervasyon gönderilemedi
            print("Rezervasyon alınamadı, atlandı:", icerik["baslik"])
            continue
        print("Başlık:", icerik["baslik"], "| puan", kanca.puan(icerik["baslik"]))
        dosya = f"haber-{simdi.strftime('%Y%m%d-%H%M')}.jpg"
        kategori = icerik.get("kategori") or "Gündem"
        sorgular = [q for q in (icerik.get("gorsel") or []) if isinstance(q, str) and q.strip()]
        sorgular.append("Antalya")
        ton = (icerik.get("ton") or "notr").split()[0].lower()
        foto = foto_bul(sorgular, durum.get("fotolar", []), kontrol=gorsel_kontrolcusu(icerik["baslik"], ton), en_fazla_kontrol=4)
        if not foto:   # fotoğrafsız gönderi paylaşılmaz
            print("Uygun fotoğraf bulunamadı, fotoğrafsız paylaşılmadı:", icerik["baslik"])
            gecmis.durum_guncelle(kayit["id"], "failed", not_="fotoğraf bulunamadı")
            continue
        spot = (icerik.get("spot") or kategori).strip()
        haber_karti_v2(spot, icerik["baslik"], h["kaynak"], CIKTI / dosya,
                       foto=foto["yol"] if foto else None, temsili=bool(foto), son_dakika=son_dakika,
                       renk=os.environ.get("HABER_RENK", "kirmizi"))
        if foto:
            durum.setdefault("fotolar", []).append(foto["id"])
            durum["fotolar"] = durum["fotolar"][-200:]
        etiketler = ["#antalya", "#antalyahaber", "#antalyacebimde", etiket(kategori)]
        if icerik.get("ilce"):
            etiketler.append(etiket(icerik["ilce"]))
        etiketler = kanca.etiket_sinirla(etiketler)
        detaylar = [str(x).strip(" -•") for x in (icerik.get("detaylar") or []) if str(x).strip()][:14]
        detay_metni = ""
        if detaylar:
            detay_metni = "📋 Detaylar:\n" + "\n".join(f"• {x[:140]}" for x in detaylar) + "\n\n"
            if len(detay_metni) > 1300:
                detay_metni = detay_metni[:1300].rsplit("\n", 1)[0] + "\n• … (tamamı kaynakta)\n\n"
        caption = (f"{'🔴 SON DAKİKA · ' if son_dakika else '📰 '}{icerik['baslik']}\n\n{icerik['ozet']}\n\n"
                   + detay_metni +
                   f"Kaynak: {h['kaynak']}\n" + (f"{foto['kredi']} (temsili)\n" if foto else "") +
                   f"\nAntalya'da olanları ilk sen öğren, takip et 📍\n\n" + " ".join(etiketler))
        gecmis.kalp_kontrol()   # kalp atışı kesildiyse yayın durdurulur
        sonuc_yolu.write_text(json.dumps({
            "paylas": True, "gecmis_id": kayit["id"], "dosya": f"cikti/{dosya}", "caption": caption,
            "photo_url": f"https://raw.githubusercontent.com/{DEPO}/main/cikti/{dosya}",
        "story_url": hikaye.olustur(CIKTI / dosya, "haber"),
            "kaynak_adres": adres, "orijinal_baslik": h["baslik"],
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        durum["paylasilan"].append({"zaman": simdi.isoformat(), "baslik": icerik["baslik"], "kaynak": h["kaynak"],
                                    "orijinal": h["baslik"]})
        print("Gönderi hazır:", icerik["baslik"])
        break
    if not onizleme:
        durum_yaz(durum)


if __name__ == "__main__":
    main()
