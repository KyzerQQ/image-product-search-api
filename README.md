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
- One-command Docker setup that runs offline, plus an Ollama override for a local vision model
- 30 tests, no network needed; GitHub Actions CI runs them and an end-to-end smoke test against the Docker image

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

### One command with Docker

```bash
git clone https://github.com/KyzerQQ/image-product-search-api && cd image-product-search-api
docker compose up --build
```

The API starts on http://localhost:8000 with the offline mock providers, so it needs no GPU and no API key. Try it with the sample photo (a drawing of a fictional navy jacket):

```bash
curl -F image=@samples/navy-jacket.jpg -F hint=jacket -F limit=3 localhost:8000/search
```

`sh scripts/smoke_test.sh` runs the same request and checks the result; CI runs it against the built container on every push.

### Without Docker

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
pytest -q                                            # 30 passed
uvicorn app.main:app --reload
```

Then open http://localhost:8000/docs for the interactive API.

### Example

Request (multipart form):

```http
POST /search
Content-Type: multipart/form-data

image=@samples/navy-jacket.jpg   hint=jacket   limit=3
```

Response with the offline mock providers (attributes shortened):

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

Products, brands and store links in the demo catalogue are made up.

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

With Docker, put these settings in a `.env` file (copy [`.env.example`](.env.example); `.env` is git-ignored) and run `docker compose up --build` again. To run a local vision model next to the API:

```bash
docker compose -f docker-compose.yml -f docker-compose.ollama.yml up --build
docker compose exec ollama ollama pull qwen2.5vl:7b
```

Keys are read only from the environment and never logged.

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

## What this project shows

- **Multimodal LLM integration:** turning a vision model's free-form answer into validated, structured data that the rest of a product can rely on.
- **Provider-agnostic design:** local Ollama, hosted OpenAI-compatible models and a paid search API sit behind small interfaces, so swapping one is a single class and tests need no network.
- **Privacy and cost care:** location metadata is stripped before any image leaves the server, images are downscaled, and repeat requests are cached so they don't cost a second API call.
- **Production habits:** input limits against oversized files, graceful fallbacks instead of 500 errors, CI and a non-root container with a health check.

## Limitations and next steps

- One garment per request; multi-item detection (object detection boxes) is the next step.
- Re-ranking uses keyword matches on titles. Comparing image embeddings (e.g. CLIP) between the photo and product images would rank by visual similarity.
- The cache is per process. Use Redis when running several workers.

## License

MIT
