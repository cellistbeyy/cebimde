"""Git'e güvenli yazma: commit, pull --rebase, push; her denemede doğrular.

Eski döngüler (`git pull --rebase -q && git push -q && break`) beş denemeden sonra
hata vermeden çıkıyordu; böylece başarısız bir push "kaydedildi" sayılıyordu.
Bu modül başarısızlıkta RuntimeError fırlatır ve git'in hata çıktısını yazar.

Kullanım:
  python motor/gityaz.py push                  # yalnızca pull --rebase + push + doğrulama
  python motor/gityaz.py ekle "mesaj" yol...   # belirtilen yolları ekle, commit et, gönder
"""
import random
import subprocess
import sys
import time
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent


def _git(kok, *args):
    r = subprocess.run(["git", *args], cwd=kok, capture_output=True, text=True)
    if r.returncode != 0 and r.stderr.strip():
        print(f"[git {args[0]}] {r.stderr.strip()[:400]}", file=sys.stderr)
    return r


def cakisma_mi(stderr):
    """Rebase/merge içerik çakışması mı? (Ağ hatası veya push yarışı değildir.)"""
    s = (stderr or "").lower()
    return any(k in s for k in ("conflict", "could not apply", "needs merge", "unmerged"))


def _dal(kok):
    return _git(kok, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()


def push_et(yollar=(), mesaj="cebimde-bot: güncelleme", deneme=12, kok=None):
    """Verilen yolları commit'leyip uzak dala gönderir. Gönderim doğrulanmadan başarı sayılmaz.
    kok: depo dizini (verilmezse modüldeki KOK; çağrı anında okunur, testlerde yamanabilir)."""
    kok = kok or KOK
    if yollar:
        _git(kok, "add", "--", *yollar)
    # Kimlik yoksa commit "Author identity unknown" ile düşer; bot kimliğini varsayılan yap
    if _git(kok, "config", "user.name").returncode != 0:
        _git(kok, "config", "user.name", "cebimde-bot")
    if _git(kok, "config", "user.email").returncode != 0:
        _git(kok, "config", "user.email", "cebimde-bot@users.noreply.github.com")
    if _git(kok, "diff", "--cached", "--quiet").returncode != 0:
        if _git(kok, "commit", "-m", mesaj).returncode != 0:
            raise RuntimeError("commit başarısız")
    dal = _dal(kok)
    for i in range(1, deneme + 1):
        pull = _git(kok, "pull", "--rebase", "--autostash", "-q", "origin", dal)
        if pull.returncode != 0:
            _git(kok, "rebase", "--abort")
            if cakisma_mi(pull.stderr):
                # İçerik çakışması: otomatik çözüm yok, yeniden denemek de işe yaramaz
                raise RuntimeError("Rebase çakışması; otomatik çözülmedi, elle incelenmeli.")
        elif _git(kok, "push", "-q", "origin", f"HEAD:{dal}").returncode == 0:
            _git(kok, "fetch", "-q", "origin", dal)
            # Commit'imiz uzak dalın içinde mi? Değilse push sayılmaz.
            if _git(kok, "merge-base", "--is-ancestor", "HEAD", f"origin/{dal}").returncode == 0:
                return True
        print(f"Push denemesi {i}/{deneme} başarısız (ağ veya yarış), yeniden denenecek.", file=sys.stderr)
        # Eşzamanlı yazıcılar aynı anda yeniden denemesin diye rastgele gecikme (jitter)
        time.sleep(random.uniform(1, 3) * min(i, 6))
    raise RuntimeError(f"Git push {deneme} denemede doğrulanamadı (dal: {dal}).")


if __name__ == "__main__":
    try:
        if len(sys.argv) >= 2 and sys.argv[1] == "ekle":
            push_et(sys.argv[3:], sys.argv[2])
        else:
            push_et()
        print("Git: gönderim doğrulandı.")
    except RuntimeError as e:
        sys.exit(f"Git yazma hatası: {e}")


def sira_haritasi(kok=None, dal=None):
    """Uzak depoda durum/kayitlar dosyalarının ilk eklendiği commit sırası: {dosya_adi: sira}.
    Tüm botlar aynı uzak geçmişi okuduğu için aynı sıralamayı görür."""
    kok = kok or KOK
    dal = dal or _dal(kok)
    _git(kok, "fetch", "-q", "origin", dal)
    cikti = _git(kok, "log", "FETCH_HEAD", "--diff-filter=A", "--name-only", "--reverse",
                 "--format=", "--", "durum/kayitlar").stdout
    harita = {}
    for satir in cikti.splitlines():
        ad = Path(satir.strip()).name
        if ad.endswith(".json") and ad not in harita:
            harita[ad] = len(harita)
    return harita


def push_ref(kaynak, hedef, kok=None, deneme=6):
    """Bir commit'i uzak depoda belirli bir ref'e (ör. refs/cebimde/kalp/<id>) fast-forward gönderir.
    Başarısızlıkta RuntimeError: çağıran taraf yayını durdurmalıdır."""
    kok = kok or KOK
    son = ""
    for i in range(deneme):
        r = _git(kok, "push", "-q", "origin", f"{kaynak}:{hedef}")
        if r.returncode == 0:
            return
        son = r.stderr.strip()[-200:]
        time.sleep(random.uniform(1, 3) * (i + 1))   # eşzamanlı yazıcılar için jitter
    raise RuntimeError(f"ref push başarısız ({hedef}): {son}")


def fetch_kalp_refleri(kok=None):
    kok = kok or KOK
    return _git(kok, "fetch", "-q", "origin", "+refs/cebimde/kalp/*:refs/cebimde/kalp/*").returncode == 0
