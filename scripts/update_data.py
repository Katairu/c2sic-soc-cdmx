#!/usr/bin/env python3
"""Collect public weather, earthquake and CISA KEV data into datos.json.
No API keys are required for the sources used in this first release.
"""
from __future__ import annotations
import json
import os
import re
import xml.etree.ElementTree as ET
import urllib.request
import urllib.error
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "datos.json"
UA = "C2SIC-ProteccionCivil-Monitor/1.0 (public-data dashboard)"
TIMEOUT = 25
CITIES = [
    {"name": "Ciudad de México", "latitude": 19.4326, "longitude": -99.1332},
    {"name": "Guadalajara, Jalisco", "latitude": 20.6597, "longitude": -103.3496},
    {"name": "Monterrey, Nuevo León", "latitude": 25.6866, "longitude": -100.3161},
    # Punto de referencia para el estado de Morelos; no representa un promedio estatal.
    {"name": "Morelos (Cuernavaca)", "latitude": 18.9242, "longitude": -99.2216},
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


def fetch_text(url: str, accept: str = "application/rss+xml, application/xml, text/xml, application/json") -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as response:
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status} from {url}")
        return response.read().decode("utf-8", errors="replace")


def first_value(obj, *keys):
    if not isinstance(obj, dict):
        return None
    lowered = {str(k).lower(): v for k, v in obj.items()}
    for key in keys:
        value = lowered.get(key.lower())
        if value not in (None, ""):
            return value
    return None


def parse_datetime(value):
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        # API mirrors may return Unix seconds or milliseconds.
        stamp = value / 1000 if value > 10_000_000_000 else value
        return datetime.fromtimestamp(stamp, timezone.utc).isoformat()
    text = str(value).strip()
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    except ValueError:
        try:
            dt = parsedate_to_datetime(text)
            return dt.astimezone(timezone.utc).isoformat()
        except Exception:
            return text


def normalize_ssn_event(item):
    """Normalize common SSN RSS/API shapes without guessing epicenter coordinates."""
    if not isinstance(item, dict):
        return None
    props = item.get("properties") if isinstance(item.get("properties"), dict) else item
    geom = item.get("geometry") if isinstance(item.get("geometry"), dict) else {}
    coords = geom.get("coordinates") or item.get("coordinates") or []
    lat = first_value(props, "lat", "latitude", "latitud")
    lon = first_value(props, "lon", "lng", "longitude", "longitud")
    depth = first_value(props, "depth", "depth_km", "profundidad", "profundidad_km")
    if len(coords) >= 2:
        # GeoJSON order is longitude, latitude, depth.
        lon = lon if lon is not None else coords[0]
        lat = lat if lat is not None else coords[1]
        if len(coords) >= 3 and depth is None:
            depth = coords[2]
    mag = first_value(props, "mag", "magnitude", "magnitud", "magnitud_reportada")
    place = first_value(props, "place", "location", "ubicacion", "localizacion", "lugar", "region", "titulo", "title")
    event_time = first_value(props, "time", "datetime", "date", "fecha", "origen_utc", "origin_time", "origintime")
    event_id = first_value(props, "id", "eventid", "event_id", "enlace", "link")
    # The Datos México mirror uses the SSN field names literally: magnitud,
    # lugar, origen_utc, profundidad_km, lat, lon, enlace. Some preliminary
    # records have magnitud=null but include "Preliminar: M x.x" in lugar.
    place_text = str(place or "").strip()
    preliminary_mag = re.search(r"\bM\s*([0-9]+(?:\.[0-9]+)?)", place_text, re.I)
    mag = number(mag, 1)
    if mag is None and preliminary_mag:
        mag = number(preliminary_mag.group(1), 1)
    if mag is None:
        return None
    if preliminary_mag:
        place_text = re.sub(r"^\s*Preliminar\s*:\s*", "", place_text, flags=re.I)
        place_text = re.sub(r"^\s*M\s*[0-9]+(?:\.[0-9]+)?\s*,?\s*", "", place_text, flags=re.I).strip()
    lat_n, lon_n = number(lat, 5), number(lon, 5)
    # Mexico bounding box is a sanity check, not a geocoder.
    if lat_n is not None and lon_n is not None and not (12 <= lat_n <= 34 and -120 <= lon_n <= -85):
        return None
    return {
        "id": str(event_id or f"ssn-{event_time}-{place}"), "mag": mag,
        "place": place_text or "Ubicación no especificada",
        "lat": lat_n, "lon": lon_n, "depth": number(depth, 1),
        "time": parse_datetime(event_time), "url": first_value(props, "url", "enlace", "link"),
        "source": "SSN–UNAM", "status": str(first_value(props, "status", "estado", "review_status") or ("Preliminar" if preliminary_mag else "Reportado por SSN")),
    }


def parse_ssn_rss(xml_text: str):
    root = ET.fromstring(xml_text)
    events = []
    for item in root.findall('.//item'):
        values = {}
        for child in list(item):
            tag = child.tag.split('}')[-1].lower()
            values[tag] = (child.text or '').strip()
        title = values.get('title', '')
        description = values.get('description', '')
        combined = f"{title} {description}"
        # SSN titles commonly begin with magnitude followed by distance/direction and locality.
        mag_match = re.search(r'(?:M(?:agnitud)?\s*)?([0-9]+(?:\.[0-9]+)?)\s*(?:,|\s)', title, re.I)
        mag = number(mag_match.group(1), 1) if mag_match else None
        place = re.sub(r'^\s*(?:M(?:agnitud)?\s*)?[0-9]+(?:\.[0-9]+)?\s*,?\s*', '', title, flags=re.I).strip() or title.strip()
        depth_match = re.search(r'(?:profundidad|depth)\s*[:=]?\s*([0-9]+(?:\.[0-9]+)?)\s*km', combined, re.I)
        # GeoRSS / W3C Geo / RSS spatial extensions, if supplied by the feed.
        lat = values.get('lat') or values.get('latitude')
        lon = values.get('long') or values.get('lon') or values.get('longitude')
        point = values.get('point') or values.get('where')
        if point:
            nums = re.findall(r'-?\d+(?:\.\d+)?', point)
            if len(nums) >= 2:
                # GeoRSS point is latitude longitude.
                lat, lon = nums[0], nums[1]
        if mag is None:
            continue
        lat_n, lon_n = number(lat, 5), number(lon, 5)
        if lat_n is not None and lon_n is not None and not (12 <= lat_n <= 34 and -120 <= lon_n <= -85):
            lat_n = lon_n = None
        events.append({
            "id": values.get('guid') or values.get('link') or f"ssn-{values.get('pubdate','')}-{title}",
            "mag": mag, "place": place, "lat": lat_n, "lon": lon_n,
            "depth": number(depth_match.group(1), 1) if depth_match else None,
            "time": parse_datetime(values.get('pubdate') or values.get('date')),
            "url": values.get('link'), "source": "SSN–UNAM", "status": "Preliminar RSS" if 'preliminar' in combined.lower() else "Reportado por SSN",
        })
    return events


def collect_quakes():
    # Primary data origin: SSN-UNAM RSS. The public Datos México endpoint is only
    # a JSON transport mirror of that same RSS feed (polled once per minute).
    mirror_url = "https://api.datosmexico.org/api/v1/sismos/recientes"
    rss_url = "https://www.ssn.unam.mx/rss/ultimos-sismos.xml"
    errors = []
    try:
        payload = get_json(mirror_url)
        candidates = payload if isinstance(payload, list) else None
        if candidates is None and isinstance(payload, dict):
            for key in ("sismos", "events", "items", "data", "results", "features"):
                value = payload.get(key)
                if isinstance(value, list):
                    candidates = value
                    break
        if candidates is None:
            raise ValueError("La respuesta del espejo SSN no contiene una lista de eventos reconocible")
        events = [e for e in (normalize_ssn_event(x) for x in candidates) if e]
        if not events:
            raise ValueError("El espejo SSN no devolvió eventos normalizables")
        events.sort(key=lambda x: x.get("time") or "", reverse=True)
        return {"status": "ok", "events": events[:100], "updated": datetime.now(timezone.utc).isoformat(),
                "source": "SSN–UNAM RSS (espejo JSON Datos México)", "source_url": rss_url,
                "transport_url": mirror_url, "errors": []}
    except Exception as exc:
        errors.append(f"Espejo JSON: {exc}")
    try:
        events = parse_ssn_rss(fetch_text(rss_url))
        if not events:
            raise ValueError("El RSS respondió, pero no se encontraron eventos interpretables")
        events.sort(key=lambda x: x.get("time") or "", reverse=True)
        return {"status": "ok", "events": events[:100], "updated": datetime.now(timezone.utc).isoformat(),
                "source": "SSN–UNAM RSS", "source_url": rss_url, "errors": errors}
    except Exception as exc:
        errors.append(f"RSS directo SSN: {exc}")
        return {"status": "error", "events": [], "errors": errors,
                "updated": datetime.now(timezone.utc).isoformat(), "source": "SSN–UNAM RSS", "source_url": rss_url}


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
    if quakes["status"] != "ok" and old.get("quakes") and str(old.get("quakes_source", "")).startswith("SSN"):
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
            "earthquakes": "SSN-UNAM latest earthquakes RSS; JSON mirror is a transport cache of that RSS",
            "vulnerabilities": "CISA Known Exploited Vulnerabilities catalog",
        },
        "notes": [
            "Primary seismic source is the Servicio Sismológico Nacional (SSN-UNAM). Coordinates are only mapped when supplied by the source; no geocoding or inferred epicenters are used.",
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
