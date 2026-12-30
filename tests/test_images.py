import io

import pytest
from PIL import Image

from app.images import ImageError, dominant_color, nearest_color_name, prepare
from tests.conftest import make_image


def test_resizes_and_reencodes_as_jpeg():
    out = prepare(make_image(size=(3000, 2000), fmt="PNG"), max_side=1024)
    assert max(out.width, out.height) == 1024
    assert Image.open(io.BytesIO(out.jpeg)).format == "JPEG"


def test_strips_exif_and_gps_metadata():
    raw = make_image(exif_gps=True)
    assert Image.open(io.BytesIO(raw)).getexif()  # input really has metadata
    out = prepare(raw)
    assert not Image.open(io.BytesIO(out.jpeg)).getexif()


def test_rejects_non_images_and_bad_formats():
    with pytest.raises(ImageError):
        prepare(b"definitely not an image")
    buf = io.BytesIO()
    Image.new("RGB", (64, 64)).save(buf, "GIF")
    with pytest.raises(ImageError):
        prepare(buf.getvalue())


def test_crop_and_validation():
    out = prepare(make_image(size=(1000, 1000)), crop=(0.25, 0.25, 0.75, 0.75))
    assert (out.width, out.height) == (500, 500)
    assert dominant_color(out.open()) == "red"
    with pytest.raises(ImageError):
        prepare(make_image(), crop=(0.8, 0.1, 0.2, 0.9))
    with pytest.raises(ImageError):
        prepare(make_image(), crop=(0.5, 0.5, 0.501, 0.501))


@pytest.mark.parametrize("rgb,name", [((10, 10, 10), "black"), ((35, 45, 95), "navy"), ((210, 190, 150), "beige")])
def test_colour_names(rgb, name):
    assert nearest_color_name(rgb) == name


def test_dominant_colour_uses_the_centre():
    assert dominant_color(Image.open(io.BytesIO(make_image(color=(40, 140, 60))))) == "green"
