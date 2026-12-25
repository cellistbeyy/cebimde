"""Git'e güvenli yazma: commit, pull --rebase, push; her denemede doğrular.

Eski döngüler (`git pull --rebase -q && git push -q && break`) beş denemeden sonra
hata vermeden çıkıyordu; böylece başarısız bir push "kaydedildi" sayılıyordu.
Bu modül başarısızlıkta RuntimeError fırlatır ve git'in hata çıktısını yazar.

Kullanım:
  python motor/gityaz.py push                  # yalnızca pull --rebase + push + doğrulama
  python motor/gityaz.py ekle "mesaj" yol...   # belirtilen yolları ekle, commit et, gönder
"""
import subprocess
import sys
import time
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent


def _git(*args):
    r = subprocess.run(["git", *args], cwd=KOK, capture_output=True, text=True)
    if r.returncode != 0 and r.stderr.strip():
        print(f"[git {args[0]}] {r.stderr.strip()[:400]}", file=sys.stderr)
    return r


def _dal():
    return _git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()


def push_et(yollar=(), mesaj="cebimde-bot: güncelleme", deneme=6):
    """Verilen yolları commit'leyip uzak dala gönderir. Gönderim doğrulanmadan başarı sayılmaz."""
    if yollar:
        _git("add", "--", *yollar)
    # Kimlik yoksa commit "Author identity unknown" ile düşer; bot kimliğini varsayılan yap
    if _git("config", "user.name").returncode != 0:
        _git("config", "user.name", "cebimde-bot")
    if _git("config", "user.email").returncode != 0:
        _git("config", "user.email", "cebimde-bot@users.noreply.github.com")
    if _git("diff", "--cached", "--quiet").returncode != 0:
        if _git("commit", "-m", mesaj).returncode != 0:
            raise RuntimeError("commit başarısız")
    dal = _dal()
    for i in range(1, deneme + 1):
        pulled = _git("pull", "--rebase", "--autostash", "-q", "origin", dal).returncode == 0
        if pulled and _git("push", "-q", "origin", f"HEAD:{dal}").returncode == 0:
            _git("fetch", "-q", "origin", dal)
            # Commit'imiz uzak dalın içinde mi? Değilse push sayılmaz.
            if _git("merge-base", "--is-ancestor", "HEAD", f"origin/{dal}").returncode == 0:
                return True
        _git("rebase", "--abort")
        print(f"Push denemesi {i}/{deneme} başarısız, yeniden denenecek.", file=sys.stderr)
        time.sleep(5 * i)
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
