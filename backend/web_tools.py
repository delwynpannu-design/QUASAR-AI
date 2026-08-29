import re
import requests
from urllib.parse import quote_plus

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"}


def web_search(query, limit=5):
    try:
        r = requests.post(
            "https://html.duckduckgo.com/html/",
            data={"q": query},
            headers=UA,
            timeout=12,
        )
        if r.status_code != 200:
            return []
        results = []
        blocks = re.findall(
            r'<a rel="nofollow" class="result__a" href="([^"]+)">(.*?)</a>.*?'
            r'class="result__snippet"[^>]*>(.*?)</a>',
            r.text, re.DOTALL,
        )
        for url, title, snip in blocks[:limit]:
            title = re.sub(r"<[^>]+>", "", title).strip()
            snip = re.sub(r"<[^>]+>", "", snip).strip()
            results.append({"title": title, "url": url, "snippet": snip})
        if not results:
            titles = re.findall(r'class="result__a"[^>]*>(.*?)</a>', r.text, re.DOTALL)
            for t in titles[:limit]:
                results.append({"title": re.sub(r"<[^>]+>", "", t).strip(), "url": "", "snippet": ""})
        return results
    except Exception:
        return []


def wikipedia_summary(query):
    try:
        url = "https://en.wikipedia.org/api/rest_v1/page/summary/" + quote_plus(query.strip())
        r = requests.get(url, headers=UA, timeout=10)
        if r.status_code == 200:
            d = r.json()
            if d.get("type") == "standard":
                return {
                    "title": d.get("title"),
                    "summary": d.get("extract", ""),
                    "url": d.get("content_urls", {}).get("desktop", {}).get("page", ""),
                }
        return None
    except Exception:
        return None


def weather_report(city=None):
    try:
        loc = city or "auto"
        url = f"https://wttr.in/{quote_plus(loc)}?format=j1"
        r = requests.get(url, headers=UA, timeout=10)
        if r.status_code == 200:
            d = r.json()
            cur = d.get("current_condition", [{}])[0]
            area = d.get("nearest_area", [{}])[0]
            name = area.get("areaName", [{}])[0].get("value", city or "your area")
            temp_c = cur.get("temp_C", "?")
            desc = cur.get("weatherDesc", [{}])[0].get("value", "?")
            hum = cur.get("humidity", "?")
            wind = cur.get("windspeedKmph", "?")
            return f"In {name} right now: {desc}, {temp_c}°C, humidity {hum}%, wind {wind} km/h."
    except Exception:
        pass
    return "Couldn't fetch the weather right now. Do you want me to open it in a browser?"


def duckduckgo_answer(query):
    try:
        r = requests.get(
            "https://api.duckduckgo.com/",
            params={"q": query, "format": "json", "no_html": 1, "skip_disambig": 1},
            headers=UA,
            timeout=10,
        )
        if r.status_code == 200:
            d = r.json()
            if d.get("AbstractText"):
                return d["AbstractText"]
            for topic in d.get("RelatedTopics", []):
                if isinstance(topic, dict) and topic.get("Text"):
                    return topic["Text"]
        return None
    except Exception:
        return None


def youtube_search(query):
    url = "https://www.youtube.com/results?search_query=" + quote_plus(query)
    return url


def news_search(query, limit=5):
    return web_search(query + " news", limit)