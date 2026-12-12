#!/usr/bin/env python3
"""Komut satirindan medya_analiz: python3 medya.py DOSYA "SORU" [BASLANGIC BITIS]
MCP araci yuklenmemis oturumlarda da ayni isi yapar (sadece Gemini)."""
import json, os, subprocess, sys
if len(sys.argv) < 3:
    sys.exit(__doc__)
a = {"dosya": sys.argv[1], "soru": sys.argv[2]}
if len(sys.argv) > 4:
    a["baslangic"], a["bitis"] = float(sys.argv[3]), float(sys.argv[4])
env = dict(os.environ)
env.setdefault("GEMINI_API_KEY", "proxy-injected")  # bulutta anahtari proxy ekler
msg = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                  "params": {"name": "medya_analiz", "arguments": a}})
out = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "ucuz_isci_mcp.py")],
                     input=msg + "\n", capture_output=True, text=True, env=env).stdout
print(json.loads(out)["result"]["content"][0]["text"])
