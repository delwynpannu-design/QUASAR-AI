import os
import subprocess
import platform
import shutil
import psutil
import socket

WINDOWS = platform.system() == "Windows"

APP_MAP = {
    "chrome": ["chrome.exe", "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
               "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe"],
    "edge": ["msedge.exe", "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
             "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe"],
    "firefox": ["firefox.exe", "C:\\Program Files\\Mozilla Firefox\\firefox.exe"],
    "notepad": ["notepad.exe"],
    "calculator": ["calc.exe"],
    "paint": ["mspaint.exe"],
    "cmd": ["cmd.exe"],
    "terminal": ["wt.exe", "cmd.exe"],
    "powershell": ["powershell.exe"],
    "explorer": ["explorer.exe"],
    "task manager": ["taskmgr.exe"],
    "control panel": ["control.exe"],
    "settings": ["ms-settings:"],
    "camera": ["microsoft.windows.camera:"],
    "word": ["WINWORD.EXE", "C:\\Program Files\\Microsoft Office\\root\\Office16\\WINWORD.EXE"],
    "excel": ["EXCEL.EXE", "C:\\Program Files\\Microsoft Office\\root\\Office16\\EXCEL.EXE"],
    "powerpoint": ["POWERPNT.EXE", "C:\\Program Files\\Microsoft Office\\root\\Office16\\POWERPNT.EXE"],
    "vscode": ["Code.exe", "C:\\Microsoft VS Code\\Code.exe",
               "C:\\Users\\%USER%\\AppData\\Local\\Programs\\Microsoft VS Code\\Code.exe"],
    "spotify": ["Spotify.exe"],
    "vlc": ["vlc.exe"],
    "snipping tool": ["snippingtool.exe"],
    "on-screen keyboard": ["osk.exe"],
    "whatsapp": ["WhatsApp.exe"],
    "telegram": ["Telegram.exe"],
    "discord": ["Discord.exe", "DiscordPTB.exe"],
    "zoom": ["Zoom.exe"],
    "steam": ["steam.exe"],
    "obs": ["obs64.exe"],
    "brave": ["brave.exe"],
    "opera": ["opera.exe"],
    "epic games": ["EpicGamesLauncher.exe"],
    "recycle bin": ["explorer.exe", "shell:RecycleBinFolder"],
    "this pc": ["explorer.exe"],
    "mail": ["outlook.exe", "HxMail.exe"],
    "calendar": ["outlook.exe"],
}


def _find_exe(candidates):
    for c in candidates:
        if "%USER%" in c:
            c = c.replace("%USER%", os.getenv("USERNAME", ""))
        if os.path.exists(c):
            return c
    name = candidates[0]
    found = shutil.which(name)
    if found:
        return found
    return None


def open_app(name):
    name_l = name.lower().strip()
    if name_l in APP_MAP:
        path = _find_exe(APP_MAP[name_l])
        if path:
            try:
                if path.startswith("ms-"):
                    subprocess.Popen(["explorer.exe", path])
                else:
                    subprocess.Popen([path])
                return f"Opening {name}."
            except Exception as e:
                return f"Couldn't open {name}: {e}"
        return f"I couldn't find {name} on this machine, sorry."
    app = shutil.which(name_l)
    if app:
        subprocess.Popen([app])
        return f"Opening {name}."
    if os.path.exists(name):
        os.startfile(name)
        return f"Opening {name}."
    return None


def run_command(command, timeout=30):
    try:
        proc = subprocess.run(
            command, shell=True, capture_output=True, text=True, timeout=timeout
        )
        out = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        if not out and err:
            return err[:500]
        return out[:1500] if out else "(no output)"
    except subprocess.TimeoutExpired:
        return "Command timed out."
    except Exception as e:
        return f"Command failed: {e}"


def launch_async(command):
    try:
        subprocess.Popen(command, shell=True, stdin=None, stdout=None, stderr=None,
                         close_fds=True)
        return "Done."
    except Exception as e:
        return f"Failed: {e}"


def open_search_browser(query, engine="google"):
    urls = {
        "google": "https://www.google.com/search?q=",
        "bing": "https://www.bing.com/search?q=",
        "duckduckgo": "https://duckduckgo.com/?q=",
        "youtube": "https://www.youtube.com/results?search_query=",
        "github": "https://github.com/search?q=",
    }
    base = urls.get(engine, urls["google"])
    url = base + quote_plus(query)
    browser = APP_MAP.get("edge", ["msedge.exe"])
    path = _find_exe(browser) or "start"
    if path == "start":
        os.system(f'start "" "{url}"')
    else:
        subprocess.Popen([path, url])
    return url


def quote_plus(s):
    from urllib.parse import quote_plus as qp
    return qp(s)


def system_info():
    info = {
        "os": f"{platform.system()} {platform.release()}",
        "machine": platform.machine(),
        "hostname": socket.gethostname(),
        "cpu": platform.processor() or "CPU",
        "cores": psutil.cpu_count(logical=True),
        "ram_gb": round(psutil.virtual_memory().total / 1e9, 1),
        "ram_used_gb": round(psutil.virtual_memory().used / 1e9, 1),
        "cpu_usage": psutil.cpu_percent(interval=0.3),
    }
    return info


def list_open_apps():
    names = set()
    for p in psutil.process_iter(["name"]):
        try:
            names.add(p.info["name"])
        except Exception:
            pass
    return sorted(n for n in names if n)


def screenshot(path=None):
    if not path:
        path = os.path.join(os.environ.get("TEMP", "."), "quasar_shot.png")
    try:
        import mss
        with mss.mss() as sct:
            sct.shot(output=path)
        return path
    except ImportError:
        try:
            from PIL import ImageGrab
            ImageGrab.grab().save(path)
            return path
        except ImportError:
            ps = run_command("powershell -command \"Add-Type -AssemblyName System.Windows.Forms,System.Drawing; $b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds; $bmp=New-Object System.Drawing.Bitmap($b.Width,$b.Height); $g=[System.Drawing.Graphics]::FromImage($bmp); $g.CopyFromScreen($b.Location,[System.Drawing.Point]::Empty,$b.Size); $bmp.Save('" + path + "')\"")
            return path if os.path.exists(path) else None


def volume_set(percent):
    percent = max(0, min(100, int(percent)))
    scaled = int(percent * 655.35)
    ps = (
        "$p='[DllImport(\\\"winmm.dll\\\")] public static extern int waveOutSetVolume(IntPtr hwo, uint dwVolume);';"
        f"Add-Type -Name WinMM -Namespace W -MemberDefinition $p;"
        f"[W.WinMM]::waveOutSetVolume([IntPtr]::Zero, ({scaled} -shl 16) -bor {scaled})"
    )
    run_command(f'powershell -command "{ps}"')
    return f"Volume set to {percent}%."


def volume_get():
    ps = run_command(
        'powershell -command "$p=\'[DllImport(\\\"winmm.dll\\\")] public static extern int waveOutGetVolume(IntPtr hwo, out uint dwVolume);\';'
        'Add-Type -Name WinMM2 -Namespace W -MemberDefinition $p;'
        '$v=0; [W.WinMM2]::waveOutGetVolume([IntPtr]::Zero,[ref]$v)|Out-Null;'
        '$l=$v -band 0xffff; [math]::Round($l/655.35)"'
    )
    for tok in ps.split():
        try:
            pct = float(tok)
            return f"Volume is at {int(round(pct))}%."
        except Exception:
            continue
    return "Can't read the current volume level."


def clipboard_set(text):
    try:
        run_command(f'powershell -command "Set-Clipboard -Value \'{text.replace(chr(39), chr(39)+chr(39))}\'"')
        return "Copied to your clipboard."
    except Exception:
        return "Couldn't write to clipboard."


def clipboard_get():
    return run_command('powershell -command "Get-Clipboard"')


def media_next():
    run_command('powershell -command "$p=\'[DllImport(\\\"user32.dll\\\")] public static extern void keybd_event(byte bVk, byte bScan, uint dwFlags, UIntPtr dwExtraInfo);\';Add-Type -Name MMKeys -Namespace W -MemberDefinition $p;[W.MMKeys]::keybd_event(0xB0,0,0,[UIntPtr]::Zero)"')
    return "Next track."


def media_prev():
    run_command('powershell -command "$p=\'[DllImport(\\\"user32.dll\\\")] public static extern void keybd_event(byte bVk, byte bScan, uint dwFlags, UIntPtr dwExtraInfo);\';Add-Type -Name MMKeys2 -Namespace W -MemberDefinition $p;[W.MMKeys2]::keybd_event(0xB1,0,0,[UIntPtr]::Zero)"')
    return "Previous track."


def media_play_pause():
    run_command('powershell -command "$p=\'[DllImport(\\\"user32.dll\\\")] public static extern void keybd_event(byte bVk, byte bScan, uint dwFlags, UIntPtr dwExtraInfo);\';Add-Type -Name MMKeys3 -Namespace W -MemberDefinition $p;[W.MMKeys3]::keybd_event(0xB3,0,0,[UIntPtr]::Zero)"')
    return "Toggled play/pause."


def volume_toggle_mute():
    run_command('powershell -command "$p=\'[DllImport(\\\"user32.dll\\\")] public static extern void keybd_event(byte bVk, byte bScan, uint dwFlags, UIntPtr dwExtraInfo);\';Add-Type -Name MMKeys4 -Namespace W -MemberDefinition $p;[W.MMKeys4]::keybd_event(0xAD,0,0,[UIntPtr]::Zero)"')
    return "Toggled mute."


def sleep_system():
    run_command("rundll32.exe powrprof.dll,SetSuspendState 0,1,0")
    return "Putting the machine to sleep."


def shutdown_system():
    run_command("shutdown /s /t 15")
    return "Shutting down in 15 seconds. Say the word if you want me to abort."


def abort_shutdown():
    run_command("shutdown /a")
    return "Aborted the shutdown."


def wifi_toggle():
    run_command('powershell -command "netsh interface set interface Wi-Fi disabled"')
    return "Toggled Wi-Fi."


def lock_screen():
    run_command("rundll32.exe user32.dll,LockWorkStation")
    return "Locked."


def battery_status():
    try:
        b = psutil.sensors_battery()
        if b is None:
            return "No battery detected — you're on desktop power, I think."
        pct = b.percent
        state = "charging" if b.power_plugged else "on battery"
        return f"Battery at {pct:.0f}%, {state}."
    except Exception as e:
        return f"Couldn't read battery: {e}"


def wifi_status():
    ps = run_command('powershell -command "(netsh wlan show interfaces | Select-String \'SSID|Signal|State\') -replace \'\\s+\',\' \'"', timeout=15)
    if "SSID" not in ps:
        return "No Wi-Fi network connected right now — check your connection."
    return ps


def disk_usage():
    try:
        c = psutil.disk_usage("C:")
        return (f"C: drive — {c.used / 1e9:.0f} GB used of {c.total / 1e9:.0f} GB "
                f"({c.percent:.0f}% full), {c.free / 1e9:.0f} GB free.")
    except Exception as e:
        return f"Couldn't read disk: {e}"


def open_path(path):
    """Open a folder / drive path in Explorer."""
    try:
        p = os.path.expandvars(os.path.expanduser(path))
        if os.path.isdir(p):
            os.startfile(p)
            return f"Opened the folder: {p}"
        if os.path.isfile(p):
            os.startfile(p)
            return f"Opened the file: {p}"
        parent, name = os.path.split(p.rstrip("\\/"))
        hit = None
        if parent and os.path.isdir(parent):
            hit = os.path.join(parent, name)
        if hit and os.path.exists(hit):
            os.startfile(hit)
            return f"Opened: {hit}"
        return None
    except Exception as e:
        return f"Couldn't open that path: {e}"


def open_website(site):
    """Open a known website. Returns a human confirmation string."""
    base = {
        "youtube": "https://youtube.com", "google": "https://google.com",
        "gmail": "https://mail.google.com", "mail": "https://mail.google.com",
        "github": "https://github.com", "twitter": "https://x.com",
        "x": "https://x.com", "instagram": "https://instagram.com",
        "facebook": "https://facebook.com", "netflix": "https://netflix.com",
        "whatsapp": "https://web.whatsapp.com", "maps": "https://maps.google.com",
        "maps google": "https://maps.google.com", "amazon": "https://amazon.com",
        "flipkart": "https://flipkart.com", "spotify": "https://open.spotify.com",
        "linkedin": "https://linkedin.com", "reddit": "https://reddit.com",
        "chess": "https://chess.com", "chatgpt": "https://chatgpt.com",
        "weather": "https://wttr.in", "news": "https://news.google.com",
        "sports": "https://www.espn.com",
    }
    key = site.lower().strip()
    url = base.get(key)
    if not url:
        for k, u in base.items():
            if k in key:
                url = u
                break
    if not url:
        return None
    browser = APP_MAP.get("edge", ["msedge.exe"])
    path = _find_exe(browser) or "start"
    if path == "start":
        os.system(f'start "" "{url}"')
    else:
        subprocess.Popen([path, url])
    return f"Opening {site}."
