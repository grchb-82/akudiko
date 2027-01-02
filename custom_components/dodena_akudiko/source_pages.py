"""Pages of the other DODENA integrations on the displays, and the list of their versions.

A device gets the contents only while the page is open. Personal values need the person and the code as in a talk. They
go directly to the device, so that neither an entity nor an event of Home Assistant ever contains them.
"""
from __future__ import annotations

import asyncio
import logging

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.loader import IntegrationNotFound, async_get_integration

from .const import PAGE_ACTION, PAGE_RESULT_ACTION, SCREEN_NAME, SOURCE_LETTERS, SOURCE_SCREENS, SOURCES_NAME, VERSION
from .dodena.page import field, message
from .policy import Denied
from .refusal import REQUIRED, Refusal, notice_of

_LOGGER = logging.getLogger(__name__)
MAX_TEXT = 250          # bytes; an ESPHome text accepts 255
TIMEOUT = 5
FIRST_PAGE = 13         # as in sources.h
REJECTED = "NICHT ANGENOMMEN"


class SourcePages:
    def __init__(self, management):
        self.m = management
        self.c = management.c
        self.sent: dict[str, str] = {}              # device -> contents of its open page
        self.lock = asyncio.Lock()

    def clear(self) -> None:
        self.sent.clear()

    def open_page(self, pod: str) -> str | None:
        """Integration whose page a device shows at the moment."""
        return SOURCE_SCREENS.get(self.m.state(pod, "select", SCREEN_NAME))

    def exists(self, screen: str) -> bool:
        """Whether a page belongs to an integration that is installed and released, or to none."""
        return screen not in SOURCE_SCREENS or SOURCE_SCREENS[screen] in self.m.dodena.available()

    async def update(self) -> None:
        pods = [pod for pod in self.c.options.get("pods", {}) if self.m.offers(pod, "text", SOURCES_NAME)]
        if not pods:
            return
        versions = await self.versions()
        for pod in pods:
            await self.m.sync_text(pod, SOURCES_NAME, versions)
            await self.refresh(pod)

    async def versions(self) -> str:
        """Format described in sources.h. Every integration that is installed and released is named."""
        entries = [VERSION]
        for key, source in self.m.dodena.released().items():
            if (version := await self.version(source)) is None:
                continue
            entries.append(";".join((SOURCE_LETTERS[key], field(source.name()).upper()[:22], field(version)[:10],
                                     "1" if source.installed() else "0")))
        while len("|".join(entries).encode()) > MAX_TEXT:
            entries.pop()
        return "|".join(entries)

    async def version(self, source) -> str | None:
        """Version of an integration that is set up, or of the firmware if the source is a device."""
        if not source.domain:
            return source.version()
        if not self.c.hass.config_entries.async_entries(source.domain):
            return None
        try:
            return str((await async_get_integration(self.c.hass, source.domain)).version or "–")
        except IntegrationNotFound:
            return None

    # Contents of the open page

    async def changed(self, pod: str) -> None:
        """Another page was opened."""
        self.sent.pop(pod, None)
        await self.refresh(pod)

    async def refresh(self, pod: str) -> None:
        async with self.lock:
            if (key := self.open_page(pod)) is None:
                self.sent.pop(pod, None)
                return
            content, private = await self.content(pod, key)
            if self.sent.get(pod) == content:
                return
            number = next(number for number, other in enumerate(SOURCE_SCREENS.values()) if other == key) + FIRST_PAGE
            try:
                await self.send(pod, private, page=number, content=content)
            except (Denied, HomeAssistantError, TimeoutError) as err:
                _LOGGER.debug("A page could not be sent: %s", type(err).__name__)
                return
            self.sent[pod] = content

    async def content(self, pod: str, key: str) -> tuple[str, bool]:
        """Contents, and whether they are personal."""
        source = self.m.dodena.available().get(key)
        if source is None:
            return message("Nicht eingerichtet"), False
        try:
            self.c.verify_origin(pod)
            if source.ranks and (problem := self.m.private_talk.closed(pod, source.ranks)):
                return message(problem), False
            async with asyncio.timeout(TIMEOUT):
                return (await source.page(pod)).text(bool(source.ranks)), bool(source.ranks)
        except (Denied, HomeAssistantError, TimeoutError, ValueError, KeyError) as err:
            _LOGGER.warning("The page of %s is not available: %s", source.title, type(err).__name__)
            return message("Keine Daten"), False

    async def send(self, pod: str, private: bool, **data) -> None:
        if not private:
            return await self.m.run_pod_action(pod, PAGE_ACTION, **data)
        device = dr.async_get(self.c.hass).async_get(pod)
        entry = self.c.hass.config_entries.async_get_entry(device.config_entry_id) if device else None
        connection = getattr(entry, "runtime_data", None) if entry and entry.domain == "esphome" else None
        services = getattr(connection, "services", None) or {}
        action = next((service for service in services.values() if service.name == PAGE_ACTION), None)
        if action is None:
            raise Denied("pod endpoint unavailable")
        async with asyncio.timeout(TIMEOUT):
            await connection.client.execute_service(action, data)

    # Buttons

    async def touched(self, pod: str, request: str) -> None:
        """Carry out what a button of the open page asks for."""
        try:
            problem = await self.carry_out(pod, request)
        except (Denied, HomeAssistantError, TimeoutError) as err:
            _LOGGER.warning("A request of a page was refused: %s", err if isinstance(err, Denied) else type(err).__name__)
            problem = notice_of(err) or REJECTED
        try:
            await self.m.run_pod_action(pod, PAGE_RESULT_ACTION, reason=problem)
        except (Denied, HomeAssistantError, TimeoutError):
            _LOGGER.debug("The outcome could not be shown")
        await self.changed(pod)

    async def carry_out(self, pod: str, request: str) -> str:
        """Empty if it is done, otherwise the reason for the display."""
        self.c.verify_origin(pod)
        source = self.m.dodena.available().get(self.open_page(pod) or "")
        if source is None:
            raise Denied("this DODENA integration is not available")
        page = await source.page(pod)
        if request == "clean" and page.room:
            reply = await source.clean(pod, page.room)
        elif request.startswith("mode_") and 0 < int(request[5:]) <= len(page.modes):
            reply = await source.set_mode(pod, page.modes[int(request[5:]) - 1])
        else:
            raise Denied("not offered")
        if reply == REQUIRED:
            return "CODE SAGEN"
        if isinstance(reply, Refusal):
            return reply.notice or REJECTED
        return "" if reply else REJECTED

