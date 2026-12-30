"""Re-rank provider results against the detected attributes and summarise prices."""

from __future__ import annotations

import statistics
from urllib.parse import urlsplit, urlunsplit

from .models import GarmentAttributes, PriceSummary, Product

_CATEGORY_WORDS = {
    "t-shirt": {"t-shirt", "tee", "tshirt"}, "trousers": {"trousers", "pants", "chinos", "joggers"},
    "sneakers": {"sneakers", "trainers", "shoes"}, "hoodie": {"hoodie", "sweatshirt"},
}
_OTHER_GENDER = {"men": ("women", "woman's", "women's", "ladies"), "women": ("men's", " men ", "mens ")}


def _canonical(link: str) -> str:
    parts = urlsplit(link)
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path.rstrip("/"), "", ""))


def score(product: Product, attrs: GarmentAttributes) -> float:
    title = f" {product.title.lower()} "
    s = 0.0
    words = _CATEGORY_WORDS.get(attrs.category, {attrs.category})
    if any(w in title for w in words):
        s += 0.5
    if attrs.color != "unknown" and attrs.color in title:
        s += 0.3
    if attrs.brand and attrs.brand.lower() in title:
        s += 0.2
    if attrs.gender in _OTHER_GENDER and any(w in title for w in _OTHER_GENDER[attrs.gender]):
        s -= 0.4
    return round(max(s, 0.0), 3)


def rerank(products: list[Product], attrs: GarmentAttributes, limit: int = 10) -> list[Product]:
    seen: set[str] = set()
    unique = []
    for p in products:
        key = _canonical(p.link)
        if key not in seen:
            seen.add(key)
            unique.append(p.model_copy(update={"match_score": score(p, attrs)}))
    unique.sort(key=lambda p: -p.match_score)  # stable: provider order breaks ties
    return unique[:limit]


def price_summary(products: list[Product]) -> PriceSummary | None:
    prices = [p.price for p in products if p.price is not None and p.price > 0]
    if not prices:
        return None
    currencies = {p.currency for p in products if p.price}
    return PriceSummary(
        count=len(prices), min=min(prices), median=round(statistics.median(prices), 2), max=max(prices),
        currency=currencies.pop() if len(currencies) == 1 else None,
    )
