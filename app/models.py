from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

CATEGORIES = [
    "t-shirt", "shirt", "sweater", "hoodie", "jacket", "coat", "dress", "skirt", "jeans", "trousers",
    "shorts", "sneakers", "boots", "bag", "hat", "other",
]
_ALIASES = {
    "tee": "t-shirt", "tshirt": "t-shirt", "top": "t-shirt", "blouse": "shirt", "polo": "shirt",
    "sweatshirt": "hoodie", "jumper": "sweater", "cardigan": "sweater", "blazer": "jacket",
    "parka": "coat", "denim": "jeans", "pants": "trousers", "joggers": "trousers", "sweatpants": "trousers",
    "shoes": "sneakers", "trainers": "sneakers", "backpack": "bag", "handbag": "bag", "cap": "hat",
}


class GarmentAttributes(BaseModel):
    category: str = "other"
    color: str = "unknown"
    style: str | None = None
    pattern: str | None = None
    gender: str | None = None
    brand: str | None = None
    search_query: str = ""
    confidence: float = Field(default=0.5, ge=0, le=1)

    @field_validator("category", mode="before")
    @classmethod
    def normalise_category(cls, value: object) -> str:
        text = str(value or "").strip().lower()
        if text in CATEGORIES:
            return text
        for word in text.replace("-", " ").split()[::-1]:  # "black denim jacket" -> jacket
            if word in CATEGORIES:
                return word
            if word in _ALIASES:
                return _ALIASES[word]
        return _ALIASES.get(text, "other")

    @field_validator("gender", mode="before")
    @classmethod
    def normalise_gender(cls, value: object) -> str | None:
        text = str(value or "").strip().lower()
        mapping = {"men": "men", "man": "men", "male": "men", "women": "women", "woman": "women",
                   "female": "women", "unisex": "unisex"}
        return mapping.get(text)

    @field_validator("confidence", mode="before")
    @classmethod
    def accept_percentages(cls, value: object) -> float:
        try:
            number = float(value)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return 0.5
        return number / 100 if number > 1 else max(number, 0.0)

    def build_query(self) -> str:
        if self.search_query.strip():
            return self.search_query.strip()
        parts = [self.gender, self.color if self.color != "unknown" else None, self.pattern, self.style,
                 self.brand, self.category if self.category != "other" else "clothing"]
        return " ".join(p for p in parts if p)


class Product(BaseModel):
    title: str
    price: float | None = None
    currency: str | None = None
    store: str | None = None
    link: str
    image_url: str | None = None
    match_score: float = 0.0


class PriceSummary(BaseModel):
    count: int
    min: float
    median: float
    max: float
    currency: str | None


class SearchResponse(BaseModel):
    attributes: GarmentAttributes
    query: str
    products: list[Product]
    price_summary: PriceSummary | None
    vision_backend: str
    search_backend: str
    cached: bool
