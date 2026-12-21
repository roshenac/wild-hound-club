"""Walk-day weather (Open-Meteo, no key needed) + place lookup for adventure map pins."""
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from lib.auth import current_member, require_role
from lib.db import db

router = APIRouter()
logger = logging.getLogger(__name__)
GEO = "https://geocoding-api.open-meteo.com/v1/search"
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


async def _get(url: str, params: dict) -> dict:
    async with httpx.AsyncClient(timeout=8) as c:
        r = await c.get(url, params=params)
        r.raise_for_status()
        return r.json()


async def geocode(q: str) -> Optional[Place]:
    """Tries the full text, then each comma/space-separated part, restricted to the UK."""
    tries = [q] + [p.strip() for p in q.replace(";", ",").split(",") if p.strip()] + q.split()[::-1]
    seen = set()
    for t in tries:
        t = t.strip()
        if len(t) < 3 or t.lower() in seen or t.lower() in ("car", "park", "the", "near"):
            continue
        seen.add(t.lower())
        cached = await db.geo_cache.find_one({"q": t.lower()}, {"_id": 0})
        if cached:
            if cached.get("lat") is not None:
                return Place(name=cached["name"], lat=cached["lat"], lng=cached["lng"])
            continue
        try:
            data = await _get(GEO, {"name": t, "count": 1, "countryCode": "GB", "language": "en"})
        except httpx.HTTPError as e:
            logger.warning("geocode failed: %s", e)
            return None
        hit = (data.get("results") or [None])[0]
        doc = {"q": t.lower(), "name": hit and f"{hit['name']}, {hit.get('admin1', '')}".strip(", "),
               "lat": hit and hit["latitude"], "lng": hit and hit["longitude"]}
        await db.geo_cache.update_one({"q": t.lower()}, {"$set": doc}, upsert=True)
        if hit:
            return Place(name=doc["name"], lat=doc["lat"], lng=doc["lng"])
    return None


def _tips(temp: float, rain: int, wind: float, code: int) -> list[str]:
    tips = ["Water and a collapsible bowl"]
    if rain >= 40 or code in range(51, 83):
        tips.append("Waterproofs and a towel for the car")
    if temp >= 20:
        tips.append("Extra water and shade breaks — avoid the hottest part of the day")
    if temp <= 5:
        tips.append("Warm layers, and a dog coat for short-coated breeds")
    if wind >= 35:
        tips.append("Windproof layer — exposed ridges will feel colder")
    if code in (45, 48):
        tips.append("Hi-vis or a light-up collar in the fog")
    if code in (71, 73, 75, 77, 85, 86) or temp <= 0:
        tips.append("Paw balm and check pads for ice")
    return tips


@router.get("/weather", response_model=Weather)
async def weather(at: datetime, place: str = Query("", max_length=200), lat: Optional[float] = None,
                  lng: Optional[float] = None, _: dict = Depends(current_member)):
    at = at if at.tzinfo else at.replace(tzinfo=timezone.utc)
    if at - datetime.now(timezone.utc) > timedelta(days=15):
        return Weather(available=False, reason="Forecast appears about 2 weeks before the walk")
    if at < datetime.now(timezone.utc) - timedelta(hours=3):
        return Weather(available=False, reason="This walk has passed")
    name = place
    if lat is None or lng is None:
        if not place.strip():
            return Weather(available=False, reason="No location set")
        p = await geocode(place)
        if not p:
            return Weather(available=False, reason="Couldn't find this place for a forecast")
        lat, lng, name = p.lat, p.lng, p.name
    hour = at.replace(minute=0, second=0, microsecond=0)
    key = f"{round(lat, 2)}:{round(lng, 2)}:{hour.isoformat()}"
    cached = await db.weather_cache.find_one({"key": key}, {"_id": 0})
    if cached and datetime.now(timezone.utc) - cached["fetched_at"].replace(tzinfo=timezone.utc) < CACHE_TTL:
        return Weather(**cached["data"])
    try:
        data = await _get(FORECAST, {"latitude": lat, "longitude": lng, "timezone": "UTC", "forecast_days": 16, "wind_speed_unit": "kmh",
                                     "hourly": "temperature_2m,apparent_temperature,precipitation_probability,weather_code,wind_speed_10m"})
    except httpx.HTTPError as e:
        logger.warning("forecast failed: %s", e)
        raise HTTPException(502, "Weather is unavailable right now")
    h = data.get("hourly") or {}
    stamp = hour.strftime("%Y-%m-%dT%H:00")
    if stamp not in (h.get("time") or []):
        return Weather(available=False, reason="No forecast for this time yet")
    i = h["time"].index(stamp)
    temp, feels = h["temperature_2m"][i], h["apparent_temperature"][i]
    rain, wind, code = int(h["precipitation_probability"][i] or 0), h["wind_speed_10m"][i], int(h["weather_code"][i])
    out = Weather(available=True, place=name, summary=CODES.get(code, "Mixed"), temp_c=round(temp), feels_c=round(feels),
                  rain_chance=rain, wind_kmh=round(wind), tips=_tips(temp, rain, wind, code))
    await db.weather_cache.update_one({"key": key}, {"$set": {"key": key, "data": out.model_dump(), "fetched_at": datetime.now(timezone.utc)}}, upsert=True)
    return out


@router.get("/admin/geocode", response_model=Optional[Place])
async def admin_geocode(q: str = Query(min_length=2, max_length=200), _: dict = Depends(require_role("admin"))):
    return await geocode(q)
