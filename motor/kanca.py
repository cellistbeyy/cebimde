"""Yerel haber sayfası için kanca (başlık) kuralları ve puanlayıcı.
instagram-agent-skill (MIT, Jake Schincariol) fikirlerinden yerel habere uyarlandı:
rakam söyle, belirsiz sıfat kullanma, ilk cümlede somut bilgi ver, tık tuzağı yapma."""
import re

# Haber sayfasına uyan kanca kalıpları (kişisel hesap kalıpları çıkarıldı)
FORMULLER = """
1. RAKAM: En çarpıcı sayıyla aç. "211 araca 10,8 milyon lira ceza"
2. DOĞRUDAN ETKİ: Kimi etkilediğini söyle. "Kepez'de 12 mahallede su yok"
3. ZAMAN: Ne zaman başladığını/biteceğini söyle. "Yarın sabah 09.00'da başlıyor"
4. ÖNCE-SONRA: Değişimi göster. "40 dakikalık yol 20 dakikaya iniyor"
5. YER + OLAY: Mekânla aç. "Konyaaltı sahilinde nadir görülen misafir"
6. İLK KEZ / REKOR: Gerçekten ilkse söyle. "Antalya'da ilk kez: ..."
"""

KURALLAR = """Başlık kuralları:
- Somut bilgi ver: sayı, yer, zaman. "Çok", "büyük", "ciddi" gibi belirsiz kelimeler yerine rakam yaz.
- Tık tuzağı YASAK: "şok", "flaş", "bomba", "inanılmaz", "herkes bunu konuşuyor", "bakın ne oldu", "sonuna kadar izle".
- Metinde olmayan hiçbir bilgiyi ekleme; abartma.
- Kalıp cümleler YASAK (yapay zekâ gibi duruyor): "dikkat çekti", "gözler ... çevrildi", "merakla beklenen", "adeta", "son derece", "önemli bir adım", "büyük önem taşıyor", "gündeme oturdu", "vatandaşlardan tam not".
- Gazete dili değil, insanların konuştuğu sade Türkçe."""

TIK_TUZAGI = ["şok", "flaş", "bomba", "inanılmaz", "bakın", "herkes", "olay oldu", "sonuna kadar", "kimse bilmiyor",
              "akılalmaz", "ortalık karıştı", "yok artık"]
KALIP = ["dikkat çekti", "dikkat çeken", "gözler", "merakla", "adeta", "son derece", "önemli bir adım",
         "büyük önem", "gündeme oturdu", "tam not", "göz kamaştır"]
YERLER = ["antalya", "kepez", "muratpaşa", "konyaaltı", "aksu", "döşemealtı", "alanya", "manavgat", "serik",
          "kemer", "kaş", "kumluca", "finike", "demre", "elmalı", "korkuteli", "gazipaşa", "akseki", "gündoğmuş",
          "ibradı", "kaleiçi", "lara", "side", "belek"]


def puan(baslik):
    b = baslik.strip()
    k = b.lower().replace("İ", "i").replace("I", "ı")
    s = 50
    if re.search(r"\d", b):
        s += 15
    if any(y in k for y in YERLER):
        s += 10
    if 30 <= len(b) <= 62:
        s += 10
    elif len(b) > 75:
        s -= 15
    s -= 20 * sum(1 for w in TIK_TUZAGI if w in k)
    s -= 10 * sum(1 for w in KALIP if w in k)
    if b.count("?") > 1 or b.count("!") > 1:
        s -= 10
    if b.endswith("..."):
        s -= 10
    return max(0, min(100, s))


def en_iyi(adaylar, yedek=""):
    """adaylar: ['başlık', ...] ya da [{'metin': ...}] -> en yüksek puanlı başlık."""
    metinler = [a.get("metin", "") if isinstance(a, dict) else str(a) for a in (adaylar or [])]
    metinler = [m.strip() for m in metinler if m and m.strip()]
    if yedek:
        metinler.append(yedek)
    if not metinler:
        return yedek
    return max(metinler, key=puan)


def etiket_sinirla(etiketler, en_fazla=5):
    """Instagram 2025 sonundan beri gönderi başına en fazla 5 hashtag'e izin veriyor."""
    return list(dict.fromkeys(e for e in etiketler if e and e != "#"))[:en_fazla]


AYLAR_RE = r"(ocak|şubat|mart|nisan|mayıs|haziran|temmuz|ağustos|eylül|ekim|kasım|aralık)"


def anlamli(baslik):
    """Başlık tek başına anlaşılır mı? (ör. '21 Aralık 2026'da açıldı' gibi öznesiz başlıkları ele)"""
    b = (baslik or "").strip()
    kel = b.split()
    if len(kel) < 4:
        return False
    if re.match(r"^\d{1,2}\s+" + AYLAR_RE, b.lower()):
        return False
    return True


# ---------------------------------------------------------------- Reels açılış cümlesi
KAPANIS_CUMLESI = "Düşünceni merak ediyoruz, yorumlara yaz. Takip etmeyi de unutma!"
TANITIM_CUMLESI = "Sayfamızı takip ettiysen hazırsın, günün 3 haberi geliyor!"

GIRIS_KURALI = ("videonun İLK cümlesi, en önemli kısım: yerle başla, olayı doğrudan ve çarpıcı söyle, ünlemle bitir, "
                "en fazla 55 karakter (ör. \"Antalya'da jet yakıtı sokaklara aktı!\"). Saat, tarih, 'bugün', 'dün' ile "
                "BAŞLAMA ve bunları yazma; metinde olmayan şey ekleme, abartma")

_ZAMAN_BASI = re.compile(
    r"^(?:(?:bugün|dün|bu sabah|bu akşam)\s+(?:saatlerinde\s+)?"
    r"|(?:sabah|akşam|gece|öğle)\s+saatlerinde\s+"
    r"|saat\s+\d{1,2}[.:]\d{2}(?:['’]?\w+)?\s+(?:sıralarında\s+)?"
    r"|\d{1,2}\s+(?:ocak|şubat|mart|nisan|mayıs|haziran|temmuz|ağustos|eylül|ekim|kasım|aralık)"
    r"(?:\s+\d{4})?(?:['’]\w+)?\s+(?:günü\s+)?)+[,:]?\s*", re.I)


def giris_cumlesi(aday, baslik):
    """'Saat 15.30'da jet yakıtı sokaklara aktı' -> "Antalya'da jet yakıtı sokaklara aktı!" """
    for metin in (aday, baslik):
        m = _ZAMAN_BASI.sub("", (metin or "").strip()).strip().rstrip(".!?… ")
        if len(m.split()) < 3:
            continue
        m = m[0].replace("i", "İ").upper() + m[1:]
        if not any(re.search(rf"\b{y}", m, re.I) for y in YERLER):
            m = "Antalya'da " + m[0].replace("I", "ı").replace("İ", "i").lower() + m[1:]
        if len(m) <= 62 or metin == baslik:
            return m + "!"
    return (baslik or "Antalya'da bugün").rstrip(".!?") + "!"
