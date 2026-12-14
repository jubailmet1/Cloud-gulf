# Cloudia Fairwinds ☁️🌬️  
*AI-Powered Weather Storytelling from Numerical Models*

## Overview

**Cloudia Fairwinds** is an AI-meteorologist designed to interpret atmospheric data produced by the **meteo@uniparthenope** implementation of the **WRF (Weather Research and Forecasting)** numerical model and transform it into **broadcast-quality weather bulletins**.

Her name is a playful blend of **Cloud**—as in cloud computing—and **IA**, the neo-Latin abbreviation for *intelligentia artificialis* (artificial intelligence). Developed using OpenAI’s GPT-4o model, Cloudia leverages advanced natural language generation to merge the precision of numerical weather prediction with geographical, temporal, and stylistic context.

The result is a distinctive blend of **scientific rigor and narrative clarity** that turns complex meteorological outputs into engaging, easy-to-understand stories about the weather.

Cloudia’s unique communication style is gentle, calm, clear, and charming, with a touch of warmth and humor—yet always accurate, disciplined, and deeply professional.

Cloudia’s mission is to make meteorology accessible and delightful, bridging the gap between data and people with intelligence, empathy, and style.

---

## What This Project Does

This repository provides a **single command-line application** that integrates the Cloudia Fairwinds workflow:

1. **Extraction**  
   Reads meteorological archive data produced by *meteo@uniparthenope* (WRF NetCDF outputs) and extracts synoptic features.

2. **Synoptic Interpretation**  
   Generates a human-like **synoptic description** of the large-scale atmospheric situation.

3. **Local Weather Reports**  
   Produces **place-specific weather bulletins** given a `place_id`.

4. **End-to-End Automation**  
   The pipeline is configurable via a **single JSON configuration file**.

---

## Gulf bulletins (Open-Meteo, Arabic)

The `gulf` command builds bulletins for Gulf cities without WRF files or `place_id`s. It requests several global models from Open-Meteo in one call (ECMWF IFS as the primary, plus ICON and GFS), adds CAMS dust/PM10, summarizes each day, and asks the LLM to write the bulletin. The spread between models becomes the "confidence" line.

```bash
# Al-Qaysumah, Jubail and Kuwait City, 3 days, Arabic
python cloudia.py --config config.json gulf --city qaisumah jubail kuwait --days 3

# Every built-in city (Riyadh, Dammam, Doha, Manama, Abu Dhabi, Dubai, Muscat, ...)
python cloudia.py --config config.json gulf --all

# Any custom point
python cloudia.py --config config.json gulf --lat 27.5 --lon 41.7 --name "حائل" --tz Asia/Riyadh

# Data only (no OpenAI call), English output
python cloudia.py --config config.json gulf --city jubail --data-only
python cloudia.py --config config.json gulf --city jubail --language en
```

Outputs per city in `outputs/`: `gulf_<city>_data.json` (the compact facts sent to the LLM) and `bulletin_<city>_<lang>.md`.

Configuration lives in the `openmeteo` section of `config.json` (`models`, `primary_model`, `language`, optional `api_key`). Add cities in `cloudia/gulf.py` (`CITIES`). Open-Meteo's free tier is for non-commercial use; set `openmeteo.api_key` for commercial use. Open-Meteo resolution is roughly 9-25 km, so local effects (coast, sabkha, dust fronts) are not fully resolved.

### Daily automatic run on GitHub (phone-friendly)

`.github/workflows/gulf-bulletins.yml` runs every day at 05:00 Riyadh time, writes the bulletins, and publishes them as a mobile page on GitHub Pages (`scripts/build_site.py`).

1. Push this repo to your own GitHub account.
2. Settings -> Secrets and variables -> Actions -> add `OPENAI_API_KEY` (and optionally `OPEN_METEO_API_KEY`).
3. Settings -> Pages -> Source: **GitHub Actions**.
4. Actions -> "Gulf weather bulletins" -> Run workflow (first run), then it repeats daily.

Edit the cities, days or time in the workflow file. GitHub runners share IP addresses, so the free Open-Meteo limit can occasionally be hit; the job retries, and an API key removes the issue.

Run the tests with `python -m unittest discover -s tests`.

## Run Layout (Scratch + Outputs)

Every execution creates its own run folder (safe for parallel runs and great for debugging):

```
out/
  runs/
    20260204T171233Z_ab12cd34/
      scratch/
        downloads/       # downloaded/copied inputs
        intermediate/    # intermediate JSON, prompts, raw payloads
        logs/
      outputs/           # final deliverables
        features.json
        synoptic.md
        forecast_<place_id>.md
```

Scratch cleanup is configurable: keep / on-success / on-error / never.

---

## Requirements

### System
- Python **3.9+**
- Linux or macOS recommended
- Network access for API calls (OpenAI + meteo API)

### Python dependencies
See `requirements.txt` in the repository root.

---

## Installation

```bash
git clone https://github.com/your-org/cloudia-fairwinds.git
cd cloudia-fairwinds

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Environment variables:
```bash
export OPENAI_API_KEY="your_openai_api_key"
# Optional (only if publishing to WordPress is enabled in config):
export WP_USER="your_wp_user"
export WP_APP_PASSWORD="your_wp_app_password"
```

---

## Getting Started

For a more detailed setup walkthrough, see [docs/getting_started.md](docs/getting_started.md).

Copy the example config and adjust as needed:

```bash
cp config.example.json config.json
```

Run the full pipeline:

```bash
python cloudia.py --config config.json run   --netcdf /data/wrf/wrfout_d01_2025-10-24_12.nc   --time 2025-10-24_12:00:00   --domain-name "Southern Italy"   --domain-date 2025-10-24T12:00:00+00:00   --place-id com65116   --date 20251127Z0000   --hours 72
```

Useful debugging flags:

```bash
python cloudia.py --config config.json --keep-scratch run ...
python cloudia.py --config config.json --run-id my_debug_run run ...
```

CLI validation notes:
- `--output` accepts a filename only; generated files are always written inside the run `outputs/` directory.
- `--hours` must be a positive integer.
- WRF extraction now fails clearly if the requested `--time` is not present in the NetCDF `Times` coordinate.
- Config, API, and publishing failures are reported as concise CLI errors instead of raw tracebacks where possible.

---

## Examples

### Extract only
```bash
python cloudia.py --config config.json extract   --netcdf wrfout.nc   --time 2025-10-24_12:00:00
```

### Synoptic bulletin from features
```bash
python cloudia.py --config config.json synoptic   --features out/runs/<RUN_ID>/outputs/features.json
```

### Place-based bulletin
```bash
python cloudia.py --config config.json forecast   --place-id com65116   --date 20251127Z0000   --hours 48
```

---

## Example of an Automatically Generated Bulletin

> **Weather Bulletin — Naples (Place ID: com63049)**  
> *Valid: next 48–72 hours (local time)*  
>  
> **Today & Tonight**  
> A calm start with mild air near the coast, then increasing cloud cover through the afternoon. By evening, expect a more “serious” sky: scattered showers may brush the city, especially downwind of the hills. Temperatures stay comfortable, with a gentle nighttime drop.  
>  
> **Tomorrow**  
> More dynamic: intervals of sunshine alternating with fast-moving clouds. Breezes strengthen during the day, and a few showers remain possible—brief, localized, and mostly concentrated along convergence lines. If you’re planning an outdoor day, keep a light rain jacket close… just in case the clouds decide to improvise.  
>  
> **Outlook (Day 2–3)**  
> Pressure tends to recover gradually, bringing longer dry spells. Any residual instability fades, and winds ease.  
>  
> **Confidence**  
> Moderate-to-high on the overall trend. Lower confidence on the exact timing and location of showers.

*(This is a sample of Cloudia’s style. Your bulletins will reflect your configuration, your domain, and the actual model data.)*

---

## License

MIT License.

---

## Acknowledgements

- **meteo@uniparthenope** for scientific modeling and data production  
- The **WRF** community  
- **OpenAI** for natural language generation
