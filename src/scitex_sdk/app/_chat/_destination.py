"""The server-selected destination disclosed before assistant requests."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
from dataclasses import dataclass
from urllib.parse import urlsplit

from ._backends import _resolve_default_model


@dataclass(frozen=True)
class ChatDestination:
    """Describe an actual receiving endpoint without exposing credentials."""

    provider: str
    model: str
    api_base: str

    def __post_init__(self) -> None:
        endpoint = urlsplit(self.api_base)
        if (
            not self.provider.strip()
            or not self.model.strip()
            or endpoint.scheme not in {"http", "https"}
            or not endpoint.hostname
            or endpoint.username is not None
            or "?" in self.api_base
            or "#" in self.api_base
            or any(char.isspace() or ord(char) < 32 for char in self.api_base)
        ):
            raise ValueError("Invalid AI destination configuration.")
        # Validate a supplied port before advertising the endpoint.
        _ = endpoint.port

    @property
    def id(self) -> str:
        """Identify the exact destination shown to the sender."""
        encoded = json.dumps([self.provider, self.model, self.api_base]).encode()
        return hashlib.sha256(encoded).hexdigest()

    def matches(self, destination_id: object) -> bool:
        """Check the sender's destination against the current configuration."""
        return (
            isinstance(destination_id, str)
            and destination_id.isascii()
            and hmac.compare_digest(self.id, destination_id)
        )

    def as_dict(self) -> dict[str, str]:
        """Return the public wire representation."""
        return {
            "id": self.id,
            "provider": self.provider,
            "model": self.model,
            "api_base": self.api_base,
        }


def configured_destination() -> ChatDestination:
    """Read the SDK assistant destination from the application environment."""
    return ChatDestination(
        provider=os.getenv("SCITEX_APP_LLM_PROVIDER", "").strip(),
        model=_resolve_default_model(default="").strip(),
        api_base=os.getenv("SCITEX_APP_LLM_API_BASE", "").strip().rstrip("/"),
    )


def planned_destination() -> str:
    """Return an optional public label for a planned, non-dispatching route."""
    label = os.getenv("SCITEX_APP_LLM_PLANNED_DESTINATION", "")
    return " ".join(label.split())[:160]
