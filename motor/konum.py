"""Antalya ilçe listesi ve ilçe doğrulaması. LLM'in verdiği ilçe, haber metninde ya da başlıkta
geçmiyorsa iddia edilmez: kayıt incelemeye düşer. Mahalle adından ilçe tahmin edilmez."""
import re

ILCELER = ["Akseki", "Aksu", "Alanya", "Demre", "Döşemealtı", "Elmalı", "Finike", "Gazipaşa",
           "Gündoğmuş", "İbradı", "Kaş", "Kemer", "Kepez", "Konyaaltı", "Korkuteli", "Kumluca",
           "Manavgat", "Muratpaşa", "Serik"]


def _kucuk(s):
    return (s or "").replace("I", "ı").replace("İ", "i").lower()


def _desen(ilce):
    # Kelime sınırı: 'Kemer' 'Kemer'de', 'KEMER'DE' eşleşir; 'Kemerburgaz' eşleşmez
    return rf"(?<![\wğüşıöçĞÜŞİÖÇ]){re.escape(_kucuk(ilce))}(?![\wğüşıöçĞÜŞİÖÇ])"


def kanonik(ilce):
    """Verilen adın Antalya ilçe listesindeki yazımı; ilçe değilse None."""
    aday = _kucuk(str(ilce or "").strip())
    return next((i for i in ILCELER if _kucuk(i) == aday), None) if aday else None


def ilce_dogrula(ilce, metin):
    """(gecerli, neden). Boş ilçe: iddia yok, geçerli. Dolu ilçe: Antalya ilçesi olmalı ve metinde geçmeli."""
    if not ilce or not str(ilce).strip():
        return True, "ilçe belirtilmedi"
    ad = kanonik(ilce)
    if ad is None:
        return False, f"Antalya ilçesi değil: {ilce}"
    if re.search(_desen(ad), _kucuk(metin)):
        return True, f"{ad} metinde geçiyor"
    return False, f"{ad} kaynak metinde/başlıkta geçmiyor"
