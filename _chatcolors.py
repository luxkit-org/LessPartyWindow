# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import random

ChatColor = tuple[float, float, float]

DEFAULT_CHAT_COLOR: ChatColor = (1.0, 1.0, 1.0)
DIM_CHAT_COLOR: ChatColor = (0.85, 0.85, 0.85)


class ChatColorTracker:
    """Assigns a consistent random color to each chat sender"""

    def __init__(self) -> None:
        self._saved: dict[str, ChatColor] = {}

    def _generate(self, sender: str) -> ChatColor:
        while True:
            color = (random.random(), random.random(), random.random())
            if sum(c * c for c in color) > 0.15:
                self._saved[sender] = color
                if len(self._saved) > 30:
                    self._saved.pop(next(iter(self._saved)))
                return color

    def get(self, sender: str) -> ChatColor:
        if sender not in self._saved:
            return self._generate(sender)
        return self._saved[sender]


def resolve_chat_color(
    tracker: ChatColorTracker,
    key: str,
    intensity: str,
    fallback: ChatColor = DEFAULT_CHAT_COLOR,
) -> ChatColor:
    if intensity == 'off':
        return fallback
    base = tracker.get(key)
    if intensity == 'strong':
        return (
            min(1.0, base[0] + 0.3),
            min(1.0, base[1] + 0.3),
            min(1.0, base[2] + 0.3),
        )
    return (
        (base[0] + 1.0) / 2.0,
        (base[1] + 1.0) / 2.0,
        (base[2] + 1.0) / 2.0,
    )
