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


# ---- Görev 5: başlık kalite kapısı -------------------------------------------------
# puan() sıralar; sorun() ise başlığı tümden reddeder. Puan değiştirilmedi.
MAX_BASLIK = 80
ABARTMA = ["felaket", "dehşet", "skandal", "kıyamet", "korkunç", "rezalet", "vahim", "şoke", "tüyler ürpert"]
BAGLAC_SONU = {"ve", "ile", "ama", "ki", "için", "ancak", "veya", "fakat", "ise", "ya", "da", "ne", "bir"}
YANLIS_YAZIM = {"yada": "ya da", "birşey": "bir şey", "bişey": "bir şey", "herşey": "her şey",
                "hersey": "her şey", "bi": "bir", "herkez": "herkes"}
ASCII_TURKCE = {"yagmur": "yağmur", "sicak": "sıcak", "cocuk": "çocuk", "guzel": "güzel", "yangin": "yangın",
                "gunes": "güneş", "saglik": "sağlık", "egitim": "eğitim", "ogrenci": "öğrenci", "ozel": "özel",
                "guncel": "güncel", "sehir": "şehir", "kazasi": "kazası", "kapali": "kapalı", "gunluk": "günlük",
                "uyari": "uyarı", "sarsinti": "sarsıntı"}
DURAK_KELIMELER = {"ve", "ile", "bir", "için", "olan", "olarak", "ama", "ancak", "çok", "daha", "bugün", "yeni",
                   "şöyle", "gibi", "kadar", "sonra", "önce", "hem", "veya", "fakat", "ise"}


def _kucuk_tr(s):
    return s.replace("I", "ı").replace("İ", "i").lower()


def sorun(baslik, maxlen=MAX_BASLIK, kaynak_metin=None):
    """Başlığın reddedilme nedeni (str) ya da None (kabul). Sıra: uzunluk, kesik, abartı, yazım,
    Türkçe karakter, tekrar, kaynakta olmayan rakam, öznesiz."""
    b = (baslik or "").strip()
    if not b:
        return "boş başlık"
    if len(b) > maxlen:
        return f"çok uzun ({len(b)} > {maxlen}), kesilmeden reddedildi"
    k = _kucuk_tr(b)
    son = k.rstrip(" .!?\"'’")
    if b.endswith(("…", "...", ":", "-", "–")) or re.search(r"\.\.\.$", b):
        return "kesik başlık (sonu yarım)"
    son_kelime = re.split(r"\s+", son)[-1] if son else ""
    if son_kelime in BAGLAC_SONU:
        return f"kesik başlık (bağlaçla bitiyor: {son_kelime})"
    for w in TIK_TUZAGI + ABARTMA:
        if w in k:
            return f"abartılı / tık tuzağı: {w}"
    if re.search(r"  |\s[,.!?:;](?!\d)", b):
        return "boşluk/noktalama hatası"
    if re.search(r"[!?]{2,}|\.{2,}", b.replace("...", "")):
        return "tekrarlı noktalama"
    if re.search(r",(?=[A-Za-zÇĞİÖŞÜçğıöşü])", b):
        return "virgülden sonra boşluk yok"
    kelimeler = re.findall(r"[a-zçğıöşüâîû]+", k)
    for w in kelimeler:
        if w in YANLIS_YAZIM:
            return f"yazım: '{w}' -> '{YANLIS_YAZIM[w]}'"
        if w in ASCII_TURKCE:
            return f"Türkçe karakter eksik: '{w}' -> '{ASCII_TURKCE[w]}'"
    sayilmis = {}
    for w in kelimeler:
        if len(w) >= 4 and w not in DURAK_KELIMELER:
            sayilmis[w] = sayilmis.get(w, 0) + 1
    tekrar = [w for w, n in sayilmis.items() if n >= 2]
    if tekrar:
        return f"tekrar eden kelime: {tekrar[0]}"
    if kaynak_metin is not None:
        kaynak = kaynak_metin.replace(".", ",") + " " + kaynak_metin
        for sayi in re.findall(r"\d+(?:[.,]\d+)?", b):
            if sayi not in kaynak and sayi.replace(",", ".") not in kaynak and sayi.replace(".", ",") not in kaynak:
                return f"rakam kaynakta yok: {sayi}"
    if not anlamli(b):
        return "öznesiz / eksik başlık"
    return None


def gecerli_mi(baslik, maxlen=MAX_BASLIK, kaynak_metin=None):
    return sorun(baslik, maxlen, kaynak_metin) is None


def en_iyi_gecerli(adaylar, yedek="", maxlen=MAX_BASLIK, kaynak_metin=None):
    """Kabul edilebilir adaylar arasından mevcut puanlamayla en iyisi. Hiçbiri geçmezse None."""
    metinler = [a.get("metin", "") if isinstance(a, dict) else str(a) for a in (adaylar or [])]
    metinler = [m.strip() for m in metinler if m and m.strip()]
    if yedek and yedek.strip():
        metinler.append(yedek.strip())
    gecerliler = [m for m in metinler if gecerli_mi(m, maxlen, kaynak_metin)]
    return max(gecerliler, key=puan) if gecerliler else None
