"""DODENA ZIGARIA (formerly SCALOS): what is left on the detergent scale."""
from __future__ import annotations

from homeassistant.core import State
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .page import Card, Page
from .source import Source
from .values import MISSING, amount, facts, number, plain, spoken_number, Value, words

MODELS = {"zigaria", "scalos", "smart-scale"}       # project names of the firmware
# End of the entity name after the product, longest first
VALUES = ("Durchschnittliche Dosierung", "Nachbestellung erforderlich", "Verbleibende Waschgänge",
          "Behälter vorhanden", "Letzte Entnahme", "Füllstand", "Bestand", "Status")


class Scalos(Source):
    key = "scalos"
    title = "DODENA ZIGARIA"
    topics = "detergent on the scale: amount left, remaining washes"

    def version(self) -> str | None:
        """Firmware of the scale; ESPHome adds its own version in brackets."""
        devices = dr.async_get(self.hass)
        found = [(devices.async_get(device).sw_version or "").split(" ")[0] for device in sorted(self.devices())]
        return next(filter(None, found), "–") if found else None

    async def page(self, pod: str) -> Page:
        """One card for every product on the scale."""
        cards = []
        for product, states in self.products().items():
            stock, level, washes, dose = (states.get(kind) for kind in ("Bestand", "Füllstand", "Verbleibende Waschgänge", "Durchschnittliche Dosierung"))
            amount_left = number(stock.state) if stock else None
            lines = [(label, f"{spoken_number(number(state.state) or 0, 0)} {state.attributes.get('unit_of_measurement') or ''}".strip())
                     for label, state in (("Waschgänge", washes), ("Dosierung", dose)) if state and number(state.state) is not None]
            if (order := states.get("Nachbestellung erforderlich")) and order.state == "on":
                lines = [*lines[:1], ("Nachbestellen", "")]
            away = (present := states.get("Behälter vorhanden")) is not None and present.state == "off"
            cards.append(Card(plain(product), "Nicht da" if away else spoken_number(amount_left) if amount_left is not None else "",
                              "" if away or amount_left is None else stock.attributes.get("unit_of_measurement") or "",
                              percent=number(level.state) if level and not away else None, lines=tuple(lines)))
        return Page(tuple(cards))

    def devices(self) -> set[str]:
        return {device.id for device in dr.async_get(self.hass).devices
                if (device.manufacturer or "").casefold() == "dodena" and (device.model or "").casefold() in MODELS}

    def installed(self) -> bool:
        return bool(self.devices())

    def values(self) -> list[Value]:
        """The key consists of the product and the kind of value, as named by the firmware."""
        devices, found = self.devices(), []
        for entity in er.async_get(self.hass).entities.values():
            if entity.platform != "esphome" or entity.device_id not in devices or entity.disabled_by:
                continue
            name = getattr(entity, "original_name_unprefixed", None) or entity.original_name or ""
            state = self.hass.states.get(entity.entity_id)
            if name.endswith(tuple(f" {kind}" for kind in VALUES)) and state and state.state not in MISSING:
                found.append(Value(name, "", entity.device_id, state))
        return sorted(found, key=lambda value: value.key)

    async def read(self, about: str | None = None) -> dict:
        return {"facts": facts(self.values(), about)}

    def products(self) -> dict[str, dict[str, State]]:
        result: dict[str, dict[str, State]] = {}
        for value in self.values():
            kind = next(kind for kind in VALUES if value.key.endswith(f" {kind}"))
            result.setdefault(value.key.removesuffix(f" {kind}"), {})[kind] = value.state
        return result

    async def stock(self, pod: str, name: str) -> str | None:
        """Amount left of a product on the scale."""
        wanted = words(name)
        found = {product: states for product, states in self.products().items()
                 if wanted and all(word in product.casefold() for word in wanted)}
        if len(found) != 1:
            return None
        (product, states), = found.items()
        product = plain(product)
        if (present := states.get("Behälter vorhanden")) and present.state == "off":
            return f"{product} steht gerade nicht auf der Waage."
        if (stock := states.get("Bestand")) is None or number(stock.state) is None:
            return None
        text = f"Auf der Waage: {product}, noch {amount(stock.state, stock.attributes.get('unit_of_measurement'))}"
        washes = states.get("Verbleibende Waschgänge")
        left = number(washes.state) if washes else None
        return text + (f", das reicht für etwa {amount(left, None, 0)} {'Waschgang' if round(left) == 1 else 'Waschgänge'}."
                       if left is not None else ".")
