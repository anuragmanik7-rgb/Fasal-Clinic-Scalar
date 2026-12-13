"""Who may use the WhatsApp bot: an optional "paid members only" gate with an allowed-numbers list.

Off by default, so everyone can use the bot. When an operator switches it on (from the WhatsApp tab, with the
admin PIN), messages from numbers that are not on the list get one short reply saying how to get access, and
nothing else. The list and the switch live in this server's memory (and in a small JSON file next to the other
generated files when one can be written), so a redeploy starts with the gate off and an empty list.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Any

NOTIFY_WINDOW_S, NOTIFY_LIMIT = 3600, 10  # a blocked number is told up to 10 times an hour, then silence
MAX_NUMBERS = 5000
FAIL_WINDOW_S, FAIL_LIMIT = 600, 10  # wrong PINs: at most 10 in 10 minutes, then the admin panel waits

BLOCKED_TEXT = (
    "Fasal Clinic on WhatsApp is open to registered members right now. "
    "Ask your FPO or KVK to register your number, then send \"hi\" again.\n"
    "फ़सल क्लिनिक WhatsApp अभी पंजीकृत सदस्यों के लिए है। अपना नंबर जुड़वाने के लिए अपने FPO या KVK से कहें, फिर \"hi\" भेजें।\n"
    "Kisan Call Centre (free): 1800-180-1551 · Tele-MANAS, if you feel low: 14416"
)


def normalize(number: str) -> str | None:
    """'+91 98765 43210', '09876543210' or 'whatsapp:+919876543210' -> '+919876543210'. A bare 10-digit
    number is taken as Indian. None if it does not look like a phone number."""
    digits = re.sub(r"\D", "", number or "")
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 10:
        digits = "91" + digits
    if not 8 <= len(digits) <= 15:
        return None
    return "+" + digits


def masked(number: str) -> str:
    """'+919876543210' -> '+91 ••••• •3210'."""
    d = number.lstrip("+")
    cc = d[:-10] if len(d) > 10 else ""
    return (f"+{cc} " if cc else "") + "••••• •" + d[-4:]


def number_id(number: str) -> str:
    return hashlib.sha256(number.encode()).hexdigest()[:12]


class Access:
    def __init__(self, path: Path | None = None):
        self._lock = threading.Lock()
        self._path = path
        self.enabled = False
        self.numbers: set[str] = set()
        self._notified: dict[str, list[float]] = {}
        self._fails: list[float] = []
        self._load()

    # ── persistence (best effort) ──
    def _load(self) -> None:
        if not (self._path and self._path.is_file()):
            return
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            self.enabled = bool(data.get("enabled"))
            self.numbers = {n for n in (normalize(x) for x in data.get("numbers", [])) if n}
        except Exception:  # noqa: BLE001 - a bad file just means a fresh start
            pass

    def _save(self) -> None:
        if not self._path:
            return
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"enabled": self.enabled, "numbers": sorted(self.numbers)}), encoding="utf-8")
            tmp.replace(self._path)
        except Exception:  # noqa: BLE001
            pass

    # ── the gate ──
    def allows(self, sender: str) -> bool:
        if not self.enabled:
            return True
        n = normalize(sender)
        return bool(n and n in self.numbers)

    def should_notify(self, sender: str, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        key = normalize(sender) or sender
        with self._lock:
            recent = [t for t in self._notified.get(key, []) if now - t < NOTIFY_WINDOW_S]
            if len(recent) >= NOTIFY_LIMIT:
                self._notified[key] = recent
                return False
            self._notified[key] = recent + [now]
            if len(self._notified) > 20000:
                self._notified.clear()
            return True

    # ── admin ──
    def check_pin(self, pin: str, expected: str, now: float | None = None) -> str:
        """'ok', 'wrong' or 'locked'."""
        now = time.time() if now is None else now
        with self._lock:
            self._fails = [t for t in self._fails if now - t < FAIL_WINDOW_S]
            if len(self._fails) >= FAIL_LIMIT:
                return "locked"
            if expected and hmac.compare_digest(pin.encode(), expected.encode()):
                return "ok"
            self._fails.append(now)
            return "wrong"

    def set_enabled(self, on: bool) -> None:
        with self._lock:
            self.enabled = bool(on)
            self._save()

    def add(self, number: str) -> str | None:
        n = normalize(number)
        if not n:
            return None
        with self._lock:
            if n not in self.numbers and len(self.numbers) >= MAX_NUMBERS:
                return None
            self.numbers.add(n)
            self._save()
        return n

    def remove(self, nid: str) -> bool:
        with self._lock:
            hit = next((n for n in self.numbers if number_id(n) == nid), None)
            if hit:
                self.numbers.discard(hit)
                self._save()
            return bool(hit)

    def public_state(self) -> dict[str, Any]:
        return {"enabled": self.enabled, "count": len(self.numbers)}

    def admin_state(self) -> dict[str, Any]:
        with self._lock:
            items = [{"id": number_id(n), "masked": masked(n)} for n in sorted(self.numbers)]
        return {"enabled": self.enabled, "count": len(items), "numbers": items}


def admin_pin() -> str:
    return (os.getenv("FASAL_ADMIN_PIN") or "").strip()


ACCESS: Access | None = None


def access(path: Path | None = None) -> Access:
    global ACCESS
    if ACCESS is None:
        ACCESS = Access(path)
    return ACCESS
