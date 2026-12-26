"""Yayın öncesi ortak kapılar: yayıncı kaynağı ve başlık kalite kapısı.

haber.py kendi kontrolünü korur; bu modül turkiye.py, reels.py, magazin.py ve haftalik.py tarafından
kullanılır. Kaynak doğrulanamıyorsa çağıran taraf kaydı incelemeye alır (yayınlamaz)."""
import kaynak_guven
import kanca

GOOGLE_YONLENDIRME = "news.google.com"


def yayinci_kapisi(adres):
    """(gecerli, neden). Adres kaynaklar.json'daki bir yayıncı ya da resmi kuruma aitse geçerli.
    Google Haberler yönlendirme adresi gerçek yayıncı sayılmaz. Listede olmayan ya da okunamayan
    adres geçmez; çağıran taraf bunu incelemeye alır."""
    host = kaynak_guven.alan_adi(adres)
    if host and (host == GOOGLE_YONLENDIRME or host.endswith("." + GOOGLE_YONLENDIRME)):
        return False, "Google Haberler yönlendirmesi, gerçek yayıncı çözülemedi"
    durum, kategori = kaynak_guven.degerlendir(adres)
    if durum == "guvenilir":
        return True, kategori
    return False, f"kaynak {durum}: {adres or 'adres çözülemedi'}"


def baslik_sec(icerik, yeniden_uret, metin, maxlen):
    """(icerik, secim). Mevcut puanlamayla kabul edilebilir en iyi başlığı seçer. Hiçbiri geçmezse
    yazımı bir kez yeniden üretir ve kapıyı son başlık üzerinde tekrar çalıştırır. Hâlâ yoksa secim None.
    Başlık kalite kapısının kendisi kanca.en_iyi_gecerli'dedir; burada yalnızca akış bağlanır."""
    secim = kanca.en_iyi_gecerli(icerik.get("basliklar"), icerik.get("baslik", ""),
                                 maxlen=maxlen, kaynak_metin=metin)
    if secim is None:
        yeni = yeniden_uret()
        if yeni and yeni.get("uygun"):
            icerik = yeni
            secim = kanca.en_iyi_gecerli(icerik.get("basliklar"), icerik.get("baslik", ""),
                                         maxlen=maxlen, kaynak_metin=metin)
    return icerik, secim
