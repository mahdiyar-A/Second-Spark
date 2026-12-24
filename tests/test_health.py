import httpx

from backend.ai import health
from backend.ai.lookup.outside import Outside, use_outside
from backend.ai.router import Provider, Router


def test_each_service_is_asked_alone_and_nothing_secret_is_shown(monkeypatch):
    def reply(request):
        if request.url.host == "bad.example":
            return httpx.Response(401, json={})
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "m"}]})
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"unit": "ohm"}'}}]})

    made = Router.__init__
    monkeypatch.setattr(
        Router, "__init__", lambda self, *a, **k: made(self, *a, transport=httpx.MockTransport(reply), **k)
    )
    monkeypatch.setattr(health, "_kept", None)
    use_outside(Outside(httpx.MockTransport(lambda _: httpx.Response(200, json={"items": []}))))
    both = [
        Provider("good", "https://good.example/v1", "k3y", ("m",)),
        Provider("bad", "https://bad.example/v1", "s3cret", ("m",)),
    ]
    try:
        found = health.health(Router(both))
    finally:
        use_outside(None)
    assert [(r["provider"], r["answers"]) for r in found["services"]] == [("good", True), ("bad", False)]
    assert found["ready"] and not found["web"] and "k3y" not in str(found) and "example" not in str(found)
    monkeypatch.setattr(health, "_kept", None)
