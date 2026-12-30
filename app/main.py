"""FastAPI app: photo in, garment attributes and matching products out."""

from __future__ import annotations

from functools import lru_cache

import httpx
from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from . import __version__
from .cache import TTLCache
from .config import Settings
from .images import ImageError, prepare
from .models import SearchResponse
from .providers import SearchProvider, build_provider
from .ranking import price_summary, rerank
from .vision import Analyzer, build_analyzer


class Pipeline:
    def __init__(self, settings: Settings, analyzer: Analyzer, provider: SearchProvider):
        self.settings, self.analyzer, self.provider = settings, analyzer, provider
        self.cache = TTLCache(settings.cache_size, settings.cache_ttl_s)

    def run(self, raw: bytes, hint: str | None, crop: tuple[float, float, float, float] | None, limit: int) -> SearchResponse:
        image = prepare(raw, self.settings.max_image_side, crop)
        key = f"{image.sha256}:{hint or ''}:{limit}"
        cached = self.cache.get(key)
        if cached is not None:
            return cached.model_copy(update={"cached": True})

        attrs = self.analyzer.analyze(image, hint)
        query = attrs.build_query()
        products = rerank(self.provider.search(query, limit=limit * 2), attrs, limit)
        result = SearchResponse(
            attributes=attrs, query=query, products=products, price_summary=price_summary(products),
            vision_backend=self.analyzer.name, search_backend=self.provider.name, cached=False,
        )
        self.cache.set(key, result)
        return result


@lru_cache
def get_pipeline() -> Pipeline:
    settings = Settings()
    return Pipeline(settings, build_analyzer(settings), build_provider(settings))


app = FastAPI(
    title="Image to Product Search",
    version=__version__,
    description="Upload a photo of a garment; get its attributes and similar products to buy.",
)


def _parse_crop(crop: str | None) -> tuple[float, float, float, float] | None:
    if not crop:
        return None
    try:
        values = tuple(float(v) for v in crop.split(","))
    except ValueError as exc:
        raise HTTPException(422, "crop must be four comma-separated numbers: left,top,right,bottom") from exc
    if len(values) != 4:
        raise HTTPException(422, "crop must have exactly four values")
    return values  # type: ignore[return-value]


@app.get("/health")
def health(p: Pipeline = Depends(get_pipeline)) -> dict:
    return {"status": "ok", "vision": p.analyzer.name, "search": p.provider.name, "cached_results": len(p.cache)}


@app.post("/search", response_model=SearchResponse)
async def search(
    image: UploadFile = File(..., description="JPEG, PNG or WEBP photo"),
    hint: str | None = Form(None, max_length=120, description="optional, e.g. 'jacket'"),
    crop: str | None = Form(None, description="optional box as fractions: left,top,right,bottom"),
    limit: int = Form(10, ge=1, le=30),
    p: Pipeline = Depends(get_pipeline),
) -> SearchResponse:
    max_bytes = p.settings.max_upload_mb * 1024 * 1024
    raw = await image.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise HTTPException(413, f"Image is larger than {p.settings.max_upload_mb} MB")
    try:
        # Model and search calls are blocking HTTP; keep them off the event loop.
        return await run_in_threadpool(p.run, raw, hint, _parse_crop(crop), limit)
    except ImageError as exc:
        raise HTTPException(422, str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(502, f"Upstream service error: {exc.__class__.__name__}") from exc
