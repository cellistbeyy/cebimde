"""
Bugünkü planlı elektrik kesintilerini AEDAŞ'tan çeker, gönderi görselini ve
metnini üretir. Çıktı: cikti/elektrik-YYYY-MM-DD.jpg ve cikti/son-elektrik.json
"""
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aedas import kesintileri_getir  # noqa: E402
import hikaye  # noqa: E402
import gunluk  # noqa: E402
from tasarim import kesinti_gonderisi  # noqa: E402

KOK = Path(__file__).resolve().parent.parent
CIKTI = KOK / "cikti"
DEPO = os.environ.get("GITHUB_REPOSITORY", "cellistbeyy/cebimde")
AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos",
         "Eylül", "Ekim", "Kasım", "Aralık"]
GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]


def hashtag(s):
    tablo = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    return "#" + s.translate(tablo).replace(" ", "").lower()


def metin_olustur(tarih_yazi, kayitlar):
    ilceler = ", ".join(k["ilce"] for k in kayitlar[:6]) + (" ve diğerleri" if len(kayitlar) > 6 else "")
    satirlar = [
        f"⚡ Antalya elektrik kesintisi, {tarih_yazi}: {ilceler}. Saatler ve mahalleler aşağıda 👇",
        "📩 Mahallende kesinti varsa komşuna, ailene gönder; bilmeyen kalmasın.",
        "",
        "AEDAŞ'ın planlı bakım verisine göre bugün kesinti olan bölgeler ve elektriklerin geleceği saatler:",
        "",
    ]
    for k in kayitlar:
        satirlar.append(f"📍 {k['ilce']} ({k['bas']}–{k['bit']}): {', '.join(k['mahalleler'])}")
    satirlar += [
        "",
        "Saatler tahminidir, çalışma erken biterse elektrik daha önce gelebilir. Arıza bildirimi: ALO 186",
    ]
    etiketler = ["#antalya", "#elektrikkesintisi", "#antalyaelektrikkesintisi", "#aedas", "#antalyacebimde"]
    govde = "\n".join(satirlar)
    son = "\n\n⏰ Her sabah güncel kesinti listesi burada. Kaçırmamak için takip et 📍\n\n" + " ".join(etiketler)
    if len(govde) + len(son) > 2150:  # Instagram sınırı 2200
        govde = govde[: 2150 - len(son) - 40].rsplit(",", 1)[0] + " … (tam liste: ALO 186)"
    return govde + son


def main():
    simdi = datetime.now(ZoneInfo("Europe/Istanbul"))
    if gunluk.yapildi("elektrik"):
        (CIKTI / "son-elektrik.json").write_text(json.dumps({"paylas": False, "neden": "bugün zaten paylaşıldı"}), encoding="utf-8")
        print("Bugün zaten paylaşıldı, atlanıyor.")
        return
    tarih_yazi = f"{simdi.day} {AYLAR[simdi.month - 1]} {GUNLER[simdi.weekday()]}"
    kayitlar = kesintileri_getir()
    print(f"{len(kayitlar)} ilçede planlı kesinti bulundu")
    CIKTI.mkdir(exist_ok=True)
    ozet = {"tarih": simdi.strftime("%Y-%m-%d"), "kayit_sayisi": len(kayitlar), "kayitlar": kayitlar}
    if not kayitlar:
        (CIKTI / "son-elektrik.json").write_text(json.dumps({**ozet, "paylas": False}, ensure_ascii=False, indent=2), encoding="utf-8")
        print("Bugün Antalya'da planlı kesinti yok, gönderi üretilmedi.")
        return
    dosya = f"elektrik-{simdi.strftime('%Y-%m-%d')}.jpg"
    kesinti_gonderisi(
        f"{tarih_yazi} · Elektrikler kaçta gelecek?", kayitlar, CIKTI / dosya,
        ust="BUGÜN ELEKTRİK KESİNTİSİ", kaynak="Kaynak: AEDAŞ planlı bakım verisi",
    )
    ozet.update({
        "paylas": True, "gunluk": "elektrik",
        "dosya": f"cikti/{dosya}",
        "photo_url": f"https://raw.githubusercontent.com/{DEPO}/main/cikti/{dosya}",
        "story_url": hikaye.olustur(CIKTI / dosya, "genel", baslik="Antalya'da elektrik kesintileri", rozet="ELEKTRİK KESİNTİSİ"),
        "caption": metin_olustur(tarih_yazi, kayitlar),
    })
    (CIKTI / "son-elektrik.json").write_text(json.dumps(ozet, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Görsel ve metin hazır:", dosya)


if __name__ == "__main__":
    main()
