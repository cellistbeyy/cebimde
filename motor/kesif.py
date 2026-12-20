"""
Keşif: Kaynak sitelerin hangi veriyi nereden yüklediğini öğrenmek için
sayfaları gerçek bir tarayıcıda açar, arka planda çağrılan adresleri ve
dönen JSON'ları kesif/ klasörüne kaydeder. Bir kez çalıştırılır, sonuçlara
göre asıl veri çekiciler yazılır.
"""
import json
import re
from pathlib import Path
from playwright.sync_api import sync_playwright

KOK = Path(__file__).resolve().parent.parent
CIKTI = KOK / "kesif"

HEDEFLER = [
    {"ad": "aedas-harita", "url": "https://kesinti.akdenizedas.com.tr/",
     "tikla": ["Bildirimli", "Planlanan Bakımlar"]},
    {"ad": "aedas-haftalik", "url": "https://www.akdenizedas.com.tr/elektrik-kesintisi-sorgulama", "tikla": []},
    {"ad": "asat-duyurular", "url": "https://www.asat.gov.tr/tr/1/duyurular", "tikla": []},
    {"ad": "eczaci-odasi", "url": "https://www.antalyaeo.org.tr/", "tikla": ["Nöbetçi"]},
]


def guvenli(ad):
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", ad)[:80]


def kesfet(tarayici, hedef):
    klasor = CIKTI / hedef["ad"]
    klasor.mkdir(parents=True, exist_ok=True)
    istekler = []
    sayac = {"n": 0}

    sayfa = tarayici.new_page(locale="tr-TR", viewport={"width": 1280, "height": 900})

    def yanit(r):
        req = r.request
        if req.resource_type not in ("xhr", "fetch", "document"):
            return
        kayit = {"tur": req.resource_type, "yontem": req.method, "url": r.url,
                 "durum": r.status, "post": req.post_data, "icerik_turu": r.headers.get("content-type", "")}
        try:
            govde = r.text()
        except Exception:
            govde = ""
        if "json" in kayit["icerik_turu"] or govde[:1] in ("{", "["):
            sayac["n"] += 1
            dosya = f"yanit-{sayac['n']:02d}-{guvenli(r.url.split('/')[-1] or 'kok')}.json"
            (klasor / dosya).write_text(govde[:300_000], encoding="utf-8")
            kayit["dosya"] = dosya
        istekler.append(kayit)

    sayfa.on("response", yanit)
    durum = "tamam"
    try:
        sayfa.goto(hedef["url"], wait_until="networkidle", timeout=60_000)
    except Exception as e:
        durum = f"yukleme hatasi: {e}"
    sayfa.wait_for_timeout(3000)
    for metin in hedef["tikla"]:
        try:
            sayfa.get_by_text(metin, exact=False).first.click(timeout=8000)
            sayfa.wait_for_timeout(4000)
        except Exception as e:
            istekler.append({"tiklama_hatasi": metin, "hata": str(e)[:300]})
    try:
        (klasor / "sayfa.html").write_text(sayfa.content(), encoding="utf-8")
        (klasor / "metin.txt").write_text(sayfa.inner_text("body")[:200_000], encoding="utf-8")
        sayfa.screenshot(path=str(klasor / "ekran.png"), full_page=True)
    except Exception as e:
        durum += f" | kayit hatasi: {e}"
    (klasor / "istekler.json").write_text(
        json.dumps({"durum": durum, "istekler": istekler}, ensure_ascii=False, indent=2), encoding="utf-8")
    sayfa.close()
    print(hedef["ad"], durum, len(istekler), "istek")


def main():
    CIKTI.mkdir(exist_ok=True)
    with sync_playwright() as p:
        tarayici = p.chromium.launch()
        for h in HEDEFLER:
            kesfet(tarayici, h)
        tarayici.close()


if __name__ == "__main__":
    main()
