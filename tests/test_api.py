from tests.conftest import make_image


def post(client, data, **form):
    return client.post("/search", files={"image": ("photo.jpg", data, "image/jpeg")}, data=form)


def test_health(client):
    assert client.get("/health").json() == {"status": "ok", "vision": "mock", "search": "mock", "cached_results": 0}


def test_search_end_to_end(client):
    res = post(client, make_image(color=(20, 20, 20)), hint="hoodie", limit="5")
    assert res.status_code == 200
    body = res.json()
    assert body["attributes"]["color"] == "black"
    assert body["attributes"]["category"] == "hoodie"
    assert body["query"] == "black hoodie"
    assert body["products"] and body["products"][0]["match_score"] > 0
    assert "Black" in body["products"][0]["title"] and "Hoodie" in body["products"][0]["title"]
    assert body["price_summary"]["currency"] == "USD"
    assert body["cached"] is False


def test_second_identical_request_is_cached(client):
    img = make_image(color=(30, 40, 90))
    assert post(client, img, hint="jacket").json()["cached"] is False
    assert post(client, img, hint="jacket").json()["cached"] is True


def test_crop_parameter(client):
    body = post(client, make_image(color=(200, 30, 40)), hint="dress", crop="0.3,0.3,0.7,0.7").json()
    assert body["attributes"]["color"] == "red"
    assert post(client, make_image(), crop="1,2,3").status_code == 422


def test_bad_input(client):
    assert post(client, b"not an image").status_code == 422
    assert post(client, make_image(), limit="0").status_code == 422
