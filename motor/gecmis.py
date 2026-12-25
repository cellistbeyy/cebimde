"""Ortak yayın geçmişi: haber, Türkiye son dakika ve Reels aynı olayı ikinci kez yayınlamasın diye.

Tasarım:
  - Her gönderi için AYRI bir kayıt dosyası: durum/kayitlar/<id>.json. Paylaşılan tek bir JSON
    dosyası yok; iki bot aynı anda yazsa bile farklı dosyalar oluşur, birbirinin kaydını ezmez
    ve git rebase çakışması çıkmaz.
  - Durumlar:
      pending   : üretildi / Make'e gönderildi, Instagram'da doğrulanmadı. Tekrar engeller.
      published : Instagram medya kimliği ile doğrulandı. Tekrar engeller.
      failed    : gönderim kesin olarak reddedildi. Tekrar engellemez (yeniden denenebilir).
    Belirsiz sonuçlar (zaman aşımı gibi) "pending" kalır; böylece çift paylaşım önlenir.
  - Eşleştirme: olay.ayni_olay (tür, ilçe, sayı, tarih, kaynak bağlantısı, kök örtüşmesi).
  - Pencere: varsayılan 72 saat. Eski haber.json / turkiye.json kayıtları da okunur.
"""
import hashlib
import json
import uuid
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import olay  # noqa: E402

KOK = Path(__file__).resolve().parent.parent
DURUM = KOK / "durum"
KAYIT_KLASOR = DURUM / "kayitlar"
PENCERE_SAAT = 72
DURUMLAR = ("reserved", "pending", "published", "failed")
RESERVE_DAKIKA = 25   # rezerve edilip gönderilmeyen kayıt bu süre sonra etkisizleşir
ENGELLEYEN = ("pending", "published", "legacy")


def _simdi():
    return datetime.now(timezone.utc)


def _zaman(metin):
    try:
        t = datetime.fromisoformat(metin)
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def kimlik_uret(bicim, baslik):
    temiz = re.sub(r"\s+", " ", olay.normalize(baslik)).strip()
    return hashlib.sha1(f"{bicim}|{temiz}".encode("utf-8")).hexdigest()[:16]


def _oku(yol):
    try:
        return json.loads(yol.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _yaz(yol, veri):
    yol.parent.mkdir(parents=True, exist_ok=True)
    tmp = yol.with_suffix(".tmp")
    tmp.write_text(json.dumps(veri, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(yol)


def kaydet(bicim, baslik, kaynak="", link="", ek_basliklar=(), durum="pending"):
    """Gönderiyi kaydeder. Aynı kimlik zaten varsa (failed dışında) mevcut kaydı döndürür: idempotent."""
    kimlik = kimlik_uret(bicim, baslik)
    yol = KAYIT_KLASOR / f"{kimlik}.json"
    mevcut = _oku(yol)
    if mevcut and mevcut.get("durum") != "failed":
        return mevcut
    kayit = {"id": kimlik, "format": bicim, "zaman": _simdi().isoformat(timespec="seconds"),
             "baslik": baslik, "orijinal": " | ".join(ek_basliklar)[:300], "kaynak": kaynak,
             "link": link or "", "durum": durum, "instagram_id": None, "not": ""}
    _yaz(yol, kayit)
    return kayit


def durum_guncelle(kimlik, durum, not_="", instagram_id=None):
    if durum not in DURUMLAR:
        raise ValueError(f"Geçersiz durum: {durum}")
    yol = KAYIT_KLASOR / f"{kimlik}.json"
    kayit = _oku(yol)
    if kayit is None:
        raise FileNotFoundError(f"Kayıt yok: {kimlik}")
    kayit["durum"] = durum
    kayit["not"] = not_[:300]
    kayit["guncelleme"] = _simdi().isoformat(timespec="seconds")
    if instagram_id:
        kayit["instagram_id"] = instagram_id
    _yaz(yol, kayit)
    return kayit


def _kayitlar():
    kayitlar = []
    if KAYIT_KLASOR.exists():
        for yol in KAYIT_KLASOR.glob("*.json"):
            k = _oku(yol)
            if k:
                kayitlar.append(k)
    for ad, bicim in (("haber.json", "haber"), ("turkiye.json", "turkiye")):
        eski = _oku(DURUM / ad) or {}
        for p in eski.get("paylasilan", []):
            kayitlar.append({"id": None, "format": bicim, "zaman": p.get("zaman"), "baslik": p.get("baslik", ""),
                             "orijinal": p.get("orijinal", ""), "kaynak": p.get("kaynak", ""), "link": "",
                             "durum": "legacy"})
    return kayitlar


def tekrar_bul(*basliklar, link=None, saat=PENCERE_SAAT, haric_id=None):
    """Verilen başlıklardan biri son `saat` içinde engelleyici bir kayda benziyorsa o kaydı döndürür."""
    sinir = _simdi() - timedelta(hours=saat)
    adaylar = [b for b in basliklar if b and olay.kokler(b)]
    if not adaylar:
        return None
    for kayit in _kayitlar():
        if kayit.get("id") and kayit.get("id") == haric_id:
            continue
        if not _engel_mi(kayit):
            continue
        zaman = _zaman(kayit.get("zaman") or "")
        if zaman is None or zaman < sinir:
            continue
        eski = [b for b in (kayit.get("baslik"), kayit.get("orijinal")) if b]
        for yeni in adaylar:
            for e in eski:
                if olay.ayni_olay(yeni, e, link, kayit.get("link")):
                    return kayit
    return None


def _taze_rezerve(k):
    """Kiralama (lease): son kalp atışı (yoksa oluşturma zamanı) RESERVE_DAKIKA içindeyse canlı sayılır."""
    z = _zaman(k.get("son_kalp") or k.get("zaman") or "")
    return z is not None and z >= _simdi() - timedelta(minutes=RESERVE_DAKIKA)


def _engel_mi(k):
    d = k.get("durum")
    return d in ENGELLEYEN or (d == "reserved" and _taze_rezerve(k))


def _ayni_olay_mi(basliklar, k, link):
    eski = [b for b in (k.get("baslik"), k.get("orijinal")) if b]
    return any(olay.ayni_olay(y, e, link, k.get("link")) for y in basliklar if y and olay.kokler(y) for e in eski)


def rezerve(bicim, baslik, kaynak="", link="", ek_basliklar=(), basliklar=None, kok=None):
    """Yayın öncesi rezervasyon. Her deneme KENDİ benzersiz dosyasında (kimlik-deneme) yazılır ve
    uzak depoya gönderilir. Aynı olayı uzak geçmişte daha önce rezerve eden canlı bir kayıt varsa
    bu deneme failed olur ve None döner. Kazanan: uzak depoda ilk eklenen canlı deneme.
    Eski failed denemeler sıralamayı etkilemez (durum filtresi + ayrı dosya)."""
    import gityaz
    kok = kok or KOK
    olay_kimligi = kimlik_uret(bicim, baslik)
    deneme = f"{olay_kimligi}-{uuid.uuid4().hex[:12]}"
    yol = KAYIT_KLASOR / f"{deneme}.json"
    simdi = _simdi().isoformat(timespec="seconds")
    kayit = {"id": deneme, "olay": olay_kimligi, "format": bicim, "zaman": simdi, "son_kalp": simdi,
             "baslik": baslik, "orijinal": " | ".join(ek_basliklar)[:300], "kaynak": kaynak,
             "link": link or "", "durum": "reserved", "instagram_id": None, "not": ""}
    _yaz(yol, kayit)
    try:
        gityaz.push_et([yol], f"cebimde-bot: rezerve {olay_kimligi}", kok=kok)
    except RuntimeError as e:
        yol.unlink(missing_ok=True)
        print("Rezervasyon gönderilemedi, yayın yapılmayacak:", e)
        return None
    sira = gityaz.sira_haritasi(kok=kok)
    benim = sira.get(yol.name)
    if benim is None:
        print("Rezervasyon uzak depoda doğrulanamadı, yayın yapılmayacak")
        return None
    basliklar = basliklar or [baslik]
    for k in _kayitlar():
        if k.get("id") == deneme or not _engel_mi(k) or not _ayni_olay_mi(basliklar, k, link):
            continue
        if k.get("id") is None:          # eski haber.json / turkiye.json kaydı: her zaman öncedir
            onceki = True
        else:
            onceki = sira.get(f"{k['id']}.json", benim + 1) < benim
        if onceki:
            durum_guncelle(deneme, "failed", not_=f"çakışma: önce rezerve edilen canlı kayıt var ({k.get('id') or 'eski'})")
            gityaz.push_et([yol], f"cebimde-bot: çakışma {deneme}", kok=kok)
            return None
    return kayit


def kalp_at(deneme_id, kok=None):
    """Uzun işlem sürerken rezervasyonu canlı tutar. Yalnızca 'reserved' kaydın son_kalp alanını günceller."""
    import gityaz
    kok = kok or KOK
    yol = KAYIT_KLASOR / f"{deneme_id}.json"
    kayit = _oku(yol)
    if not kayit or kayit.get("durum") != "reserved":
        return False
    kayit["son_kalp"] = _simdi().isoformat(timespec="seconds")
    _yaz(yol, kayit)
    gityaz.push_et([yol], f"cebimde-bot: kalp {deneme_id}", kok=kok)
    return True


def yazdir_engel(kayit, baslik):
    print(f"Tekrar engellendi: '{baslik}' ~ {kayit.get('format')} [{kayit.get('durum')}] "
          f"{(kayit.get('zaman') or '')[:16]} '{(kayit.get('baslik') or '')[:60]}'")
