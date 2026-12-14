#!/usr/bin/env python3
"""Cloudia Gulf: single-file weather bulletins for Gulf cities.

Open-Meteo (ECMWF + ICON + GFS + CAMS dust) -> LLM (Gemini/OpenAI-compatible) -> Arabic web page.
Only needs: pip install requests markdown
"""
from __future__ import annotations

import argparse, html, json, logging, math, os, sys, time
from datetime import datetime, timezone
from pathlib import Path

import requests

log = logging.getLogger("cloudia")

# ---- Cities: (arabic, english, country, lat, lon, timezone) -------------------------------
CITIES = {
    "qaisumah": ("القيصومة", "Al-Qaysumah", "السعودية", 28.3117, 46.1275, "Asia/Riyadh"),
    "jubail": ("الجبيل", "Jubail", "السعودية", 27.0046, 49.6460, "Asia/Riyadh"),
    "kuwait": ("مدينة الكويت", "Kuwait City", "الكويت", 29.3759, 47.9774, "Asia/Kuwait"),
    "riyadh": ("الرياض", "Riyadh", "السعودية", 24.7136, 46.6753, "Asia/Riyadh"),
    "dammam": ("الدمام", "Dammam", "السعودية", 26.4207, 50.0888, "Asia/Riyadh"),
    "hafar": ("حفر الباطن", "Hafar Al-Batin", "السعودية", 28.4328, 45.9708, "Asia/Riyadh"),
    "doha": ("الدوحة", "Doha", "قطر", 25.2854, 51.5310, "Asia/Qatar"),
    "manama": ("المنامة", "Manama", "البحرين", 26.2235, 50.5876, "Asia/Bahrain"),
    "abudhabi": ("أبوظبي", "Abu Dhabi", "الإمارات", 24.4539, 54.3773, "Asia/Dubai"),
    "dubai": ("دبي", "Dubai", "الإمارات", 25.2048, 55.2708, "Asia/Dubai"),
    "muscat": ("مسقط", "Muscat", "عُمان", 23.5880, 58.3829, "Asia/Muscat"),
}
MODELS = ["ecmwf_ifs025", "icon_seamless", "gfs_seamless"]
PRIMARY = "ecmwf_ifs025"
HOURLY = ["temperature_2m", "relative_humidity_2m", "precipitation", "cloud_cover",
          "wind_speed_10m", "wind_gusts_10m", "wind_direction_10m"]
COMPASS = ["شمالية", "شمالية شرقية", "شرقية", "جنوبية شرقية", "جنوبية", "جنوبية غربية", "غربية", "شمالية غربية"]


def compass(deg: float) -> str:
    return COMPASS[int(((deg % 360) + 22.5) // 45) % 8]


# ---- Open-Meteo ---------------------------------------------------------------------------
def get_json(url: str, params: dict) -> dict:
    """GET with short retries (shared CI IPs can hit per-minute limits)."""
    key = os.getenv("OPEN_METEO_API_KEY")
    if key:
        params = {**params, "apikey": key}
    reason = ""
    for attempt in range(3):
        r = requests.get(url, params=params, timeout=30)
        try:
            data = r.json()
        except ValueError:
            data = {}
        if r.status_code < 300 and not data.get("error"):
            return data
        reason = data.get("reason", r.text[:200])
        if "daily" in reason.lower() or attempt == 2:
            break
        time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"Open-Meteo: {reason}")


def fetch(city: tuple, days: int) -> dict:
    _, _, _, lat, lon, tz = city
    fc = get_json("https://api.open-meteo.com/v1/forecast", {
        "latitude": lat, "longitude": lon, "hourly": ",".join(HOURLY), "models": ",".join(MODELS),
        "forecast_days": days, "timezone": tz})
    try:
        air = get_json("https://air-quality-api.open-meteo.com/v1/air-quality", {
            "latitude": lat, "longitude": lon, "hourly": "dust,pm10", "forecast_days": min(days, 5), "timezone": tz})
    except Exception as exc:  # dust is optional
        log.warning("dust unavailable: %s", exc)
        air = {}
    return {"forecast": fc, "air": air}


def clean(v):
    return [x for x in v if x is not None]


def wind_dir(speeds, dirs):
    x = y = 0.0
    for s, d in zip(speeds, dirs):
        if s is None or d is None:
            continue
        x += s * math.sin(math.radians(d)); y += s * math.cos(math.radians(d))
    return None if x == 0 and y == 0 else math.degrees(math.atan2(x, y)) % 360


def summarize(raw: dict, city: tuple) -> dict:
    h = raw["forecast"].get("hourly", {})
    times = h.get("time", [])
    multi = len(MODELS) > 1
    ah = raw.get("air", {}).get("hourly", {})
    dust = dict(zip(ah.get("time", []), ah.get("dust", [])))
    by_day: dict = {}
    for i, t in enumerate(times):
        by_day.setdefault(t[:10], []).append(i)

    def ser(var, m):
        return h.get(f"{var}_{m}" if multi else var) or []

    days = []
    for date, idx in by_day.items():
        per = {}
        for m in MODELS:
            pick = lambda v: [ser(v, m)[i] for i in idx if i < len(ser(v, m))]
            t, hum, rain = clean(pick("temperature_2m")), clean(pick("relative_humidity_2m")), clean(pick("precipitation"))
            w, g, cl = clean(pick("wind_speed_10m")), clean(pick("wind_gusts_10m")), clean(pick("cloud_cover"))
            if not t:
                continue
            d = wind_dir(pick("wind_speed_10m"), pick("wind_direction_10m"))
            per[m] = {"temp_max_c": round(max(t), 1), "temp_min_c": round(min(t), 1),
                      "humidity_pct": round(sum(hum) / len(hum)) if hum else None,
                      "rain_mm": round(sum(rain), 1) if rain else None,
                      "cloud_pct": round(sum(cl) / len(cl)) if cl else None,
                      "wind_max_kmh": round(max(w)) if w else None,
                      "gust_max_kmh": round(max(g)) if g else None,
                      "wind_dir": compass(d) if d is not None else None}
        if not per:
            continue
        p = PRIMARY if PRIMARY in per else next(iter(per))

        def spread(k):
            v = [x[k] for x in per.values() if x.get(k) is not None]
            return round(max(v) - min(v), 1) if len(v) > 1 else None

        dv = clean([dust.get(times[i]) for i in idx])
        days.append({"date": date, "forecast": per[p], "other_models": {k: v for k, v in per.items() if k != p},
                     "model_spread": {"temp_max_c": spread("temp_max_c"), "wind_max_kmh": spread("wind_max_kmh"),
                                      "rain_mm": spread("rain_mm")},
                     "dust_max_ugm3": round(max(dv)) if dv else None})
    return {"city": city[0], "country": city[2], "primary_model": PRIMARY, "models": MODELS, "days": days}


# ---- LLM (any OpenAI-compatible endpoint; default Gemini) -----------------------------------
SYSTEM_AR = ("أنت كلوديا، خبيرة أرصاد. اكتبي نشرة طقس للجمهور بالعربية الفصحى المبسطة بصيغة Markdown، "
             "بنبرة هادئة وواضحة دون تهويل. استخدمي الدرجات المئوية والكم/ساعة وأسماء الاتجاهات بالعربية. "
             "لا تخترعي أرقامًا؛ استخدمي البيانات المرفقة فقط. الأرقام الرئيسية من النموذج الأساسي، "
             "واستخدمي model_spread للحكم على الثقة (فرق صغير = ثقة عالية، فرق كبير = اذكري عدم اليقين). "
             "اذكري الغبار فقط إذا كان dust_max_ugm3 مرتفعًا (فوق 200) أو الرياح قوية؛ وإذا كان null فلا تذكريه. "
             "الهيكل: عنوان (المدينة والتاريخ)، ملخص اليوم، سطر لكل يوم قادم، الرياح والغبار والرؤية، درجة الثقة.")
SYSTEM_EN = ("You are Cloudia, an AI meteorologist. Write a clear, calm public weather bulletin in Markdown. "
             "Metric units. Never invent numbers. Headline numbers from the primary model; use model_spread for confidence. "
             "Mention dust only if dust_max_ugm3 > 200 or winds are strong; skip if null. "
             "Structure: title, today, one line per later day, wind/dust/visibility, confidence.")


def llm(summary: dict, lang: str) -> str:
    key = os.getenv("OPENAI_API_KEY") or os.getenv("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("Missing OPENAI_API_KEY (put your Gemini key in it).")
    base = os.getenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/").rstrip("/")
    body = {"model": os.getenv("LLM_MODEL", "gemini-flash-latest"), "temperature": 0.5, "max_tokens": 3000,
            "messages": [{"role": "system", "content": SYSTEM_AR if lang == "ar" else SYSTEM_EN},
                         {"role": "user", "content": json.dumps(summary, ensure_ascii=False)}]}
    r = requests.post(f"{base}/chat/completions", json=body, timeout=120,
                      headers={"Authorization": f"Bearer {key}"})
    if r.status_code >= 300:
        raise RuntimeError(f"LLM error {r.status_code}: {r.text[:300]}")
    return (r.json()["choices"][0]["message"].get("content") or "").replace("```markdown", "").replace("```", "").strip()


# ---- Site ---------------------------------------------------------------------------------
PAGE = """<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>نشرات الطقس - كلوديا</title>
<style>body{{font-family:system-ui,Tahoma,sans-serif;margin:0;background:#f4f6f8;color:#1c2630;line-height:1.9}}
header{{background:#12354f;color:#fff;padding:18px 16px}}header h1{{margin:0;font-size:1.25rem}}
header p{{margin:4px 0 0;font-size:.85rem;opacity:.8}}main{{max-width:720px;margin:0 auto;padding:12px}}
article{{background:#fff;border-radius:12px;padding:14px 16px;margin:12px 0;box-shadow:0 1px 3px rgba(0,0,0,.08)}}
article h1,article h2{{font-size:1.1rem;margin:.4em 0}}footer{{text-align:center;font-size:.75rem;color:#667;padding:16px}}</style></head>
<body><header><h1>نشرات الطقس - كلوديا</h1><p>آخر تحديث: {stamp}</p></header><main>{cards}</main>
<footer>البيانات: Open-Meteo (ECMWF / ICON / GFS). النص مولّد بالذكاء الاصطناعي وقد يخطئ؛ راجع الجهات الرسمية للتحذيرات.</footer></body></html>"""


def build_site(site: Path, bulletins: list[str]) -> None:
    import markdown
    cards = "\n".join(f"<article>{markdown.markdown(b, extensions=['tables'])}</article>" for b in bulletins) \
        or "<article><p>لا توجد نشرات حاليًا.</p></article>"
    site.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    (site / "index.html").write_text(PAGE.format(stamp=html.escape(stamp), cards=cards), encoding="utf-8")


# ---- Main ---------------------------------------------------------------------------------
def main() -> int:
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
    ap = argparse.ArgumentParser(description="Gulf weather bulletins")
    ap.add_argument("--city", nargs="+", default=["qaisumah", "jubail", "kuwait"], help=", ".join(CITIES))
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--days", type=int, default=3)
    ap.add_argument("--language", choices=["ar", "en"], default="ar")
    ap.add_argument("--data-only", action="store_true", help="skip the LLM; print summaries")
    ap.add_argument("--site", default="site", help="output folder for index.html")
    a = ap.parse_args()
    slugs = list(CITIES) if a.all else a.city
    bad = [s for s in slugs if s not in CITIES]
    if bad:
        log.error("Unknown city: %s. Available: %s", bad, ", ".join(CITIES)); return 2
    out, errors = [], 0
    Path(a.site).mkdir(parents=True, exist_ok=True)
    for s in slugs:
        try:
            summary = summarize(fetch(CITIES[s], a.days), CITIES[s])
            (Path(a.site) / f"{s}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
            if a.data_only:
                log.info("%s: %d days", s, len(summary["days"])); continue
            out.append(llm(summary, a.language)); log.info("%s: done", s)
        except Exception as exc:  # keep going with the other cities
            errors += 1; log.error("%s failed: %s", s, exc)
    if not a.data_only:
        build_site(Path(a.site), out)
    return 1 if (errors and not out and not a.data_only) else 0


if __name__ == "__main__":
    sys.exit(main())
