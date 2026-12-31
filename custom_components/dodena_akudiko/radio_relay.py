"""Radio for players that cannot fetch a station themselves: Home Assistant passes it on as MP3.

DLNA receivers, for example, refuse addresses with https. They get an address of Home Assistant instead, the same
way as for spoken answers. It contains a random name, is only valid for one start and only leads to that station.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import secrets

from aiohttp import web

from homeassistant.components.ffmpeg import get_ffmpeg_manager
from homeassistant.components.http import HomeAssistantView
from homeassistant.components.media_source import async_resolve_media
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
URL = f"/api/{DOMAIN}/radio/"
KEY = f"{DOMAIN}_radio_relay"
NEEDY = frozenset({"dlna_dmr"})         # integrations whose players only play plain addresses of the own network
PROTOCOLS = "http,https,tcp,tls,crypto"     # a playlist of a station must not lead to files of Home Assistant
CHUNK = 4096
FIRST_SOUND = 10                        # seconds until a station has to send something
MOST = 2                                # connections of a player to one address; some ask twice


def arguments(binary: str, source: str) -> list[str]:
    return [binary, "-nostdin", "-loglevel", "quiet", "-protocol_whitelist", PROTOCOLS,
            "-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5", "-i", source,
            "-vn", "-map_metadata", "-1", "-ac", "2", "-ar", "44100", "-b:a", "192k", "-f", "mp3", "pipe:1"]


class Relay(HomeAssistantView):
    requires_auth = False               # the random name is the permission, as for spoken answers
    url = URL + "{name}"
    name = f"api:{DOMAIN}:radio"

    def __init__(self, hass: HomeAssistant):
        self.hass = hass
        self.sources: dict[str, str] = {}                   # name of an address -> station
        self.names: dict[str, str] = {}                     # device -> name of its address
        self.running: dict[str, list[asyncio.subprocess.Process]] = {}

    async def open(self, pod: str, station: str, player: str) -> str:
        """Address of a station for a player; the one before is not valid any more."""
        source = (await async_resolve_media(self.hass, station, player)).url
        if not source.startswith(("http://", "https://")):
            raise HomeAssistantError("the station has no address on the internet")
        self.close(pod)
        name = self.names[pod] = secrets.token_urlsafe(12) + ".mp3"
        self.sources[name] = source
        # Without a query Home Assistant would add a long signature, which some players do not accept.
        return f"{URL}{name}?radio"

    @callback
    def close(self, pod: str) -> None:
        name = self.names.pop(pod, None)
        self.sources.pop(name, None)
        for process in self.running.pop(name, ()):
            stop(process)

    async def head(self, request: web.Request, name: str) -> web.Response:
        """Asked before the sound, to know its kind."""
        return web.Response(content_type="audio/mpeg") if name in self.sources else web.Response(status=404)

    async def get(self, request: web.Request, name: str) -> web.StreamResponse:
        if name not in self.sources:
            return web.Response(status=404)
        # Home Assistant cancels this task when it stops.
        return await self.hass.async_create_background_task(self.pass_on(request, name), "AKUDIKO radio")

    async def pass_on(self, request: web.Request, name: str) -> web.StreamResponse:
        process = await asyncio.create_subprocess_exec(
            *arguments(get_ffmpeg_manager(self.hass).binary, self.sources[name]),
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        running = self.running.setdefault(name, [])
        running.append(process)
        while len(running) > MOST:
            stop(running.pop(0))
        try:
            async with asyncio.timeout(FIRST_SOUND):
                sound = await process.stdout.read(CHUNK)
            if not sound:
                raise TimeoutError
            response = web.StreamResponse(headers={"Cache-Control": "no-cache"})
            response.content_type = "audio/mpeg"
            await response.prepare(request)
            with contextlib.suppress(ConnectionError):          # the player has hung up
                while sound:
                    await response.write(sound)
                    sound = await process.stdout.read(CHUNK)
                await response.write_eof()
            return response
        except TimeoutError:
            _LOGGER.warning("A radio station sends nothing that could be passed on")
            return web.Response(status=502)
        finally:
            stop(process)
            if process in running:
                running.remove(process)
            await process.wait()


def stop(process: asyncio.subprocess.Process) -> None:
    with contextlib.suppress(ProcessLookupError):
        if process.returncode is None:
            process.kill()


def relay(hass: HomeAssistant) -> Relay:
    """The only one of Home Assistant, because an address cannot be removed again."""
    if KEY not in hass.data:
        hass.data[KEY] = Relay(hass)
        hass.http.register_view(hass.data[KEY])
    return hass.data[KEY]


@callback
def close(hass: HomeAssistant, pod: str) -> None:
    if KEY in hass.data:
        hass.data[KEY].close(pod)


def needs_relay(hass: HomeAssistant, player: str) -> bool:
    entity = er.async_get(hass).async_get(player)
    return entity is not None and entity.platform in NEEDY
