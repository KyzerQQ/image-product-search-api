# Image to Product Search API

![tests](https://github.com/KyzerQQ/image-product-search-api/actions/workflows/ci.yml/badge.svg)

Send a photo of a piece of clothing, get back **what it is** (category, colour, style, pattern, gender, visible brand) and **where to buy something like it**, ranked by how well each product matches.

A standalone, simplified version of the backend behind my mobile app Looksc. Vision models and shopping search are **pluggable providers**, and the default mock providers mean the whole API runs and passes its tests **offline, without any API key**.

## Features

- `POST /search` with an image (JPEG, PNG, WEBP), an optional text hint and an optional crop box
- Vision providers: **Ollama** (local, e.g. `qwen2.5vl:7b`, `llama3.2-vision`), any **OpenAI-compatible** vision model, or an offline **mock** that really detects the dominant colour
- Search providers: **Serper** (Google Shopping) or an offline **mock** catalogue of 32 fictional products
- Model output is validated with Pydantic and normalised to a fixed category list ("Black Denim Jacket" becomes `jacket`, "sweatpants" becomes `trousers`); unreadable output falls back gracefully instead of failing the request
- Results are de-duplicated, re-ranked against the detected attributes and summarised (min / median / max price)
- **Privacy by default:** every upload is re-encoded, which drops EXIF metadata such as GPS location, and is downscaled before it reaches any model
- Size and pixel limits guard against oversized files and decompression bombs
- Identical requests are served from a TTL cache, so the same photo never costs a second paid API call
- 30 tests, no network needed; GitHub Actions CI

## Architecture

```mermaid
flowchart LR
    C[Client] -->|photo + hint + crop| V[Validate & clean<br/>format, size, EXIF strip,<br/>crop, resize]
    V --> K{Cache hit?}
    K -->|yes| C
    K -->|no| A[Vision analyzer<br/>mock / Ollama / OpenAI-compatible]
    A --> N[Validate & normalise<br/>attributes]
    N --> Q[Build search query]
    Q --> S[Search provider<br/>mock / Serper]
    S --> R[Dedupe + re-rank<br/>+ price summary]
    R --> C
```

| Module | Responsibility |
| --- | --- |
| `app/images.py` | Image validation, EXIF stripping, crop, resize, dominant colour |
| `app/vision.py` | `Analyzer` protocol, three backends, robust JSON parsing |
| `app/models.py` | Pydantic models and attribute normalisation |
| `app/providers.py` | `SearchProvider` protocol, mock and Serper providers, price parsing |
| `app/ranking.py` | Re-ranking, de-duplication, price summary |
| `app/cache.py` | Thread-safe LRU cache with expiry |
| `app/main.py` | FastAPI routes; blocking model calls run in a thread pool |

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
pytest -q                                            # 30 passed
uvicorn app.main:app --reload
```

Then open http://localhost:8000/docs, or:

```bash
curl -F image=@jacket.jpg -F hint=jacket -F limit=3 localhost:8000/search
```

Sample output with the offline mock providers (photo of a navy jacket):

```json
{
  "attributes": { "category": "jacket", "color": "navy", "confidence": 0.3, "...": "..." },
  "query": "navy jacket",
  "products": [
    { "title": "Urban Loom Men's Navy Classic Denim Jacket", "price": 69.0, "currency": "USD", "match_score": 0.8 },
    { "title": "Fieldstone Men's Olive Utility Field Jacket", "price": 89.5, "currency": "USD", "match_score": 0.5 },
    { "title": "Kestrel Sport Unisex Navy Logo Baseball Cap", "price": 19.0, "currency": "USD", "match_score": 0.3 }
  ],
  "price_summary": { "count": 3, "min": 19.0, "median": 69.0, "max": 89.5, "currency": "USD" },
  "vision_backend": "mock",
  "search_backend": "mock",
  "cached": false
}
```

The mock analyser only knows colour, so the third result shows what keyword matching alone gives you. With a real vision model the category, gender and style tighten the ranking.

## Using real providers

Local vision model with Ollama (fits a 12 GB GPU):

```bash
ollama pull qwen2.5vl:7b
export VISION_BACKEND=ollama
```

Hosted vision model through any OpenAI-compatible API:

```bash
export VISION_BACKEND=openai OPENAI_API_KEY=... OPENAI_VISION_MODEL=gpt-4o-mini
```

Real shopping results:

```bash
export SEARCH_BACKEND=serper SERPER_API_KEY=...
```

All settings are in [`.env.example`](.env.example). Keys are read only from the environment and never logged.

## API

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Active providers and cache size |
| `POST` | `/search` | Multipart form: `image` (file), `hint` (text, optional), `crop` (`left,top,right,bottom` as 0..1 fractions, optional), `limit` (1-30) |

## Design decisions

- **Providers behind protocols.** Swapping Gemini for a local model, or Serper for a store's own catalogue API, means writing one small class. The rest of the pipeline does not change, and tests use fakes instead of real services.
- **Never trust model output.** Vision models return prose, code fences or invented categories. Output is parsed defensively, validated against a schema and mapped onto a closed category list, and a bad answer degrades to a colour-only search instead of a 500 error.
- **Clean images before they leave the server.** Re-encoding removes location metadata and shrinking to 1024 px cuts upload time and token cost without hurting recognition.
- **The user's hint is data.** It is quoted inside the prompt rather than appended as an instruction, which limits prompt injection through the hint field.
- **Cache by content hash.** The key is the SHA-256 of the cleaned image plus the hint, so re-uploads of the same photo are free.

## Limitations and next steps

- One garment per request; multi-item detection (object detection boxes) is the next step.
- Re-ranking uses keyword matches on titles. Comparing image embeddings (e.g. CLIP) between the photo and product images would rank by visual similarity.
- The cache is per process. Use Redis when running several workers.

## License

MIT
