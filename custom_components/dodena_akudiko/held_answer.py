"""Keeps back what the language model says too early.

Home Assistant speaks the words of the model while they are still being written. AKUDIKO may let the
model look again after "Dazu habe ich keine Daten.", so this sentence must not have been spoken by then,
and neither must a marker such as AKUDIKO_DENIED, even if it is misspelled.
Everything else is passed on at once, unless another player speaks instead of the device.
"""
from __future__ import annotations

from .refusal import NO_DATA

MARKER = "AKUDIKO_"                                  # all of them begin like this


class HeldAnswer:
    """Stands between the talk of the model and the speech output for one request."""

    def __init__(self, chat_log, everything: bool = False):
        self.log = chat_log
        self.everything = everything                 # nothing is spoken before the whole answer is known
        self.listener = chat_log.delta_listener      # None if nothing is spoken before the end
        self.begin()

    def __enter__(self) -> HeldAnswer:
        if self.listener:
            self.log.delta_listener = self.receive
        return self

    def __exit__(self, *_error) -> None:
        self.log.delta_listener = self.listener

    def begin(self) -> None:
        self.held = ""                               # beginning of a message that is perhaps this sentence or a marker
        self.free = False                            # it is none of them

    def receive(self, log, delta: dict) -> None:
        if delta.get("role") or delta.get("tool_calls"):
            # The model goes on working, so what is held was no answer.
            self.begin()
        content = delta.get("content")
        if self.free or not content or delta.get("role", "assistant") != "assistant":
            self.listener(log, delta)
            return
        self.held += content
        begun = self.held.strip()
        if self.everything or begun.startswith(MARKER) or MARKER.startswith(begun) or NO_DATA.startswith(begun):
            delta = {key: value for key, value in delta.items() if key != "content"}
        else:
            delta, self.held, self.free = {**delta, "content": self.held}, "", True
        if delta:
            self.listener(log, delta)

    def release(self, answer: str | None) -> None:
        """Nobody looks again: what is held is replaced by the answer that AKUDIKO has made of it."""
        if self.held and answer:
            self.listener(self.log, {"content": answer})
        self.begin()
