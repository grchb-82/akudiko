"""Ephemeral administrator-issued authorizations, never exposed to an LLM."""
from dataclasses import dataclass
import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque

from .policy import Denied

WORDS = ("ALPHA", "BRAVO", "CHARLIE", "DELTA", "ECHO", "FOXTROTT", "GOLF",
         "HOTEL", "INDIA", "JULIETT", "KILO", "LIMA", "MIKE", "NOVEMBER",
         "OSCAR", "PAPA", "QUEBEC", "ROMEO", "SIERRA", "TANGO", "UNIFORM",
         "VICTOR", "WHISKEY", "XRAY", "YANKEE", "ZULU")
ALPHABET = WORDS + tuple(str(i) for i in range(10))


@dataclass(frozen=True)
class Ticket:
    digest: bytes
    deadline: float
    duration: int


class Authorizations:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.key = secrets.token_bytes(32)
        self.tickets: dict[tuple[str, str], Ticket] = {}
        self.grants: dict[tuple[str, str], float] = {}
        self.attempts = defaultdict(deque)

    def digest(self, pod, area, code):
        normalized = " ".join(code.upper().split())
        return hmac.digest(self.key, f"{pod}\0{area}\0{normalized}".encode(), hashlib.sha256)

    def issue(self, pod: str, area: str, duration: int) -> str:
        if not 1 <= duration <= 15:
            raise Denied("invalid grant duration")
        code = " ".join(secrets.choice(ALPHABET) for _ in range(6))
        self.tickets[pod, area] = Ticket(self.digest(pod, area, code), self.clock()+120, duration)
        return code

    def redeem(self, pod: str, area: str, code: str) -> None:
        now = self.clock()
        attempts = self.attempts[pod]
        while attempts and now-attempts[0] >= 120:
            attempts.popleft()
        if len(attempts) >= 5:
            raise Denied("authorization rate limited")
        attempts.append(now)
        ticket = self.tickets.get((pod, area))
        if (not ticket or ticket.deadline <= now or not isinstance(code, str) or len(code)>100
                or not hmac.compare_digest(ticket.digest, self.digest(pod, area, code))):
            raise Denied("invalid or expired authorization")
        self.tickets.pop((pod, area))
        self.grants[pod, area] = now+60*ticket.duration

    def valid(self, pod: str, area: str) -> bool:
        return self.grants.get((pod, area), 0) > self.clock()

    def revoke(self, pod: str, area: str) -> None:
        self.grants.pop((pod, area), None)
        self.tickets.pop((pod, area), None)

    def clear(self) -> None:
        self.grants.clear()
        self.tickets.clear()
        self.attempts.clear()
