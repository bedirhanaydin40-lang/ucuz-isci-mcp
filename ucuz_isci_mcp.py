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

Claude Code'a ekleme:
  claude mcp add ucuz-isci -e GROQ_API_KEY=... -e GEMINI_API_KEY=... -- python3 /yol/ucuz_isci_mcp.py
"""
import json, os, sys, urllib.request, urllib.error, glob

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
SIRA = [s.strip() for s in E("ISCI_SIRA", "cerebras,zai,groq,gemini,openrouter,nvidia,cloudflare,ollama").split(",") if s.strip()]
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
                  "serverInfo": {"name": "ucuz-isci", "version": "0.2.0"}})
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
