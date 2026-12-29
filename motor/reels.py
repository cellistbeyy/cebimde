"""
'Günün 3 Haberi' Reels botu: günün Antalya haberlerinden en önemli 3'ünü Gemini'ye seçtirir,
kısa spiker metni yazdırır, seslendirir ve hareketli grafikli dikey video üretir.
Çıktı: cikti/reels-YYYYMMDD.mp4 ve cikti/son-reels.json
"""
import json
import re
import os
import sys
from datetime import datetime
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from elektrik import AYLAR, GUNLER  # noqa: E402
from foto import foto_bul, gorsel_kontrolcusu  # noqa: E402
from gemini import json_uret  # noqa: E402
from haber import CIKTI, DEPO, ILCELER, KATEGORILER, TR, etiket, metni_al  # noqa: E402
import haber  # noqa: E402
import reels_video  # noqa: E402
import gecmis  # noqa: E402
import gunluk  # noqa: E402
import kanca  # noqa: E402
from ses import SesYok, seslendir  # noqa: E402
from tasarim import SLOGAN_UST, SLOGAN_ALT  # noqa: E402


# Paylaşım kutusundaki aç/kapa düğmesi. Sayfa yükleme servisiyle küçük bir JPEG yazar:
# yatay (genişlik > yükseklik) = açık, dikey ya da dosya yok = kapalı. Yalnız Reels'i etkiler.
ANAHTAR = Path(__file__).resolve().parent.parent / "cikti" / "manuel" / "reels-00000000" / "haber-0.jpg"


def otomatik_acik():
    try:
        with Image.open(ANAHTAR) as im:
            return im.width > im.height
    except OSError:
        return False


def topla():
    # Günün özeti: son 8 saat yerine bütün gün (20 saat)
    return haber.haberleri_topla({}, saat=20, adet=100)


def _kelimeler(t):
    import re
    return {k for k in re.findall(r"[a-zçğıöşü0-9]+", t.lower().replace("İ", "i").replace("I", "ı")) if len(k) > 2 and k not in ("antalya", "için", "ile", "bir")}


def benzer(a, b):
    ka, kb = _kelimeler(a), _kelimeler(b)
    return bool(ka and kb) and len(ka & kb) / min(len(ka), len(kb)) >= 0.5


def kaynak_sayisi(h, haberler):
    """Aynı olayı kaç farklı kaynak yazmış (önem göstergesi)."""
    return len({x["kaynak"] for x in haberler if x is h or benzer(h["baslik"], x["baslik"])})


def sec(haberler):
    liste = "\n".join(f"{i}. {h['baslik']} ({h['kaynak']}; {kaynak_sayisi(h, haberler)} kaynak yazdı)"
                      for i, h in enumerate(haberler))
    istem = f"""Sen "Antalya Cebimde" sayfasının editörüsün. Akşam yayınlanacak "Günün 3 Haberi" videosu için bugünün en önemli/en çok konuşulacak 3 Antalya haberini seç.
Kurallar: Antalya'yı doğrudan ilgilendirsin; AYNI OLAYI anlatan farklı kaynaklardan başlıkları ASLA birlikte seçme; birbirinden farklı konular olsun (üçü de kaza olmasın); reklam, köşe yazısı, magazin dedikodusu olmasın; kanlı/şiddet ayrıntısı ön planda olan haberleri seçme.
ÖNEM SIRASI (yukarıdaki önce gelir): 1) afet, fırtına, sel, yangın, deprem, büyük kaza 2) çok kişiyi etkileyen olay ve kararlar (su, ulaşım, yol, zam, ücret, okul, sağlık) 3) büyük yatırım, turizm, ekonomi gelişmesi 4) şehirde herkesin konuştuğu ilginç olay.
"Kaç kaynak yazdı" sayısı yüksek olan daha önemlidir.
SEÇME: açılış/tören, kurum ziyareti, başkanların kutlama ve demeçleri, küçük çaplı spor ve okul etkinliği, planlı elektrik kesintisi ve nöbetçi eczane duyurusu (bunların ayrı gönderisi var).
Başlıklar:
{liste}
JSON: {{"secimler": [sayı, sayı, sayı, yedek, yedek, yedek, yedek]}}  (KESİN önem sırasıyla: ilk sayı günün EN önemli haberi; 3 ana + 4 yedek)"""
    cevap = json_uret(istem)
    print("Seçim cevabı:", str(cevap)[:300])
    ham = cevap.get("secimler") or cevap.get("_liste") or next((v for v in cevap.values() if isinstance(v, list)), [])
    if not ham:   # hafif model boş döndüyse Groq'a sor
        import gemini
        yedek = gemini._groq(istem, 0.3) or {}
        print("Groq seçim cevabı:", str(yedek)[:300])
        ham = yedek.get("secimler") or yedek.get("_liste") or next((v for v in yedek.values() if isinstance(v, list)), [])
    sonuc = []
    for x in ham:   # modeller bazen "3", {"no": 3} gibi farklı biçimler döndürüyor
        if isinstance(x, dict):
            x = x.get("no", x.get("numara", x.get("index")))
        try:
            sonuc.append(int(str(x).strip().rstrip(".")))
        except (TypeError, ValueError):
            pass
    print("Seçilen numaralar:", sonuc)
    return sonuc


def yaz(h, metin):
    istem = f"""Instagram Reels "Günün 3 Haberi" videosu için bu haberi hazırla.
Kurallar:
- Sadece metinde açıkça yazan bilgileri kullan; uydurma, abartma.
- Kendi cümlelerinle yaz, kaynağı kopyalama.
- Sıradan kişilerin adını yazma; suç haberlerinde "şüpheli", "iddiaya göre" kullan; kanlı ayrıntı verme.
- Emin değilsen ya da reklamsa "uygun": false.
{kanca.KURALLAR}
Başlık tek başına anlaşılmalı: NE olduğunu ve neyle ilgili olduğunu söyle ("binaya akın ettiler" gibi belirsiz ifade YASAK; "Haciz mesajı alan yüzlerce kişi belediyeye koştu" gibi yaz). Başlığa tarihle başlama.
Ekran başlığı için şu kalıplardan habere uyan 3 FARKLI aday yaz:
{kanca.FORMULLER}
Seslendirmede "Bugün", "Bu haberde" gibi dolgu girişler yok; doğrudan olayla başla.
Başlık: {h['baslik']}
Metin:
{metin[:9000]}
JSON:
{{"uygun": true/false,
 "basliklar": [{{"formul": "kalıp adı", "metin": "ekranda görünecek, en fazla 55 karakter"}}, {{"formul": "...", "metin": "..."}}, {{"formul": "...", "metin": "..."}}],
 "baslik": "adaylardan en iyisi",
 "giris": "{kanca.GIRIS_KURALI}",
 "detay": "editör için 3-4 cümle: ne oldu, nerede, hangi kurum/bina, kaç kişi, neden; metinde yazan somut bilgiler, sayıları kendin sayma ya da tahmin etme",
 "gorsel_fikri": "editörün kapak/fotoğraf hazırlaması için Türkçe 1-2 cümle: fotoğrafta ne görünmeli (yer, nesne, sahne); fotoğrafın üstünde yazı olmayacak",
 "seslendirme": "spikerin okuyacağı 2 kısa cümle, toplam 12-16 kelime, en önemli bilgi ilk cümlede, konuşma dilinde akıcı Türkçe; rakamları okunuşlarıyla yaz (ör. 'on milyon lira')",
 "kategori": "{'/'.join(KATEGORILER)} içinden biri",
 "ilce": "{', '.join(ILCELER)} içinden biri ya da boş",
 "vurgu": {{"deger": "metindeki EN çarpıcı somut bilgi, en fazla 3 kelime (ör. '10,8 milyon TL', '4,1 büyüklüğünde', '27 lojman'); yoksa boş", "etiket": "bu bilginin ne olduğu, en fazla 4 kelime (ör. 'kesilen toplam ceza')"}},
 "gorsel": ["TEMSİLİ stok fotoğraf için 3 İngilizce arama ifadesi, özelden genele, 2-4 kelime, kişi adı yok; ölüm, kaza, suç gibi haberlerde yalnızca ağırbaşlı, insansız sahne (ör. emergency lights bokeh, road traffic night blur); yazılı/amblemli araç arama; asla komik ya da oyuncak çağrıştıran ifade"]}}"""
    return json_uret(istem, sicaklik=0.4)


def main():
    CIKTI.mkdir(exist_ok=True)
    sonuc_yolu = CIKTI / "son-reels.json"
    sonuc_yolu.write_text(json.dumps({"paylas": False}), encoding="utf-8")
    simdi = datetime.now(TR)
    if not otomatik_acik():
        print("Otomatik Reels kapalı (Paylaşım kutusundan açılabilir).")
        return
    if gunluk.yapildi("reels"):
        print("Bugün zaten paylaşıldı, atlanıyor.")
        return
    haberler = topla()
    # Ortak geçmiş: haber/Türkiye botlarında son 72 saatte yayınlanmış olaylar Reels'e alınmaz
    acik = []
    for h in haberler:
        kayit = gecmis.tekrar_bul(h["baslik"], link=h.get("link"))
        if kayit:
            gecmis.yazdir_engel(kayit, h["baslik"])
        else:
            acik.append(h)
    haberler = acik
    print(f"{len(haberler)} başlık")
    if len(haberler) < 3:
        print("Yeterli haber yok.")
        return
    secilen, kullanilan_foto = [], []
    for no in sec(haberler):
        if len(secilen) == 3:
            break
        if not isinstance(no, int) or not 0 <= no < len(haberler):
            continue
        h = haberler[no]
        if any(benzer(h["baslik"], x["orijinal"]) or benzer(h["baslik"], x["baslik"]) for x in secilen):
            print("Aynı olay, atlandı:", h["baslik"])
            continue
        adres, metin = metni_al(h["link"])
        if not metin or len(metin) < 300:
            continue
        icerik = yaz(h, metin)
        if not icerik.get("uygun") or not icerik.get("seslendirme"):
            continue
        if any(benzer(icerik["baslik"], x["baslik"]) or benzer(icerik["baslik"], x["orijinal"]) for x in secilen):
            print("Aynı olay, atlandı:", icerik["baslik"])
            continue
        icerik["baslik"] = kanca.en_iyi(icerik.get("basliklar"), icerik.get("baslik", ""))[:70]
        if not kanca.anlamli(icerik["baslik"]):   # öznesiz/eksik başlık çıkarsa haberin kendi başlığını kullan
            icerik["baslik"] = h["baslik"][:70]
        rez = gecmis.rezerve("reel", icerik["baslik"], h["kaynak"], link=h.get("link", ""),
                             ek_basliklar=[h["baslik"]], basliklar=[icerik["baslik"], h["baslik"]])
        if not rez:
            print("Rezervasyon alınamadı, atlandı:", icerik["baslik"])
            continue
        sorgular = [q for q in (icerik.get("gorsel") or []) if isinstance(q, str) and q.strip()] + ["Antalya city"]
        fotolar = []
        for _ in range(3):   # her haberde 3 görsel (3 haberde 9 görsel)
            foto = foto_bul(sorgular, kullanilan_foto, kontrol=gorsel_kontrolcusu(icerik["baslik"], "ciddi"), en_fazla_kontrol=4)
            if not foto:
                break
            kullanilan_foto.append(foto["id"])
            fotolar.append(foto)
        foto = fotolar[0] if fotolar else None
        secilen.append({**icerik, "kaynak": h["kaynak"], "adres": adres, "foto": foto, "fotolar": fotolar,
                        "orijinal": h["baslik"], "rezerv_id": rez["id"]})
        print("Seçildi:", icerik["baslik"])
    if len(secilen) < 3:
        print("3 uygun haber çıkmadı, video üretilmedi.")
        return

    tarih = f"{simdi.day} {AYLAR[simdi.month - 1]} {GUNLER[simdi.weekday()]}"
    # En önemli haber sona (seçim önem sırasıyla gelir); açılışta onun başlığı. Sıra: kanca -> tanıtım -> haberler -> slogan
    secilen = secilen[::-1]
    ekran_kancasi = kanca.giris_cumlesi(secilen[-1].get("giris"), secilen[-1]["baslik"])[:63]
    metinler = [kanca.giris_cumlesi(secilen[-1].get("giris"), secilen[-1]["baslik"]), kanca.TANITIM_CUMLESI]
    metinler += [x["seslendirme"].strip() for x in secilen]
    metinler += [f"{SLOGAN_UST} {SLOGAN_ALT} Takip et."]
    print("Kanca:", ekran_kancasi)
    try:
        ses = seslendir(metinler)
    except SesYok as e:
        # Başka sese geçmiyoruz: video bu turda paylaşılmaz, zamanlayıcı yarım saat sonra tekrar dener
        print("Gemini sesi şu an alınamadı, video bekletiliyor:", e)
        return
    dosya = f"reels-{simdi.strftime('%Y%m%d-%H%M')}.mp4"
    sure = reels_video.uret(tarih, secilen, [[f["yol"] for f in s["fotolar"]] for s in secilen],
                            ses, metinler, CIKTI / dosya, ekran_kancasi=ekran_kancasi)

    satirlar = [f"Antalya'da bugün: " + "; ".join(x["baslik"] for x in secilen) + ".", ""]
    satirlar += [f"Antalya haberleri, {tarih}:"]
    for i, s in enumerate(secilen):
        satirlar.append(f"{i + 1}. {s['baslik']}" + (f" ({s['ilce']})" if s.get("ilce") else ""))
    satirlar += ["", "Kaynaklar: " + ", ".join(dict.fromkeys(s["kaynak"] for s in secilen))]
    kredi = [f["kredi"] for s in secilen for f in s["fotolar"]]
    if kredi:
        satirlar.append("Temsili görseller: " + "; ".join(k.replace("Görsel: ", "") for k in kredi))
    satirlar.append("Müzik: \"Just Breaking\" - David Fesliyan (FesliyanStudios.com)")
    satirlar += ["", "Her akşam Antalya'nın günü 30 saniyede burada. Takip et 📍", ""]
    etiketler = ["#antalya", "#antalyahaber", "#antalyacebimde"] + [etiket(s["ilce"]) for s in secilen if s.get("ilce")]
    satirlar.append(" ".join(kanca.etiket_sinirla(etiketler)))
    idler = [s["rezerv_id"] for s in secilen]
    gecmis.kalp_kontrol()   # kalp atışı kesildiyse yayın durdurulur
    sonuc_yolu.write_text(json.dumps({
        "paylas": True, "tur": "reel", "gunluk": "reels", "gecmis_idler": idler, "dosya": f"cikti/{dosya}", "sure": round(sure, 1),
        "caption": "\n".join(satirlar),
        "haberler": [{k: v for k, v in s.items() if k not in ("foto", "fotolar")} for s in secilen],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Reels hazır:", dosya)


if __name__ == "__main__":
    main()
