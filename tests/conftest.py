import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.main import Pipeline, app, get_pipeline
from app.providers import MockProvider
from app.vision import MockAnalyzer


def make_image(color=(200, 30, 40), size=(600, 800), fmt="JPEG", exif_gps=False) -> bytes:
    img = Image.new("RGB", size, (240, 240, 240))
    w, h = size
    img.paste(Image.new("RGB", (w // 2, h // 2), color), (w // 4, h // 4))  # the "garment" in the middle
    buf = io.BytesIO()
    kwargs = {}
    if exif_gps:
        exif = Image.Exif()
        exif[0x010F] = "PhoneMaker"  # Make
        exif[0x8825] = {1: "N", 2: (39.0, 55.0, 0.0)}  # GPS IFD
        kwargs["exif"] = exif
    img.save(buf, fmt, **kwargs)
    return buf.getvalue()


@pytest.fixture
def pipeline():
    return Pipeline(Settings(), MockAnalyzer(), MockProvider())


@pytest.fixture
def client(pipeline):
    app.dependency_overrides[get_pipeline] = lambda: pipeline
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
