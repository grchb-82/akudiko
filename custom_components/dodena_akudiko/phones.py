"""iPhones as beacons.

An iPhone changes its Bluetooth address every few minutes. Whoever has its identity key (IRK)
recognises the addresses nevertheless. A device gets the key by pairing with the phone once, on
its page "iPhone anlernen", and hands it over here; from here all devices get it. The keys travel
over the encrypted connection of wake_word.py, or sealed for one further anchor, see sealing.py.
They never appear in a state, a log or the diagnostics, and are never shown again.
"""
from __future__ import annotations

import base64
import binascii
from functools import partial
import hashlib
import logging
import re
import time

from homeassistant.exceptions import HomeAssistantError

from .beacons import IPHONE, MAX_BEACONS, beacon_ids
from .const import ANCHOR_KEY_NAME, DOMAIN, PHONE_KEYS_ACTION, PHONE_KEYS_NAME
from .crew import CAPTAIN, FIRST_OFFICER
from .policy import Denied
from .sealing import public_key, seal
from .wake_word import KEYS, MAX_PERSONS, PHONE, TICKET, person_folder

_LOGGER = logging.getLogger(__name__)
KEY_SIZE = 16
SESSION = 300.0            # seconds in which a device may hand over a key
RETRY = 30.0               # seconds until the keys are offered again
CHOICES = "?"              # offers the two questions after the registration, see phone_enrolling.h
CHOOSING = 130.0           # seconds in which they can be answered
SHOW_PLACE, SHARE_ROOM = 1, 2
# Whether a person may register a phone at a device, see phone_enrolling.h.
GIVEN, NEEDS_CODE, NEEDS_BEACON = range(3)
# Answers to a device.
REGISTERED, TAKEN, FULL, REGISTERED_WITHOUT_RANK, REFUSED = 1, 2, 3, 4, 5
REFERENCE, EXPONENT = -59.0, 2.0     # until the phone is calibrated


def parse_key(text: str) -> str | None:
    """Key as 32 hexadecimal digits, or in the Base64 notation of the Apple keychain."""
    text = text.strip().removeprefix("irk:")
    try:
        key = base64.b64decode(text, validate=True)[::-1] if text.endswith("=") else binascii.unhexlify(text)
    except (binascii.Error, ValueError):
        return None
    return key.hex() if len(key) == KEY_SIZE and any(key) else None


def key_list(beacons: dict) -> bytes:
    """Transfer ID and key of every registered phone, see phone_keys.h."""
    return b"".join(transfer_id.encode() + bytes.fromhex(beacons[label]["irk"])
                    for transfer_id, label in beacon_ids(beacons).items() if beacons[label].get("kind") == IPHONE)


class Phones:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.clock = time.monotonic
        self.offered: dict[str, tuple[str, float]] = {}      # device -> version and time of the last offer
        self.registered: dict[str, str] = {}                 # device -> beacon whose owner may still choose

    @property
    def beacons(self) -> dict[str, dict]:
        return self.c.options.get("beacons", {})

    # Keys for the devices

    def supported(self, pod: str) -> bool:
        """Older firmware rejects a list of beacons that contains phones."""
        return self.m.offers(pod, "sensor", PHONE_KEYS_NAME)

    async def update(self) -> None:
        """Send the keys to every device that does not have the current ones."""
        waiting, self.registered = self.registered, {}
        for pod, label in waiting.items():
            # The change of the options has ended the transfer that brought the key.
            await self.m.wake_word.invite(pod, PHONE, CHOOSING, CHOICES, partial(self.choose, pod, label))
        content = key_list(self.beacons)
        if not content:
            return
        version, now = hashlib.sha256(content).hexdigest()[:12], self.clock()
        for pod in self.c.options.get("pods", {}):
            if self.due(pod, version, now) and not self.m.wake_word.expected(pod):
                self.offered[pod] = version, now
                await self.m.wake_word.invite(pod, KEYS, TICKET, f"{version},{len(content)}", data=content)
        for anchor in self.c.options.get("anchors", {}):
            recipient = public_key(self.m.state(anchor, "sensor", ANCHOR_KEY_NAME))
            if recipient and self.due(anchor, version, now):
                self.offered[anchor] = version, now
                await self.send(anchor, version, seal(recipient, version, content))

    def due(self, device: str, version: str, now: float) -> bool:
        """Whether a device lacks the current keys and has not been offered them a moment ago."""
        last = self.offered.get(device)
        return (self.supported(device) and self.m.state(device, "sensor", PHONE_KEYS_NAME) not in (version, "", "unknown", "unavailable")
                and not (last and last[0] == version and now - last[1] < RETRY))

    async def send(self, anchor: str, version: str, sealed: str) -> None:
        """A further anchor has no address for the connection of wake_word.py if it uses Thread."""
        try:
            await self.m.run_pod_action(anchor, PHONE_KEYS_ACTION, version=version, content=sealed)
        except (Denied, HomeAssistantError, TimeoutError) as err:
            _LOGGER.warning("Keys of iPhones: an anchor could not be reached: %s", type(err).__name__)

    # Registration

    def persons(self, pod: str) -> dict[str, int]:
        """Persons of Home Assistant, the one next to the device first, and whether they may register a phone."""
        closest, granted, codes = self.m.codes.person_at(pod), self.m.codes.granted(pod), self.m.codes.persons
        states = sorted(self.c.hass.states.async_all("person"), key=lambda state: (state.entity_id != closest, state.name))
        # A code protects the data of a person; a foreign phone must not take the place of the beacon.
        return {state.entity_id: GIVEN if state.entity_id == granted or not codes.get(state.entity_id, {}).get("hash")
                else NEEDS_CODE if state.entity_id == closest else NEEDS_BEACON for state in states[:MAX_PERSONS]}

    async def begin(self, pod: str) -> None:
        """The page "iPhone anlernen" was opened."""
        self.m.wake_word.revoke(pod)
        try:
            self.c.verify_origin(pod)
        except Denied:
            return
        # Decided now: while a phone is paired, the device receives no beacons.
        persons, granted = self.persons(pod), self.m.codes.granted(pod)
        rows = (f"{re.sub(r'[|,;]', ' ', self.c.hass.states.get(person).name)[:20]}|{permission}"
                for person, permission in persons.items())
        await self.m.wake_word.invite(pod, PHONE, SESSION, ";".join((*rows, CHOICES)), partial(self.receive, pod, persons, granted))

    async def receive(self, pod: str, persons: dict[str, int], granted: str | None, number: int, content: bytes) -> int:
        """Key of a phone that was paired at a device."""
        person = list(persons)[number] if number < len(persons) else None
        if person is None or persons[person] != GIVEN or len(content) != KEY_SIZE or not any(content):
            return REFUSED
        answer = self.register(pod, person, content.hex(), trusted=person == granted)
        if pod in self.registered:
            # A phone that was known before changes no options, so nobody else sends the invitation.
            self.c.hass.async_create_task(self.update())
        return answer

    async def choose(self, pod: str, label: str, _number: int, content: bytes) -> int:
        """Whether the devices show the place of a phone, and whether Home Assistant gets its room."""
        beacons = self.beacons
        if len(content) != 1 or content[0] > SHOW_PLACE | SHARE_ROOM or label not in beacons:
            return REFUSED
        shown, shared = bool(content[0] & SHOW_PLACE), bool(content[0] & SHARE_ROOM)
        config = {**beacons[label], "show_location": shown, "tracker": shared}
        self.notify(pod, self.m.presence.person_name(label) or label, label, shown, shared, False)
        self.c.hass.config_entries.async_update_entry(
            self.c.entry, options={**self.c.options, "beacons": {**beacons, label: config}})
        return REGISTERED

    def register(self, pod: str, person: str, key: str, trusted: bool) -> int:
        """Register a phone. Only an authorized person takes the rank over to the phone."""
        options = self.c.options
        beacons = options.get("beacons", {})
        known = next((label for label, config in beacons.items() if config.get("irk") == key), None)
        if known is not None:
            if beacons[known].get("person") != person:
                return TAKEN
            self.registered[pod] = known
            return REGISTERED
        if len(beacons) >= MAX_BEACONS:
            return FULL
        own = [label for label, config in beacons.items() if config.get("consent") and self.m.presence.person(label) == person]
        name = self.c.hass.states.get(person).name
        label = self.free_label(name)
        ranks = [rank for rank in (CAPTAIN, FIRST_OFFICER) if set(own) & set(options.get(rank, []))]
        options["beacons"] = {**beacons, label: {
            "kind": IPHONE, "irk": key, "person": person, "owner_pod": pod, "alarm_pods": [], "consent": True,
            "calibrated": False, "reference": REFERENCE, "exponent": EXPONENT,
            "show_location": any(beacons[other].get("show_location") for other in own), "tracker": False}}
        if trusted:
            options |= {rank: [*options[rank], label] for rank in ranks}
        self.registered[pod] = label
        # The devices are informed by the listener in __init__.py, after this one has got its answer.
        self.c.hass.config_entries.async_update_entry(self.c.entry, options=options)
        missing = bool(ranks) and not trusted
        self.notify(pod, name, label, options["beacons"][label]["show_location"], False, missing)
        return REGISTERED_WITHOUT_RANK if missing else REGISTERED

    def free_label(self, name: str) -> str:
        base = f"{person_folder(name.split()[0] if name.split() else name)}-iphone"
        return next(label for label in (base, *(f"{base}-{number}" for number in range(2, MAX_BEACONS + 2)))
                    if label not in self.beacons)

    def notify(self, pod: str, name: str, label: str, shown: bool, shared: bool, rank_missing: bool) -> None:
        """Nobody shall be able to register a phone unnoticed."""
        from homeassistant.components import persistent_notification
        room = self.m.location.area_name(self.c.options["pods"][pod]["area"]) or "?"
        text = f"Am AKUDIKO in „{room}“ wurde ein iPhone als Beacon „{label}“ für {name} registriert."
        if not shown:
            text += " Die AKUDIKOs zeigen seinen Ort nicht; das lässt sich in den Optionen des Beacons freigeben."
        if shared:
            text += f" Der Raum steht in „Beacon {label}“; dieses Gerät unter Einstellungen → Personen zuordnen."
        else:
            text += " In Home Assistant erscheint es erst als Gerät, wenn in den Optionen des Beacons der Gerätetracker eingeschaltet ist."
        if rank_missing:
            text += " Captain oder Nummer 1 ist noch der bisherige Beacon; das iPhone bitte in den Optionen ergänzen."
        text += " Falls das unbekannt ist: In den Optionen die Einwilligung dieses Beacons entfernen."
        persistent_notification.async_create(self.c.hass, text, "AKUDIKO: iPhone registriert", f"{DOMAIN}_{label}")
