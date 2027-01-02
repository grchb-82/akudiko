"""Common ground of all DODENA integrations that an AKUDIKO can ask."""
from .page import Page
from .values import facts, installed, values


class Source:
    key = ""            # name for the options and the language model
    title = ""
    topics = ""         # tells the language model what can be asked
    domain = ""
    keys: tuple[str, ...] = ()       # only these values are ever read
    ranks: tuple[str, ...] = ()      # who may ask; empty means everybody

    def __init__(self, management):
        self.m = management
        self.c = management.c

    @property
    def hass(self):
        return self.c.hass

    def installed(self) -> bool:
        return installed(self.hass, self.domain)

    def name(self) -> str:
        """Short name for the display."""
        return self.title.removeprefix("DODENA ")

    async def page(self, pod: str) -> Page:
        """Contents of the page on the display."""
        return Page(())

    def values(self):
        return values(self.hass, self.domain, self.keys)

    async def read(self, about: str | None = None) -> dict:
        return {"facts": facts(self.values(), about)}
