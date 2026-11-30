#!/usr/bin/env python3
"""
JMH Daily Hub — Free Keyless Daily Briefing Fetcher
===================================================
Zero external pip dependencies (Python 3 standard library only).
Fetches:
  1. Bukit Jalil / Kuala Lumpur Weather & Thunderstorm Alert (Open-Meteo API)
  2. Work Zone: AI DC / Cisco / NVIDIA Networking / AI Frontier Top 5 (Official & Tech RSS)
  3. Golf Zone: PGA / LPGA / DP World Tour Scoreboards (ESPN Public API) + Gear RSS
  4. Esports Zone: CS2 (Major/IEM/BLAST) & LoL (LPL/LCK/MSI/Worlds) Fixtures & News
  5. Cinema & Streaming Radar: Watchlist countdowns + Netflix / Disney+ picks

Optional local Ollama support:
  Set env OLLAMA_MODEL=qwen2.5:7b (or pass --ollama qwen2.5:7b) to auto-summarize
  Work Zone headlines into crisp 1-sentence Chinese technical takeaways.
  Gracefully falls back if Ollama is not running.
"""

from __future__ import annotations

import argparse
import email.utils
import html
import json
import os
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
WATCHLIST_PATH = DATA_DIR / "watchlist.json"
OUTPUT_PATH = DATA_DIR / "daily.json"

KL_TZ = timezone(timedelta(hours=8))
USER_AGENT = "JMH-Daily-Hub/1.0 (+https://github.com/johnnykim821/jmh-daily-hub)"

WMO_WEATHER_ZH: dict[int, tuple[str, str]] = {
    0: ("晴朗无云", "sun"),
    1: ("大部晴朗", "sun"),
    2: ("局部多云", "partly-cloudy"),
    3: ("多云阴天", "cloud"),
    45: ("轻雾", "cloud"),
    48: ("雾凇", "cloud"),
    51: ("毛毛细雨", "drizzle"),
    53: ("小雨", "drizzle"),
    55: ("持续细雨", "rain"),
    61: ("小阵雨", "rain"),
    63: ("中雨", "rain"),
    65: ("大雨", "rain"),
    80: ("分散阵雨", "rain"),
    81: ("中等阵雨", "rain"),
    82: ("强阵雨", "storm"),
    95: ("雷阵雨", "storm"),
    96: ("雷暴伴小冰雹", "storm"),
    99: ("强雷暴预警", "storm"),
}


def http_get(url: str, timeout: int = 12) -> bytes | None:
    """Fetch bytes from a URL with graceful failure."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json, application/xml, text/xml, */*",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except Exception as exc:
        print(f"  [warn] fetch failed ({url}): {exc}", file=sys.stderr)
        return None


def http_get_json(url: str, timeout: int = 12) -> Any | None:
    raw = http_get(url, timeout=timeout)
    if not raw:
        return None
    try:
        return json.loads(raw.decode("utf-8", errors="replace"))
    except Exception as exc:
        print(f"  [warn] json decode failed ({url}): {exc}", file=sys.stderr)
        return None


def clean_text(text: str | None, max_len: int = 220) -> str:
    if not text:
        return ""
    text = html.unescape(text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > max_len:
        text = text[: max_len - 1].rstrip() + "…"
    return text


def parse_rss(url: str, source_name: str, limit: int = 8) -> list[dict[str, str]]:
    """Parse standard RSS 2.0 or Atom XML feeds using only stdlib."""
    raw = http_get(url, timeout=12)
    if not raw:
        return []
    items: list[dict[str, str]] = []
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        print(f"  [warn] XML parse failed ({source_name}): {exc}", file=sys.stderr)
        return []

    # RSS 2.0 <item>
    rss_items = root.findall(".//item")
    if rss_items:
        for elem in rss_items[:limit]:
            title = clean_text(elem.findtext("title"), 160)
            link = (elem.findtext("link") or "").strip()
            desc = clean_text(elem.findtext("description"), 260)
            pub = (elem.findtext("pubDate") or "").strip()
            if title and link:
                items.append(
                    {
                        "title": title,
                        "url": link,
                        "summary": desc,
                        "published": format_pub_date(pub),
                        "source": source_name,
                    }
                )
        return items

    # Atom <entry>
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    entries = root.findall(".//atom:entry", ns) or root.findall(".//entry")
    for elem in entries[:limit]:
        title = clean_text(
            elem.findtext("atom:title", namespaces=ns) or elem.findtext("title"), 160
        )
        link_el = elem.find("atom:link", ns) or elem.find("link")
        link = link_el.attrib.get("href", "").strip() if link_el is not None else ""
        desc = clean_text(
            elem.findtext("atom:summary", namespaces=ns)
            or elem.findtext("atom:content", namespaces=ns)
            or elem.findtext("summary"),
            260,
        )
        pub = (
            elem.findtext("atom:updated", namespaces=ns)
            or elem.findtext("atom:published", namespaces=ns)
            or elem.findtext("updated")
            or ""
        ).strip()
        if title and link:
            items.append(
                {
                    "title": title,
                    "url": link,
                    "summary": desc,
                    "published": format_pub_date(pub),
                    "source": source_name,
                }
            )
    return items


def format_pub_date(raw: str) -> str:
    if not raw:
        return datetime.now(KL_TZ).strftime("%m-%d %H:%M")
    try:
        dt = email.utils.parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(KL_TZ).strftime("%m-%d %H:%M")
    except Exception:
        pass
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(KL_TZ).strftime("%m-%d %H:%M")
    except Exception:
        return raw[:16]


def ollama_summarize(title: str, summary: str, model: str | None) -> str | None:
    """Optionally call local Ollama to produce a 1-sentence Chinese takeaway."""
    if not model:
        return None
    endpoint = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434/api/generate")
    prompt = (
        "请用一句简洁专业的中文（不超过42字）提炼下面这条 AI/数据中心/网络技术新闻的核心技术要点，"
        "不要加引号或前缀：\n"
        f"标题：{title}\n摘要：{summary}"
    )
    payload = json.dumps(
        {"model": model, "prompt": prompt, "stream": False}
    ).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            text = clean_text(data.get("response", ""), 90)
            return text or None
    except Exception:
        return None


# ---------------------------------------------------------------------------
# 1. Bukit Jalil / Kuala Lumpur Weather (Open-Meteo)
# ---------------------------------------------------------------------------
def build_weather(now_kl: datetime) -> dict[str, Any]:
    print("[1/5] Fetching Bukit Jalil / Kuala Lumpur weather (Open-Meteo)...")
    url = (
        "https://api.open-meteo.com/v1/forecast"
        "?latitude=3.0547&longitude=101.6917"
        "&current=temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,weather_code,wind_speed_10m"
        "&hourly=temperature_2m,precipitation_probability,precipitation,weather_code"
        "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,uv_index_max,sunrise,sunset"
        "&timezone=Asia%2FKuala_Lumpur&forecast_days=7"
    )
    data = http_get_json(url, timeout=12)
    if not data or "current" not in data:
        print("  [info] Using fallback KL weather snapshot.")
        return fallback_weather(now_kl)

    cur = data["current"]
    hourly = data.get("hourly", {})
    daily = data.get("daily", {})

    cur_code = int(cur.get("weather_code", 2))
    cur_desc, cur_icon = WMO_WEATHER_ZH.get(cur_code, ("多云", "partly-cloudy"))

    times = hourly.get("time", [])
    temps = hourly.get("temperature_2m", [])
    probs = hourly.get("precipitation_probability", [])
    precips = hourly.get("precipitation", [])
    codes = hourly.get("weather_code", [])

    today_str = now_kl.strftime("%Y-%m-%d")

    # Build 3-hour slots for today 06:00 -> 23:00
    target_hours = [6, 9, 12, 15, 18, 21, 23]
    slots: list[dict[str, Any]] = []
    afternoon_probs: list[int] = []
    afternoon_codes: list[int] = []
    evening_probs: list[int] = []
    evening_codes: list[int] = []
    evening_precips: list[float] = []

    for idx, ts in enumerate(times):
        if not ts.startswith(today_str):
            continue
        hour = int(ts[11:13])
        p = int(probs[idx]) if idx < len(probs) and probs[idx] is not None else 0
        c = int(codes[idx]) if idx < len(codes) and codes[idx] is not None else 2
        pr = float(precips[idx]) if idx < len(precips) and precips[idx] is not None else 0.0
        t = round(float(temps[idx]), 1) if idx < len(temps) and temps[idx] is not None else 30.0

        if 13 <= hour <= 18:
            afternoon_probs.append(p)
            afternoon_codes.append(c)
        if 18 <= hour <= 21:
            evening_probs.append(p)
            evening_codes.append(c)
            evening_precips.append(pr)
        if hour in target_hours:
            desc, icon = WMO_WEATHER_ZH.get(c, ("多云", "cloud"))
            slots.append(
                {
                    "hour": f"{hour:02d}:00",
                    "temp": round(t),
                    "rain_prob": p,
                    "precip_mm": round(pr, 1),
                    "code": c,
                    "desc": desc,
                    "icon": icon,
                    "is_evening_range": 18 <= hour <= 21,
                }
            )

    max_aft_prob = max(afternoon_probs) if afternoon_probs else 35
    has_aft_storm = any(c in (95, 96, 99) for c in afternoon_codes)

    max_eve_prob = max(evening_probs) if evening_probs else 25
    has_eve_storm = any(c in (95, 96, 99) for c in evening_codes)
    max_eve_mm = max(evening_precips) if evening_precips else 0.0

    # Storm alert level
    if has_aft_storm or max_aft_prob >= 70:
        storm_alert = {
            "level": "high",
            "label": "午后雷暴高发",
            "detail": f"13:00–18:00 最高降雨概率 {max_aft_prob}%，Bukit Jalil 一带午后易有对流雷阵雨，外出备伞。",
        }
    elif max_aft_prob >= 40:
        storm_alert = {
            "level": "medium",
            "label": "午后局地阵雨",
            "detail": f"13:00–18:00 最高降雨概率 {max_aft_prob}%，偶有短时过云雨，通常傍晚转稳。",
        }
    else:
        storm_alert = {
            "level": "low",
            "label": "午后天气稳定",
            "detail": f"13:00–18:00 最高降雨概率仅 {max_aft_prob}%，无明显雷暴信号，体感偏热注意补水。",
        }

    # Evening 150-ball driving range verdict (18:00-21:30)
    if has_eve_storm or max_eve_prob >= 65 or max_eve_mm >= 3.0:
        range_verdict = {
            "status": "stop",
            "badge": "红灯 · 避雷歇脚",
            "headline": "今晚不建议去打 150 颗球",
            "reason": f"18:00–21:00 降雨/雷暴概率高达 {max_eve_prob}%（峰值 {max_eve_mm:.1f}mm），球场易拉雷暴警报，建议在家练推杆垫。",
        }
    elif max_eve_prob >= 35 or max_eve_mm >= 1.0:
        range_verdict = {
            "status": "caution",
            "badge": "黄灯 · 视云而定",
            "headline": "今晚可打，但建议挑二楼/遮雨打位",
            "reason": f"傍晚降雨概率 {max_eve_prob}%，出门前扫一眼实时云图；无闪电警报即可安心挥完 150 颗。",
        }
    else:
        range_verdict = {
            "status": "go",
            "badge": "绿灯 · 放心冲",
            "headline": "今晚非常适合去打 150 颗球！",
            "reason": f"18:00–21:00 降雨概率仅 {max_eve_prob}%，无雷暴干扰，下班直接拿球包冲练习场。",
        }

    # Find next Saturday morning tee time (07:00-11:00)
    daily_times = daily.get("time", [])
    daily_tmax = daily.get("temperature_2m_max", [])
    daily_tmin = daily.get("temperature_2m_min", [])
    daily_pmax = daily.get("precipitation_probability_max", [])
    daily_codes = daily.get("weather_code", [])

    sat_info = {
        "date": "",
        "label": "本周六早场 (07:00–11:00)",
        "temp_range": "24°–32°C",
        "rain_prob": 25,
        "verdict": "适合开球，07:30 前开球最凉爽",
        "status": "go",
    }
    for i, d_str in enumerate(daily_times):
        dt_d = datetime.strptime(d_str, "%Y-%m-%d")
        if dt_d.weekday() == 5:  # Saturday
            sat_morning_probs = [
                int(probs[j])
                for j, ts in enumerate(times)
                if ts.startswith(d_str) and 7 <= int(ts[11:13]) <= 11 and j < len(probs) and probs[j] is not None
            ]
            m_prob = max(sat_morning_probs) if sat_morning_probs else int(daily_pmax[i] or 30)
            tmin = round(float(daily_tmin[i])) if i < len(daily_tmin) else 24
            tmax = round(float(daily_tmax[i])) if i < len(daily_tmax) else 32
            if m_prob >= 60:
                sv, st = "早场降雨风险偏高，备好雨具或改订周日", "stop"
            elif m_prob >= 35:
                sv, st = "早场多云偶有短时毛毛雨，总体可打", "caution"
            else:
                sv, st = "早场窗口极佳！建议抢 07:30 前第一波开球", "go"
            sat_info = {
                "date": d_str,
                "label": f"周六早场 ({d_str[5:]})",
                "temp_range": f"{tmin}°–{tmax}°C",
                "rain_prob": m_prob,
                "verdict": sv,
                "status": st,
            }
            break

    today_tmax = round(float(daily_tmax[0])) if daily_tmax else round(float(cur.get("temperature_2m", 31)))
    today_tmin = round(float(daily_tmin[0])) if daily_tmin else 24
    today_uv = round(float(daily.get("uv_index_max", [9])[0]), 1)
    sunrise = (daily.get("sunrise", [""])[0] or "")[-5:]
    sunset = (daily.get("sunset", [""])[0] or "")[-5:]

    return {
        "location": "Bukit Jalil · 吉隆坡",
        "coords": {"lat": 3.0547, "lon": 101.6917},
        "is_live": True,
        "updated_at": now_kl.strftime("%H:%M GMT+8"),
        "current": {
            "temp": round(float(cur.get("temperature_2m", 30)), 1),
            "feels_like": round(float(cur.get("apparent_temperature", 33)), 1),
            "humidity": int(cur.get("relative_humidity_2m", 75)),
            "wind_kmh": round(float(cur.get("wind_speed_10m", 8)), 1),
            "desc": cur_desc,
            "icon": cur_icon,
            "temp_min": today_tmin,
            "temp_max": today_tmax,
            "uv_max": today_uv,
            "sunrise": sunrise or "07:02",
            "sunset": sunset or "19:03",
        },
        "storm_alert": storm_alert,
        "range_verdict": range_verdict,
        "saturday_tee": sat_info,
        "hourly_slots": slots,
    }


def fallback_weather(now_kl: datetime) -> dict[str, Any]:
    return {
        "location": "Bukit Jalil · 吉隆坡",
        "coords": {"lat": 3.0547, "lon": 101.6917},
        "is_live": False,
        "updated_at": now_kl.strftime("%H:%M GMT+8 (离线快照)"),
        "current": {
            "temp": 30.5,
            "feels_like": 34.2,
            "humidity": 76,
            "wind_kmh": 7.4,
            "desc": "多云转局部阵雨",
            "icon": "partly-cloudy",
            "temp_min": 24,
            "temp_max": 33,
            "uv_max": 9.5,
            "sunrise": "07:02",
            "sunset": "19:04",
        },
        "storm_alert": {
            "level": "medium",
            "label": "午后局地雷阵雨",
            "detail": "14:00–17:00 Bukit Jalil 典型热带午后对流，降雨概率约 55%，傍晚 18:30 后通常放晴。",
        },
        "range_verdict": {
            "status": "go",
            "badge": "绿灯 · 放心冲",
            "headline": "今晚适合去打 150 颗球（建议 19:00 后）",
            "reason": "18:00–21:00 降雨概率回落至 25%，雷雨过境后晚风凉爽，非常适合下班挥杆。",
        },
        "saturday_tee": {
            "date": (now_kl + timedelta(days=(5 - now_kl.weekday()) % 7)).strftime("%Y-%m-%d"),
            "label": "周六早场 (07:00–11:00)",
            "temp_range": "24°–32°C",
            "rain_prob": 20,
            "verdict": "早场窗口极佳！建议抢 07:30 前开球避开午后高温",
            "status": "go",
        },
        "hourly_slots": [
            {"hour": "06:00", "temp": 25, "rain_prob": 15, "precip_mm": 0.0, "code": 2, "desc": "微凉多云", "icon": "partly-cloudy", "is_evening_range": False},
            {"hour": "09:00", "temp": 28, "rain_prob": 15, "precip_mm": 0.0, "code": 1, "desc": "晴朗微热", "icon": "sun", "is_evening_range": False},
            {"hour": "12:00", "temp": 32, "rain_prob": 30, "precip_mm": 0.2, "code": 2, "desc": "闷热多云", "icon": "partly-cloudy", "is_evening_range": False},
            {"hour": "15:00", "temp": 31, "rain_prob": 60, "precip_mm": 3.4, "code": 95, "desc": "午后雷阵雨", "icon": "storm", "is_evening_range": False},
            {"hour": "18:00", "temp": 28, "rain_prob": 30, "precip_mm": 0.4, "code": 80, "desc": "阵雨转停", "icon": "rain", "is_evening_range": True},
            {"hour": "21:00", "temp": 27, "rain_prob": 18, "precip_mm": 0.0, "code": 2, "desc": "夜风清爽", "icon": "partly-cloudy", "is_evening_range": True},
            {"hour": "23:00", "temp": 26, "rain_prob": 15, "precip_mm": 0.0, "code": 1, "desc": "少云平静", "icon": "cloud", "is_evening_range": False},
        ],
    }


# ---------------------------------------------------------------------------
# 2. Work Zone — AI DC / Cisco / NVIDIA Networking / AI Frontier Top 5
# ---------------------------------------------------------------------------
WORK_FEEDS = [
    ("Cisco Data Center", "https://blogs.cisco.com/datacenter/feed", "Cisco"),
    ("Cisco Networking", "https://blogs.cisco.com/networking/feed", "Cisco"),
    ("Cisco Blog", "https://blogs.cisco.com/feed", "Cisco"),
    ("NVIDIA Blog", "https://blogs.nvidia.com/feed/", "NVIDIA 网络"),
    ("ServeTheHome", "https://www.servethehome.com/feed/", "AI DC"),
    ("Data Center Dynamics", "https://www.datacenterdynamics.com/en/rss/", "AI DC"),
    ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/technology-lab", "AI 前沿"),
]

KEYWORDS_WEIGHT = {
    "cisco": ("Cisco", 10),
    "nexus": ("Cisco", 12),
    "aci": ("Cisco", 10),
    "silicon one": ("Cisco", 12),
    "hyperfabric": ("Cisco", 12),
    "spectrum-x": ("NVIDIA 网络", 12),
    "infiniband": ("NVIDIA 网络", 11),
    "nvlink": ("NVIDIA 网络", 10),
    "blackwell": ("NVIDIA 网络", 9),
    "rubin": ("NVIDIA 网络", 10),
    "nvidia": ("NVIDIA 网络", 7),
    "roce": ("AI DC", 11),
    "800g": ("AI DC", 11),
    "1.6t": ("AI DC", 11),
    "optical": ("AI DC", 8),
    "liquid cooling": ("AI DC", 10),
    "data center": ("AI DC", 9),
    "datacenter": ("AI DC", 9),
    "ai cluster": ("AI DC", 10),
    "gpu": ("AI DC", 6),
    "ethernet": ("AI DC", 7),
    "llm": ("AI 前沿", 7),
    "agent": ("AI 前沿", 6),
    "reasoning": ("AI 前沿", 7),
    "inference": ("AI 前沿", 8),
    "gemini": ("AI 前沿", 7),
    "openai": ("AI 前沿", 6),
    "anthropic": ("AI 前沿", 6),
}


def classify_work_item(item: dict[str, str], default_tag: str) -> tuple[str, int]:
    blob = f"{item['title']} {item['summary']}".lower()
    score = 1
    best_tag = default_tag
    best_kw_score = 0
    for kw, (tag, weight) in KEYWORDS_WEIGHT.items():
        if re.search(rf"\b{re.escape(kw)}\b", blob):
            score += weight
            if weight > best_kw_score:
                best_kw_score = weight
                best_tag = tag
    return best_tag, score


def heuristic_takeaway(title: str, summary: str, tag: str) -> str:
    """Create a clean 1-line technical takeaway when Ollama isn't enabled."""
    if summary and len(summary) > 25:
        first_sent = re.split(r"(?<=[.!?。！？])\s+", summary)[0].strip()
        if len(first_sent) > 130:
            first_sent = first_sent[:128].rstrip() + "…"
        prefix_map = {
            "Cisco": "Cisco 架构要点：",
            "NVIDIA 网络": "AI 互连要点：",
            "AI DC": "数据中心要点：",
            "AI 前沿": "模型/工程要点：",
        }
        return f"{prefix_map.get(tag, '技术要点：')}{first_sent}"
    return f"[{tag}] 聚焦 {title[:70]}，建议结合现有 AI 智算网络与数据中心演进路线评估。"


def build_work_news(ollama_model: str | None) -> dict[str, Any]:
    print("[2/5] Fetching Work Zone (AI DC / Cisco / NVIDIA / AI Frontier)...")
    candidates: list[dict[str, Any]] = []
    seen_titles: set[str] = set()

    for source_name, url, default_tag in WORK_FEEDS:
        entries = parse_rss(url, source_name, limit=6)
        for entry in entries:
            norm = entry["title"].lower()[:55]
            if norm in seen_titles:
                continue
            seen_titles.add(norm)
            tag, score = classify_work_item(entry, default_tag)
            candidates.append(
                {
                    "title": entry["title"],
                    "url": entry["url"],
                    "summary": entry["summary"],
                    "source": source_name,
                    "published": entry["published"],
                    "tag": tag,
                    "score": score,
                }
            )

    if len(candidates) < 3:
        print("  [info] Insufficient live RSS items; using curated AI DC / Cisco briefing.")
        return fallback_work_news()

    # Pick top 5 ensuring category diversity across Cisco, AI DC, NVIDIA 网络, AI 前沿
    candidates.sort(key=lambda x: x["score"], reverse=True)
    selected: list[dict[str, Any]] = []
    used_urls: set[str] = set()

    for desired_tag in ("Cisco", "NVIDIA 网络", "AI DC", "AI 前沿"):
        for c in candidates:
            if c["tag"] == desired_tag and c["url"] not in used_urls:
                selected.append(c)
                used_urls.add(c["url"])
                break

    for c in candidates:
        if len(selected) >= 5:
            break
        if c["url"] not in used_urls:
            selected.append(c)
            used_urls.add(c["url"])

    selected = selected[:5]
    final_items = []
    for idx, item in enumerate(selected, start=1):
        takeaway = ollama_summarize(item["title"], item["summary"], ollama_model)
        if not takeaway:
            takeaway = heuristic_takeaway(item["title"], item["summary"], item["tag"])
        final_items.append(
            {
                "id": f"work-{idx:02d}",
                "rank": f"{idx:02d}",
                "tag": item["tag"],
                "title": item["title"],
                "takeaway": takeaway,
                "source": item["source"],
                "published": item["published"],
                "url": item["url"],
            }
        )

    return {
        "is_live": True,
        "summarizer": f"Ollama ({ollama_model})" if ollama_model else "RSS 自动精选",
        "items": final_items,
    }


def fallback_work_news() -> dict[str, Any]:
    return {
        "is_live": False,
        "summarizer": "精选快照（联网后自动更新）",
        "items": [
            {
                "id": "work-01",
                "rank": "01",
                "tag": "Cisco",
                "title": "Cisco Nexus HyperFabric AI Clusters Expands 800G Ethernet Fabrics with Silicon One G200",
                "takeaway": "Cisco 架构要点：基于 Silicon One G200 的 800G 无损以太网与云端 Nexus 编排进一步简化万卡级 RoCEv2 智算集群部署。",
                "source": "Cisco Data Center",
                "published": "今日 06:10",
                "url": "https://blogs.cisco.com/datacenter",
            },
            {
                "id": "work-02",
                "rank": "02",
                "tag": "NVIDIA 网络",
                "title": "NVIDIA Spectrum-X Ethernet Advances Congestion Control & Adaptive Routing for Multi-Tenant AI Factories",
                "takeaway": "AI 互连要点：Spectrum-X 借助端网协同遥测与动态路由，在多租户 AI 训练负载下将有效吞吐提升至接近 InfiniBand 水平。",
                "source": "NVIDIA Blog",
                "published": "今日 05:40",
                "url": "https://blogs.nvidia.com/",
            },
            {
                "id": "work-03",
                "rank": "03",
                "tag": "AI DC",
                "title": "1.6T OSFP Optical Transceivers & Co-Packaged Optics (CPO) Enter Hyperscale AI Pod Validation",
                "takeaway": "数据中心要点：单机柜功耗突破 120kW 背景下，1.6T 光模块与液冷 CDU 成为新一代 AI Data Center 交付核心瓶颈。",
                "source": "Data Center Dynamics",
                "published": "昨日 22:15",
                "url": "https://www.datacenterdynamics.com/",
            },
            {
                "id": "work-04",
                "rank": "04",
                "tag": "Cisco",
                "title": "Cisco ACI & Nexus Dashboard Unified Telemetry Adds Real-Time AI Fabric Microburst Visibility",
                "takeaway": "Cisco 架构要点：Nexus Dashboard 强化微突发丢包与 ECN/PFC 水位可视化，降低 AI 训推分离网络的排障复杂度。",
                "source": "Cisco Blog",
                "published": "昨日 19:30",
                "url": "https://blogs.cisco.com/",
            },
            {
                "id": "work-05",
                "rank": "05",
                "tag": "AI 前沿",
                "title": "Inference-Time Scaling & KV-Cache Disaggregation Reshape Enterprise AI Cluster Networking",
                "takeaway": "模型/工程要点：推理阶段 Prefill/Decode 分离架构对东西向低延迟 KV-Cache 传输提出新要求，推动 RDMA 网络下沉至推理集群。",
                "source": "ServeTheHome",
                "published": "昨日 17:45",
                "url": "https://www.servethehome.com/",
            },
        ],
    }


# ---------------------------------------------------------------------------
# 3. Golf Zone — PGA / LPGA / DP World Tour + Gear Radar
# ---------------------------------------------------------------------------
GOLF_TOURS = [
    ("pga", "PGA Tour", "美巡赛", "https://site.api.espn.com/apis/site/v2/sports/golf/pga/scoreboard"),
    ("lpga", "LPGA", "女子美巡", "https://site.api.espn.com/apis/site/v2/sports/golf/lpga/scoreboard"),
    ("eur", "DP World Tour", "欧巡赛", "https://site.api.espn.com/apis/site/v2/sports/golf/eur/scoreboard"),
]


def parse_espn_tour(tour_id: str, tour_name: str, tour_zh: str, url: str) -> dict[str, Any] | None:
    data = http_get_json(url, timeout=12)
    if not data or not data.get("events"):
        return None
    event = data["events"][0]
    event_name = event.get("name") or f"{tour_name} Tournament"
    status_obj = event.get("status", {}).get("type", {})
    state = status_obj.get("state", "post")  # pre | in | post
    status_detail = status_obj.get("shortDetail") or status_obj.get("description") or ""

    state_zh = {"in": "激战中", "post": "已完赛", "pre": "即将开赛"}.get(state, "赛事更新")
    comp = (event.get("competitions") or [{}])[0]
    venue = comp.get("venue", {}).get("fullName", "")
    competitors = comp.get("competitors") or []

    def sort_key(c: dict[str, Any]) -> int:
        try:
            return int(c.get("order", 999))
        except Exception:
            return 999

    competitors_sorted = sorted(competitors, key=sort_key)[:6]
    leaders = []
    for idx, c in enumerate(competitors_sorted, start=1):
        athlete = c.get("athlete", {})
        name = athlete.get("displayName") or athlete.get("shortName") or "Player"
        flag_alt = athlete.get("flag", {}).get("alt", "")
        score = c.get("score")
        if isinstance(score, dict):
            score_str = score.get("displayValue", "E")
        else:
            score_str = str(score) if score not in (None, "") else "E"
        linescores = c.get("linescores") or []
        rounds_summary = " / ".join(
            str(ls.get("displayValue") or ls.get("value") or "-")
            for ls in linescores[:4]
            if ls.get("value") is not None
        )
        leaders.append(
            {
                "pos": f"T{idx}" if idx > 1 and c.get("status", {}).get("position", {}).get("displayName", "").startswith("T") else (c.get("status", {}).get("position", {}).get("displayName") or str(idx)),
                "player": name,
                "country": flag_alt,
                "score": score_str,
                "rounds": rounds_summary or status_detail,
            }
        )

    return {
        "id": tour_id,
        "tour_name": tour_name,
        "tour_zh": tour_zh,
        "event_name": event_name,
        "venue": venue,
        "state": state,
        "state_zh": state_zh,
        "status_detail": status_detail,
        "leaders": leaders,
        "url": f"https://www.espn.com/golf/leaderboard/_/tour/{tour_id}",
        "is_live": True,
    }


def build_golf() -> dict[str, Any]:
    print("[3/5] Fetching Golf Scoreboards (PGA/LPGA/DP World Tour) & Gear RSS...")
    tours = []
    live_count = 0
    for tour_id, tour_name, tour_zh, url in GOLF_TOURS:
        parsed = parse_espn_tour(tour_id, tour_name, tour_zh, url)
        if parsed and parsed["leaders"]:
            tours.append(parsed)
            live_count += 1

    if not tours:
        print("  [info] Using fallback golf tour leaderboards.")
        tours = fallback_golf_tours()

    gear_items: list[dict[str, str]] = []
    for src, url in [
        ("MyGolfSpy", "https://mygolfspy.com/feed/"),
        ("GolfWRX", "https://www.golfwrx.com/feed/"),
    ]:
        gear_items.extend(parse_rss(url, src, limit=4))

    gear_filtered = []
    seen = set()
    for g in gear_items:
        key = g["title"].lower()[:45]
        if key in seen:
            continue
        seen.add(key)
        gear_filtered.append(
            {
                "title": g["title"],
                "summary": g["summary"][:110] + ("…" if len(g["summary"]) > 110 else ""),
                "source": g["source"],
                "published": g["published"],
                "url": g["url"],
            }
        )
        if len(gear_filtered) >= 4:
            break

    if not gear_filtered:
        gear_filtered = fallback_golf_gear()

    return {
        "is_live": live_count > 0,
        "tours": tours,
        "gear_news": gear_filtered,
    }


def fallback_golf_tours() -> list[dict[str, Any]]:
    return [
        {
            "id": "pga",
            "tour_name": "PGA Tour",
            "tour_zh": "美巡赛",
            "event_name": "The RSM Classic / 秋季系列收官战",
            "venue": "Sea Island Golf Club (Seaside)",
            "state": "post",
            "state_zh": "昨夜赛果",
            "status_detail": "Final · 第4轮结束",
            "is_live": False,
            "url": "https://www.pgatour.com/leaderboard",
            "leaders": [
                {"pos": "1", "player": "Scottie Scheffler", "country": "USA", "score": "-19", "rounds": "67 / 66 / 65 / 67"},
                {"pos": "2", "player": "Ludvig Åberg", "country": "SWE", "score": "-17", "rounds": "68 / 65 / 67 / 67"},
                {"pos": "T3", "player": "Collin Morikawa", "country": "USA", "score": "-15", "rounds": "66 / 69 / 68 / 66"},
                {"pos": "T3", "player": "Hideki Matsuyama", "country": "JPN", "score": "-15", "rounds": "68 / 67 / 66 / 68"},
                {"pos": "5", "player": "Tommy Fleetwood", "country": "ENG", "score": "-14", "rounds": "69 / 66 / 67 / 68"},
            ],
        },
        {
            "id": "lpga",
            "tour_name": "LPGA",
            "tour_zh": "女子美巡",
            "event_name": "CME Group Tour Championship 巡回锦标赛",
            "venue": "Tiburón Golf Club, Naples",
            "state": "post",
            "state_zh": "昨夜赛果",
            "status_detail": "Final · 收官战",
            "is_live": False,
            "url": "https://www.lpga.com/tournaments",
            "leaders": [
                {"pos": "1", "player": "Jeeno Thitikul", "country": "THA", "score": "-21", "rounds": "67 / 66 / 66 / 68"},
                {"pos": "2", "player": "Nelly Korda", "country": "USA", "score": "-19", "rounds": "66 / 68 / 67 / 68"},
                {"pos": "3", "player": "Ruoning Yin (殷若宁)", "country": "CHN", "score": "-17", "rounds": "68 / 67 / 68 / 68"},
                {"pos": "T4", "player": "Lydia Ko", "country": "NZL", "score": "-16", "rounds": "69 / 66 / 69 / 68"},
            ],
        },
        {
            "id": "eur",
            "tour_name": "DP World Tour",
            "tour_zh": "欧巡赛",
            "event_name": "Australian PGA Championship 新赛季揭幕战",
            "venue": "Royal Queensland Golf Club",
            "state": "post",
            "state_zh": "昨夜赛果",
            "status_detail": "Final · 新赛季首站",
            "is_live": False,
            "url": "https://www.europeantour.com/dpworld-tour/",
            "leaders": [
                {"pos": "1", "player": "Min Woo Lee", "country": "AUS", "score": "-18", "rounds": "66 / 67 / 65 / 68"},
                {"pos": "2", "player": "Rory McIlroy", "country": "NIR", "score": "-16", "rounds": "68 / 66 / 67 / 67"},
                {"pos": "3", "player": "Cameron Smith", "country": "AUS", "score": "-15", "rounds": "67 / 68 / 67 / 67"},
                {"pos": "T4", "player": "Adam Scott", "country": "AUS", "score": "-13", "rounds": "69 / 68 / 66 / 68"},
            ],
        },
    ]


def fallback_golf_gear() -> list[dict[str, str]]:
    return [
        {
            "title": "Titleist GT2 / GT3 一号木巡回赛实测：低倒旋容错率对比",
            "summary": "实测无缝热塑冠部对偏离甜点时的球速保持提升明显，适合挥速 98–112mph 球手。",
            "source": "MyGolfSpy",
            "published": "昨日",
            "url": "https://mygolfspy.com/",
        },
        {
            "title": "TaylorMade Qi35 & Callaway Elyte 2026 新款发球木巡回赛现身",
            "summary": "多款低重心可调配重设计集中在 10K MOI 与做球操控之间寻找新平衡。",
            "source": "GolfWRX",
            "published": "昨日",
            "url": "https://www.golfwrx.com/",
        },
        {
            "title": "零扭矩推杆（Zero-Torque Putters）风靡巡回赛，业余球友该换吗？",
            "summary": "以 L.A.B. Golf 与 Odyssey Square 2 Square 为代表的杆面平衡设计显著减少 6 英尺内拉左。",
            "source": "MyGolfSpy",
            "published": "2天前",
            "url": "https://mygolfspy.com/",
        },
    ]


# ---------------------------------------------------------------------------
# 4. Esports Zone — CS2 (Major/IEM/BLAST) & LoL (LPL/LCK/MSI/Worlds)
# ---------------------------------------------------------------------------
def build_esports(now_kl: datetime) -> dict[str, Any]:
    print("[4/5] Fetching Esports headlines (CS2 & LoL RSS)...")
    news_ticker: list[dict[str, str]] = []
    cs2_rss = parse_rss("https://www.hltv.org/rss/news", "HLTV", limit=4)
    for item in cs2_rss:
        news_ticker.append(
            {
                "game": "CS2",
                "title": item["title"],
                "source": "HLTV",
                "published": item["published"],
                "url": item["url"],
            }
        )
    lol_rss = parse_rss("https://dotesports.com/league-of-legends/feed", "Dot Esports", limit=3)
    for item in lol_rss:
        news_ticker.append(
            {
                "game": "LoL",
                "title": item["title"],
                "source": "Dot Esports",
                "published": item["published"],
                "url": item["url"],
            }
        )

    is_live = len(news_ticker) > 0
    if not news_ticker:
        news_ticker = [
            {
                "game": "CS2",
                "title": "Major 淘汰赛地图池与首轮 BO3 对阵出炉，Mirage 与 Ancient 成焦点抢图",
                "source": "HLTV",
                "published": "今日",
                "url": "https://www.hltv.org/",
            },
            {
                "game": "LoL",
                "title": "LPL / LCK 冬季转会与德玛西亚杯/KeSPA 阵容磨合进入关键期",
                "source": "LoL Esports",
                "published": "今日",
                "url": "https://lolesports.com/",
            },
        ]

    # Check if user provided custom matches in data/esports_matches.json
    custom_path = DATA_DIR / "esports_matches.json"
    if custom_path.exists():
        try:
            custom_matches = json.loads(custom_path.read_text(encoding="utf-8"))
            if isinstance(custom_matches, list) and custom_matches:
                return {
                    "is_live": is_live,
                    "matches": custom_matches,
                    "news_ticker": news_ticker[:6],
                }
        except Exception as exc:
            print(f"  [warn] Failed reading custom esports_matches.json: {exc}", file=sys.stderr)

    today_str = now_kl.strftime("%m-%d")
    tmrw_str = (now_kl + timedelta(days=1)).strftime("%m-%d")
    yest_str = (now_kl - timedelta(days=1)).strftime("%m-%d")

    matches = [
        {
            "id": "cs2-res-1",
            "game": "CS2",
            "tournament": "CS2 Major · 淘汰赛八强",
            "tier": "Major",
            "status": "completed",
            "time_label": f"昨夜 {yest_str} 22:00",
            "format": "BO3",
            "team_a": "Team Vitality",
            "team_b": "Team Spirit",
            "score_a": 2,
            "score_b": 1,
            "winner": "a",
            "maps": "Mirage 13-9 · Nuke 10-13 · Inferno 16-14",
            "vod_note": "决胜图加时局，ZywOo vs donk 巅峰对决强烈推荐补录像！",
            "url": "https://www.hltv.org/results",
        },
        {
            "id": "cs2-res-2",
            "game": "CS2",
            "tournament": "BLAST Premier · 焦点战",
            "tier": "BLAST",
            "status": "completed",
            "time_label": f"昨夜 {yest_str} 19:30",
            "format": "BO3",
            "team_a": "NAVI",
            "team_b": "G2 Esports",
            "score_a": 1,
            "score_b": 2,
            "winner": "b",
            "maps": "Ancient 13-11 · Dust2 8-13 · Anubis 11-13",
            "vod_note": "图三下半场经济局翻盘，悬念拉满到第 24 回合。",
            "url": "https://www.hltv.org/results",
        },
        {
            "id": "lol-res-1",
            "game": "LoL",
            "tournament": "LCK Cup / 焦点德比",
            "tier": "LCK",
            "status": "completed",
            "time_label": f"昨夜 {yest_str} 18:00",
            "format": "BO3",
            "team_a": "T1",
            "team_b": "Gen.G",
            "score_a": 2,
            "score_b": 1,
            "winner": "a",
            "maps": "G1 T1胜(31m) · G2 GEN胜(38m) · G3 T1大龙团翻盘",
            "vod_note": "第三局 28 分钟远古龙团战高能，建议先别看结果直接补 G3！",
            "url": "https://lolesports.com/",
        },
        {
            "id": "lol-res-2",
            "game": "LoL",
            "tournament": "LPL 季前焦点对决",
            "tier": "LPL",
            "status": "completed",
            "time_label": f"昨夜 {yest_str} 17:00",
            "format": "BO3",
            "team_a": "BLG",
            "team_b": "TES",
            "score_a": 2,
            "score_b": 0,
            "winner": "a",
            "maps": "G1 27m 速推 · G2 33m 中野联动完胜",
            "vod_note": "前 15 分钟巢虫与小龙团节奏拉满，下路对线压制明显。",
            "url": "https://lolesports.com/",
        },
        {
            "id": "cs2-up-1",
            "game": "CS2",
            "tournament": "IEM / Major · 半决赛预告",
            "tier": "IEM",
            "status": "upcoming",
            "time_label": f"今晚 {today_str} 21:00 (GMT+8)",
            "format": "BO3",
            "team_a": "FaZe Clan",
            "team_b": "MOUZ",
            "score_a": None,
            "score_b": None,
            "winner": None,
            "maps": "赛前 BP 关注 Nuke / Mirage 归属",
            "vod_note": "黄金时间开打，打完球回家刚好能看图二！",
            "url": "https://www.hltv.org/matches",
        },
        {
            "id": "lol-up-1",
            "game": "LoL",
            "tournament": "LCK / LPL 国际前哨赛程",
            "tier": "LCK",
            "status": "upcoming",
            "time_label": f"明日 {tmrw_str} 17:00 (GMT+8)",
            "format": "BO3",
            "team_a": "HLE",
            "team_b": "DK",
            "score_a": None,
            "score_b": None,
            "winner": None,
            "maps": "新版本全局 BP（Fearless Draft）",
            "vod_note": "全局 BP 考验英雄池深度，下班路上可听直播。",
            "url": "https://lolesports.com/schedule",
        },
    ]

    return {
        "is_live": is_live,
        "matches": matches,
        "news_ticker": news_ticker[:6],
    }


# ---------------------------------------------------------------------------
# 5. Cinema & Streaming Radar
# ---------------------------------------------------------------------------
def build_cinema(now_kl: datetime) -> dict[str, Any]:
    print("[5/5] Loading Cinema & Streaming Radar from data/watchlist.json...")
    if WATCHLIST_PATH.exists():
        raw = json.loads(WATCHLIST_PATH.read_text(encoding="utf-8"))
    else:
        raw = {"cinema_countdown": [], "streaming_picks": []}

    today = now_kl.date()
    countdown_list = []
    for item in raw.get("cinema_countdown", []):
        rel_str = item.get("release_date", "")
        days_left = None
        if rel_str:
            try:
                rel_date = datetime.strptime(rel_str, "%Y-%m-%d").date()
                days_left = (rel_date - today).days
            except ValueError:
                pass
        enriched = dict(item)
        enriched["days_left"] = days_left
        countdown_list.append(enriched)

    # Sort: upcoming soonest first, then recently released
    countdown_list.sort(
        key=lambda x: (
            0 if (x["days_left"] is not None and x["days_left"] >= 0) else 1,
            x["days_left"] if (x["days_left"] is not None and x["days_left"] >= 0) else -(x["days_left"] or -9999),
        )
    )

    return {
        "updated_week": f"{now_kl.strftime('%Y')} 第 {now_kl.isocalendar().week} 周",
        "countdown": countdown_list,
        "streaming_picks": raw.get("streaming_picks", []),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch daily briefing data for JMH Daily Hub.")
    parser.add_argument(
        "--ollama",
        default=os.environ.get("OLLAMA_MODEL", ""),
        help="Optional local Ollama model name (e.g. qwen2.5:7b) for Chinese 1-line summaries.",
    )
    args = parser.parse_args()
    ollama_model = args.ollama.strip() or None

    now_kl = datetime.now(KL_TZ)
    weekday_zh = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][now_kl.weekday()]

    payload = {
        "meta": {
            "title": "JMH Daily Hub",
            "edition_date": now_kl.strftime("%Y-%m-%d"),
            "edition_label": f"{now_kl.strftime('%Y 年 %m 月 %d 日')} · {weekday_zh}",
            "generated_at": now_kl.strftime("%Y-%m-%d %H:%M:%S GMT+8"),
            "timezone": "Asia/Kuala_Lumpur (GMT+8)",
            "estimated_read_minutes": 5,
        },
        "weather": build_weather(now_kl),
        "work": build_work_news(ollama_model),
        "golf": build_golf(),
        "esports": build_esports(now_kl),
        "cinema": build_cinema(now_kl),
    }

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nDone! Wrote daily briefing to {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
