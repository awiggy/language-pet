"""In-memory clipboard history primitives for Language Pet."""

from __future__ import annotations

from dataclasses import dataclass
import re
import time


@dataclass(frozen=True)
class ClipboardHistoryEntry:
    entry_id: int
    text: str
    language: str
    local_only: bool
    captured_at: float
    source_kind: str = "clipboard"


class ClipboardHistoryStore:
    """Keep a small, session-only, newest-first clipboard history."""

    def __init__(self, max_items: int = 30) -> None:
        self.max_items = max(1, int(max_items))
        self._entries: list[ClipboardHistoryEntry] = []
        self._next_id = 1

    @property
    def entries(self) -> tuple[ClipboardHistoryEntry, ...]:
        return tuple(self._entries)

    def add(
        self,
        text: str,
        language: str,
        *,
        local_only: bool = False,
        captured_at: float | None = None,
        source_kind: str = "clipboard",
    ) -> ClipboardHistoryEntry | None:
        candidate = text.strip()
        if not candidate:
            return None
        self._entries = [entry for entry in self._entries if entry.text != candidate]
        entry = ClipboardHistoryEntry(
            entry_id=self._next_id,
            text=candidate,
            language=language,
            local_only=bool(local_only),
            captured_at=time.time() if captured_at is None else float(captured_at),
            source_kind="ocr" if source_kind == "ocr" else "clipboard",
        )
        self._next_id += 1
        self._entries.insert(0, entry)
        del self._entries[self.max_items :]
        return entry

    def get(self, entry_id: int) -> ClipboardHistoryEntry | None:
        return next(
            (entry for entry in self._entries if entry.entry_id == entry_id),
            None,
        )

    def delete(self, entry_id: int) -> bool:
        original_count = len(self._entries)
        self._entries = [
            entry for entry in self._entries if entry.entry_id != entry_id
        ]
        return len(self._entries) != original_count

    def clear(self) -> None:
        self._entries.clear()

    def search(self, query: str) -> tuple[ClipboardHistoryEntry, ...]:
        needle = query.strip().casefold()
        if not needle:
            return self.entries
        return tuple(
            entry for entry in self._entries if needle in entry.text.casefold()
        )


def is_probable_url_clipboard(text: str) -> bool:
    candidate = text.strip()
    return bool(
        re.fullmatch(
            r"(?i)(?:https?|ftp)://[^\s]+",
            candidate,
        )
        or re.fullmatch(r"(?i)www\.[^\s]+", candidate)
    )
