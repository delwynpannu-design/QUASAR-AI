"""QUASAR AI provider setup tester.

Run:  python test_setup.py
Tests Groq, OpenRouter, and Ollama connections and tells you exactly
what to fix to get full AI mode.
"""
import json
import os
import sys

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "backend"))

CONFIG_PATH = os.path.join(HERE, "config.json")


def load_config():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def check_endpoint(name, cfg, key):
    base = cfg.get("base_url", "").rstrip("/")
    url = base + "/models"
    headers = {}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    try:
        r = requests.get(url, headers=headers, timeout=12)
        if r.status_code == 200:
            body = r.json()
            models = [m.get("id") for m in body.get("data", [])][:6]
            want = cfg.get("model", "")
            have = want in [m.get("id") for m in body.get("data", [])] if "data" in body else None
            return True, r.status_code, models, have, ""
        if r.status_code == 401 and key:
            return False, 401, [], False, "KEY IS INVALID or missing permission"
        if r.status_code == 401:
            return False, 401, [], False, "REACHABLE but needs an API key (free tiers exist)"
        return False, r.status_code, [], False, ""
    except Exception as e:
        return False, 0, [], False, f"NOT REACHABLE ({type(e).__name__})"


def main():
    cfg = load_config()
    llm = cfg.get("llm", {})
    key = (llm.get("api_key") or "").strip()
    providers = llm.get("providers", {})

    print("=" * 60)
    print("  QUASAR AI - provider setup check")
    print("=" * 60)
    print(f"  configured provider : {llm.get('provider', 'auto')}")
    print(f"  api_key in config   : {'YES (' + key[:6] + '...)' if key else 'NO'}")

    results = {}

    print("\n--- Ollama (full local, free, no key) ---")
    try:
        r = requests.get("http://localhost:11434/api/version", timeout=2)
        ollama_ok = r.status_code == 200
    except Exception:
        ollama_ok = False
    if ollama_ok:
        tags = requests.get("http://localhost:11434/api/tags", timeout=2).json()
        models = [m["name"] for m in tags.get("models", [])]
        want_chat = providers.get("ollama", {}).get("model", "llama3.2")
        want_vis = providers.get("ollama", {}).get("vision_model", "llava")
        print("  [OK]   Ollama is RUNNING")
        print(f"  models installed : {', '.join(models) if models else 'none'}")
        for w, kind in ((want_chat, "chat"), (want_vis, "vision")):
            hit = any(m.startswith(w.split(":")[0]) for m in models)
            print(f"  {'[OK]' if hit else '[NEED]'} {kind} model '{w}' ->",
                  "present" if hit else f"run:  ollama pull {w}")
        results["ollama"] = True
    else:
        print("  [NOT RUNNING] Install Ollama (https://ollama.com) then:")
        print("     ollama pull llama3.2      (chat brain)")
        print("     ollama pull llava         (camera vision)")
        print("  QUASAR auto-detects it and uses it - no key needed, 100% private.")
        results["ollama"] = False

    print("\n--- Cloud providers (need a free API key) ---")
    for name in ("openai", "groq", "openrouter"):
        pc = providers.get(name, {})
        base = pc.get("base_url", "")
        ok, code, models, have, note = check_endpoint(name, pc, key)
        print(f"  {name:<11} {base}")
        extra = ""
        if ok:
            extra = f" key works! {len(models)} models listed"
            if not have:
                extra += f" (model '{pc.get('model')}' may not exist in list)"
        else:
            extra = note or f"HTTP {code}"
        print(f"           -> {extra}")
        results[name] = ok

    print("\n" + "=" * 60)
    active = llm.get("provider", "auto")
    if results.get("ollama"):
        print("  RESULT: Full AI mode available NOW via local Ollama.")
    elif key:
        print("  RESULT: API key set - QUASAR is in full AI mode.")
    else:
        print("  RESULT: Local mode only. Easiest upgrades:")
        print("    1) Groq      -> https://console.groq.com (free key, paste into config.json)")
        print("    2) OpenRouter-> https://openrouter.ai (free key)")
        print("    3) Ollama    -> local + free, no key, auto-detected")
    print("=" * 60)


if __name__ == "__main__":
    main()