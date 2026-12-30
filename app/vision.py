"""Garment analysis backends: image in, structured attributes out."""

from __future__ import annotations

import base64
import json
import logging
import re
from typing import Protocol

import httpx
from pydantic import ValidationError

from .config import Settings
from .images import PreparedImage, dominant_color
from .models import CATEGORIES, GarmentAttributes

log = logging.getLogger(__name__)

PROMPT = f"""You are a fashion product tagger. Look at the main garment in the photo (ignore the background
and other people). Return JSON only, with these keys:
category: one of {", ".join(CATEGORIES)}
color: main colour in plain English (e.g. black, navy, beige)
style: e.g. casual, sporty, formal, oversized, vintage, or null
pattern: e.g. solid, striped, checked, floral, graphic, or null
gender: men, women, unisex or null if unsure
brand: only if a logo or label is clearly visible, else null
search_query: 3 to 6 words a shopper would type to find this item
confidence: number from 0 to 1
Describe only what you can see. Do not guess a brand."""


class Analyzer(Protocol):
    name: str

    def analyze(self, image: PreparedImage, hint: str | None = None) -> GarmentAttributes:
        ...


def parse_model_json(raw: str, image: PreparedImage) -> GarmentAttributes:
    """Models sometimes wrap JSON in prose or code fences, or return junk. Never crash on it."""
    match = re.search(r"\{.*\}", raw, re.S)
    try:
        data = json.loads(match.group(0)) if match else None
        if not isinstance(data, dict) or not data:
            raise ValueError("no JSON object in model output")
        return GarmentAttributes(**{k: v for k, v in data.items() if k in GarmentAttributes.model_fields})
    except (ValueError, ValidationError, TypeError) as exc:  # JSONDecodeError is a ValueError
        log.warning("Could not parse model output, using colour-only fallback: %s", exc)
        return GarmentAttributes(color=dominant_color(image.open()), confidence=0.2)


def _prompt(hint: str | None) -> str:
    # The hint is user text, so it is quoted as data rather than appended as an instruction.
    return PROMPT + (f'\nThe user described the item as: "{hint[:120]}"' if hint else "")


class MockAnalyzer:
    """Offline analyser: real dominant-colour detection, category from the hint (or 'other')."""

    name = "mock"

    def analyze(self, image: PreparedImage, hint: str | None = None) -> GarmentAttributes:
        color = dominant_color(image.open())
        return GarmentAttributes(category=hint or "other", color=color, confidence=0.3)


class OllamaVisionAnalyzer:
    def __init__(self, settings: Settings):
        self.url = settings.ollama_url.rstrip("/") + "/api/chat"
        self.model = settings.ollama_vision_model
        self.timeout = settings.request_timeout_s
        self.name = f"ollama:{self.model}"

    def analyze(self, image: PreparedImage, hint: str | None = None) -> GarmentAttributes:
        payload = {
            "model": self.model,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0},
            "messages": [{"role": "user", "content": _prompt(hint), "images": [base64.b64encode(image.jpeg).decode()]}],
        }
        resp = httpx.post(self.url, json=payload, timeout=self.timeout)
        resp.raise_for_status()
        return parse_model_json(resp.json()["message"]["content"], image)


class OpenAIVisionAnalyzer:
    """Any OpenAI-compatible chat endpoint that accepts image_url parts (OpenAI, Gemini's OpenAI endpoint, vLLM...)."""

    def __init__(self, settings: Settings):
        self.url = settings.openai_base_url.rstrip("/") + "/chat/completions"
        self.model = settings.openai_vision_model
        self.headers = {"Authorization": f"Bearer {settings.openai_api_key}"}
        self.timeout = settings.request_timeout_s
        self.name = f"openai:{self.model}"

    def analyze(self, image: PreparedImage, hint: str | None = None) -> GarmentAttributes:
        data_uri = "data:image/jpeg;base64," + base64.b64encode(image.jpeg).decode()
        payload = {
            "model": self.model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": _prompt(hint)},
                {"type": "image_url", "image_url": {"url": data_uri}},
            ]}],
        }
        resp = httpx.post(self.url, headers=self.headers, json=payload, timeout=self.timeout)
        resp.raise_for_status()
        return parse_model_json(resp.json()["choices"][0]["message"]["content"], image)


def build_analyzer(settings: Settings) -> Analyzer:
    backend = settings.vision_backend.lower()
    if backend == "mock":
        return MockAnalyzer()
    if backend == "ollama":
        return OllamaVisionAnalyzer(settings)
    if backend == "openai":
        return OpenAIVisionAnalyzer(settings)
    raise ValueError(f"Unknown VISION_BACKEND '{settings.vision_backend}' (use mock, ollama or openai)")
