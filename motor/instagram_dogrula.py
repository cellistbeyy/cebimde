"""Instagram yayın doğrulaması.

Kural: Make'e gönderilmiş olmak yayınlanmış olmak DEĞİLDİR. Bir kayıt yalnızca Instagram'dan
medya kimliğiyle doğrulandığında "published" olur. Doğrulanamıyorsa "pending" kalır ve tekrar
engellemeye devam eder (çift paylaşımı önler).

Durumlar (gecmis.py):
  pending   -> gönderildi / belirsiz; doğrulanmadı
  published -> Instagram medya kimliği Graph API'de bulundu
  failed    -> Make/gönderim kesin olarak reddetti (gecmis.durum_guncelle ile yazılır, burada değil)

Kimlik bilgisi: INSTAGRAM_TOKEN ortam değişkeni (GitHub Secrets). Yoksa doğrulama yapılmaz,
kayıt pending kalır. Token değeri hiçbir yere yazılmaz.
"""
import os
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gecmis  # noqa: E402

GRAPH = os.environ.get("INSTAGRAM_GRAPH", "https://graph.facebook.com/v21.0")


def dogrula(medya_id, token=None, oturum=None):
    """(sonuc, aciklama): sonuc True = doğrulandı, False = bulunamadı, None = karar verilemedi."""
    token = token or os.environ.get("INSTAGRAM_TOKEN")
    if not token:
        return None, "INSTAGRAM_TOKEN tanımlı değil"
    if not medya_id:
        return None, "medya kimliği yok"
    istemci = oturum or requests
    try:
        r = istemci.get(f"{GRAPH}/{medya_id}", params={"fields": "id,permalink", "access_token": token}, timeout=20)
    except requests.RequestException as e:
        return None, f"ağ hatası: {type(e).__name__}"
    if r.status_code == 200:
        try:
            veri = r.json()
        except ValueError:
            return None, "geçersiz yanıt"
        if str(veri.get("id")) == str(medya_id):
            return True, veri.get("permalink", "")
        return None, "kimlik eşleşmedi"
    # Yalnızca "nesne yok" (code 100 / subcode 33) ya da 404 kesin "bulunamadı" sayılır.
    # Token, izin, oran sınırı ve sunucu hataları karar değildir: None (pending kalır).
    if r.status_code == 404:
        return False, "HTTP 404: medya bulunamadı"
    try:
        hata = (r.json() or {}).get("error", {})
    except ValueError:
        hata = {}
    if hata.get("code") == 100 and hata.get("error_subcode") == 33:
        return False, "medya bulunamadı (nesne yok)"
    return None, f"HTTP {r.status_code}: karar verilemedi ({hata.get('code', '?')})"


def kaydi_dogrula(kimlik, token=None, oturum=None):
    """Bir gecmis kaydını doğrular; yalnızca kesin doğrulamada published yapar."""
    kayit = gecmis._oku(gecmis.KAYIT_KLASOR / f"{kimlik}.json")
    if not kayit:
        return None, "kayıt yok"
    if not kayit.get("instagram_id"):
        return None, "medya kimliği yok; pending kalıyor"
    sonuc, aciklama = dogrula(kayit["instagram_id"], token=token, oturum=oturum)
    if sonuc is True:
        gecmis.durum_guncelle(kimlik, "published", not_=f"doğrulandı: {aciklama}"[:300])
        return True, aciklama
    return sonuc, aciklama


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Kullanım: python motor/instagram_dogrula.py <kayit-id>")
    sonuc, aciklama = kaydi_dogrula(sys.argv[1])
    print({True: "doğrulandı", False: "doğrulanamadı", None: "karar verilemedi"}[sonuc], "-", aciklama)
