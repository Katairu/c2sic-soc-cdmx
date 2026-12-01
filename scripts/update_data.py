#!/usr/bin/env python3
"""Collect public weather, earthquake and CISA KEV data into datos.json.
No API keys are required for the sources used in this first release.
"""
from __future__ import annotations
import json
import os
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "datos.json"
UA = "C2SIC-ProteccionCivil-Monitor/1.0 (public-data dashboard)"
TIMEOUT = 25
CITIES = [
    {"name": "Ciudad de México", "latitude": 19.4326, "longitude": -99.1332},
    {"name": "Guadalajara", "latitude": 20.6597, "longitude": -103.3496},
    {"name": "Monterrey", "latitude": 25.6866, "longitude": -100.3161},
    {"name": "Mérida", "latitude": 20.9674, "longitude": -89.5926},
    {"name": "Oaxaca", "latitude": 17.0732, "longitude": -96.7266},
    {"name": "Tijuana", "latitude": 32.5149, "longitude": -117.0382},
    {"name": "Veracruz", "latitude": 19.1738, "longitude": -96.1342},
    {"name": "Cancún", "latitude": 21.1619, "longitude": -86.8515},
]


def get_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/geo+json, application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as response:
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status} from {url}")
        return json.loads(response.read().decode("utf-8"))


def number(value, digits=1):
    try:
        return round(float(value), digits) if value is not None else None
    except (TypeError, ValueError):
        return None


def collect_weather():
    results = []
    errors = []
    for city in CITIES:
        url = (
            "https://api.open-meteo.com/v1/forecast?"
            f"latitude={city['latitude']}&longitude={city['longitude']}"
            "&current=temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,wind_speed_10m,wind_gusts_10m,weather_code"
            "&timezone=America%2FMexico_City"
        )
        try:
            payload = get_json(url)
            current = payload.get("current") or {}
            results.append({
                **city,
                "temperature": number(current.get("temperature_2m")),
                "apparent_temperature": number(current.get("apparent_temperature")),
                "humidity": number(current.get("relative_humidity_2m"), 0),
                "precipitation": number(current.get("precipitation")),
                "wind_speed": number(current.get("wind_speed_10m")),
                "wind_gusts": number(current.get("wind_gusts_10m")),
                "weather_code": current.get("weather_code"),
                "observed_at": current.get("time"),
            })
        except Exception as exc:
            errors.append(f"{city['name']}: {exc}")
    return {"status": "ok" if results else "error", "cities": results, "errors": errors,
            "updated": datetime.now(timezone.utc).isoformat()}


def collect_quakes():
    url = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson"
    try:
        payload = get_json(url)
        events = []
        for feature in payload.get("features", []):
            geometry = feature.get("geometry") or {}
            coords = geometry.get("coordinates") or []
            if len(coords) < 3:
                continue
            lon, lat, depth = coords[:3]
            # Geographic envelope for Mexico; intentionally broad and documented.
            if not (12 <= lat <= 34 and -120 <= lon <= -85):
                continue
            props = feature.get("properties") or {}
            mag = number(props.get("mag"), 1)
            if mag is None:
                continue
            events.append({
                "id": feature.get("id"), "mag": mag,
                "place": props.get("place") or "Ubicación no especificada",
                "lat": number(lat, 4), "lon": number(lon, 4), "depth": number(depth, 1),
                "time": datetime.fromtimestamp(props["time"] / 1000, timezone.utc).isoformat() if props.get("time") else None,
                "url": props.get("url"), "tsunami": props.get("tsunami", 0),
            })
        events.sort(key=lambda item: item.get("time") or "", reverse=True)
        return {"status": "ok", "events": events[:40], "updated": datetime.now(timezone.utc).isoformat(), "source": url}
    except Exception as exc:
        return {"status": "error", "events": [], "errors": [str(exc)], "updated": datetime.now(timezone.utc).isoformat(), "source": url}


def collect_kev():
    url = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
    try:
        payload = get_json(url)
        vulnerabilities = payload.get("vulnerabilities", [])
        vulnerabilities.sort(key=lambda item: item.get("dateAdded", ""), reverse=True)
        items = []
        for item in vulnerabilities[:30]:
            items.append({
                "cve": item.get("cveID", ""),
                "vendor": item.get("vendorProject", ""),
                "product": item.get("product", ""),
                "name": item.get("vulnerabilityName", ""),
                "description": item.get("shortDescription", ""),
                "date_added": item.get("dateAdded", ""),
                "required_action": item.get("requiredAction", ""),
                "due_date": item.get("dueDate", ""),
                "known_ransomware_use": item.get("knownRansomwareCampaignUse", "Unknown"),
                "notes": item.get("notes", ""),
            })
        return {"status": "ok", "total": len(vulnerabilities), "items": items,
                "updated": datetime.now(timezone.utc).isoformat(), "source": url}
    except Exception as exc:
        return {"status": "error", "total": None, "items": [], "errors": [str(exc)],
                "updated": datetime.now(timezone.utc).isoformat(), "source": url}


def main():
    now = datetime.now(timezone.utc).isoformat()
    old = {}
    if OUT.exists():
        try:
            old = json.loads(OUT.read_text(encoding="utf-8"))
        except Exception:
            old = {}

    weather = collect_weather()
    quakes = collect_quakes()
    kev = collect_kev()

    # Preserve last known good data if a source temporarily fails; status still marks it stale/error.
    if weather["status"] != "ok" and old.get("weather", {}).get("cities"):
        weather["cities"] = old["weather"]["cities"]
        weather["last_successful_update"] = old["weather"].get("updated")
    if quakes["status"] != "ok" and old.get("quakes"):
        quakes["events"] = old["quakes"]
        quakes["last_successful_update"] = old.get("quakes_updated")
    if kev["status"] != "ok" and old.get("cves"):
        kev["items"] = old["cves"]
        kev["total"] = old.get("kev_total")
        kev["last_successful_update"] = old.get("kev_updated")

    data = {
        "schema_version": 1,
        "updated": now,
        "weather": weather,
        "quakes": quakes.get("events", []),
        "quakes_status": quakes.get("status"),
        "quakes_updated": quakes.get("updated"),
        "quakes_source": quakes.get("source"),
        "kev_status": kev.get("status"),
        "kev_total": kev.get("total"),
        "cves": kev.get("items", []),
        "kev_updated": kev.get("updated"),
        "sources": {
            "weather": "Open-Meteo API; current conditions for selected Mexican cities",
            "earthquakes": "USGS all_day GeoJSON, filtered to a broad Mexico geographic envelope",
            "vulnerabilities": "CISA Known Exploited Vulnerabilities catalog",
        },
        "notes": [
            "USGS is an international catalog and does not replace the Servicio Sismológico Nacional (UNAM).",
            "CISA KEV identifies vulnerabilities known to be exploited; it does not indicate compromise of this institution.",
            "Weather observations are informational and do not replace official SMN/CONAGUA alerts.",
        ],
    }
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {OUT}; weather={weather['status']} ({len(weather['cities'])} cities), "
          f"quakes={quakes['status']} ({len(data['quakes'])}), KEV={kev['status']} ({len(data['cves'])} shown / {data['kev_total']})")
    # Fail only if all external sources failed. This keeps partial data refreshes useful.
    if weather["status"] != "ok" and quakes["status"] != "ok" and kev["status"] != "ok":
        raise SystemExit("All data sources failed; output preserves last known good data where available.")


if __name__ == "__main__":
    main()
