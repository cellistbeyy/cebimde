"""Panelden Reels (otomatik Reels'e ek seçenek): fotoğrafları kullanıcı yükler, bot videoyu üretir.
Bu modül Instagram'a hiçbir şey göndermez; video ve açıklama Paylaşım kutusuna (cikti/manuel) düşer.

Her çalıştırma aynı işi yapar (zamanlayıcı ve fotoğraf yüklemesi aynı komutu çağırır):
  1. 18:00'den sonra bugünün listesi yoksa hazırlar  -> cikti/manuel/reels-YYYYMMDD/haberler.json
  2. 4 fotoğraf (haber-0 kapak, haber-1..3) tamamsa videoyu üretir -> cikti/manuel/<zaman>-reels.json
"""
import hashlib
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import haber  # noqa: E402
import kanca  # noqa: E402
import reels  # noqa: E402
import reels_video  # noqa: E402
import ses_bol  # noqa: E402
from elektrik import AYLAR, GUNLER  # noqa: E402
from ses import SesYok, seslendir  # noqa: E402
from tasarim import SLOGAN_UST, SLOGAN_ALT  # noqa: E402

TR = haber.TR
KOK = Path(__file__).resolve().parent.parent
CIKTI = KOK / "cikti"
MANUEL = CIKTI / "manuel"
HAZIRLIK_SAATI = 18


def _yaz_json(yol, veri):
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(json.dumps(veri, ensure_ascii=False, indent=1), encoding="utf-8")


def ses_dosyasi(k):
    """Panelden yüklenen kayıt. Küçük dosya = "kayıt kaldırıldı" işareti."""
    yol = k / "ses.mp3"
    return yol if yol.exists() and yol.stat().st_size > 2000 else None


def _liste_yaz(yol, simdi, haberler):
    veri = {"tarih": f"{simdi:%Y%m%d}", "hazirlandi": simdi.isoformat(timespec="seconds"),
            "kanca": kanca.giris_cumlesi(haberler[-1].get("giris"), haberler[-1]["baslik"]),
            "haberler": haberler}
    veri["metin"] = seslendirme_metinleri(veri)   # panelde kopyalanıp seslendirilir
    _yaz_json(yol, veri)


def _oku_json(yol):
    try:
        return json.loads(yol.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def klasor(gun):
    return MANUEL / f"reels-{gun:%Y%m%d}"


def onceki_basliklar(simdi):
    onceki = _oku_json(klasor(simdi - timedelta(days=1)) / "haberler.json")
    return [h.get("orijinal", "") for h in onceki.get("haberler", [])]


def haberleri_sec(simdi):
    """Günün en önemli 3 haberi; en önemlisi sonda (videodaki sıra ile aynı, kanca ondan)."""
    dunku = onceki_basliklar(simdi)
    adaylar = [h for h in reels.topla()
               if not re.search(r"elektrik kesinti|nöbetçi eczane", h["baslik"], re.I)
               and not any(reels.benzer(h["baslik"], d) for d in dunku)]
    print(f"{len(adaylar)} aday başlık")
    if len(adaylar) < 3:
        return []
    secilen = []
    sira = reels.sec(adaylar)
    # seçim yetmezse listenin başından tamamlanır
    for no in list(sira) + list(range(min(len(adaylar), 15))):
        if len(secilen) == 3:
            break
        if not 0 <= no < len(adaylar):
            continue
        h = adaylar[no]
        if any(reels.benzer(h["baslik"], x["orijinal"]) for x in secilen):
            continue
        adres, metin = haber.metni_al(h["link"])
        if not metin or len(metin) < 300:
            continue
        icerik = reels.yaz(h, metin)
        if not icerik.get("uygun") or not icerik.get("seslendirme") or not icerik.get("baslik"):
            continue
        if any(reels.benzer(icerik["baslik"], x["baslik"]) for x in secilen):
            continue
        adaylar_b = [b.get("metin", "") for b in icerik.get("basliklar") or [] if isinstance(b, dict)]
        uygunlar = [b for b in adaylar_b + [icerik["baslik"]] if 0 < len(b) <= 70 and kanca.anlamli(b)]
        baslik = kanca.en_iyi(uygunlar) or h["baslik"]
        secilen.append({"baslik": (baslik or icerik["baslik"])[:70], "seslendirme": icerik["seslendirme"].strip(),
                        "kategori": icerik.get("kategori") or "", "ilce": icerik.get("ilce") or "",
                        "vurgu": icerik.get("vurgu") or {}, "kaynak": h["kaynak"], "adres": adres,
                        "orijinal": h["baslik"], "temsili": False,
                        "giris": str(icerik.get("giris") or "").strip(),
                        "detay": str(icerik.get("detay") or "").strip(),
                        "gorsel_fikri": str(icerik.get("gorsel_fikri") or "").strip()})
        print("Seçildi:", secilen[-1]["baslik"])
    # seçim önem sırasıyla geliyor; ters çevrilir: en önemli haber en sonda
    return secilen[::-1] if len(secilen) == 3 else []


def hazirla(simdi):
    """Bugünün haber listesini yazar (varsa dokunmaz)."""
    yol = klasor(simdi) / "haberler.json"
    if yol.exists() or simdi.hour < HAZIRLIK_SAATI:
        return False
    secilen = haberleri_sec(simdi)
    if not secilen:
        print("3 uygun haber çıkmadı; sonraki turda tekrar denenecek.")
        return False
    _liste_yaz(yol, simdi, secilen)
    return True


def otomatikten(simdi):
    """Otomatik Reels bugün üretildiyse panele aynı 3 haberi koyar (fotoğraf yüklenmişse dokunmaz)."""
    son = _oku_json(CIKTI / "son-reels.json")
    k = klasor(simdi)
    if (not son.get("paylas") or not str(son.get("dosya", "")).startswith(f"cikti/reels-{simdi:%Y%m%d}-")
            or len(son.get("haberler", [])) != 3 or list(k.glob("haber-*.jpg"))):
        return False
    haberler = [{**h, "temsili": False} for h in son["haberler"]]
    _liste_yaz(k / "haberler.json", simdi, haberler)
    return True


def bekleyen_klasor(simdi):
    """Fotoğraf bekleyen en yeni liste: bugün, yoksa dün (gece yarısından sonra yükleme)."""
    for gun in (simdi, simdi - timedelta(days=1)):
        if (klasor(gun) / "haberler.json").exists():
            return klasor(gun)
    return None


def fotograflar(k):
    yollar = [k / f"haber-{i}.jpg" for i in range(4)]
    return yollar if all(y.exists() and y.stat().st_size > 0 for y in yollar) else None


def imza(yollar):
    h = hashlib.sha1()
    for y in yollar:
        h.update(y.read_bytes())
    return h.hexdigest()


def aciklama(tarih, haberler):
    satirlar = ["Antalya'da bugün: " + "; ".join(x["baslik"] for x in haberler) + ".", "",
                f"Antalya haberleri, {tarih}:"]
    satirlar += [f"{i}. {s['baslik']}" + (f" ({s['ilce']})" if s.get("ilce") else "")
                 for i, s in enumerate(haberler, 1)]
    satirlar += ["", "Kaynaklar: " + ", ".join(dict.fromkeys(s["kaynak"] for s in haberler)),
                 "Müzik: \"Just Breaking\" - David Fesliyan (FesliyanStudios.com)", "",
                 "Her akşam Antalya'nın günü 30 saniyede burada. Takip et 📍", ""]
    etiketler = ["#antalya", "#antalyahaber", "#antalyacebimde"] + [haber.etiket(s["ilce"]) for s in haberler if s.get("ilce")]
    satirlar.append(" ".join(kanca.etiket_sinirla(etiketler)))
    return "\n".join(satirlar)


def seslendirme_metinleri(veri):
    """Sıra: kanca -> tanıtım -> 3 haber -> slogan."""
    return ([veri["kanca"].rstrip(".!? ") + ("!" if veri["kanca"].rstrip().endswith("!") else "."), kanca.TANITIM_CUMLESI]
            + [h["seslendirme"] for h in veri["haberler"]]
            + [f"{SLOGAN_UST} {SLOGAN_ALT} Takip et."])


def uret(simdi):
    """4 fotoğraf hazırsa videoyu üretir. Aynı fotoğraflarla ikinci kez üretmez."""
    k = bekleyen_klasor(simdi)
    yollar = k and fotograflar(k)
    if not yollar:
        print("Üretilecek bir şey yok (liste ya da 4 fotoğraf eksik).")
        return False
    durum_yolu = k / "durum.json"
    kayit = ses_dosyasi(k)
    yeni = imza(yollar + ([kayit] if kayit else []))
    onceki = _oku_json(durum_yolu)
    if onceki.get("imza") == yeni and onceki.get("durum") == "hazir":
        print("Bu fotoğraflarla video zaten hazır.")
        return False
    veri = _oku_json(k / "haberler.json")
    haberler = veri["haberler"]
    gun = datetime.strptime(veri["tarih"], "%Y%m%d")
    tarih = f"{gun.day} {AYLAR[gun.month - 1]} {GUNLER[gun.weekday()]}"
    metinler = seslendirme_metinleri(veri)
    dosya = f"reels-{veri['tarih']}-{simdi:%H%M%S}.mp4"
    try:
        ses = ses_bol.bol(kayit, metinler) if kayit else seslendir(metinler)
        with tempfile.TemporaryDirectory() as gecici:
            fotolar = [reels_video.serit_ac(y, gecici) for y in yollar[1:]]
            reels_video.uret(tarih, [{**h, "esit": True} for h in haberler], fotolar, ses, metinler, CIKTI / dosya,
                             ekran_kancasi=veri["kanca"][:63], kapak_foto=reels_video.serit_ac(yollar[0], gecici)[0])
    except SesYok as e:
        print("Ses alınamadı:", e)
        _yaz_json(durum_yolu, {"imza": yeni, "durum": "hata",
                               "mesaj": "Seslendirme şu an alınamadı. Biraz sonra yeniden gönder."})
        return True
    except Exception as e:   # bozuk fotoğraf / ses / video: sayfada görünsün
        print("Video üretilemedi:", type(e).__name__, e)
        _yaz_json(durum_yolu, {"imza": yeni, "durum": "hata",
                               "mesaj": "Video üretilemedi. Fotoğrafları" + (" ve ses kaydını" if kayit else "") + " kontrol edip yeniden gönder."})
        return True
    depo = os.environ.get("GITHUB_REPOSITORY", "cellistbeyy/cebimde")
    _yaz_json(MANUEL / f"{simdi:%Y%m%d-%H%M%S}-reels.json", {
        "zaman": simdi.isoformat(timespec="seconds"), "tur": "reels",
        "caption": aciklama(tarih, haberler) + ("\nSeslendirme: elevenlabs.io" if kayit else ""),
        "video": f"https://raw.githubusercontent.com/{depo}/main/cikti/{dosya}"})
    _yaz_json(durum_yolu, {"imza": yeni, "durum": "hazir", "ses": bool(kayit)})
    print("Reels hazır:", dosya)
    return True


def main():
    simdi = datetime.now(TR)
    otomatikten(simdi) or hazirla(simdi)
    uret(simdi)


if __name__ == "__main__":
    main()
