import os

import requests

key = os.environ.get("POLLINATIONS_API_KEY", "").strip()
print("key gesetzt:", bool(key), len(key))
h = {"Authorization": f"Bearer {key}"}

for url in ["https://gen.pollinations.ai/v1/models", "https://gen.pollinations.ai/text/models"]:
    try:
        r = requests.get(url, headers=h, timeout=30)
        print(url, r.status_code)
        d = r.json()
        items = d.get("data", d) if isinstance(d, dict) else d
        print([(m.get("id") or m.get("name")) for m in items][:40])
    except Exception as e:
        print(url, e)

for m in ["openai", "openai-fast", "mistral", "gemini", "deepseek", "qwen-coder", "openai-large", "claude"]:
    try:
        r = requests.post(
            "https://gen.pollinations.ai/v1/chat/completions",
            headers={**h, "Content-Type": "application/json"},
            timeout=90,
            json={"model": m, "messages": [{"role": "user", "content": "Antworte nur mit JSON: {\"ok\": true}"}]},
        )
        print(m, r.status_code, r.text[:250].replace("\n", " "))
    except Exception as e:
        print(m, e)

try:
    r = requests.get("https://gen.pollinations.ai/account/balance", headers=h, timeout=30)
    print("balance", r.status_code, r.text[:200])
except Exception as e:
    print(e)
