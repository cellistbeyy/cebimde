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

GIRIS_KURALI = ("videonun İLK cümlesi, en önemli kısım: haber başlığı DEĞİL, merak uyandıran kısa bir kanca. EN FAZLA 6 kelime "
                "ve 40 karakter. Olayın en şaşırtıcı yanını söyle ama her şeyi anlatma, izleyici devamını merak etsin; ünlem "
                "ya da soru işaretiyle bitir (ör. \"Alanya'da o araçta 6 çocuk vardı!\", \"Antalya'da sokaklara jet yakıtı "
                "aktı!\"). Saat, tarih, 'bugün', 'dün' ile BAŞLAMA; metinde olmayan şey ekleme, abartma")
GIRIS_EN_UZUN = 40

_ZAMAN_BASI = re.compile(
    r"^(?:(?:bugün|dün|bu sabah|bu akşam)\s+(?:saatlerinde\s+)?"
    r"|(?:sabah|akşam|gece|öğle)\s+saatlerinde\s+"
    r"|saat\s+\d{1,2}[.:]\d{2}(?:['’]?\w+)?\s+(?:sıralarında\s+)?"
    r"|\d{1,2}\s+(?:ocak|şubat|mart|nisan|mayıs|haziran|temmuz|ağustos|eylül|ekim|kasım|aralık)"
    r"(?:\s+\d{4})?(?:['’]\w+)?\s+(?:günü\s+)?)+[,:]?\s*", re.I)


_YER_EKI = {"antalya": "Antalya'da", "kepez": "Kepez'de", "muratpaşa": "Muratpaşa'da", "konyaaltı": "Konyaaltı'nda",
            "aksu": "Aksu'da", "döşemealtı": "Döşemealtı'nda", "alanya": "Alanya'da", "manavgat": "Manavgat'ta",
            "serik": "Serik'te", "kemer": "Kemer'de", "kaş": "Kaş'ta", "kumluca": "Kumluca'da", "finike": "Finike'de",
            "demre": "Demre'de", "elmalı": "Elmalı'da", "korkuteli": "Korkuteli'de", "gazipaşa": "Gazipaşa'da",
            "akseki": "Akseki'de", "gündoğmuş": "Gündoğmuş'ta", "ibradı": "İbradı'da", "kaleiçi": "Kaleiçi'nde",
            "lara": "Lara'da", "side": "Side'de", "belek": "Belek'te"}
# uzun başlık gelirse: olayın türüne göre kısa merak cümlesi
_KISA_KANCA = [(r"\b(kaza|çarpış|devril|takla)", "korkutan kaza!"), (r"\b(yangın|alev)", "korkutan yangın!"),
               (r"\bdeprem", "deprem oldu!"), (r"\b(sel\b|su baskın|sağanak|fırtına|hortum)", "hava fena bastırdı!"),
               (r"\b(operasyon|gözaltı|tutuklan)", "polis baskını!")]


def _kucuk(s):
    return s.replace("I", "ı").replace("İ", "i").lower()


def _temizle(metin):
    m = _ZAMAN_BASI.sub("", (metin or "").strip()).strip().rstrip(".!?… ")
    return m[0].replace("i", "İ").upper() + m[1:] if m else ""


def _yer_bul(metin):
    k = _kucuk(metin)
    ilceler = [y for y in YERLER if y != "antalya" and re.search(rf"\b{y}(?!\w)", k)]
    return ilceler[0] if ilceler else "antalya"


def giris_cumlesi(aday, baslik):
    """Videonun ilk cümlesi: en fazla GIRIS_EN_UZUN karakterlik, merak uyandıran kısa kanca."""
    for metin in (aday, baslik):
        m = _temizle(metin)
        if len(m.split()) < 3 or len(m) > GIRIS_EN_UZUN:
            continue
        son = "?" if (metin or "").strip().endswith("?") else "!"
        if not any(re.search(rf"\b{y}", _kucuk(m)) for y in YERLER):
            uzun = "Antalya'da " + _kucuk(m[0]) + m[1:]
            m = uzun if len(uzun) <= GIRIS_EN_UZUN else m
        return m + son
    b = (baslik or "").strip()
    if len(b.split()) < 3 and len(b) <= GIRIS_EN_UZUN:
        return (b or "Antalya'da bugün").rstrip(".!?") + "!"
    yer = _YER_EKI[_yer_bul(b)]
    for desen, soz in _KISA_KANCA:
        if re.search(desen, _kucuk(b)):
            return f"{yer} {soz}"
    return f"{yer} bunu duydun mu?"
