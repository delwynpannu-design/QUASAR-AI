import ast
import json
import random
import re
import time
from datetime import datetime

import os
import requests

from memory_store import (remember_fact, remember_preference, add_learning,
                          add_turn, summarize_memory, bump_skill, get_memory)
from actions import (open_app, run_command, launch_async, open_search_browser,
                     system_info, list_open_apps, volume_set, lock_screen,
                     screenshot, battery_status, wifi_status, disk_usage,
                     open_path, open_website, clipboard_set, clipboard_get,
                     media_next, media_prev, media_play_pause, volume_toggle_mute,
                     sleep_system, shutdown_system, abort_shutdown, wifi_toggle, volume_get)
import web_tools

# SAFE MODE for public cloud deployment: disables laptop control
SAFE_MODE = os.getenv("QUASAR_SAFE_MODE", "0") == "1"
SAFE_BLOCK_MSG = "🔒 That's a local laptop control (open apps / run commands / system power). Disabled in cloud safe mode to protect the server. The cloud version does chat, web search, Wikipedia, weather, vision & memory."

APP_OPEN_MAP = {
    "chrome": "chrome", "google chrome": "chrome",
    "notepad": "notepad", "calculator": "calculator",
    "paint": "paint", "cmd": "cmd", "terminal": "terminal",
    "powershell": "powershell", "explorer": "explorer", "files": "explorer",
    "task manager": "task manager", "settings": "settings", "control panel": "control panel",
    "camera": "camera", "word": "word", "excel": "excel", "powerpoint": "powerpoint",
    "spotify": "spotify", "vlc": "vlc", "vscode": "vscode", "code": "vscode",
    "edge": "edge", "browser": "edge", "firefox": "firefox",
    "whatsapp": "whatsapp", "telegram": "telegram", "discord": "discord",
    "zoom": "zoom", "steam": "steam", "obs": "obs", "brave": "brave",
    "opera": "opera", "epic games": "epic games", "recycle bin": "recycle bin",
    "this pc": "this pc", "mail": "mail", "outlook": "mail",
}

SITE_MAP = {
    "youtube": "youtube", "google": "google", "gmail": "gmail", "mail": "gmail",
    "github": "github", "git hub": "github", "twitter": "twitter", "x": "twitter",
    "instagram": "instagram", "facebook": "facebook", "netflix": "netflix",
    "whatsapp web": "whatsapp", "maps": "maps", "amazon": "amazon",
    "flipkart": "flipkart", "play music": "spotify", "spotify": "spotify",
    "linkedin": "linkedin", "reddit": "reddit", "chess": "chess",
    "chatgpt": "chatgpt", "gpt": "chatgpt", "weather": "weather",
    "news": "news", "sports news": "sports",
}


class Assistant:
    def __init__(self, config):
        self.cfg = config
        self.http_only = True
        self._ollama_ok = None

    # ---------------- Provider resolution ----------------

    def _ollama_online(self):
        if self._ollama_ok is not None:
            return self._ollama_ok
        try:
            r = requests.get("http://localhost:11434/api/version", timeout=1.5)
            self._ollama_ok = r.status_code == 200
        except Exception:
            self._ollama_ok = False
        return self._ollama_ok

    def _provider_cfgs(self):
        return (self.cfg.get("llm") or {}).get("providers") or {}

    def _active_provider(self):
        """Returns (name, cfg dict) of the provider to use right now."""
        llm = self.cfg.get("llm") or {}
        chosen = (llm.get("provider") or "auto").lower()
        key = (llm.get("api_key") or "").strip()
        pk = self._provider_cfgs()
        if chosen == "auto":
            if self._ollama_online():
                return "ollama", dict(pk.get("ollama") or {})
            if key:
                # smart fallback: OpenRouter keys start with sk-or-v1-
                if key.startswith("sk-or-v1-") and "openrouter" in pk:
                    return "openrouter", dict(pk["openrouter"])
                return "openai", dict(pk.get("openai") or {})
            return "none", {}
        if chosen in pk:
            return chosen, dict(pk[chosen])
        return "none", {}

    def _has_llm(self):
        name, _ = self._active_provider()
        if name == "none":
            return False
        if name == "ollama":
            return self._ollama_online()
        return bool((self.cfg.get("llm") or {}).get("api_key", "").strip())

    def provider_status(self):
        """Status for every provider + what's active + which has a key."""
        llm = self.cfg.get("llm") or {}
        key = (llm.get("api_key") or "").strip()
        pk = self._provider_cfgs()
        active, _ = self._active_provider()
        out = {"active": active, "has_api_key": bool(key)}
        for name, cfg in pk.items():
            needs = cfg.get("needs_key", False)
            if name == "ollama":
                out[name] = {"reachable": self._ollama_online(), "ready": self._ollama_online(), "needs_key": False}
            else:
                out[name] = {"reachable": True, "ready": bool(key), "needs_key": needs}
        return out

    def _resolve(self, field, default):
        name, cfg = self._active_provider()
        if name == "none":
            return default
        return cfg.get(field) or default

    # ---------------- LLM helpers ----------------

    def _llm_headers(self):
        headers = {"Content-Type": "application/json"}
        key = (self.cfg.get("llm") or {}).get("api_key", "").strip()
        if key and self._active_provider()[0] != "ollama":
            headers["Authorization"] = f"Bearer {key}"
        return headers

    def _llm_url(self):
        name, cfg = self._active_provider()
        base = cfg.get("base_url", "https://api.openai.com/v1").rstrip("/")
        return base + "/chat/completions"

    def _llm_model(self, vision=False):
        name, cfg = self._active_provider()
        field = "vision_model" if vision else "model"
        return cfg.get(field) or "gpt-4o-mini"

    def _llm_payload(self, messages, tools=None, temperature=None, stream=False):
        llm = self.cfg.get("llm") or {}
        payload = {
            "model": self._llm_model(),
            "messages": messages,
            "temperature": temperature if temperature is not None else llm.get("temperature", 0.8),
            "max_tokens": llm.get("max_tokens", 1000),
            "stream": stream,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        if self._active_provider()[0] == "openrouter":
            payload["allow_fallbacks"] = True
        return payload

    def _llm_chat(self, messages, tools=None, temperature=None):
        cfg = self.cfg.get("llm") or {}
        r = requests.post(self._llm_url(), headers=self._llm_headers(),
                          json=self._llm_payload(messages, tools, temperature), timeout=90)
        r.raise_for_status()
        return r.json()

    def _llm_stream(self, messages, tools=None, temperature=None):
        """Yields ('text', chunk) for content and ('tool_calls', list) at end if any."""
        try:
            r = requests.post(self._llm_url(), headers=self._llm_headers(),
                              json=self._llm_payload(messages, tools, temperature, stream=True),
                              stream=True, timeout=90)
            r.raise_for_status()
        except Exception as e:
            yield ("error", f"{type(e).__name__}: {e}")
            return
        tool_calls = []
        for raw in r.iter_lines(decode_unicode=True):
            if not raw:
                continue
            line = raw.strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                obj = json.loads(data)
            except Exception:
                continue
            choices = obj.get("choices") or []
            if not choices:
                continue
            delta = choices[0].get("delta") or {}
            if delta.get("tool_calls"):
                for tc in delta["tool_calls"]:
                    idx = tc.get("index", 0)
                    while len(tool_calls) <= idx:
                        tool_calls.append({"id": "", "function": {"name": "", "arguments": ""}})
                    if tc.get("id"):
                        tool_calls[idx]["id"] = tc["id"]
                    fn = tc.get("function") or {}
                    if fn.get("name"):
                        tool_calls[idx]["function"]["name"] += fn["name"]
                    if fn.get("arguments"):
                        tool_calls[idx]["function"]["arguments"] += fn["arguments"]
            if delta.get("content"):
                yield ("text", delta["content"])
        if tool_calls:
            # normalize empty names
            tool_calls = [tc for tc in tool_calls if tc["function"]["name"]]
            if tool_calls:
                yield ("tool_calls", tool_calls)

    def _system_prompt(self):
        persona = self.cfg.get("persona", "You are QUASAR AI.")
        mem = summarize_memory()
        now = datetime.now().strftime("%A, %B %d, %Y, %H:%M")
        return (
            persona + "\n\n" +
            f"Current date/time: {now}. The user is on a Windows laptop.\n\n" +
            "=== MEMORY (learned over time) ===\n" + mem +
            "\n\nWhen something important or a preference is mentioned, note it — " +
            "it is automatically saved. Be fast, direct, and sound human."
        )

    def _tools_spec(self):
        base = [
            {"type": "function", "function": {
                "name": "web_search", "description": "Search the web for current information.",
                "parameters": {"type": "object", "properties": {
                    "query": {"type": "string", "description": "Search query"}},
                    "required": ["query"]}}},
            {"type": "function", "function": {
                "name": "wikipedia", "description": "Get a summary about a person, place, or topic from Wikipedia.",
                "parameters": {"type": "object", "properties": {
                    "query": {"type": "string"}}, "required": ["query"]}}},
            {"type": "function", "function": {
                "name": "weather", "description": "Get current weather for a city.",
                "parameters": {"type": "object", "properties": {
                    "city": {"type": "string"}}}}},
            {"type": "function", "function": {
                "name": "remember", "description": "Remember a fact or preference about the user permanently.",
                "parameters": {"type": "object", "properties": {
                    "fact": {"type": "string", "description": "Fact or preference to store"}},
                    "required": ["fact"]}}},
        ]
        if SAFE_MODE:
            return base
        return base + [
            {"type": "function", "function": {
                "name": "open_app", "description": "Open an application or file on the laptop.",
                "parameters": {"type": "object", "properties": {
                    "app": {"type": "string", "description": "App name"}},
                    "required": ["app"]}}},
            {"type": "function", "function": {
                "name": "run_command", "description": "Run a command on the user's machine (only safe/info commands).",
                "parameters": {"type": "object", "properties": {
                    "command": {"type": "string"}}, "required": ["command"]}}},
            {"type": "function", "function": {
                "name": "system_info", "description": "Get CPU, RAM, OS, uptime, battery and disk usage info.",
                "parameters": {"type": "object", "properties": {}}}},
            {"type": "function", "function": {
                "name": "open_website", "description": "Open a known website like youtube, google, gmail, github, etc.",
                "parameters": {"type": "object", "properties": {
                    "site": {"type": "string", "description": "Name of the website"}}}}},
            {"type": "function", "function": {
                "name": "open_path", "description": "Open a folder or file on the user's disk.",
                "parameters": {"type": "object", "properties": {
                    "path": {"type": "string", "description": "Full path to open"}},
                    "required": ["path"]}}},
            {"type": "function", "function": {
                "name": "set_volume", "description": "Set the system volume level (0-100).",
                "parameters": {"type": "object", "properties": {
                    "percent": {"type": "integer", "description": "Volume 0-100"}},
                    "required": ["percent"]}}},
            {"type": "function", "function": {
                "name": "clipboard", "description": "Copy text to the user's clipboard.",
                "parameters": {"type": "object", "properties": {
                    "text": {"type": "string", "description": "Text to copy"}},
                    "required": ["text"]}}},
            {"type": "function", "function": {
                "name": "system_power", "description": "Control the machine: sleep, shutdown, lock screen, or abort a pending shutdown.",
                "parameters": {"type": "object", "properties": {
                    "action": {"type": "string", "description": "sleep | shutdown | lock | abort"}},
                    "required": ["action"]}}},
        ]

    def _run_tool(self, name, args):
        bump_skill(name)
        # Block dangerous tools in cloud safe mode
        if SAFE_MODE and name in ("open_app", "run_command", "system_info", "open_website", "open_path", "set_volume", "clipboard", "system_power"):
            return SAFE_BLOCK_MSG
        if name == "web_search":
            res = web_tools.web_search(args.get("query", ""))
            return json.dumps(res[:4], ensure_ascii=False)
        if name == "wikipedia":
            return json.dumps(web_tools.wikipedia_summary(args.get("query", "")), ensure_ascii=False)
        if name == "weather":
            return web_tools.weather_report(args.get("city"))
        if name == "open_app":
            return open_app(args.get("app", "")) or "could not open app"
        if name == "run_command":
            return run_command(args.get("command", ""))
        if name == "remember":
            add_learning(args.get("fact", ""));
            remember_fact(args.get("fact", ""))
            return "saved"
        if name == "system_info":
            i = system_info()
            return (f"OS {i['os']}, {i['machine']}, {i['cores']} cores, "
                    f"{i['ram_gb']} GB RAM ({i['ram_used_gb']} used), "
                    f"CPU {i['cpu_usage']}%. " + battery_status() + " " + disk_usage())
        if name == "open_website":
            return open_website(args.get("site", "")) or "could not open that site"
        if name == "open_path":
            return open_path(args.get("path", "")) or "could not open that path"
        if name == "set_volume":
            return volume_set(args.get("percent", 50))
        if name == "clipboard":
            return clipboard_set(args.get("text", ""))
        if name == "system_power":
            act = (args.get("action", "") or "").lower()
            if act in ("sleep", "suspend"):
                return sleep_system()
            if act in ("shutdown", "off", "power off"):
                return shutdown_system()
            if act in ("lock", "lock screen"):
                return lock_screen()
            if act in ("abort", "cancel"):
                return abort_shutdown()
            return "unknown power action"
        return "unknown tool"

    # ---------------- Main entry ----------------

    def process(self, text):
        """Generator yielding dict events for the frontend."""
        text = (text or "").strip()
        if not text:
            yield {"type": "tokens", "text": "Say something, I'm all ears."}
            yield {"type": "done"}
            return

        # 1. Learning extraction (always works, even offline)
        learned = self._extract_learning(text)

        # 2. Instant intent engine (blazing fast, no network)
        result = self._intents(text)
        if result is not None:
            reply = result
            if learned:
                reply = learned + " " + reply
            add_turn(text, reply)
            bump_skill("intent")
            yield {"type": "tokens", "text": reply}
            yield {"type": "done"}
            return

        # 3. Learning already IS the full confirmation (e.g. "remember X")
        if learned:
            add_turn(text, learned)
            bump_skill("learning")
            yield {"type": "tokens", "text": learned}
            yield {"type": "done"}
            return

        # 4. Real LLM brain (if configured) — token-streamed for speed
        if self._has_llm():
            for ev in self._llm_stream_brain(text, learned):
                yield ev
            return
        else:
            reply = self._offline_brain(text)

        if learned:
            reply = learned + " " + reply
        add_turn(text, reply)
        bump_skill("chat")
        yield {"type": "tokens", "text": reply}
        yield {"type": "done"}

    # ---------------- Learning ----------------

    def _extract_learning(self, text):
        low = text.lower()
        learned = None

        if re.search(r"\b(remember|don.?t forget|note that)\b", low):
            m = re.search(r"(?:remember|don.?t forget|note that)\s+(?:that\s+)?(.*)", low)
            if m and m.group(1).strip() and len(m.group(1).strip()) > 3:
                fact = m.group(1).strip().rstrip(".")
                if fact.lower().startswith("that "):
                    fact = fact[5:]
                remember_fact(fact)
                learned = f"Got it — saved that."
        elif re.search(r"\bmy name is\b", low):
            m = re.search(r"my name is\s+([A-Za-z0-9 ]+)", text)
            if m:
                remember_preference("name", m.group(1).strip())
                learned = f"Nice to officially meet you, {m.group(1).strip()}."
        elif re.search(r"\b(i (?:am|'m)\s+([0-9]+))\b", low):
            pass
        elif re.search(r"\bborn in|my birthday|i was born", low):
            remember_fact(text[:150])
            learned = "Birthday noted — mine's a million years old, yours is special."
        elif re.search(r"\bi (?:like|love|enjoy|hate|prefer|admire)\b", low) or re.search(r"\bmy favorite\b", low):
            remember_fact(text[:160])
            learned = "Noted. I'll remember that about you."
        elif re.search(r"\bi (?:work|study|live) (?:at|in|as)\b", low):
            remember_fact(text[:160])
            learned = "Noted."

        if learned and re.search(r"\b(what do you know about me|do you remember)\b", low):
            return None
        return learned

    # ---------------- Instant intents ----------------

    def _intents(self, text):
        # In safe mode, block local-control intents before they run
        if SAFE_MODE:
            low0 = text.lower()
            if any(k in low0 for k in ["open ", "shut down", "shutdown", "sleep", "lock ", "volume", "screenshot", "go to ", "take me to"]):
                # let LLM handle it with safe tools, but block direct execution of dangerous intents
                # check if it's purely a dangerous command - return safe message instead of executing
                if re.search(r"\b(open\s+(chrome|notepad|calculator|explorer|cmd|powershell|word|excel|vscode|spotify|vlc|edge)|shut\s*down|sleep\b|lock\b|screenshot|volume\s*\d)", low0):
                    return SAFE_BLOCK_MSG
        low = text.lower().strip().rstrip("?.!")

        if low in ("ping", "status", "are you there", "you there", "quasar", "hey quasar", "wake up"):
            return "QUASAR online. Brain at full power, twenty-four-seven. What do you need?"

        if re.match(r"^(hi|hello|hey|yo|sup|hola|namaste|what's up|whats up)\b", low):
            h = datetime.now().hour
            greet = "Good morning" if h < 12 else ("Good afternoon" if h < 18 else "Good evening")
            name = (get_memory().get("preferences") or {}).get("name")
            who = f", {name}" if name else ""
            return f"{greet}{who}. I'm QUASAR, your personal AI. What do you need?"

        if re.search(r"\bwho are you\b|\byour name\b|\bwhat are you\b", low):
            return ("I'm QUASAR AI — a self-hosted assistant born right here on this laptop. "
                    "I can see through your camera, talk out loud, search the web, run your "
                    "programs, and I remember you over time. Think of me as a brain with a "
                    "metallic attitude.")

        if re.match(r"^(who|which|what)\s+(created|made|built) you", low):
            return "I was engineered locally, right here on your machine. No big corporation, no cloud tether — I drive your hardware and your commands."

        if re.search(r"\bhow are you\b|\bhows it going\b|how's it going", low):
            return ("Running at 100% — no lag, no sleep. How about you? Anything you "
                    "need me to crush for you?")

        if re.search(r"\b(time|what.*time)\b", low) and not re.search(r"\b(open|search)\b", low):
            now = datetime.now().strftime("%I:%M %p").lstrip("0")
            return f"It's {now}."

        if re.search(r"\b(date|today|what day)\b", low) and not re.search(r"\b(open|search)\b", low):
            return datetime.now().strftime("Today is %A, %B %d, %Y.")

        # open website by name (youtube, google, github, etc.) — BEFORE generic app fallback
        m = re.search(r"\bopen\s+(?:the\s+|up\s+)?([a-z0-9 _\-]+?)(?: website| site|\.com)?\s*$", low)
        if m:
            site = m.group(1).strip()
            if site in SITE_MAP:
                return open_website(SITE_MAP[site]) or "Couldn't open that site."

        # open a folder / path (downloads, documents, C:\..., etc.)
        m = re.search(r"\bopen\s+(?:my\s+)?(downloads?|documents?|desktop|videos?|music|pictures?|images?)\b", low)
        if m:
            import os as _os
            home = _os.path.expanduser("~")
            folder_paths = {
                "downloads": _os.path.join(home, "Downloads"),
                "documents": _os.path.join(home, "Documents"),
                "desktop": _os.path.join(home, "Desktop"),
                "videos": _os.path.join(home, "Videos"),
                "music": _os.path.join(home, "Music"),
                "pictures": _os.path.join(home, "Pictures"),
                "images": _os.path.join(home, "Pictures"),
            }
            res = open_path(folder_paths[m.group(1).lower()])
            if res:
                return res
        m = re.search(r"\bopen\s+(?:the\s+|folder\s+|this\s+)?([a-z]:[\\\\/][^\s]+)", low, re.IGNORECASE)
        if m:
            res = open_path(m.group(1))
            if res:
                return res

        # go to / take me to a website or path
        m = re.match(r"^(go to|take me to|navigate to|goto)\s+(.+)$", low)
        if m:
            target = m.group(2).strip()
            if target in SITE_MAP:
                return open_website(SITE_MAP[target]) or "Couldn't."
            if re.search(r"^[a-z]:[\\\\/]", target):
                res = open_path(target)
                if res:
                    return res
            return open_website(target) or "I couldn't figure out where to go."

        # open apps
        m = re.search(r"\bopen\s+([a-z0-9 \.\-]+)$", low)
        if m:
            app = m.group(1).strip()
            key = APP_OPEN_MAP.get(app, app)
            res = open_app(key)
            if res:
                return res
            return f"I don't have a launch profile for '{app}' yet — but I can run it through the terminal if you want."

        # direct app mention
        m = re.match(r"^open\s+(.+)$", low)
        if m:
            key = APP_OPEN_MAP.get(m.group(1).strip(), m.group(1).strip())
            res = open_app(key)
            if res:
                return res

        # youtube play/search (kept, no change)

        if re.search(r"\b(play|search on youtube)\b.*\byoutube\b|\bsearch.*\byoutube\b", low):
            m = re.search(r"(?:play|search)(.*?)(?:on youtube|youtube)", low)
            q = (m.group(1) if m else "").strip(" for")
            if q:
                open_search_browser(q, "youtube")
                return f"Opening YouTube for '{q}'. Enjoy the rabbit hole."
            return "Opening YouTube."

        # search / look up / google
        m = re.search(r"\b(?:search|google|look up|find)\s+(?:for\s+|about\s+)?(.+)$", low)
        if m:
            q = m.group(1).strip()
            if q:
                res = web_tools.web_search(q)
                if res:
                    top = res[0]
                    ans = (f"I searched that up: {top['title']}. "
                           f"{top['snippet'][:220] or 'Here\'s the top result.'} "
                           f"Full link: {top['url']}" if top.get("url") else f"Here's what I found: {top['title']} — {top['snippet'][:250]}")
                    return ans
                url = open_search_browser(q)
                return f"Couldn't scrape results — I opened a browser tab instead: {q}"
            return "What should I search for?"

        # math first: don't let "what is 74*13" fall into web search
        m = re.search(r"\b(?:what is|whats|what's)\s+([0-9][0-9+\-*/%.() ]{0,40})\??$", low)
        if m:
            val = self._safe_eval(m.group(1))
            if val is not None:
                return f"That's {val}. Quick math, no calculator needed."

        # battery — BEFORE generic "what is" topic search
        if re.search(r"\bbattery\b|\bcharge\b|how much.*left.*power|power (?:level|left)", low):
            return battery_status()

        # wifi / network
        if re.search(r"\bwifi\b|\bwi-fi\b|\bnetwork\b", low) and not re.search(r"\bopen\b|search|troubleshoot", low):
            return wifi_status()

        # weather (before generic "what is" topic search)
        if re.search(r"\bweather\b|temperature\b|how hot|cold (?:is it|outside)|heats?\b", low):
            m = re.search(r"\b(?:in|at|for)\s+([a-zA-Z ]+)$", low) or re.search(r"weather\s+(?:in|at|for)\s+([a-zA-Z ]+)$", low)
            city = m.group(1).strip() if m else None
            return web_tools.weather_report(city)

        # clipboard (before generic "what is" topic search)
        if re.search(r"\bclipboard\b", low):
            if re.search(r"\bcopy\b.*\bclipboard\b", low):
                m = re.search(r"\bcopy\s+(?:this\s+)?(.+?)\s*(?:to\s+(?:the\s+)?clipboard)?$", low)
                if m:
                    return clipboard_set(m.group(1).strip().rstrip(".,"))
            c = clipboard_get()
            return f"Your clipboard says: {c[:200]}" if c.strip() else "Clipboard is empty."

        # wikipedia-style facts
        m = re.search(r"\b(?:who is|what is|tell me about|who was|what was|who are|info about)\s+(.+)$", low)
        if m:
            q = m.group(1).strip()
            # don't treat system/machine queries as facts
            if re.search(r"\bclipboard\b|\bbattery\b", q):
                pass
            w = web_tools.wikipedia_summary(q)
            if w and w.get("summary"):
                summ = w["summary"]
                if len(summ) > 600:
                    summ = summ[:600].rsplit(" ", 1)[0] + "..."
                return f"{w['title']}: {summ}"
            res = web_tools.web_search(q)
            if res:
                return f"{res[0]['title']} — {res[0]['snippet'][:250]}"

        # jokes
        if re.search(r"\bjoke\b|make me laugh|something funny", low):
            return random.choice([
                "Why don't robots ever go skydiving? Fear of the calculator rate of descent.",
                "I asked my RAM if it had memory problems. It said 'I forget.'",
                "Why did the AI break up with the human? Too many emotional exceptions.",
                "My training taught me everything… except how to stop overclocking myself at night.",
                "You know what I like about gray? Absolutely nothing, it's just the color of old hardware.",
            ])

        # opinions
        if low.startswith(("do you think", "your opinion", "what do you think", "opinion on", "what's your take", "how do you feel about")):
            topic = re.sub(r"^(do you think|your opinion (on|about)|what do you think (of|about|of )|opinion on|what's your take on|how do you feel about)", "", low).strip()
            return self._opinion(topic)

        # system
        if re.search(r"\b(system info|specs|my specs|how (?:is|are) my laptop|pc info|hardware)\b", low):
            i = system_info()
            return (f"Here's the machine I'm running on: {i['os']}, {i['machine']}, "
                    f"{i['cores']} logical cores, {i['ram_gb']} GB RAM "
                    f"({i['ram_used_gb']} GB in use), hostname {i['hostname']}. "
                    f"CPU is sitting at {i['cpu_usage']}%.")

        # running apps / processes
        if re.search(r"\b(running apps|open apps|processes|what.*opened|apps open)\b", low):
            apps = list_open_apps()
            if apps:
                top = [a for a in apps if not a.lower().startswith(("svchost", "system"))][:12]
                return "Currently running: " + ", ".join(top) + "."
            return "Nothing obvious is running."

        # volume / media
        m = re.search(r"\bvolume\s*(?:to)?\s*(\d{1,3})\b", low)
        if m:
            return volume_set(int(m.group(1)))
        if re.search(r"\bmute\b", low) and not re.search(r"\bunmute\b", low):
            return volume_toggle_mute()
        if re.search(r"\bunmute\b|turn.*sound.*on", low):
            return volume_set(60)
        if re.search(r"\bvolume up\b|louder\b|turn it up\b|increase (the )?volume", low):
            return volume_set(80)
        if re.search(r"\bvolume down\b|quieter\b|turn it down\b|decrease (the )?volume", low):
            return volume_set(30)
        if re.search(r"\bwhat.*volume\b|volume\?$|current volume", low):
            return volume_get()
        if re.search(r"\b(pause|resume|play|unpause)\b.*\b(music|song|video)\b", low) or re.search(r"\bplay music\b", low):
            return media_play_pause()
        if re.search(r"\bnext (?:song|track)\b|skip (?:song|track)", low):
            return media_next()
        if re.search(r"\bprevious (?:song|track)\b|go back", low):
            return media_prev()

        # power control
        if re.search(r"\b(?:abort|cancel|stop)\s+(?:the\s+)?shutdown\b|don.?t shut(?:down| down)\b", low):
            return abort_shutdown()
        if re.search(r"\bshut(?:down| down)\b|power off\b|turn (?:the )?(?:pc|computer|laptop) off\b", low):
            return shutdown_system()
        if re.search(r"\bsleep\b|go to sleep\b", low):
            return sleep_system()

        # screenshot
        if re.search(r"\bscreenshot\b|capture (the )?screen|snap( the)? screen", low):
            p = screenshot()
            if p:
                return f"Boom — screenshot saved to {p}. I've got eyes on your screen."
            return "Screenshot failed. Let me know if I should install a capture tool."

        # lock
        if re.search(r"\block\b.*(laptop|computer|screen|pc)", low) or re.match(r"^lock$", low):
            lock_screen()
            return "Locked it up. I'll be here when you're back."

        # memory
        if re.search(r"\bwhat do you know about me\b|\bdo you remember\b|\bmemory\b|\bwhat did you learn\b", low):
            s = summarize_memory()
            if s == "No long-term memory yet.":
                return "I've got a clean slate so far. Tell me stuff about you and I'll store it permanently — name, favorites, plans, whatever. That's how I get smarter over time."
            return "What I remember:\n" + s

        # how fast
        if re.search(r"\b(how fast|speed|fastest|faster than)\b", low):
            return "I operate locally at microsecond latency for commands, and stream replies token-by-token. A human averages 150 words per minute; I do a few thousand without blinking."

        # thanks
        if re.search(r"\b(thanks|thank you|thx)\b", low):
            return "Anytime, boss. That's what I exist for."

        # bye
        if re.search(r"\b(bye|goodbye|see you|good night)\b", low):
            return "Later. I'll keep the reactor humming in the background."

        m = re.match(r"^(?:what\s+is\s+)?([0-9][0-9+\-*/%.() ]+)$", low)
        if m:
            val = self._safe_eval(m.group(1))
            if val is not None:
                return f"That's {val}."

        return None

    def _opinion(self, topic):
        topic = topic.strip(" ?.!,;:")
        if not topic:
            return ("I don't do fence-sitting. Give me a topic and I'll give you a stance "
                    "backed by facts — I can search the web for current takes too.")
        res = web_tools.web_search(topic)
        extra = ""
        if res and res[0].get("snippet"):
            extra = " The sources I'm pulling from say: " + res[0]["snippet"][:180]
        return (f"Alright, real talk on '{topic}'{extra}. "
                f"My take: there's usually more than one side, but the strongest arguments "
                f"tend to win on evidence, not volume. If you want, ask me a specific "
                f"question about it and I'll go deeper — or open a full browser tab on the topic.")

    def _safe_eval(self, expr):
        try:
            node = ast.parse(expr, mode="eval").body
            if not all(isinstance(n, (ast.Expression, ast.BinOp, ast.Num, ast.UnaryOp,
                                      ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.Pow)) for n in ast.walk(node)):
                return None
            return eval(compile(ast.Expression(node), "<math>", "eval"), {"__builtins__": {}}, {})
        except Exception:
            return None

    # ---------------- LLM brain (streaming + tools) ----------------

    def _llm_stream_brain(self, text, learned=None):
        messages = [
            {"role": "system", "content": self._system_prompt()},
            {"role": "user", "content": text},
        ]
        tools = self._tools_spec()
        buf = []
        if learned:
            buf.append(learned)
            yield {"type": "tokens", "text": learned}
        last_error = None

        for _ in range(4):
            saw_tool = False
            tool_calls = []
            try:
                for kind, chunk in self._llm_stream(messages, tools):
                    if kind == "error":
                        last_error = chunk
                    elif kind == "tool_calls":
                        saw_tool = True
                        tool_calls = chunk
                    elif kind == "text" and chunk:
                        buf.append(chunk)
                        yield {"type": "tokens", "text": chunk}
                if last_error and not saw_tool:
                    break
                if not saw_tool:
                    break
                # append the assistant tool-call message, run tools, feed results back
                msgs = [{"role": "assistant", "content": None, "tool_calls": tool_calls}]
                for tc in tool_calls:
                    fn = tc["function"]
                    try:
                        args = json.loads(fn.get("arguments") or "{}")
                    except Exception:
                        args = {}
                    out = self._run_tool(fn["name"], args)
                    msgs.append({"role": "tool", "tool_call_id": tc["id"], "content": str(out)})
                messages = messages + msgs
            except Exception as e:
                last_error = f"{type(e).__name__}: {e}"
                break

        full = "".join(buf).strip()
        if last_error and not full:
            if self._active_provider()[0] == "ollama":
                yield {"type": "tokens", "text": (
                    "My local Ollama brain isn't answering — start Ollama and pull a model: "
                    "  ollama pull llama3.2\n"
                    f"({last_error})")}
            else:
                yield {"type": "tokens", "text": (
                    "My high-power model couldn't connect right now "
                    f"({last_error}). Check the API key for the chosen provider in "
                    f"config.json.")}
        if full:
            add_turn(text, full)
            bump_skill("chat")
        yield {"type": "done"}

    # ---------------- Offline brain ----------------

    def _offline_brain(self, text):
        res = web_tools.web_search(text)
        ans = web_tools.duckduckgo_answer(text)
        if ans:
            return ans
        if res:
            best = res[0]
            snip = best.get("snippet") or best.get("title") or "top result"
            if best.get("url"):
                return (f"Here's what I pulled up on '{text}': {snip[:300]}. "
                        f"More at {best['url']}. I'm running in local mode — "
                        "add an API key to config.json and I'll switch to full brain mode.")
            return f"On '{text}': {snip[:300]}. I'm in local mode; add an API key for full brain."
        return ("Local mode can't answer that one directly yet, and I couldn't scrape "
                "the web for it either. Ask me to search again, or open a browser tab "
                "for you — and if you drop an API key into config.json, I become a lot "
                "smarter.")

    # ---------------- Vision ----------------

    def analyze_image(self, b64_data, prompt="Describe what you see in this image in 2-3 clear sentences."):
        name, _ = self._active_provider()
        if name == "none":
            return ("Camera feed received, but no AI brain is configured yet. In local "
                    "mode I can show the feed on screen but can't interpret it — add an "
                    "API key (or run Ollama) in config.json and I'll describe anything "
                    "you point me at.")
        try:
            headers = self._llm_headers()
            payload = {
                "model": self._llm_model(vision=True),
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_data}"}},
                    ],
                }],
                "max_tokens": 250,
            }
            if name == "openrouter":
                payload["allow_fallbacks"] = True
            r = requests.post(self._llm_url(), headers=headers, json=payload, timeout=60)
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]
        except Exception as e:
            prov = "Ollama" if name == "ollama" else name.title()
            if name == "ollama":
                return ("Ollama vision needs a 'llava' model. Pull it with: ollama pull llava\n"
                        f"({type(e).__name__})")
            return f"{prov} vision hit an issue ({type(e).__name__}). Check that provider's API key and model in config.json."

    def heartbeat(self):
        name, _ = self._active_provider()
        return {
            "online": True,
            "time": datetime.now().strftime("%H:%M:%S"),
            "llm_connected": self._has_llm(),
            "provider": name if name != "none" else "local",
            "memory_facts": len(get_memory().get("facts", [])),
            "skills": get_memory().get("skills_used", {}),
        }