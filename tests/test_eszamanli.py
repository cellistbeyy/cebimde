"""Eşzamanlılık testleri: paralel kayıt yazımı kayıp üretmez; iki klon aynı anda gönderince ikisi de kalır."""
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "motor"))
import gecmis  # noqa: E402
import gityaz  # noqa: E402


class KayitYazimiTest(unittest.TestCase):
    def test_paralel_kayitlar_kayip_olmaz(self):
        d = Path(tempfile.mkdtemp()) / "durum"
        d.mkdir()
        with mock.patch.object(gecmis, "DURUM", d), mock.patch.object(gecmis, "KAYIT_KLASOR", d / "kayitlar"):
            hatalar = []

            def yaz(i):
                try:
                    gecmis.kaydet("haber", f"Antalya'da {i} kişi yakalandı yangın kaza farkı {i}")
                except Exception as e:  # noqa: BLE001
                    hatalar.append(e)

            ths = [threading.Thread(target=yaz, args=(i,)) for i in range(60)]
            for t in ths:
                t.start()
            for t in ths:
                t.join()
            self.assertEqual(hatalar, [])
            self.assertEqual(len(list((d / "kayitlar").glob("*.json"))), 60)


class GitYarisTest(unittest.TestCase):
    def _git(self, cwd, *a):
        return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, check=True).stdout

    def test_iki_klon_ayni_anda_kayit_gonderir_ikisi_de_kalir(self):
        base = Path(tempfile.mkdtemp())
        remote = base / "remote.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True)
        seed = base / "seed"
        subprocess.run(["git", "clone", "-q", str(remote), str(seed)], check=True, capture_output=True)
        self._git(seed, "config", "user.name", "t")
        self._git(seed, "config", "user.email", "t@x")
        (seed / "a.txt").write_text("a")
        self._git(seed, "add", "a.txt")
        self._git(seed, "commit", "-q", "-m", "ilk")
        self._git(seed, "push", "-q", "origin", "main")
        klonlar = []
        for ad in ("bot1", "bot2"):
            k = base / ad
            subprocess.run(["git", "clone", "-q", str(remote), str(k)], check=True, capture_output=True)
            self._git(k, "config", "user.name", ad)
            self._git(k, "config", "user.email", f"{ad}@x")
            klonlar.append(k)
        sonuc = {}
        bar = threading.Barrier(2)

        def gonder(k, ad):
            kayit = k / "durum" / "kayitlar"
            kayit.mkdir(parents=True, exist_ok=True)
            (kayit / f"{ad}.json").write_text(f'{{"id": "{ad}"}}')
            bar.wait()
            try:
                sonuc[ad] = gityaz.push_et([str(kayit / f"{ad}.json")], f"kayit {ad}", kok=k)
            except RuntimeError as e:
                sonuc[ad] = str(e)

        ths = [threading.Thread(target=gonder, args=(k, k.name)) for k in klonlar]
        for t in ths:
            t.start()
        for t in ths:
            t.join()
        self.assertEqual(sonuc, {"bot1": True, "bot2": True}, sonuc)
        dosyalar = self._git(remote, "ls-tree", "-r", "--name-only", "main")
        self.assertIn("durum/kayitlar/bot1.json", dosyalar)
        self.assertIn("durum/kayitlar/bot2.json", dosyalar)


class CakismaAyrimiTest(unittest.TestCase):
    def test_cakisma_ile_ag_hatasi_ayrilir(self):
        self.assertTrue(gityaz.cakisma_mi("CONFLICT (content): Merge conflict in durum/haber.json"))
        self.assertTrue(gityaz.cakisma_mi("error: could not apply 3f2a... msg"))
        self.assertFalse(gityaz.cakisma_mi("fatal: unable to access: Could not resolve host: github.com"))
        self.assertFalse(gityaz.cakisma_mi("! [rejected] HEAD -> main (fetch first)"))


if __name__ == "__main__":
    unittest.main()
