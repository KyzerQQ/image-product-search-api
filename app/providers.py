"""Product search providers behind one interface."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Protocol

import httpx

from .config import Settings
from .models import Product

CATALOG = Path(__file__).resolve().parent.parent / "data" / "demo_catalog.json"
_WORD = re.compile(r"[a-z0-9]+")


class SearchProvider(Protocol):
    name: str

    def search(self, query: str, limit: int = 20) -> list[Product]:
        ...


def parse_price(text: str | float | None) -> float | None:
    """'$1,299.99' -> 1299.99, '1.299,99 TL' -> 1299.99, 'Free' -> None."""
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text)
    digits = re.sub(r"[^\d.,]", "", str(text))
    if not digits:
        return None
    if "," in digits and "." in digits:
        decimal = "," if digits.rfind(",") > digits.rfind(".") else "."
        thousands = "." if decimal == "," else ","
        digits = digits.replace(thousands, "").replace(decimal, ".")
    elif "," in digits:
        head, _, tail = digits.rpartition(",")
        digits = f"{head.replace(',', '')}.{tail}" if len(tail) in (1, 2) else digits.replace(",", "")
    elif digits.count(".") > 1 or (digits.count(".") == 1 and len(digits.rpartition(".")[2]) == 3):
        digits = digits.replace(".", "")
    try:
        return float(digits)
    except ValueError:
        return None


class MockProvider:
    """Keyword search over a small fictional catalogue, so the API works without any key."""

    name = "mock"

    def __init__(self, path: Path = CATALOG):
        self.items = json.loads(path.read_text(encoding="utf-8"))

    def search(self, query: str, limit: int = 20) -> list[Product]:
        terms = set(_WORD.findall(query.lower()))
        scored = []
        for item in self.items:
            words = set(_WORD.findall(" ".join([item["title"], item["category"], item["color"], item.get("gender", "")]).lower()))
            overlap = len(terms & words)
            if overlap:
                scored.append((overlap, item))
        scored.sort(key=lambda pair: -pair[0])
        return [
            Product(title=i["title"], price=i["price"], currency=i["currency"], store=i["store"],
                    link=i["link"], image_url=i.get("image_url"))
            for _, i in scored[:limit]
        ]


class SerperShoppingProvider:
    """Google Shopping results through serper.dev. Needs SERPER_API_KEY."""

    URL = "https://google.serper.dev/shopping"

    def __init__(self, settings: Settings):
        if not settings.serper_api_key:
            raise ValueError("SEARCH_BACKEND=serper needs SERPER_API_KEY")
        self.headers = {"X-API-KEY": settings.serper_api_key, "Content-Type": "application/json"}
        self.country = settings.serper_country
        self.timeout = settings.request_timeout_s
        self.name = "serper"

    def search(self, query: str, limit: int = 20) -> list[Product]:
        resp = httpx.post(self.URL, headers=self.headers, json={"q": query, "gl": self.country, "num": limit},
                          timeout=self.timeout)
        resp.raise_for_status()
        products = []
        for item in resp.json().get("shopping", [])[:limit]:
            if not item.get("link") or not item.get("title"):
                continue
            products.append(Product(
                title=item["title"], price=parse_price(item.get("price")), store=item.get("source"),
                link=item["link"], image_url=item.get("imageUrl"),
            ))
        return products


def build_provider(settings: Settings) -> SearchProvider:
    backend = settings.search_backend.lower()
    if backend == "mock":
        return MockProvider()
    if backend == "serper":
        return SerperShoppingProvider(settings)
    raise ValueError(f"Unknown SEARCH_BACKEND '{settings.search_backend}' (use mock or serper)")
