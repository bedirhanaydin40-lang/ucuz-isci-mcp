#!/usr/bin/env python3
"""ucuz-isci MCP: Claude (sef) dusunur ve onaylar; ucuz/bedava modeller (isci) dosya okur, taslak yazar.

Bagimlilik yok (Python 3 standart kutuphanesi). stdio uzerinden MCP konusur.

Saglayicilar sirayla denenir; anahtari olmayan atlanir, kota dolan (429) ya da hata veren
saglayicidan sonrakine gecilir. Sira ISCI_SIRA ile degistirilebilir.

Anahtarlar (hangisi varsa o kullanilir):
  CEREBRAS_API_KEY, ZAI_API_KEY, GROQ_API_KEY, GEMINI_API_KEY, MISTRAL_API_KEY,
  OPENROUTER_API_KEY, NVIDIA_API_KEY, SAMBANOVA_API_KEY (ticari kullanim yasak), CLOUDFLARE_API_KEY (+ CLOUDFLARE_ACCOUNT_ID)
  Yerel Ollama icin: OLLAMA_ON=1
Model degistirmek: <SAGLAYICI>_MODEL (or. GROQ_MODEL=llama-3.3-70b-versatile)

Basit is kurali: toplam dosya ISCI_MIN_KARAKTER'den (varsayilan 6000 ~ 1500 token) kucukse
isci cagrilmaz; gidis-donus maliyeti kazanci yer. Claude dosyayi kendisi okumali.

Medya (ses/video): medya_analiz araci SADECE Gemini kullanir (GEMINI_API_KEY). Buyuk dosyalar
ffmpeg ile kucultulur (360p, 2 fps, mono ses); istenirse baslangic/bitis araligi kesilir.
Model: GEMINI_MEDYA_MODEL (varsayilan gemini-3.5-flash-lite).

Claude Code'a ekleme:
  claude mcp add ucuz-isci -e GROQ_API_KEY=... -e GEMINI_API_KEY=... -- python3 /yol/ucuz_isci_mcp.py
"""
import json, os, sys, urllib.request, urllib.error, glob, base64, subprocess, tempfile, shutil

E = os.environ.get
CF_ACC = E("CLOUDFLARE_ACCOUNT_ID", "")

# ad: (base_url, varsayilan_model, anahtar_degiskeni)
SAGLAYICILAR = {
    "cerebras":   ("https://api.cerebras.ai/v1", "gpt-oss-120b", "CEREBRAS_API_KEY"),
    "zai":        ("https://api.z.ai/api/paas/v4", "glm-4.7-flash", "ZAI_API_KEY"),
    "groq":       ("https://api.groq.com/openai/v1", "openai/gpt-oss-120b", "GROQ_API_KEY"),
    "gemini":     ("https://generativelanguage.googleapis.com/v1beta/openai", "gemini-3.5-flash-lite", "GEMINI_API_KEY"),
    "mistral":    ("https://api.mistral.ai/v1", "mistral-small-latest", "MISTRAL_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1", "openrouter/free", "OPENROUTER_API_KEY"),
    "nvidia":     ("https://integrate.api.nvidia.com/v1", "nvidia/nemotron-3-ultra-550b-a55b", "NVIDIA_API_KEY"),
    "cloudflare": ("https://api.cloudflare.com/client/v4/accounts/%s/ai/v1" % CF_ACC,
                   "@cf/openai/gpt-oss-120b", "CLOUDFLARE_API_KEY"),
    "sambanova":  ("https://api.sambanova.ai/v1", "gpt-oss-120b", "SAMBANOVA_API_KEY"),
    "ollama":     ("http://localhost:11434/v1", "qwen3:8b", "OLLAMA_ON"),
}
SIRA = [s.strip() for s in E("ISCI_SIRA", "cerebras,zai,groq,openrouter,nvidia,cloudflare,gemini,ollama").split(",") if s.strip()]
MAX_CHARS = int(E("ISCI_MAX_CHARS", "400000"))
MIN_CHARS = int(E("ISCI_MIN_KARAKTER", "6000"))
STATS = {}

SYSTEM_OKU = ("Sen bir yardimci iscisin. Verilen dosyalara gore kisa, net ve dogru cevap ver. "
              "Bilmedigini uydurma; dosyada yoksa 'dosyada yok' de. Giris/kapanis cumlesi yazma.")
SYSTEM_TASLAK = ("Sen yaratici bir taslak yazarisin. Istenen metni dogrudan yaz; kurallara ve "
                 "uzunluga uy. Aciklama, giris veya kapanis cumlesi ekleme.")


def aktif():
    out = []
    for ad in SIRA:
        if ad not in SAGLAYICILAR:
            continue
        base, model, keyvar = SAGLAYICILAR[ad]
        key = E(keyvar, "")
        if not key or (ad == "cloudflare" and not CF_ACC):
            continue
        out.append((ad, base, E(ad.upper() + "_MODEL", model), "" if ad == "ollama" else key))
    return out


def tek_istek(base, model, key, system, prompt, max_tokens):
    body = json.dumps({"model": model, "max_tokens": max_tokens,
                       "messages": [{"role": "system", "content": system},
                                    {"role": "user", "content": prompt}]}).encode()
    h = {"Content-Type": "application/json", "User-Agent": "ucuz-isci-mcp/0.2"}
    if key:
        h["Authorization"] = "Bearer " + key
    req = urllib.request.Request(base + "/chat/completions", data=body, method="POST", headers=h)
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.load(r)


def ask(prompt, max_tokens=2000, system=SYSTEM_OKU):
    liste = aktif()
    if not liste:
        return "ISCI HATASI: hicbir saglayicinin anahtari yok."
    hatalar = []
    for ad, base, model, key in liste:
        try:
            data = tek_istek(base, model, key, system, prompt, max_tokens)
            text = (data["choices"][0]["message"].get("content") or "").strip()
            if not text:
                raise ValueError("bos cevap")
        except urllib.error.HTTPError as e:
            hatalar.append("%s %s: %s" % (ad, e.code, e.read()[:200].decode("utf-8", "replace").replace("\n", " ")))
            continue  # 429 kota, 401 anahtar, 404 model, 5xx -> siradakine gec
        except Exception as e:
            hatalar.append("%s: %s" % (ad, e)); continue
        u = data.get("usage") or {}
        s = STATS.setdefault(ad, {"istek": 0, "girdi_token": 0, "cikti_token": 0})
        s["istek"] += 1
        s["girdi_token"] += u.get("prompt_tokens", 0)
        s["cikti_token"] += u.get("completion_tokens", 0)
        not_ = (" [onceki hatalar: %s]" % " | ".join(hatalar)) if hatalar else ""
        return "[isci: %s/%s]%s\n%s" % (ad, model, not_, text)
    return "ISCI HATASI: tum saglayicilar basarisiz -> " + " | ".join(hatalar)


def read_files(patterns):
    parts, total = [], 0
    for pat in patterns:
        for p in sorted(glob.glob(os.path.expanduser(pat), recursive=True)) or [pat]:
            if not os.path.isfile(p):
                parts.append("### %s\n(dosya yok)" % p); continue
            try:
                txt = open(p, encoding="utf-8", errors="replace").read()
            except Exception as e:
                txt = "(okunamadi: %s)" % e
            if total + len(txt) > MAX_CHARS:
                txt = txt[: max(0, MAX_CHARS - total)] + "\n...(kesildi)"
            total += len(txt)
            parts.append("### %s\n%s" % (p, txt))
            if total >= MAX_CHARS:
                return "\n\n".join(parts), total
    return "\n\n".join(parts), total


# ---------------- medya (ses/video) -> sadece Gemini ----------------
VIDEO_EXT = {".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v"}
SES_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac", ".opus"}
MEDYA_LIMIT = 18 * 1024 * 1024  # satir ici istek siniri (~20MB) icin pay

SYSTEM_MEDYA = ("Sen bir video/ses kurgu asistanisin. Soruyu verilen medyaya gore cevapla. "
                "Mumkunse zaman damgasi ver (mm:ss). Duymadigini/gormedigini uydurma. Kisa ve net yaz.")


def _ffmpeg(args):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"] + args,
                       capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg: " + r.stderr[-400:])


def _hazirla(yol, tur, bas, bit, tmp):
    """Gerekirse kes/kucult. (dosya_yolu, format) dondurur."""
    ext = os.path.splitext(yol)[1].lower()
    aralik = (["-ss", str(bas)] if bas else []) + (["-to", str(bit)] if bit else [])
    if tur == "video":
        if ext == ".mp4" and not aralik and os.path.getsize(yol) <= MEDYA_LIMIT:
            return yol, "mp4"
        out = os.path.join(tmp, "v.mp4")
        _ffmpeg(aralik + ["-i", yol, "-vf", "scale=-2:360,fps=2", "-c:v", "libx264", "-preset", "veryfast",
                          "-crf", "32", "-c:a", "aac", "-b:a", "48k", "-ac", "1", out])
        return out, "mp4"
    if ext in (".mp3", ".wav") and not aralik and os.path.getsize(yol) <= MEDYA_LIMIT:
        return yol, ext[1:]
    out = os.path.join(tmp, "a.mp3")
    _ffmpeg(aralik + ["-i", yol, "-vn", "-ac", "1", "-b:a", "48k", out])
    return out, "mp3"


def medya_analiz(args):
    key = E("GEMINI_API_KEY", "")
    if not key:
        return "ISCI HATASI: medya icin GEMINI_API_KEY gerekli."
    yol = os.path.expanduser(args.get("dosya", ""))
    if not os.path.isfile(yol):
        return "ISCI HATASI: dosya yok: " + yol
    ext = os.path.splitext(yol)[1].lower()
    tur = args.get("tur") or ("video" if ext in VIDEO_EXT else "ses" if ext in SES_EXT else "")
    if tur not in ("video", "ses"):
        return "ISCI HATASI: desteklenmeyen uzanti %s (tur='video' ya da 'ses' ver)" % ext
    tmp = tempfile.mkdtemp(prefix="isci_medya_")
    try:
        dosya, fmt = _hazirla(yol, tur, args.get("baslangic"), args.get("bitis"), tmp)
        boyut = os.path.getsize(dosya)
        if boyut > MEDYA_LIMIT:
            return ("ISCI HATASI: kucultulmus dosya bile %.1f MB (> 18 MB). baslangic/bitis ile parca parca "
                    "gonder (or. 0-300, 300-600 saniye)." % (boyut / 1048576))
        b64 = base64.b64encode(open(dosya, "rb").read()).decode()
        if tur == "video":
            parca = {"type": "image_url", "image_url": {"url": "data:video/mp4;base64," + b64}}
        else:
            parca = {"type": "input_audio", "input_audio": {"data": b64, "format": fmt}}
        base = SAGLAYICILAR["gemini"][0]
        model = E("GEMINI_MEDYA_MODEL", "gemini-3.5-flash-lite")
        body = json.dumps({"model": model, "max_tokens": 4000, "messages": [
            {"role": "system", "content": SYSTEM_MEDYA},
            {"role": "user", "content": [{"type": "text", "text": args.get("soru", "Ne oluyor?")}, parca]}]}).encode()
        req = urllib.request.Request(base + "/chat/completions", data=body, method="POST", headers={
            "Content-Type": "application/json", "User-Agent": "ucuz-isci-mcp/0.3", "Authorization": "Bearer " + key})
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                data = json.load(r)
        except urllib.error.HTTPError as e:
            return "ISCI HATASI gemini %s: %s" % (e.code, e.read()[:300].decode("utf-8", "replace"))
        u = data.get("usage") or {}
        s = STATS.setdefault("gemini-medya", {"istek": 0, "girdi_token": 0, "cikti_token": 0})
        s["istek"] += 1
        s["girdi_token"] += u.get("prompt_tokens", 0)
        s["cikti_token"] += u.get("completion_tokens", 0)
        text = (data["choices"][0]["message"].get("content") or "").strip()
        return "[isci: gemini-medya/%s, %s %.1f MB]\n%s" % (model, tur, boyut / 1048576, text)
    except Exception as e:
        return "ISCI HATASI: %s" % e
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


TOOLS = [
    {"name": "dosya_oku_ozetle",
     "description": "Buyuk dosyalari (toplam ~1500 tokendan fazla: uzun senaryo, log, cok dosya) ucuz modele "
                    "okutur ve sadece sorunun cevabini dondurur. Kucuk dosyada KULLANMA: kendin oku, "
                    "cunku gidis-donus daha pahali olur (arac kucuk dosyayi zaten reddeder).",
     "inputSchema": {"type": "object", "properties": {
         "dosyalar": {"type": "array", "items": {"type": "string"},
                      "description": "Dosya yollari veya glob kaliplari (or. senaryo/*.md)"},
         "soru": {"type": "string", "description": "Dosyalar hakkinda ne ogrenmek istiyorsun"}},
         "required": ["dosyalar", "soru"]}},
    {"name": "taslak_yaz",
     "description": "Ucuz modele HAM taslak yazdirir. Sadece uzun ya da toplu islerde kullan "
                    "(10+ hook/baslik varyanti, 300+ kelimelik taslak, toplu aciklama). Tek cumlelik "
                    "veya kisa isleri kendin yaz: daha ucuz ve daha iyi. Sonucu her zaman sen degerlendir.",
     "inputSchema": {"type": "object", "properties": {
         "gorev": {"type": "string", "description": "Ne yazilacak, kurallar, uzunluk"},
         "baglam": {"type": "string", "description": "Istege bagli ek bilgi"}},
         "required": ["gorev"]}},
    {"name": "medya_analiz",
     "description": "Video veya ses dosyasini Gemini'ye izletir/dinletir ve soruyu zaman damgali cevaplar "
                    "(kurgu: hangi saniyede ne oluyor, konusma dokumu, ses sorunu, sahne listesi, kesme noktasi). "
                    "SADECE Gemini kullanir. Buyuk dosyayi otomatik kucultur; cok uzunsa baslangic/bitis ile parcala. "
                    "Transkript icin acik sor: 'soylenen her kelimeyi oldugu gibi yaz, her cumleye mm:ss koy'; "
                    "ozel isimleri (Tevfik, Kaan, Elif) soruda ver.",
     "inputSchema": {"type": "object", "properties": {
         "dosya": {"type": "string", "description": "Video/ses dosyasinin yolu"},
         "soru": {"type": "string", "description": "Ne ogrenmek istiyorsun"},
         "baslangic": {"type": "number", "description": "Istege bagli, saniye"},
         "bitis": {"type": "number", "description": "Istege bagli, saniye"},
         "tur": {"type": "string", "enum": ["video", "ses"], "description": "Uzantidan anlasilmazsa"}},
         "required": ["dosya", "soru"]}},
    {"name": "isci_durum",
     "description": "Hangi saglayicilar aktif, bu oturumda kac istek ve token harcandi.",
     "inputSchema": {"type": "object", "properties": {}}},
]


def call_tool(name, args):
    if name == "dosya_oku_ozetle":
        content, total = read_files(args.get("dosyalar", []))
        if total < MIN_CHARS:
            return ("KUCUK IS: dosyalar toplam %d karakter (< %d). Isci kullanilmadi; gidis-donus daha "
                    "pahali. Dosyayi kendin oku." % (total, MIN_CHARS))
        return ask("SORU: %s\n\nDOSYALAR:\n%s" % (args.get("soru", ""), content))
    if name == "taslak_yaz":
        return ask("GOREV: %s\n\nBAGLAM:\n%s" % (args.get("gorev", ""), args.get("baglam", "")), 3000, SYSTEM_TASLAK)
    if name == "medya_analiz":
        return medya_analiz(args)
    if name == "isci_durum":
        return json.dumps({"sira": [a for a, *_ in aktif()], "kullanim": STATS}, ensure_ascii=False)
    raise ValueError("bilinmeyen arac: " + name)


def reply(i, result=None, error=None):
    msg = {"jsonrpc": "2.0", "id": i}
    if error: msg["error"] = error
    else: msg["result"] = result
    sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n"); sys.stdout.flush()


for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    try:
        m = json.loads(line)
    except json.JSONDecodeError:
        continue
    meth, i = m.get("method"), m.get("id")
    if i is None:
        continue
    if meth == "initialize":
        reply(i, {"protocolVersion": m.get("params", {}).get("protocolVersion", "2025-06-18"),
                  "capabilities": {"tools": {}},
                  "serverInfo": {"name": "ucuz-isci", "version": "0.3.0"}})
    elif meth == "tools/list":
        reply(i, {"tools": TOOLS})
    elif meth == "tools/call":
        p = m.get("params", {})
        try:
            text = call_tool(p.get("name"), p.get("arguments") or {})
            reply(i, {"content": [{"type": "text", "text": text}],
                      "isError": text.startswith("ISCI HATASI")})
        except Exception as e:
            reply(i, {"content": [{"type": "text", "text": str(e)}], "isError": True})
    elif meth == "ping":
        reply(i, {})
    else:
        reply(i, error={"code": -32601, "message": "method not found: %s" % meth})
