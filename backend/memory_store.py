import json
import os
import threading
from datetime import datetime

MEMORY_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "memory")
MEMORY_FILE = os.path.join(MEMORY_DIR, "memory.json")
LOG_FILE = os.path.join(MEMORY_DIR, "log.txt")

LOCK = threading.Lock()

DEFAULT_MEMORY = {
    "created": None,
    "facts": [],
    "preferences": {},
    "learnings": [],
    "skills_used": {},
    "last_seen": None,
    "conversation": []
}


def _load():
    if os.path.exists(MEMORY_FILE):
        try:
            with open(MEMORY_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    data = dict(DEFAULT_MEMORY)
    data["created"] = datetime.now().isoformat()
    return data


def _save(data):
    os.makedirs(MEMORY_DIR, exist_ok=True)
    with open(MEMORY_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_memory():
    with LOCK:
        return _load()


def _log(entry):
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now().isoformat()}] {entry}\n")
    except Exception:
        pass


def remember_fact(fact):
    with LOCK:
        m = _load()
        if fact not in m["facts"]:
            m["facts"].append(fact)
            m["last_seen"] = datetime.now().isoformat()
            _save(m)
            _log(f"LEARNED FACT: {fact}")
            return True
    return False


def remember_preference(key, value):
    with LOCK:
        m = _load()
        m["preferences"][key] = value
        m["last_seen"] = datetime.now().isoformat()
        _save(m)
        _log(f"LEARNED PREFERENCE: {key} = {value}")
        return True


def add_learning(learning):
    with LOCK:
        m = _load()
        if learning not in m["learnings"]:
            m["learnings"].append(learning)
            m["last_seen"] = datetime.now().isoformat()
            _save(m)
            _log(f"LEARNED: {learning}")
            return True
    return False


def bump_skill(skill):
    with LOCK:
        m = _load()
        m["skills_used"][skill] = m["skills_used"].get(skill, 0) + 1
        _save(m)


def add_turn(user, ai):
    with LOCK:
        m = _load()
        m["conversation"].append({"u": user, "a": ai, "t": datetime.now().isoformat()})
        m["conversation"] = m["conversation"][-40:]
        m["last_seen"] = datetime.now().isoformat()
        _save(m)


def summarize_memory():
    m = _load()
    parts = []
    if m["facts"]:
        parts.append("Facts about the user: " + "; ".join(m["facts"]))
    if m["preferences"]:
        parts.append("User preferences: " + "; ".join(f"{k}={v}" for k, v in m["preferences"].items()))
    if m["learnings"]:
        parts.append("Things learned over time: " + "; ".join(m["learnings"][-10:]))
    return "\n".join(parts) if parts else "No long-term memory yet."
