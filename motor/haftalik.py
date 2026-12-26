"""Haftalık 'Bu hafta Antalya'da' etkinlik gönderisi (pazartesi sabahı).
Kaynaklar: Biletino Antalya etkinlik listesi + Google Haberler'deki etkinlik duyuruları.
Gemini yalnızca kaynak metinde yazan etkinlikleri çıkarır; tarih/yer uydurmaz."""
import html
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gunluk  # noqa: E402
import etkinlik_tarih  # noqa: E402
import gecmis  # noqa: E402
import kapilar  # noqa: E402
import hikaye  # noqa: E402
from gemini import json_uret  # noqa: E402
from foto import foto_bul  # noqa: E402
from haber import CIKTI, DEPO, TR, kaynak_adi  # noqa: E402
from tasarim import haftalik_etkinlik_karti  # noqa: E402

UA = {"User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/131 Mobile Safari/537.36"}
AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
GUN = 14   # önümüzdeki 2 hafta
GUNLER = ["PZT", "SAL", "ÇAR", "PER", "CUM", "CMT", "PAZ"]
TURLER = ["Konser", "Stand-up", "Tiyatro", "Festival", "Çocuk", "Parti", "Sergi", "Spor", "Diğer"]
HABER_SORGULARI = ["Antalya konser", "Antalya stand up", "Antalya tiyatro", "Antalya festival",
                   "Antalya sahne alacak", "Antalya etkinlik", "Antalya Devlet Opera ve Balesi"]


def biletino():
    """Biletino Antalya sayfasının düz metni + etkinlik bağlantıları."""
    try:
        r = requests.get("https://www.biletino.com/tr/city/antalya/", headers=UA, timeout=30)
        r.raise_for_status()
    except Exception as e:
        print("Biletino alınamadı:", e)
        return ""
    sayfa = r.text
    linkler = sorted(set(re.findall(r'href="(?:https://(?:www\.)?biletino\.com)?(/tr/e-[a-z0-9]+/[^"]+)"', sayfa)))
    govde = re.sub(r"(?is)<(script|style|svg|noscript)[^>]*>.*?</\1>", " ", sayfa)
    govde = re.sub(r"(?s)<[^>]+>", "\n", govde)
    govde = html.unescape(govde)
    satirlar = [s.strip() for s in govde.splitlines() if s.strip()]
    metin = "\n".join(satirlar)
    print(f"Biletino: {len(metin)} karakter, {len(linkler)} etkinlik bağlantısı")
    return metin[:14000] + "\n\nEtkinlik bağlantıları:\n" + "\n".join("https://biletino.com" + l for l in linkler[:60])


def haber_basliklari():
    sonuc = []
    for s in HABER_SORGULARI:
        url = f"https://news.google.com/rss/search?q={quote(s + ' when:14d')}&hl=tr&gl=TR&ceid=TR:tr"
        try:
            r = requests.get(url, headers=UA, timeout=30)
            r.raise_for_status()
            for item in ET.fromstring(r.content).iter("item"):
                b = html.unescape(item.findtext("title", ""))
                ham = item.findtext("source", "").strip()
                if ham and b.endswith(f" - {ham}"):
                    b = b[: -len(ham) - 3]
                sonuc.append(f"- {b} ({kaynak_adi(ham)})")
        except Exception as e:
            print("RSS hatası:", s, e)
    sonuc = list(dict.fromkeys(sonuc))
    print(len(sonuc), "haber başlığı")
    return "\n".join(sonuc[:120])


def cikar(bas, son, bilet_metni, basliklar):
    istem = f"""Antalya Cebimde Instagram sayfası için "Bu hafta Antalya'da" etkinlik listesi hazırlıyoruz.
Tarih aralığı: {bas:%d.%m.%Y} (dahil) – {son:%d.%m.%Y} (dahil). Bugün {bas:%A}.

KAYNAK 1 – Biletino Antalya etkinlik sayfasının metni (tarihler yılsız olabilir; yıl, aralığa göre anlaşılır):
{bilet_metni or '(alınamadı)'}

KAYNAK 2 – Son 14 günün Antalya etkinlik haberleri (yalnızca başlıkta TARİH açıkça yazıyorsa kullan):
{basliklar or '(yok)'}

Görev: Bu tarih aralığında Antalya'da gerçekleşecek etkinlikleri çıkar.
Kurallar:
- YALNIZCA kaynaklarda açıkça yazan etkinlik, tarih ve yer bilgisini kullan. Uydurma, tahmin etme.
- Tarihi aralık dışında olanı ya da tarihi belirsiz olanı alma.
- Antalya ili dışındakileri alma. Aynı etkinliği bir kez yaz.
- En fazla 8 etkinlik seç; çeşitlilik olsun (konser, stand-up, tiyatro, çocuk, festival...). Tanınmış sanatçılar ve
  geniş kitleye hitap edenler öne. Aynı türden (ör. yılbaşı partisi) en fazla 3 tane.
- Etkinlik adı kısa ve anlaşılır olsun (en fazla 55 karakter).

JSON: {{"etkinlikler": [{{"tarih": "YYYY-MM-DD", "saat": "varsa HH:MM", "ad": "...", "yer": "mekân ve/veya ilçe",
 "tur": "{'/'.join(TURLER)} içinden biri", "bilet": "Biletino ya da haberde yazan bilet yeri, yoksa boş",
 "link": "Biletino'dan geldiyse etkinlik bağlantısı, yoksa boş", "kaynak": "Biletino ya da haber kaynağının adı"}}]}}"""
    return json_uret(istem, sicaklik=0.1)


def main():
    simdi = datetime.now(TR)
    CIKTI.mkdir(exist_ok=True)
    cikis = CIKTI / "son-haftalik.json"
    cikis.write_text(json.dumps({"paylas": False}), encoding="utf-8")
    onizleme = os.environ.get("ONIZLEME") == "1"
    if not onizleme and gunluk.yapildi("haftalik"):
        print("Bu hafta zaten paylaşıldı.")
        return
    bas = simdi.date()
    son = bas + timedelta(days=GUN - 1)
    cevap = cikar(simdi, simdi + timedelta(days=GUN - 1), biletino(), haber_basliklari())
    liste = cevap.get("etkinlikler") or cevap.get("_liste") or []
    etk = []
    for e in liste:
        try:
            t = datetime.strptime(str(e.get("tarih", ""))[:10], "%Y-%m-%d").date()
        except ValueError:
            continue
        if not (bas <= t <= son) or not e.get("ad"):
            continue
        d_e, n_e = etkinlik_tarih.durum(t, t, bas, saat=str(e.get("saat") or ""), simdi_saat=simdi.strftime("%H:%M"))
        if d_e == "gecmis":   # bugünkü saati geçmiş etkinlik ya da geçmiş gün
            print("Geçmiş etkinlik atlandı:", e["ad"], "-", n_e)
            continue
        if d_e == "belirsiz" or not str(e.get("yer") or "").strip():   # saat/mekân belirsiz: incelemeye
            gecmis.incelemeye_al("haftalik", e["ad"], "", "", neden=f"saat/mekân belirsiz: {n_e or 'mekân yok'}")
            print("Etkinlik bilgisi belirsiz, incelemeye alındı:", e["ad"])
            continue
        if not etkinlik_tarih.antalya_bagi(e["ad"], e.get("yer", "")):
            print("Antalya bağlantısı yok, atlandı:", e["ad"])
            continue
        gecerli_kaynak, neden_kaynak = kapilar.yayinci_kapisi(e.get("link"))
        if not gecerli_kaynak:   # kaynak listede değil: paylaşım engellenmez, yalnızca not düşülür
            print("Kaynak listede değil, yine de paylaşılıyor:", neden_kaynak)
        e["_t"] = t
        etk.append(e)
    etk.sort(key=lambda e: (e["_t"], e.get("saat") or "99"))
    etk = etk[:8]
    print("Etkinlikler:", [(str(e["_t"]), e["ad"]) for e in etk])
    if len(etk) < 5:
        print("Yeterli etkinlik bulunamadı (en az 5 gerekli); paylaşılmıyor.")
        return
    kart = [{"gun": f"{e['_t'].day:02d}", "ay": AYLAR[e["_t"].month - 1][:3].upper().replace("İ", "I"),
             "gun_adi": GUNLER[e["_t"].weekday()], "ad": e["ad"][:60], "yer": e.get("yer", ""),
             "tur": e.get("tur") if e.get("tur") in TURLER and e.get("tur") != "Diğer" else ""} for e in etk]
    aralik = (f"{bas.day}–{son.day} {AYLAR[son.month - 1]}" if bas.month == son.month
              else f"{bas.day} {AYLAR[bas.month - 1]} – {son.day} {AYLAR[son.month - 1]}")
    dosya = f"haftalik-{simdi:%Y%m%d}.jpg"
    # Gerçek fotoğraf zorunlu: kurum izinli > Commons (lisanslı) > Openverse. Bulunamazsa paylaşılmaz.
    foto = foto_bul(["antalya city skyline", "antalya beach sea", "antalya old town"])
    if not foto:
        print("Haftalık kart için uygun fotoğraf bulunamadı; paylaşılmıyor.")
        return
    haftalik_etkinlik_karti(aralik, kart, CIKTI / dosya, arka_plan=foto["yol"])
    satirlar = [f"🎭 Önümüzdeki 2 haftada Antalya'da neler var? ({aralik})",
                "📌 Kaydet, hafta sonu planını buradan yap. Kiminle gideceksen ona gönder 📩", ""]
    for e in etk:
        t = e["_t"]
        satirlar.append(f"🗓 {t.day} {AYLAR[t.month - 1]} {GUNLER[t.weekday()].title()}"
                        + (f", {e['saat']}" if e.get("saat") else "") + f" · {e['ad']}")
        if e.get("yer"):
            satirlar.append(f"📍 {e['yer']}")
        if e.get("bilet"):
            satirlar.append(f"🎟 {e['bilet']}")
        satirlar.append("")
    kaynaklar = sorted({e.get("kaynak") for e in etk if e.get("kaynak")})
    satirlar += ["Tarih ve saatler değişebilir; gitmeden önce bilet sitesinden kontrol et.",
                 "Kaynak: " + ", ".join(kaynaklar[:4]), "",
                 "#antalya #antalyaetkinlik #antalyakonser #antalyadabugun #antalyacebimde"]
    satirlar += [f"📷 {foto['kredi']}"]
    caption = "\n".join(satirlar)
    if len(caption) > 2150:
        caption = caption[:2100].rsplit("\n\n", 1)[0] + "\n\n#antalya #antalyaetkinlik #antalyacebimde"
    cikis.write_text(json.dumps({
        "paylas": True, "dosya": f"cikti/{dosya}", "caption": caption,
        "photo_url": f"https://raw.githubusercontent.com/{DEPO}/main/cikti/{dosya}",
        "story_url": hikaye.olustur(CIKTI / dosya, "magazin"), "gunluk": "haftalik", "kredi": foto["kredi"],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Haftalık gönderi hazır:", len(etk), "etkinlik")


if __name__ == "__main__":
    main()
