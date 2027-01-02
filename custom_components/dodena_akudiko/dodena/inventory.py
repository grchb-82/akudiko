"""DODENA Home Inventory: stock of an article and bookings, which always need a spoken confirmation."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import time
from uuid import uuid4

from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import area_registry as ar
from homeassistant.util import dt as dt_util

from ..const import CONFIRMED
from .page import Card, Page
from .source import Source
from .values import amount, listing, plain, spoken_day, words

SEARCH = "find_articles"
OUTDATED = "Dafür muss Home Inventory auf Version 0.1.16 oder neuer aktualisiert werden."
CONFIRM_WITHIN = 60.0    # seconds for the answer to the question
TIMEOUT = 8
MAX_NAMED = 4
QUESTION = "Soll ich das buchen?"
OPERATIONS = {"entnehmen": "consume", "einbuchen": "restock"}


@dataclass(frozen=True)
class Booking:
    action: str
    data: dict
    until: float
    text: str           # the whole question


class Inventory(Source):
    key = "inventory"
    title = "DODENA Home Inventory"
    topics = "household stock: amount, storage location and expiry date of an article; about must be the article"
    domain = "dodena_home_inventory"
    keys = ("low_stock", "products", "locations")
    question = QUESTION
    declined = "Nicht gebucht."

    def __init__(self, management):
        super().__init__(management)
        self.clock = time.monotonic
        self.open: dict[str, Booking] = {}      # device -> booking that waits for its confirmation

    async def page(self, pod: str) -> Page:
        """Numbers only; Home Inventory names no articles without a search."""
        known = {value.key: value.state.state for value in self.values()}
        if "low_stock" not in known:
            return Page(())
        lines = [(label, known[key]) for label, key in (("Artikel", "products"), ("Lagerorte", "locations")) if key in known]
        return Page((Card("Knapp", known["low_stock"], "Artikel", lines=tuple(lines)),))

    async def find(self, name: str) -> dict:
        async with asyncio.timeout(TIMEOUT):
            return await self.hass.services.async_call(
                self.domain, SEARCH, {"name": name.strip()[:100]}, blocking=True, return_response=True,
                context=Context())

    def outdated(self) -> bool:
        return not self.hass.services.has_service(self.domain, SEARCH)

    async def read(self, about: str | None = None) -> dict:
        if self.outdated():
            return {"say": OUTDATED}
        if not words(about):
            return {"result": "call again with the name of an article as about"}
        found = await self.find(about)
        if similar := self.similar(found):
            return {"matching_articles": 0, "similar_articles": [plain(article["name"]) for article in similar],
                    "note": "None has exactly this name. Ask whether one of the similar ones was meant."}
        return {"matching_articles": found["total"], "articles": [
            {"name": plain(article["name"]), "stock": self.quantity(article["quantity"], article["unit"]),
             "locations": [f"{plain(place['name']) or 'Ort ohne Namen'}: {self.quantity(place['quantity'], article['unit'])}"
                           for place in article["locations"]],
             "next_expiry": self.expiry(article)} for article in found["articles"]]}

    @staticmethod
    def similar(found: dict) -> list[dict]:
        """Articles with a similar name if none has the wanted one; Home Inventory names them from 0.1.17 on."""
        return [] if found["articles"] else found.get("similar") or []

    @staticmethod
    def places(locations: list[dict]) -> str:
        """Names of storage locations; before 0.1.17 Home Inventory gives an internal key for some, which is left out."""
        return listing([name for place in locations if (name := plain(place["name"]))])

    @staticmethod
    def quantity(value: object, unit: str) -> str:
        return amount(value, unit, 3)

    @staticmethod
    def expiry(article: dict) -> str | None:
        day = dt_util.parse_date(article.get("next_expiry") or "")
        return spoken_day(day) if day else None

    async def stock(self, pod: str, name: str) -> str | None:
        """Amount and storage locations of the matching articles."""
        if self.outdated():
            return OUTDATED
        found = await self.find(name)
        if not found["articles"]:
            return None
        parts = []
        for article in found["articles"][:MAX_NAMED]:
            title, places = plain(article["name"]), self.places(article["locations"])
            parts.append(f"{title}: {self.quantity(article['quantity'], article['unit'])}{f', {places}' if places else ''}."
                         if article["locations"] else f"{title}: nicht mehr vorrätig.")
        others = found["total"] - len(parts)
        return " ".join(parts) + (f" Dazu {others} weitere Artikel." if others > 1 else
                                  " Dazu ein weiterer Artikel." if others else "")

    # Bookings

    async def propose(self, pod: str, operation: str, name: str, quantity: object, place: str | None) -> str:
        """Prepare a booking and return the question, or the reason why it is not possible."""
        origin = self.c.verify_origin(pod)
        if self.outdated():
            return OUTDATED
        if self.pending(pod):
            return "Bitte immer nur einen Artikel auf einmal buchen."
        count = self.count(quantity)
        if count is None:
            return "Diese Menge kann ich nicht buchen."
        found = await self.find(name)
        articles, similar = found["articles"], self.similar(found)
        missing = f"{plain(name, 40)} finde ich nicht"
        if not articles and len(similar) != 1:
            return (f"{missing}. Ähnlich heißen: {listing([plain(a['name']) for a in similar], 'oder')}. Welchen Artikel meinst du?"
                    if similar else f"{missing} in Home Inventory.")
        if len(articles) > 1 and words(articles[0]["name"]) != words(name):
            return (f"Das passt auf mehrere Artikel: {listing([plain(a['name']) for a in articles[:MAX_NAMED]])}. "
                    "Welchen meinst du?")
        article = (articles or similar)[0]
        title, action = plain(article["name"]), OPERATIONS[operation]
        location, problem = self.location(article, action, count, place)
        if problem:
            return problem if articles else f"{missing}, am ähnlichsten ist {title}. {problem}"
        room = ar.async_get(self.hass).async_get_area(origin)
        kind, way = ("Entnahme", "aus") if action == "consume" else ("Zugang", "nach")
        where = self.places([location])
        question = f"{kind}: {title}, {self.quantity(count, article['unit'])}{f', {way} {where}' if where else ''}. {QUESTION}"
        if not articles:
            question = f"{missing}. Meinst du {title}? {question}"
        self.open[pod] = Booking(action, {
            "article_number": article["article_number"], "quantity": str(count), "location_id": location["location_id"],
            # The same key for the whole question: a repeated confirmation never books twice.
            "event_key": uuid4().hex, "note": f"AKUDIKO {room.name if room else ''}".strip(),
        }, self.clock() + CONFIRM_WITHIN, question)
        return question

    @staticmethod
    def count(quantity: object) -> Decimal | None:
        try:
            value = Decimal(str(quantity).replace(",", "."))
        except InvalidOperation:
            return None
        if not value.is_finite() or not 0 < value <= 1000 or value != round(value, 3):
            return None
        return value.normalize() if value != value.to_integral() else value.quantize(Decimal(1))

    def location(self, article: dict, action: str, count: Decimal, place: str | None) -> tuple[dict, str | None]:
        """Storage location of a booking, or a sentence that says what is missing."""
        title, places = plain(article["name"]), article["locations"]
        if action == "restock" and (article["needs_expiry"] or article["needs_batch"]):
            return {}, f"{title} braucht ein Haltbarkeitsdatum oder eine Charge. Bitte den Zugang in Home Inventory buchen."
        default = article["default_location"]
        if action == "restock" and default and all(p["location_id"] != default["location_id"] for p in places):
            places = [*places, {**default, "quantity": "0"}]
        if place:
            chosen = [p for p in places if words(p["name"]) == words(place)]
        else:
            chosen = [p for p in places if default and p["location_id"] == default["location_id"]]
            # Withdraw from the only place, even if it is not the default one.
            if len(places) == 1:
                chosen = places
        if len(chosen) != 1:
            if not places:
                return {}, (f"{title} ist nicht mehr vorrätig." if action == "consume" else
                            f"Für {title} ist kein Standardlagerort hinterlegt.")
            if not (names := self.places(places)):
                return {}, f"{title} liegt an mehreren Orten. Bitte in Home Inventory buchen."
            return {}, f"{title} liegt an diesen Orten: {names}. Welchen meinst du?"
        if action == "consume" and Decimal(chosen[0]["quantity"]) < count:
            where = self.places(chosen)
            return {}, (f"Von {title} sind dort nur noch {self.quantity(chosen[0]['quantity'], article['unit'])}"
                        f"{f': {where}' if where else ''}.")
        return chosen[0], None

    def pending(self, pod: str) -> bool:
        booking = self.open.get(pod)
        if booking and self.clock() > booking.until:
            del self.open[pod]
            return False
        return booking is not None

    def asked(self, pod: str) -> str | None:
        """The whole question that waits for an answer."""
        return self.open[pod].text if self.pending(pod) else None

    def discard(self, pod: str) -> None:
        self.open.pop(pod, None)

    async def confirm(self, pod: str) -> str:
        """Carry out the confirmed booking."""
        booking = self.open.pop(pod)
        self.c.verify_origin(pod)
        self.m.dodena.source(self.key)      # still released
        try:
            async with asyncio.timeout(TIMEOUT):
                await self.hass.services.async_call(self.domain, booking.action, booking.data, blocking=True,
                                                    context=Context())
        except ServiceValidationError as err:
            return f"Nicht gebucht. {plain(err, 120)}"
        except (HomeAssistantError, TimeoutError):
            return "Es ist unklar, ob gebucht wurde. Bitte den Bestand in Home Inventory prüfen."
        return CONFIRMED
