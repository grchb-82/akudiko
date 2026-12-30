"""Connections between any two places from Transitous, a free timetable service run by volunteers.

Only used if the administrator has allowed it, because start and destination leave the house.
Rules of the service: https://transitous.org/api/ and sources of the data: https://transitous.org/sources/
"""
from __future__ import annotations

import asyncio
from collections import OrderedDict
from datetime import UTC, datetime
import json
import logging
import time

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util
from homeassistant.util.location import distance

from .const import REPOSITORY, VERSION
from .journeys import Journey
from .sentences import words

_LOGGER = logging.getLogger(__name__)
GEOCODE = "https://api.transitous.org/api/v1/geocode"
PLAN = "https://api.transitous.org/api/v6/plan"
HEADERS = {"User-Agent": f"DODENA-AKUDIKO/{VERSION} (https://github.com/{REPOSITORY})", "Accept": "application/json"}
PATIENCE = 8.0                 # seconds for one answer
LARGEST = 2_000_000            # bytes
KEPT = 60.0                    # seconds an answer is used again
MOST_KEPT = 20
MOST_A_DAY = 300               # requests; the service asks for restraint
WALK = "WALK"
# Different words for the same thing, as people and timetables write it
STATION = {"hbf": "hauptbahnhof", "bf": "bahnhof", "bhf": "bahnhof", "str": "strasse"}
TROUBLE = "Der Fahrplandienst antwortet gerade nicht."


class NoAnswer(HomeAssistantError):
    """The service could not be asked."""


def name_words(text: str) -> list[str]:
    return [STATION.get(word, word) for word in words(text).replace("-", " ").split()]


class Timetable:
    def __init__(self, hass: HomeAssistant):
        self.hass = hass
        self.clock = time.monotonic
        self.kept: OrderedDict[str, tuple[float, object]] = OrderedDict()
        self.asked: tuple[object, int] = (None, 0)       # day and number of requests

    async def get(self, address: str, params: dict) -> object:
        key = json.dumps([address, params], sort_keys=True)
        if (known := self.kept.get(key)) and self.clock() - known[0] < KEPT:
            return known[1]
        today = dt_util.now().date()
        count = self.asked[1] + 1 if self.asked[0] == today else 1
        if count > MOST_A_DAY:
            raise NoAnswer("too many requests today")
        self.asked = today, count
        try:
            async with asyncio.timeout(PATIENCE), async_get_clientsession(self.hass).get(
                    address, params=params, headers=HEADERS, allow_redirects=False) as response:
                if response.status != 200:
                    raise NoAnswer(f"status {response.status}")
                content = bytearray()
                async for part in response.content.iter_chunked(65536):
                    content += part
                    if len(content) > LARGEST:
                        raise NoAnswer("answer too large")
                result = json.loads(content)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            # The address contains start and destination, so it is not mentioned.
            raise NoAnswer(type(err).__name__) from err
        self.kept[key] = self.clock(), result
        while len(self.kept) > MOST_KEPT:
            self.kept.popitem(last=False)
        return result

    async def find(self, name: str) -> str | None:
        """Stop or coordinates of a place; of several with the same name the closest one."""
        home = self.hass.config.latitude, self.hass.config.longitude
        found = await self.get(GEOCODE, {"text": name, "language": "de", "place": f"{home[0]:.2f},{home[1]:.2f}"})
        matches = [match for match in found if isinstance(match, dict) and match.get("name") and isinstance(match.get("lat"), (int, float))
                   and isinstance(match.get("lon"), (int, float))] if isinstance(found, list) else []
        wanted = name_words(name)

        def called(match: dict) -> list[str]:
            return name_words(str(match["name"]).partition("(")[0])
        exact = [match for match in matches if match.get("type") != "ADDRESS" and called(match) == wanted]
        best = min(exact, key=lambda match: distance(*home, match["lat"], match["lon"]) or 0) if exact else next(iter(matches), None)
        if best is None:
            return None
        return str(best["id"]) if best.get("type") == "STOP" and best.get("id") else f"{best['lat']},{best['lon']}"

    async def journeys(self, origin: str, destination: str, at: datetime | None, arrive: bool) -> list[Journey]:
        """Connections in the order of their departure."""
        params = {"fromPlace": origin, "toPlace": destination, "arriveBy": str(arrive).lower(), "numItineraries": "5",
                  "detailedLegs": "false", "detailedTransfers": "false", "language": "de"}
        if at is not None:
            params["time"] = at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        answer = await self.get(PLAN, params)
        found = [journey for itinerary in (answer.get("itineraries") or [] if isinstance(answer, dict) else [])
                 if (journey := read(itinerary)) is not None]
        return sorted(found, key=lambda journey: journey.departure)


def instant(value: object) -> datetime | None:
    found = dt_util.parse_datetime(value) if isinstance(value, str) else None
    return found if found and found.tzinfo else None


def read(itinerary: object) -> Journey | None:
    """Connection of an answer; None if it is only a way on foot or not understood."""
    try:
        rides = [leg for leg in itinerary["legs"] if leg["mode"] != WALK]
        if not rides:
            return None
        first, last = rides[0], rides[-1]
        departure, planned = instant(first["startTime"]), instant(first["scheduledStartTime"])
        arrival, leave = instant(last["endTime"]), instant(itinerary["startTime"])
        if None in (departure, planned, arrival):
            return None
        return Journey(tuple(line(leg) for leg in rides), str(first["from"]["name"]), str(last["to"]["name"]), planned, departure, arrival,
                       leave, any(leg.get("cancelled") for leg in rides))
    except (KeyError, TypeError, IndexError):
        _LOGGER.debug("A connection of the timetable service was not understood")
        return None


def line(leg: dict) -> str:
    """"Bus 260"; many lines are only called by their number."""
    name = str(leg.get("displayName") or leg.get("routeShortName") or leg.get("routeLongName") or "").strip()
    kind = {"BUS": "Bus", "COACH": "Bus", "TRAM": "Tram", "SUBWAY": "U-Bahn", "FERRY": "Fähre"}.get(leg["mode"], "Zug")
    return f"{kind} {name}".strip() if not name or name[0].isdigit() else name
