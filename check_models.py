"""Check local model configuration. No secrets are printed.

Run without arguments for an offline check. --live sends one short request
to each provider and may incur charges.
"""
import argparse
import os
from pathlib import Path

from dotenv import load_dotenv

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    load_dotenv(Path(__file__).with_name(".env"), override=False)
    providers = [
        ("DeepSeek", "DEEPSEEK_API_KEY", "https://api.deepseek.com/chat/completions",
         os.getenv("DEEPSEEK_MODEL", "deepseek-flash")),
        ("GLM", "REVIEW_API_KEY", os.getenv("REVIEW_BASE_URL", "https://open.bigmodel.cn/api/paas/v4").rstrip("/") + "/chat/completions",
         os.getenv("REVIEW_MODEL", "glm-4-flash")),
    ]
    success = True
    for name, key_name, url, model in providers:
        key = os.getenv(key_name, "").strip()
        if not key:
            print(f"{name}: missing {key_name}")
            success = False
            continue
        print(f"{name}: key configured")
        if not args.live:
            continue
        # Avoid printing request headers, response bodies or exception details.
        try:
            import requests
            response = requests.post(url, headers={"Authorization": f"Bearer {key}"},
                json={"model": model, "messages": [{"role": "user", "content": "回复 OK"}],
                      "max_tokens": 32}, timeout=45, allow_redirects=False)
            if response.status_code != 200:
                print(f"{name}: HTTP {response.status_code}")
                success = False
                continue
            content = response.json()["choices"][0]["message"].get("content")
            if not content:
                print(f"{name}: empty response")
                success = False
            else:
                print(f"{name}: live request OK")
        except Exception as exc:
            print(f"{name}: request failed ({type(exc).__name__})")
            success = False
    return 0 if success else 1

if __name__ == "__main__":
    raise SystemExit(main())
