"""Dış zamanlayıcının (cron-job.org) 30 dakikada bir çağırdığı dağıtıcı.
Türkiye saatine göre hangi botların çalışacağına karar verir ve onları başlatır.
Botların kendi sınırları (günlük sayı, aralık, günde-bir-kez koruması) tekrarları engeller."""
import subprocess
from datetime import datetime
from zoneinfo import ZoneInfo

simdi = datetime.now(ZoneInfo("Europe/Istanbul"))
s = simdi.hour
calisacak = []
if 8 <= s < 23:
    calisacak.append("haber.yml")
if 7 <= s <= 23:             # Türkiye geneli son dakika (çok seçici; kendi sınırları var)
    calisacak.append("turkiye.yml")
if s in (10, 13, 16, 19, 21) and simdi.minute < 30:
    calisacak.append("magazin.yml")
if s in (10, 11, 12, 13, 14):  # ~10:40 hedef; olmazsa 15:00'e kadar tekrar dener (günde bir kez koruması var)
    calisacak.append("elektrik.yml")
if s in (17, 18, 19, 20):    # ~17:30 hedef; olmazsa 21:00'e kadar tekrar dener
    calisacak.append("eczane.yml")
if simdi.weekday() == 0 and s in (10, 11):   # pazartesi ~10:00 haftalık etkinlik listesi
    calisacak.append("haftalik.yml")
ekstra = {}
if (s == 6 and simdi.minute >= 30) or s == 7:     # ~06:30 hava durumu hikâye görseli (paylaşılmaz, hazırlanır)
    calisacak.append("hava.yml")
if (s == 7 and simdi.minute >= 30) or s == 8:     # ~07:30 sabah trafik; olmazsa 09:00'a kadar tekrar
    calisacak.append("trafik.yml")
    ekstra["trafik.yml"] = ["-f", "mod=sabah"]
if (s == 17 and simdi.minute >= 30) or s == 18:   # ~17:30 akşam trafik; olmazsa 19:00'a kadar tekrar
    calisacak.append("trafik.yml")
    ekstra["trafik.yml"] = ["-f", "mod=aksam"]
if s in (19, 20, 21, 22):    # ~19:40 hedef; Gemini hata verirse sonraki turlarda tekrar dener
    calisacak.append("reels.yml")

# Geçici duraklatma: Instagram istek sınırı (Make, kod 4) kalkana kadar Make'e gönderim yok
DURAKLAT_BITIS = datetime(2026, 12, 22, 16, 0, tzinfo=ZoneInfo("Europe/Istanbul"))
if simdi < DURAKLAT_BITIS:
    calisacak = [w for w in calisacak if w == "hava.yml"]
    print("Paylaşımlar 16:00'ya kadar duraklatıldı.")

print(f"Saat {simdi:%H:%M} (TR) -> {calisacak or 'çalışacak bot yok'}")
for w in calisacak:
    r = subprocess.run(["gh", "workflow", "run", w, "-f", "paylas=1"] + ekstra.get(w, []), capture_output=True, text=True)
    print(w, "başlatıldı" if r.returncode == 0 else f"HATA: {r.stderr.strip()}")
