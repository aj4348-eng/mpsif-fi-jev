"""Call Jev through OpenRouter's decisions endpoint.

OpenRouter serves Jev as `~typesafe/jev-latest` on /api/alpha/decisions (not chat
completions). The request and response bodies match TypeSafe's System One API, so the
SDK question objects and response model are reused.
"""

import os

import httpx
from typesafe_sdk import SystemOneResponse

OPENROUTER_URL = "https://openrouter.ai/api/alpha/decisions"
OPENROUTER_MODEL = os.environ.get("OPENROUTER_JEV_MODEL", "~typesafe/jev-latest")


class OpenRouterJev:
    def __init__(self, api_key: str | None = None, model: str = OPENROUTER_MODEL):
        self.model = model
        self._http = httpx.Client(
            headers={"Authorization": f"Bearer {api_key or os.environ['OPENROUTER_API_KEY']}"},
            timeout=120,
        )

    def system_one(self, state, questions: dict) -> SystemOneResponse:
        body = {
            "model": self.model,
            "state": state,
            "questions": {k: q.model_dump(mode="json", exclude_none=True) for k, q in questions.items()},
        }
        resp = self._http.post(OPENROUTER_URL, json=body)
        resp.raise_for_status()
        # JSON-mode validation converts the string level keys ("0", "1", ...) to ints.
        return SystemOneResponse.model_validate_json(resp.text)


def make_client():
    """TypeSafe directly if TYPESAFE_API_KEY is set, otherwise OpenRouter."""
    if os.environ.get("TYPESAFE_API_KEY"):
        from typesafe_sdk import TypeSafeClient
        return TypeSafeClient(model=os.environ.get("TYPESAFE_MODEL", "jev-latest"))
    if os.environ.get("OPENROUTER_API_KEY"):
        return OpenRouterJev()
    raise SystemExit("Set TYPESAFE_API_KEY or OPENROUTER_API_KEY, or use --dry-run.")
