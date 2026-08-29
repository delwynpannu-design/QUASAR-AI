import asyncio
import base64
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles

from assistant import Assistant

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(BASE, "config.json")
FRONTEND = os.path.join(BASE, "frontend")

# Fast boot: if another QUASAR instance is already serving, just say so.
def _already_running():
    try:
        import urllib.request
        with urllib.request.urlopen("http://127.0.0.1:8000/api/status", timeout=0.5) as r:
            return r.status == 200
    except Exception:
        return False

CONFIG = {}
if os.path.exists(CONFIG_PATH):
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        CONFIG = json.load(f)

# Cloud safety: API key from env overrides config file (never commit secrets)
if os.getenv("OPENROUTER_API_KEY"):
    if "llm" not in CONFIG:
        CONFIG["llm"] = {}
    CONFIG["llm"]["api_key"] = os.getenv("OPENROUTER_API_KEY")
if os.getenv("GROQ_API_KEY") and not CONFIG.get("llm", {}).get("api_key"):
    CONFIG["llm"]["api_key"] = os.getenv("GROQ_API_KEY")

SAFE_MODE = os.getenv("QUASAR_SAFE_MODE", "0") == "1"

app = FastAPI(title="QUASAR AI")
asst = Assistant(CONFIG)


def _mem_stats():
    import psutil
    proc = psutil.Process(os.getpid())
    rss = proc.memory_info().rss / (1024 * 1024)
    sysm = psutil.virtual_memory()
    return {
        "rss_mb": round(rss, 1),
        "system_free_gb": round(sysm.available / 1e9, 2),
        "system_total_gb": round(sysm.total / 1e9, 2),
        "system_used_pct": sysm.percent,
    }


@app.get("/")
async def index():
    return FileResponse(os.path.join(FRONTEND, "index.html"))


@app.get("/api/status")
async def status():
    s = asst.heartbeat()
    s["memory"] = _mem_stats()
    return JSONResponse(s)


@app.get("/api/memory")
async def mem():
    return JSONResponse(_mem_stats())


@app.get("/api/providers")
async def providers():
    return JSONResponse(asst.provider_status())


@app.post("/api/vision")
async def vision(body: dict):
    b64 = body.get("image", "")
    prompt = body.get("prompt", "Describe what you see in 2-3 clear sentences.")
    if not b64:
        return JSONResponse({"reply": "No image received."})
    reply = await asyncio.to_thread(asst.analyze_image, b64, prompt)
    return JSONResponse({"reply": reply})


@app.get("/api/memory")
async def memory():
    from memory_store import get_memory, summarize_memory
    m = get_memory()
    return JSONResponse({"summary": summarize_memory(), "raw": m})


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    await ws.send_json({"type": "welcome", "text": "QUASAR AI reactor online. All systems green."})
    try:
        while True:
            data = await ws.receive_text()
            try:
                payload = json.loads(data)
                text = payload.get("text", "")
            except Exception:
                text = data
            if not text or not text.strip():
                continue
            if text.strip().lower() in ("__status__", "__heartbeat__"):
                await ws.send_json({"type": "status", "data": asst.heartbeat()})
                continue
            for event in asst.process(text):
                await ws.send_json(event)
    except WebSocketDisconnect:
        pass
    except Exception:
        try:
            await ws.close()
        except Exception:
            pass


app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")


def webbrowser_helper(host, port):
    import threading
    import time

    def _open():
        time.sleep(1.2)
        import webbrowser
        try:
            webbrowser.open(f"http://{host}:{port}")
        except Exception:
            pass

    threading.Thread(target=_open, daemon=True).start()


def _lan_ips():
    """IPv4 addresses reachable from other devices on the same network."""
    import socket
    ips = set()
    try:
        import psutil
        for nic, addrs in psutil.net_if_addrs().items():
            if nic.startswith("Loopback"):
                continue
            for a in addrs:
                if a.family == socket.AF_INET:
                    ips.add(a.address)
    except Exception:
        pass
    if not ips:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ips.add(s.getsockname()[0])
            s.close()
        except Exception:
            pass
    return sorted(ips)


if __name__ == "__main__":
    import uvicorn
    # In safe cloud mode, don't check already_running and use PORT env (Render/Railway)
    if not SAFE_MODE and _already_running():
        print("=" * 54)
        print("  QUASAR AI  |  already running on port 8000")
        print("  Opening existing instance...")
        print("=" * 54)
        webbrowser_helper("127.0.0.1", 8000)
        raise SystemExit(0)
    host = os.getenv("HOST") or (CONFIG.get("server") or {}).get("host", "0.0.0.0")
    port = int(os.getenv("PORT") or (CONFIG.get("server") or {}).get("port", 8000))
    print("=" * 54)
    print("  QUASAR AI  |  reactor online")
    print(f"  This PC:  http://127.0.0.1:{port}")
    for ip in _lan_ips():
        print(f"  Phone  :  http://{ip}:{port}   (open this on your phone)")
    print("  Stop: Ctrl+C")
    print("  Say 'quasar' to wake me instantly.")
    print("=" * 54)
    # 0.0.0.0 isn't a valid browser address; always open the local UI on loopback.
    webbrowser_helper("127.0.0.1" if host in ("0.0.0.0", "::") else host, port)
    uvicorn.run(app, host=host, port=port, log_level="warning")