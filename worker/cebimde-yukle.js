const DEPO = "cellistbeyy/cebimde";
const IZINLI_SITE = "https://cellistbeyy.github.io";
const MAKS_BOYUT = 7000000;

function cevap(veri, durum = 200) {
  return new Response(JSON.stringify(veri), {
    status: durum,
    headers: {
      "Content-Type": "application/json",
      "Access-Control-Allow-Origin": IZINLI_SITE,
      "Access-Control-Allow-Methods": "POST, GET, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type, X-Anahtar",
    },
  });
}

export default {
  async fetch(request, env) {
    if (request.method === "OPTIONS") return cevap({});
    if (request.method === "GET") return cevap({ durum: "çalışıyor", surum: 3 });
    if (request.method !== "POST") return cevap({ hata: "Desteklenmeyen istek" }, 405);
    // Şifre Türkçe karakter içerebilsin diye sayfa kodlayarak gönderir
    let anahtar = "";
    try { anahtar = decodeURIComponent(request.headers.get("X-Anahtar") || ""); } catch {}
    if (!env.YUKLEME_ANAHTARI || anahtar !== env.YUKLEME_ANAHTARI) return cevap({ hata: "Şifre yanlış" }, 401);

    let veri;
    try { veri = await request.json(); } catch { return cevap({ hata: "Geçersiz veri" }, 400); }
    const { tarih, sira, icerik } = veri;
    const ses = sira === "ses";
    if (!/^\d{8}$/.test(tarih) || !(ses || [0, 1, 2, 3].includes(sira))) return cevap({ hata: "Tarih ya da sıra geçersiz" }, 400);
    if (typeof icerik !== "string") return cevap({ hata: "Geçersiz veri" }, 400);
    // ses: mp3 (ID3 ya da ham), wav, m4a; "a2FsZGly" = kayıt kaldırıldı işareti
    if (ses && !/^(SUQz|\/\/|UklGR|AAAA|a2FsZGly$)/.test(icerik)) return cevap({ hata: "Ses dosyası tanınmadı (mp3, m4a ya da wav olmalı)" }, 400);
    if (!ses && !icerik.startsWith("/9j/")) return cevap({ hata: "Fotoğraf JPEG değil" }, 400);
    if (icerik.length > MAKS_BOYUT) return cevap({ hata: "Dosya çok büyük" }, 413);
    const ad = ses ? "ses.mp3" : `haber-${sira}.jpg`;

    const url = `https://api.github.com/repos/${DEPO}/contents/cikti/manuel/reels-${tarih}/${ad}`;
    const gh = {
      Authorization: `Bearer ${env.GITHUB_TOKEN}`,
      Accept: "application/vnd.github+json",
      "User-Agent": "cebimde-yukle",
    };
    // Botlar aynı anda yazarsa GitHub 409 döner: birkaç kez yeniden dene
    let kod = 0;
    for (let deneme = 0; deneme < 4; deneme++) {
      const mevcut = await fetch(`${url}?ref=main`, { headers: gh, cf: { cacheTtl: 0 } });
      const sha = mevcut.ok ? (await mevcut.json()).sha : undefined;
      const yaz = await fetch(url, {
        method: "PUT",
        headers: { ...gh, "Content-Type": "application/json" },
        body: JSON.stringify({ message: `Reels ${ses ? "sesi" : "fotoğrafı"}: ${tarih} #${sira}`, content: icerik, branch: "main", sha }),
      });
      if (yaz.ok) return cevap({ tamam: true });
      kod = yaz.status;
      if (kod !== 409 && kod !== 422) break;
      await new Promise((r) => setTimeout(r, 1000 * (deneme + 1)));
    }
    return cevap({ hata: `GitHub'a yazılamadı (${kod})` }, 502);
  },
};
