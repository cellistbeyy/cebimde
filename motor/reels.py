"""
'Günün 3 Haberi' Reels botu: günün Antalya haberlerinden en önemli 3'ünü Gemini'ye seçtirir,
kısa spiker metni yazdırır, seslendirir ve hareketli grafikli dikey video üretir.
Çıktı: cikti/reels-YYYYMMDD.mp4 ve cikti/son-reels.json
"""
import json
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from elektrik import AYLAR, GUNLER  # noqa: E402
from foto import foto_bul  # noqa: E402
from gemini import json_uret  # noqa: E402
from haber import CIKTI, DEPO, ILCELER, KATEGORILER, TR, etiket, metni_al  # noqa: E402
import haber  # noqa: E402
import reels_video  # noqa: E402
import gunluk  # noqa: E402
from ses import seslendir  # noqa: E402


def topla():
    # Günün özeti: son 8 saat yerine bütün gün (20 saat)
    return haber.haberleri_topla({}, saat=20)


def _kelimeler(t):
    import re
    return {k for k in re.findall(r"[a-zçğıöşü0-9]+", t.lower().replace("İ", "i").replace("I", "ı")) if len(k) > 2 and k not in ("antalya", "için", "ile", "bir")}


def benzer(a, b):
    ka, kb = _kelimeler(a), _kelimeler(b)
    return bool(ka and kb) and len(ka & kb) / min(len(ka), len(kb)) >= 0.5


def sec(haberler):
    liste = "\n".join(f"{i}. {h['baslik']} ({h['kaynak']})" for i, h in enumerate(haberler))
    istem = f"""Sen "Antalya Cebimde" sayfasının editörüsün. Akşam yayınlanacak "Günün 3 Haberi" videosu için bugünün en önemli/en çok konuşulacak 3 Antalya haberini seç.
Kurallar: Antalya'yı doğrudan ilgilendirsin; AYNI OLAYI anlatan farklı kaynaklardan başlıkları ASLA birlikte seçme; birbirinden farklı konular olsun (üçü de kaza olmasın); reklam, köşe yazısı, magazin dedikodusu olmasın; kanlı/şiddet ayrıntısı ön planda olan haberleri seçme.
Başlıklar:
{liste}
JSON: {{"secimler": [sayı, sayı, sayı, yedek, yedek, yedek, yedek]}}  (önem sırasıyla, 3 ana + 4 yedek)"""
    return json_uret(istem).get("secimler", [])


def yaz(h, metin):
    istem = f"""Instagram Reels "Günün 3 Haberi" videosu için bu haberi hazırla.
Kurallar:
- Sadece metinde açıkça yazan bilgileri kullan; uydurma, abartma.
- Kendi cümlelerinle yaz, kaynağı kopyalama.
- Sıradan kişilerin adını yazma; suç haberlerinde "şüpheli", "iddiaya göre" kullan; kanlı ayrıntı verme.
- Emin değilsen ya da reklamsa "uygun": false.
Başlık: {h['baslik']}
Metin:
{metin[:5000]}
JSON:
{{"uygun": true/false,
 "baslik": "ekranda görünecek, en fazla 55 karakter, çarpıcı ama doğru",
 "seslendirme": "spikerin okuyacağı 2 kısa cümle, toplam 22-30 kelime, konuşma dilinde akıcı Türkçe; rakamları okunuşlarıyla yaz (ör. 'on milyon lira')",
 "kategori": "{'/'.join(KATEGORILER)} içinden biri",
 "ilce": "{', '.join(ILCELER)} içinden biri ya da boş",
 "vurgu": {{"deger": "metindeki EN çarpıcı somut bilgi, en fazla 3 kelime (ör. '10,8 milyon TL', '4,1 büyüklüğünde', '27 lojman'); yoksa boş", "etiket": "bu bilginin ne olduğu, en fazla 4 kelime (ör. 'kesilen toplam ceza')"}},
 "gorsel": ["TEMSİLİ stok fotoğraf için 3 İngilizce arama ifadesi, özelden genele, 2-4 kelime, kişi adı yok"]}}"""
    return json_uret(istem, sicaklik=0.4)


def main():
    CIKTI.mkdir(exist_ok=True)
    sonuc_yolu = CIKTI / "son-reels.json"
    sonuc_yolu.write_text(json.dumps({"paylas": False}), encoding="utf-8")
    simdi = datetime.now(TR)
    if gunluk.yapildi("reels"):
        print("Bugün zaten paylaşıldı, atlanıyor.")
        return
    haberler = topla()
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
        sorgular = [q for q in (icerik.get("gorsel") or []) if isinstance(q, str) and q.strip()] + ["Antalya city"]
        foto = foto_bul(sorgular, kullanilan_foto)
        if foto:
            kullanilan_foto.append(foto["id"])
        secilen.append({**icerik, "kaynak": h["kaynak"], "adres": adres, "foto": foto, "orijinal": h["baslik"]})
        print("Seçildi:", icerik["baslik"])
    if len(secilen) < 3:
        print("3 uygun haber çıkmadı, video üretilmedi.")
        return

    tarih = f"{simdi.day} {AYLAR[simdi.month - 1]} {GUNLER[simdi.weekday()]}"
    metinler = ["Antalya'da bugün öne çıkan üç haber. Hazırsan başlıyoruz."]
    gecisler = ["İlk olarak, ", "Gelelim ikinci habere. ", "Ve son olarak, "]
    for i, s in enumerate(secilen):
        metinler.append(gecisler[i] + s["seslendirme"].strip())
    metinler += ["Antalya'yı kaçırmamak için takip et."]
    ses = seslendir(metinler)
    dosya = f"reels-{simdi.strftime('%Y%m%d-%H%M')}.mp4"
    sure = reels_video.uret(tarih, secilen, [s["foto"]["yol"] if s["foto"] else None for s in secilen],
                            ses, metinler, CIKTI / dosya)

    satirlar = [f"🎬 Antalya'da bugün: günün 3 haberi ({tarih})", ""]
    for i, s in enumerate(secilen):
        satirlar.append(f"{i + 1}️⃣ {s['baslik']}")
    satirlar += ["", "Kaynaklar: " + ", ".join(dict.fromkeys(s["kaynak"] for s in secilen))]
    kredi = [s["foto"]["kredi"] for s in secilen if s["foto"]]
    if kredi:
        satirlar.append("Temsili görseller: " + "; ".join(k.replace("Görsel: ", "") for k in kredi))
    satirlar += ["", "Her akşam günün özeti burada. Takip et, Antalya'yı kaçırma 📍", ""]
    etiketler = ["#antalya", "#antalyahaber", "#antalyacebimde", "#gününözeti", "#reels"]
    etiketler += [etiket(s["ilce"]) for s in secilen if s.get("ilce")][:3]
    satirlar.append(" ".join(dict.fromkeys(etiketler)))
    sonuc_yolu.write_text(json.dumps({
        "paylas": True, "tur": "reel", "gunluk": "reels", "dosya": f"cikti/{dosya}", "sure": round(sure, 1),
        "caption": "\n".join(satirlar),
        "haberler": [{k: v for k, v in s.items() if k != "foto"} for s in secilen],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Reels hazır:", dosya)


if __name__ == "__main__":
    main()
