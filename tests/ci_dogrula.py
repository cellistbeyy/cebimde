"""CI doğrulama: yarış sonuçlarını ve devralma raporunu okur, beklenen kazanan sayısını denetler."""
import glob
import json
import os
import sys

kayitlar = [json.load(open(p, encoding="utf-8")) for p in sorted(glob.glob("artefakt/**/*.json", recursive=True))]
ciftler = {}
for k in kayitlar:
    if "cift" in k:
        ciftler.setdefault(k["cift"], []).append(k)
satirlar = ["| çift | beklenen | sonuçlar | durum |", "|---|---|---|---|"]
hatalar = []
for cift, uyeler in sorted(ciftler.items()):
    ok = sum(1 for u in uyeler if u["sonuc"] == "OK")
    beklenen = 1 if uyeler[0]["beklenen"] == "tek" else len(uyeler)
    durum = "geçti" if ok == beklenen and len(uyeler) == 2 else "KALDI"
    if durum != "geçti":
        hatalar.append(f"{cift}: beklenen {beklenen}, OK sayısı {ok}, üye {len(uyeler)}")
    satirlar.append(f"| {cift} | {uyeler[0]['beklenen']} | {', '.join(u['sonuc'] for u in uyeler)} | {durum} |")
devral = glob.glob("artefakt/**/devral.json", recursive=True)
if devral:
    r = json.load(open(devral[0], encoding="utf-8"))
    satirlar.append(f"\ndevralma: {json.dumps(r, ensure_ascii=False)}")
    if not r.get("ok"):
        hatalar.append("devralma testi KALDI")
else:
    hatalar.append("devralma raporu yok")
ozet = "\n".join(satirlar) + ("\n\nHATALAR:\n" + "\n".join(hatalar) if hatalar else "\n\nTüm kontroller geçti.")
print(ozet)
if os.environ.get("GITHUB_STEP_SUMMARY"):
    open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8").write(ozet + "\n")
sys.exit(1 if hatalar else 0)
