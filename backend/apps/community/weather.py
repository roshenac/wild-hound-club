"""Walk-day weather and admin place lookup for adventure map pins.

If Open-Meteo is down, place lookups answer "couldn't find" without caching failures; forecast requests answer 502 so
the interface can hide the weather chip."""
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import quote

import httpx
from django.http import HttpResponse
from django.utils import timezone as djtz
from pydantic import BaseModel, Field

from apps.core.api import api_path, endpoint
from apps.core.api import ApiError
from apps.data.models import GeoCache, WeatherCache

logger = logging.getLogger(__name__)
GEO = "https://geocoding-api.open-meteo.com/v1/search"
POSTCODE_LOOKUP = "https://api.postcodes.io/postcodes/"
FORECAST = "https://api.open-meteo.com/v1/forecast"
CACHE_TTL = timedelta(hours=1)
CODES = {0: "Clear sky", 1: "Mostly clear", 2: "Partly cloudy", 3: "Overcast", 45: "Fog", 48: "Freezing fog",
         51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle", 61: "Light rain", 63: "Rain", 65: "Heavy rain",
         66: "Freezing rain", 67: "Freezing rain", 71: "Light snow", 73: "Snow", 75: "Heavy snow", 77: "Snow grains",
         80: "Rain showers", 81: "Rain showers", 82: "Heavy showers", 85: "Snow showers", 86: "Snow showers",
         95: "Thunderstorm", 96: "Thunderstorm with hail", 99: "Thunderstorm with hail"}


class Place(BaseModel):
    name: str
    lat: float
    lng: float


class Weather(BaseModel):
    available: bool
    reason: str = ""
    place: str = ""
    summary: str = ""
    temp_c: Optional[float] = None
    feels_c: Optional[float] = None
    rain_chance: Optional[int] = None
    wind_kmh: Optional[float] = None
    tips: list[str] = []


class WeatherQuery(BaseModel):
    at: datetime
    place: str = Field("", max_length=200)
    lat: Optional[float] = None
    lng: Optional[float] = None


class GeoQuery(BaseModel):
    q: str = Field(min_length=2, max_length=200)


def _get(url: str, params: dict) -> dict:
    with httpx.Client(timeout=8) as c:
        r = c.get(url, params=params)
        r.raise_for_status()
        return r.json()


def geocode(q: str) -> Optional[Place]:
    """Tries the full text, then each comma/space-separated part, restricted to the UK."""
    postcode = re.search(r"\b(?:GIR\s?0AA|[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2})\b", q, re.IGNORECASE)
    if postcode:
        normalized = " ".join(postcode.group(0).upper().split())
        cached = GeoCache.objects.filter(q=normalized.lower()).values("name", "lat", "lng").first()
        if cached:
            if cached.get("lat") is not None:
                return Place(name=cached["name"], lat=cached["lat"], lng=cached["lng"])
        else:
            try:
                data = _get(f"{POSTCODE_LOOKUP}{quote(normalized, safe='')}", {})
                result = data.get("result") or {}
                if result.get("latitude") is not None and result.get("longitude") is not None:
                    district = result.get("admin_district")
                    if isinstance(district, list):
                        district = district[0] if district else ""
                    name = ", ".join(part for part in (result.get("postcode", normalized), district or "") if part)
                    GeoCache.objects.update_or_create(q=normalized.lower(), defaults={
                        "lat": result["latitude"], "lng": result["longitude"], "name": name,
                        "updated_at": djtz.now(),
                    })
                    return Place(name=name, lat=result["latitude"], lng=result["longitude"])
            except httpx.HTTPStatusError as e:
                if e.response.status_code != 404:
                    logger.warning("postcode lookup failed: HTTP %s", e.response.status_code)
            except httpx.HTTPError as e:
                logger.warning("postcode lookup failed: %s", e.__class__.__name__)
    tries = [q] + [p.strip() for p in q.replace(";", ",").split(",") if p.strip()] + q.split()[::-1]
    seen = set()
    for t in tries:
        t = t.strip()
        if len(t) < 3 or t.lower() in seen or t.lower() in ("car", "park", "the", "near"):
            continue
        seen.add(t.lower())
        cached = GeoCache.objects.filter(q=t.lower()).values("name", "lat", "lng").first()
        if cached:
            if cached.get("lat") is not None:
                return Place(name=cached["name"], lat=cached["lat"], lng=cached["lng"])
            continue
        try:
            data = _get(GEO, {"name": t, "count": 1, "countryCode": "GB", "language": "en"})
        except httpx.HTTPError as e:
            logger.warning("geocode failed: %s", e)
            return None
        hit = (data.get("results") or [None])[0]
        name = hit and f"{hit['name']}, {hit.get('admin1', '')}".strip(", ")
        lat, lng = hit and hit["latitude"], hit and hit["longitude"]
        GeoCache.objects.update_or_create(q=t.lower(), defaults={"lat": lat, "lng": lng, "name": name or "",
                                                                 "updated_at": djtz.now()})
        if hit:
            return Place(name=name, lat=lat, lng=lng)
    return None


def tips(temp: float, rain: int, wind: float, code: int) -> list[str]:
    out = ["Water and a collapsible bowl"]
    if rain >= 40 or code in range(51, 83):
        out.append("Waterproofs and a towel for the car")
    if temp >= 20:
        out.append("Extra water and shade breaks — avoid the hottest part of the day")
    if temp <= 5:
        out.append("Warm layers, and a dog coat for short-coated breeds")
    if wind >= 35:
        out.append("Windproof layer — exposed ridges will feel colder")
    if code in (45, 48):
        out.append("Hi-vis or a light-up collar in the fog")
    if code in (71, 73, 75, 77, 85, 86) or temp <= 0:
        out.append("Paw balm and check pads for ice")
    return out


@endpoint("GET", access="member", response=Weather, query=WeatherQuery)
def weather(request):
    q = request.params
    at = q.at if q.at.tzinfo else q.at.replace(tzinfo=timezone.utc)
    lat, lng, place = q.lat, q.lng, q.place
    if at - datetime.now(timezone.utc) > timedelta(days=15):
        return Weather(available=False, reason="Forecast appears about 2 weeks before the walk")
    if at < datetime.now(timezone.utc) - timedelta(hours=3):
        return Weather(available=False, reason="This walk has passed")
    name = place
    if lat is None or lng is None:
        if not place.strip():
            return Weather(available=False, reason="No location set")
        p = geocode(place)
        if not p:
            return Weather(available=False, reason="Couldn't find this place for a forecast")
        lat, lng, name = p.lat, p.lng, p.name
    hour = at.replace(minute=0, second=0, microsecond=0)
    key = f"{round(lat, 2)}:{round(lng, 2)}:{hour.isoformat()}"
    cached = WeatherCache.objects.filter(key=key).values("data", "fetched_at").first()
    if cached and datetime.now(timezone.utc) - cached["fetched_at"] < CACHE_TTL:
        return Weather(**cached["data"])
    try:
        data = _get(FORECAST, {"latitude": lat, "longitude": lng, "timezone": "UTC", "forecast_days": 16, "wind_speed_unit": "kmh",
                               "hourly": "temperature_2m,apparent_temperature,precipitation_probability,weather_code,wind_speed_10m"})
    except httpx.HTTPError as e:
        logger.warning("forecast failed: %s", e)
        raise ApiError(502, "Weather is unavailable right now")
    h = data.get("hourly") or {}
    stamp = hour.strftime("%Y-%m-%dT%H:00")
    if stamp not in (h.get("time") or []):
        return Weather(available=False, reason="No forecast for this time yet")
    i = h["time"].index(stamp)
    temp, feels = h["temperature_2m"][i], h["apparent_temperature"][i]
    rain, wind, code = int(h["precipitation_probability"][i] or 0), h["wind_speed_10m"][i], int(h["weather_code"][i])
    out = Weather(available=True, place=name, summary=CODES.get(code, "Mixed"), temp_c=round(temp), feels_c=round(feels),
                  rain_chance=rain, wind_kmh=round(wind), tips=tips(temp, rain, wind, code))
    WeatherCache.objects.update_or_create(key=key, defaults={"data": out.model_dump(mode="json"), "fetched_at": djtz.now()})
    return out


@endpoint("GET", access="admin", query=GeoQuery)
def admin_geocode(request):
    p = geocode(request.params.q)
    return p.model_dump() if p else HttpResponse("null", content_type="application/json")


@endpoint("GET", access="member", query=GeoQuery)
def member_geocode(request):
    p = geocode(request.params.q)
    return p.model_dump() if p else HttpResponse("null", content_type="application/json")


urlpatterns = [
    api_path("weather", weather),
    api_path("admin/geocode", admin_geocode),
    api_path("events/geocode", member_geocode),
]
