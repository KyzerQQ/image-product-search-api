import httpx
import pytest

from app.cache import TTLCache
from app.config import Settings
from app.images import prepare
from app.models import GarmentAttributes, Product
from app.providers import MockProvider, SerperShoppingProvider, parse_price
from app.ranking import price_summary, rerank
from app.vision import OllamaVisionAnalyzer, OpenAIVisionAnalyzer, parse_model_json
from tests.conftest import make_image


@pytest.mark.parametrize(
    "raw,expected",
    [("$1,299.99", 1299.99), ("1.299,99 TL", 1299.99), ("€45", 45.0), ("45,5", 45.5), ("1.299 TL", 1299.0),
     ("Free", None), (None, None), (12, 12.0)],
)
def test_parse_price(raw, expected):
    assert parse_price(raw) == expected


def test_attribute_normalisation():
    a = GarmentAttributes(category="Black Denim Jacket", gender="Male", confidence=85)
    assert (a.category, a.gender, a.confidence) == ("jacket", "men", 0.85)
    assert GarmentAttributes(category="sweatpants").category == "trousers"
    assert GarmentAttributes(category="spaceship").category == "other"
    assert GarmentAttributes(category="hoodie", color="black", gender="women").build_query() == "women black hoodie"


def test_model_output_parsing_is_robust():
    image = prepare(make_image())
    fenced = 'Sure! ```json\n{"category": "tee", "color": "red", "extra": 1}\n```'
    assert parse_model_json(fenced, image).category == "t-shirt"
    fallback = parse_model_json("I can't tell, sorry", image)
    assert fallback.category == "other" and fallback.color == "red" and fallback.confidence == 0.2
    assert parse_model_json('{"category": "coat", "confidence": "high"}', image).confidence == 0.5


def test_rerank_prefers_matching_items_and_dedupes():
    attrs = GarmentAttributes(category="hoodie", color="black", gender="men")
    products = [
        Product(title="Women's Black Hoodie", link="https://a.example/1"),
        Product(title="Men's Black Hoodie", link="https://a.example/2?utm_source=x"),
        Product(title="Men's Black Hoodie", link="https://A.example/2/"),
        Product(title="Blue Jeans", link="https://a.example/3"),
    ]
    ranked = rerank(products, attrs)
    assert [p.link for p in ranked][:1] == ["https://a.example/2?utm_source=x"]
    assert len(ranked) == 3
    assert ranked[-1].title == "Blue Jeans"


def test_price_summary():
    s = price_summary([Product(title="a", link="x", price=10, currency="USD"),
                       Product(title="b", link="y", price=30, currency="USD"),
                       Product(title="c", link="z", price=None)])
    assert (s.count, s.min, s.median, s.max, s.currency) == (2, 10, 20, 30, "USD")
    assert price_summary([]) is None


def test_mock_provider_keyword_search():
    results = MockProvider().search("men black hoodie", limit=3)
    assert results and "Hoodie" in results[0].title


def test_ttl_cache_expiry_and_lru():
    now = [0.0]
    cache = TTLCache(max_items=2, ttl_s=10, clock=lambda: now[0])
    cache.set("a", 1)
    cache.set("b", 2)
    cache.get("a")
    cache.set("c", 3)  # evicts b, the least recently used
    assert cache.get("b") is None and cache.get("a") == 1
    now[0] = 11
    assert cache.get("a") is None


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


def test_vision_backends_send_image_and_parse(monkeypatch):
    calls = []

    def fake_post(url, json=None, headers=None, timeout=None):
        calls.append((url, json))
        content = '{"category": "jacket", "color": "olive", "gender": "men", "confidence": 0.9}'
        if url.endswith("/api/chat"):
            return FakeResponse({"message": {"content": content}})
        return FakeResponse({"choices": [{"message": {"content": content}}]})

    monkeypatch.setattr(httpx, "post", fake_post)
    image = prepare(make_image())
    for analyzer in (OllamaVisionAnalyzer(Settings()), OpenAIVisionAnalyzer(Settings())):
        attrs = analyzer.analyze(image, hint="jacket")
        assert (attrs.category, attrs.color, attrs.gender) == ("jacket", "olive", "men")
    assert calls[0][1]["messages"][0]["images"]
    assert calls[1][1]["messages"][0]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_serper_provider(monkeypatch):
    def fake_post(url, json=None, headers=None, timeout=None):
        assert headers["X-API-KEY"] == "test-key" and json["q"] == "black hoodie"
        return FakeResponse({"shopping": [
            {"title": "Black Hoodie", "price": "$39.90", "source": "Shop A", "link": "https://a.example/h"},
            {"title": "No link item"},
        ]})

    monkeypatch.setattr(httpx, "post", fake_post)
    results = SerperShoppingProvider(Settings(serper_api_key="test-key")).search("black hoodie")
    assert len(results) == 1 and results[0].price == 39.9


def test_serper_requires_key():
    with pytest.raises(ValueError):
        SerperShoppingProvider(Settings(serper_api_key=""))
