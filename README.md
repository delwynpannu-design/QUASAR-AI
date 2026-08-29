# QUASAR AI

A self-hosted AI assistant that lives on your Windows laptop.

## What it can do
- **Wake word "quasar"** ΓÇö leave the page open, say **"quasar"** and QUASAR wakes instantly (ΓÜí visual surge + "Yes?" voice). No mic button needed. Say "quasar open notepad" as a one-shot command too.
- **Chat intelligently** ΓÇö real LLM brain (add an API key) or a fast local brain that searches the web
- **See through your camera** ΓÇö live view plus AI vision descriptions
- **Talk out loud** ΓÇö natural male voice, via your browser (Chrome/Edge)
- **Hear you** ΓÇö press the mic and just talk, or let the wake word listen continuously
- **Control your laptop** ΓÇö open apps (Chrome, Notepad, Calculator, Word, VSCode, WhatsApp, Telegram, Discord, Steam...), run commands, screenshots, system specs, battery, Wi-Fi, disk usage, volume, media keys (play/pause/next), clipboard, lock, sleep, shutdown
- **Automation** ΓÇö open any known website on command (youtube, google, gmail, maps, netflix, chess...), open folders like "open my downloads", copy text to clipboard, cancel a pending shutdown
- **Search the web** ΓÇö answers pulled from DuckDuckGo + Wikipedia + weather (no key needed)
- **Learn and evolve** ΓÇö permanent memory of facts, preferences, and what it learns from you, saved in `memory/memory.json`
- **3D revolving reactor core** ΓÇö an animated WebGL core as the interface heart (pauses when tab hidden, tuned for low memory)
- **Memory-conscious** ΓÇö live RSS/memory readout in the UI; the server runs at ~70 MB (not counting Ollama)

## Run it
Double-click **`run.bat`** ΓÇö if QUASAR is already running it just opens the browser (instant), otherwise it installs dependencies and opens `http://127.0.0.1:8000`.

> **Tip for instant wake:** keep the QUASAR tab open in Chrome/Edge and allow mic access once. The wake word listens continuously (enable with the ΓÜí button) so saying **"quasar"** wakes it in a split second with no startup delay.

Or manually:
```
pip install -r requirements.txt
python backend\main.py
```

## Use it from your phone

QUASAR binds to `0.0.0.0`, so any device on the **same Wi-Fi** can connect ΓÇö no install needed on the phone.

1. Start QUASAR with `run.bat` (or `python backend\main.py`).
2. Look at the terminal ΓÇö it prints a `Phone:` URL like `http://192.168.1.5:8000`.
3. Type that URL into your phone's browser.

What works from a phone:

| Feature | Phone status |
|---------|--------------|
| Chat, streaming, memory, chips | Γ£à Works everywhere |
| 3D reactor core | Γ£à Works (auto-tuned, pauses when tab hidden) |
| Voice output (talks to you) | Γ£à Android + iOS (iOS needs a tap first) |
| Wake word + mic button | ΓÜá∩╕Å Android Chrome/Edge only, and needs HTTPS |
| Camera vision | ΓÜá∩╕Å Needs HTTPS |

**Why the ΓÜá∩╕Å:** browsers only allow the microphone and camera on secure contexts. On your own PC it's `localhost` (always allowed), but a phone reaching your laptop over plain `http://192.168.x.x` is not. For full voice + camera from a phone, expose QUASAR over HTTPS ΓÇö e.g. `ngrok http 8000` (free) and open the `https://` tunnel URL on the phone. Chat still works without any of that.

To let someone **outside your network** test it, share the `ngrok https` URL ΓÇö everything works on their phone too.

## Go full-brain mode ΓÇö choose your AI provider

QUASAR supports four AI providers. All are OpenAI-compatible. Pick one in `config.json` under `llm`:

```json
"llm": {
  "provider": "auto",        // "auto" | "ollama" | "groq" | "openrouter" | "openai"
  "api_key": "",             // needed for groq / openrouter / openai
  "providers": { ... }
}
```

| Provider | Key needed | Cost | Notes |
|----------|-----------|------|-------|
| **Ollama** | No | Free | Fully local + private. QUASAR bundles Ollama in `tools/` ΓÇö `run.bat` auto-starts it. Models already installed: `llama3.2` (chat) + `llava` (vision). No setup needed. |
| **Groq** | Free key | Free tier | Blazing fast. Get key at https://console.groq.com |
| **OpenRouter** | Free key | Free tier + pay-as-you-go | Huge model choice. Get key at https://openrouter.ai. Uses free models: `google/gemma-4-26b-a4b-it:free` (chat) + `google/gemma-4-31b-it:free` (vision). |
| **OpenAI** | Key | Paid | `gpt-4o-mini` for chat + vision |

**Auto mode** = use Ollama if it's running, otherwise use your API key (OpenAI endpoint).

Each provider has its own `base_url`, chat `model`, and `vision_model` (for the camera).
Vision-capable defaults: Groq ΓåÆ `llama-3.2-90b-vision-preview`, OpenRouter ΓåÆ `qwen/qwen-2.5-vl-72b-instruct`, Ollama ΓåÆ `llava`.

### Quick check
Run: `python test_setup.py` ΓÇö it tests every provider and tells you exactly what's ready
and what needs a key or an `ollama pull`. You can also open `http://127.0.0.1:8000/api/providers` while QUASAR is running.

Once a provider is live, QUASAR streams replies token-by-token (faster than a human can read) and uses tools: web search, Wikipedia, weather, opening apps, running commands, and its permanent memory.

## Folders
| Path | Purpose |
|------|---------|
| `backend/main.py` | FastAPI server + WebSocket |
| `backend/assistant.py` | The brain (LLM + local intents + learning) |
| `backend/actions.py` | Laptop control |
| `backend/web_tools.py` | Search / Wikipedia / weather |
| `backend/memory_store.py` | Long-term memory |
| `frontend/` | UI + 3D reactor core (Three.js) + voice |
| `memory/` | Learned data (grows over time) |
| `config.json` | Personality + API settings |

## Notes
- Camera/voice/allowed only in Chrome or Edge (best support) ΓÇö allow permissions when prompted.
- `memory/memory.json` is the "learning". QUASAR never forgets what you've told it.
- The server listens on `0.0.0.0:8000`, so phones on your Wi-Fi can connect (see "Use it from your phone"). Only the requests you make (web searches, LLM/vision if you add a key) leave your machine.
