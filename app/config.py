from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(name: str, default: str) -> str:
    value = os.getenv(name)
    return value if value not in (None, "") else default


@dataclass(frozen=True)
class Settings:
    # "mock" works offline with no keys. Others: "ollama", "openai".
    vision_backend: str = field(default_factory=lambda: _env("VISION_BACKEND", "mock"))
    # "mock" searches a local demo catalogue. Other: "serper" (Google Shopping via serper.dev).
    search_backend: str = field(default_factory=lambda: _env("SEARCH_BACKEND", "mock"))

    ollama_url: str = field(default_factory=lambda: _env("OLLAMA_URL", "http://localhost:11434"))
    ollama_vision_model: str = field(default_factory=lambda: _env("OLLAMA_VISION_MODEL", "qwen2.5vl:7b"))

    openai_base_url: str = field(default_factory=lambda: _env("OPENAI_BASE_URL", "https://api.openai.com/v1"))
    openai_api_key: str = field(default_factory=lambda: _env("OPENAI_API_KEY", ""))
    openai_vision_model: str = field(default_factory=lambda: _env("OPENAI_VISION_MODEL", "gpt-4o-mini"))

    serper_api_key: str = field(default_factory=lambda: _env("SERPER_API_KEY", ""))
    serper_country: str = field(default_factory=lambda: _env("SERPER_COUNTRY", "us"))

    max_upload_mb: int = field(default_factory=lambda: int(_env("MAX_UPLOAD_MB", "8")))
    max_image_side: int = field(default_factory=lambda: int(_env("MAX_IMAGE_SIDE", "1024")))
    cache_size: int = field(default_factory=lambda: int(_env("CACHE_SIZE", "256")))
    cache_ttl_s: int = field(default_factory=lambda: int(_env("CACHE_TTL_S", "3600")))
    request_timeout_s: float = field(default_factory=lambda: float(_env("REQUEST_TIMEOUT_S", "60")))
