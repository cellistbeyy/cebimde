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
import threading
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
DURUMLAR = ("reserved", "pending", "published", "failed", "inceleme")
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
    if durum == "failed":   # kesin başarısızlıkta kalp atışı durur, ref silinir (lease beklemeye gerek yok)
        kalp_durdur(kimlik)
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


KALP_ARALIK_SN = 300          # kalp atışı aralığı (lease 25 dk olduğu için bol pay)
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"   # git'in boş ağacı
_sahip = set()                # bu süreçte kalbi atılan rezervasyonlar (yalnızca sahip yenileyebilir)
_kalp_sha = {}                # deneme -> son kalp commit'i
_kalp_hata = []               # kalp thread'lerinde oluşan hatalar
_kalp_thr = {}                # deneme -> (Event, Thread)


def _kalp_son_zamani(deneme, kok=None):
    """Uzak depodaki son kalp atışının zamanı (ref'in commit tarihi). Yoksa None."""
    import gityaz
    kok = kok or KOK
    if not gityaz.fetch_kalp_refleri(kok):
        return None
    r = gityaz._git(kok, "log", "-1", "--format=%ct", f"refs/cebimde/kalp/{deneme}")
    if r.returncode != 0 or not r.stdout.strip():
        return None
    return datetime.fromtimestamp(int(r.stdout.strip()), tz=timezone.utc)


def _taze_rezerve(k):
    """Kiralama (lease): son kalp atışı (yoksa oluşturma zamanı) RESERVE_DAKIKA içindeyse canlı."""
    olusturma = _zaman(k.get("zaman") or "")
    kalp = _kalp_son_zamani(k["id"]) if k.get("id") else None
    son = max([t for t in (olusturma, kalp) if t] or [None], key=lambda t: t or datetime.min.replace(tzinfo=timezone.utc))
    return son is not None and son >= _simdi() - timedelta(minutes=RESERVE_DAKIKA)


def _kalp_yaz(deneme, kok):
    """Tek kalp atışı: boş ağaçlı commit, önceki kalbe bağlı; yalnızca kendi ref'ine fast-forward."""
    import gityaz
    if deneme not in _sahip:
        raise PermissionError("bu süreç bu rezervasyonun sahibi değil")
    args = ["-c", "user.name=cebimde-bot", "-c", "user.email=bot@cebimde.local", "commit-tree", EMPTY_TREE]
    if _kalp_sha.get(deneme):
        args += ["-p", _kalp_sha[deneme]]
    args += ["-m", f"kalp {deneme} {_simdi().isoformat(timespec='seconds')}"]
    r = gityaz._git(kok, *args)
    if r.returncode != 0:
        raise RuntimeError("kalp commit'i oluşturulamadı")
    sha = r.stdout.strip()
    gityaz.push_ref(sha, f"refs/cebimde/kalp/{deneme}", kok=kok)
    _kalp_sha[deneme] = sha


def kalp_baslat(deneme, kok=None):
    """İlk kalbi hemen atar (hata fırlatır), sonra arka planda düzenli atar."""
    kok = kok or KOK
    _sahip.add(deneme)
    try:
        _kalp_yaz(deneme, kok)
    except Exception:
        _sahip.discard(deneme)
        raise
    dur = threading.Event()

    def dongu():
        while not dur.wait(KALP_ARALIK_SN):
            try:
                _kalp_yaz(deneme, kok)
            except Exception as e:
                _kalp_hata.append(f"{deneme}: {type(e).__name__}")
                return

    t = threading.Thread(target=dongu, daemon=True)
    _kalp_thr[deneme] = (dur, t)
    t.start()


def kalp_devral(deneme, kok=None):
    """Kalp zincirini başka bir süreçten (ör. haber adımı) devralır: uzak ref'in son commit'ini
    ebeveyn alır ve kalp atışını Make sonuçlanana kadar sürdürür. Ref yoksa hata verir (yayın yapılmaz)."""
    import gityaz
    kok = kok or KOK
    if not gityaz.fetch_kalp_refleri(kok):
        raise RuntimeError("kalp ref'leri alınamadı")
    r = gityaz._git(kok, "rev-parse", "--verify", "-q", f"refs/cebimde/kalp/{deneme}")
    if r.returncode != 0 or not r.stdout.strip():
        raise RuntimeError("kalp ref'i yok, devralınamaz")
    _kalp_sha[deneme] = r.stdout.strip()
    kalp_baslat(deneme, kok=kok)


def kalp_kontrol():
    """Yayın öncesi checkpoint: kalp atışı hatası varsa yayın durdurulur (güvenli taraf)."""
    if _kalp_hata:
        sys.exit("Kalp atışı başarısız (" + "; ".join(_kalp_hata) + "); rezervasyon garanti değil, yayın durduruldu.")


def kalp_durdur(deneme, kok=None):
    """Kalp atışını durdurur ve YALNIZCA bu süreçte sahip olunan ref'i siler (best-effort)."""
    import gityaz
    if deneme not in _sahip:
        return
    kok = kok or KOK
    dur, t = _kalp_thr.pop(deneme, (None, None))
    if dur:
        dur.set()
    _sahip.discard(deneme)
    _kalp_sha.pop(deneme, None)
    gityaz._git(kok, "push", "-q", "origin", f":refs/cebimde/kalp/{deneme}")


BAYAT_REF_DAKIKA = 60   # kalp 5 dakikada bir atılır; 60 dk'dan eski ref sahibi ölmüş demektir


def kalp_temizle(kok=None):
    """Sahibi ölmüş (son kalp 60 dk'dan eski) kalp ref'lerini siler. Canlı ref'lere dokunmaz."""
    import gityaz
    kok = kok or KOK
    r = gityaz._git(kok, "ls-remote", "origin", "refs/cebimde/kalp/*")
    if r.returncode != 0:
        return []
    silinen = []
    sinir = _simdi() - timedelta(minutes=BAYAT_REF_DAKIKA)
    for satir in r.stdout.splitlines():
        parcalar = satir.split()
        if len(parcalar) != 2:
            continue
        sha, ref = parcalar
        zaman_r = gityaz._git(kok, "log", "-1", "--format=%ct", sha)
        if zaman_r.returncode != 0 or not zaman_r.stdout.strip():
            continue
        son = datetime.fromtimestamp(int(zaman_r.stdout.strip()), tz=timezone.utc)
        if son < sinir and ref.startswith("refs/cebimde/kalp/"):
            gityaz._git(kok, "push", "-q", "origin", f":{ref}")
            silinen.append(ref)
    return silinen


def _engel_mi(k):
    d = k.get("durum")
    return d in ENGELLEYEN or (d == "reserved" and _taze_rezerve(k))


def _eslesme(basliklar, k, link):
    """'ayni' (kesin: engeller), 'inceleme' (düşük güven: engellemez, not düşer), 'farkli'."""
    eski = [b for b in (k.get("baslik"), k.get("orijinal")) if b]
    seviyeler = [olay.guven(y, e, link, k.get("link")) for y in basliklar if y and olay.kokler(y) for e in eski]
    if "ayni" in seviyeler:
        return "ayni"
    if "inceleme" in seviyeler:
        return "inceleme"
    return "farkli"


def _ayni_olay_mi(basliklar, k, link):
    return _eslesme(basliklar, k, link) == "ayni"


def incelemeye_al(bicim, baslik, kaynak="", link="", neden="", kok=None):
    """Yayınlanmayacak, insan incelemesi bekleyen kayıt (ENGELLEYEN'de değil: diğer haberleri engellemez)."""
    import gityaz
    kok = kok or KOK
    olay_kimligi = kimlik_uret(bicim, baslik)
    deneme = f"{olay_kimligi}-{uuid.uuid4().hex[:12]}"
    yol = KAYIT_KLASOR / f"{deneme}.json"
    simdi = _simdi().isoformat(timespec="seconds")
    kayit = {"id": deneme, "olay": olay_kimligi, "format": bicim, "zaman": simdi, "son_kalp": simdi,
             "baslik": baslik, "orijinal": "", "kaynak": kaynak, "link": link or "",
             "durum": "inceleme", "instagram_id": None, "not": f"yayın durduruldu, {neden}"}
    _yaz(yol, kayit)
    try:
        gityaz.push_et([yol], f"cebimde-bot: incelemeye alındı {deneme}", kok=kok)
    except RuntimeError as e:
        print(f"inceleme kaydı gönderilemedi (yayın yine yapılmaz): {e}", file=sys.stderr)
    return kayit


def rezerve(bicim, baslik, kaynak="", link="", ek_basliklar=(), basliklar=None, kok=None):
    """Yayın öncesi rezervasyon. Her deneme KENDİ benzersiz dosyasında (kimlik-deneme) yazılır ve
    uzak depoya gönderilir. Aynı olayı uzak geçmişte daha önce rezerve eden canlı bir kayıt varsa
    bu deneme failed olur ve None döner. Kazanan: uzak depoda ilk eklenen canlı deneme.
    Eski failed denemeler sıralamayı etkilemez (durum filtresi + ayrı dosya)."""
    import gityaz
    kok = kok or KOK
    try:
        kalp_temizle(kok)   # ölmüş sahiplerin bıraktığı ref'ler birikmesin
    except Exception:
        pass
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
        print(f"rezerve NONE (push): {e}", file=sys.stderr)
        yol.unlink(missing_ok=True)
        print("Rezervasyon gönderilemedi, yayın yapılmayacak:", e)
        return None
    sira = gityaz.sira_haritasi(kok=kok)
    benim = sira.get(yol.name)
    if benim is None:
        print("Rezervasyon uzak depoda doğrulanamadı, yayın yapılmayacak")
        return None
    basliklar = basliklar or [baslik]
    incelemeler = []
    for k in _kayitlar():
        if k.get("id") == deneme or not _engel_mi(k):
            continue
        seviye = _eslesme(basliklar, k, link)
        if seviye == "inceleme":
            incelemeler.append(k.get("id") or "eski")   # otomatik engelleme yok; kayda not düşülür
            continue
        if seviye != "ayni":
            continue
        if k.get("id") is None:          # eski haber.json / turkiye.json kaydı: her zaman öncedir
            onceki = True
        else:
            onceki = sira.get(f"{k['id']}.json", benim + 1) < benim
        if onceki:
            print(f"rezerve NONE (çakışma): {k.get('id') or 'eski'}", file=sys.stderr)
            durum_guncelle(deneme, "failed", not_=f"çakışma: önce rezerve edilen canlı kayıt var ({k.get('id') or 'eski'})")
            gityaz.push_et([yol], f"cebimde-bot: çakışma {deneme}", kok=kok)
            return None
    if incelemeler:
        # Düşük güvenli eşleşme: otomatik yayın yok. Kayıt "inceleme" olur; ENGELLEYEN'de olmadığı
        # için diğer olayları engellemez, ama bu deneme yayınlanmaz.
        not_ = "yayın durduruldu, eşleşme incelemesi gerekli: " + ", ".join(incelemeler)[:200]
        durum_guncelle(deneme, "inceleme", not_=not_)
        print(f"rezerve INCELEME: {deneme} ({not_})", file=sys.stderr)
        try:
            gityaz.push_et([yol], f"cebimde-bot: incelemeye alındı {deneme}", kok=kok)
        except RuntimeError as e:
            print(f"inceleme kaydı gönderilemedi (yayın yine yapılmaz): {e}", file=sys.stderr)
        return None
    try:
        kalp_baslat(deneme, kok=kok)
    except Exception as e:
        print(f"rezerve NONE (kalp): {type(e).__name__}: {e}", file=sys.stderr)
        durum_guncelle(deneme, "failed", not_=f"kalp atışı başlatılamadı: {type(e).__name__}")
        print("Kalp atışı başlatılamadı, yayın yapılmayacak:", e)
        return None
    return kayit


def yazdir_engel(kayit, baslik):
    print(f"Tekrar engellendi: '{baslik}' ~ {kayit.get('format')} [{kayit.get('durum')}] "
          f"{(kayit.get('zaman') or '')[:16]} '{(kayit.get('baslik') or '')[:60]}'")
