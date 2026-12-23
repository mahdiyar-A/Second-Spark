"""Cases with no database, for hosts without a lasting disk.

The whole case is encrypted into its own id. The server keeps nothing, any instance can serve any request, and the
player cannot read the hidden fault or change a reading, because a changed id no longer opens.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import threading
import zlib

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .db import now

MAX_ID = 6000


class SealedStore:
    def __init__(self, key: str):
        self._box = AESGCM(hashlib.sha256(key.encode()).digest())
        self.lock = threading.RLock()

    def create(self, mode: str, body: dict) -> dict:
        case = {"number": 100 + secrets.randbelow(9900), "mode": mode, "opened_at": now(), "closed_at": None}
        case["body"] = body
        self.save(case)
        return case

    def get(self, case_id: str) -> dict | None:
        if len(case_id) > MAX_ID:
            return None
        try:
            raw = base64.urlsafe_b64decode(case_id + "=" * (-len(case_id) % 4))
            case = json.loads(zlib.decompress(self._box.decrypt(raw[:12], raw[12:], None)))
        except (ValueError, InvalidTag, zlib.error):
            return None
        return {**case, "id": case_id}

    def save(self, case: dict) -> None:
        """Every change gives the case a new id. The browser uses the one in the reply."""
        plain = {k: v for k, v in case.items() if k != "id"}
        nonce = os.urandom(12)
        packed = zlib.compress(json.dumps(plain, separators=(",", ":")).encode(), 9)
        case["id"] = base64.urlsafe_b64encode(nonce + self._box.encrypt(nonce, packed, None)).decode().rstrip("=")

    def copy(self, case: dict) -> dict:
        """Nothing here ever changes in place, so the old id already is a copy. A new one keeps callers simple."""
        made = dict(case)
        self.save(made)
        return made

    def shelf(self, limit: int = 30) -> list[dict]:
        return []  # nothing is kept here; the browser keeps its own drawer
