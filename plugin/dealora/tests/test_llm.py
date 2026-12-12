"""The model she thinks with: providers, prices, the checks the setup makes, and what a day costs."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from dealora import spend
from dealora.llm import LlmError, client, pricing, providers

CATALOG = {
    "deepseek": {"models": {"deepseek-flash": {"cost": {"input": 0.15, "output": 0.6, "cache_read": 0.003}}}},
    "zhipuai": {"models": {"glm-5.4": {"cost": {"input": 1.2, "output": 4.2, "cache_read": 0.3}}}},
    "zai": {"models": {"glm-5.4": {"cost": {"input": 1.4, "output": 4.4, "cache_read": 0.26}}}},
    "somewhere-else": {"models": {"x": {"cost": {"input": 9, "output": 9}}}},
}


@pytest.fixture
def catalog(tmp_path):
    home = tmp_path / "profiles" / "dora"
    home.mkdir(parents=True)
    (tmp_path / "models_dev_cache.json").write_text(json.dumps(CATALOG))
    return pricing.load_catalog(home)


# ---------------------------------------------------------------- providers

def test_every_provider_names_its_key_and_its_catalog():
    for provider in providers.PROVIDERS:
        assert provider.env and len(provider.names) == 3
        if provider.key != "custom":
            assert provider.api.startswith("https://") and provider.catalog and provider.suggested
            for model in provider.suggested:          # every suggested model has a price even offline
                assert pricing.price_for(provider.runtime, model, provider.base_url), (provider.key, model)


def test_the_profile_settings_map_back_to_a_provider():
    assert providers.from_config("deepseek").key == "deepseek"
    assert providers.from_config("zai").key == "glm-intl"
    assert providers.from_config("zai", "https://open.bigmodel.cn/api/paas/v4/").key == "glm"
    assert providers.from_config("alibaba-cn").key == "qwen-cn"
    assert providers.from_config("custom", "http://127.0.0.1:11434/v1").key == "custom"
    assert providers.from_config("nous") is None       # set up some other way: not ours to check


# ---------------------------------------------------------------- prices and money

def test_prices_come_from_the_runtimes_catalog_then_the_snapshot(catalog):
    assert set(catalog) == {"deepseek", "zhipuai", "zai"}           # only the providers offered here
    assert pricing.price_for("deepseek", "deepseek-flash", catalog=catalog).source == "catalog"
    # zai pointed at the mainland endpoint is Zhipu's service and its prices
    assert pricing.price_for("zai", "glm-5.4", "https://open.bigmodel.cn/api/paas/v4", catalog).input == 1.2
    assert pricing.price_for("zai", "glm-5.4", "", catalog).input == 1.4
    # not in the catalog file: the snapshot of the suggested models
    assert pricing.price_for("alibaba-cn", "QWEN4-MAX", catalog=catalog).source == "snapshot"
    assert pricing.price_for("custom", "llama", "http://127.0.0.1:11434/v1", catalog) is None
    # a custom endpoint at a host we know is priced as that host
    assert pricing.price_for("custom", "deepseek-flash", "https://api.deepseek.com/v1", catalog).input == 0.15


def test_a_price_set_by_the_boss_wins_for_its_model_only():
    setting = {"model": "my-model", "currency": "CNY", "input": 7.2, "output": 14.4}
    price = pricing.override_for(setting, "My-Model")
    assert (price.input, price.output, price.cache_read) == (1.0, 2.0, None)
    assert pricing.override_for(setting, "other") is None
    assert pricing.override_for({}, "my-model") is None
    assert price.cost(input_tokens=1_000_000, cache_read_tokens=1_000_000) == 2.0     # cache hits at the input price


def test_money_is_in_the_bosss_currency():
    assert pricing.currency_for("", "zh") == "CNY" and pricing.currency_for(None, "zh-hant") == "HKD"
    assert pricing.currency_for("", "en") == "USD" and pricing.currency_for("rmb", "en") == "CNY"
    assert pricing.money(3.2, "HKD") == "HK$3.20" and pricing.money(10, "CNY", trim=True) == "¥10"
    assert pricing.cap_amount("", "USD") == 1.5 and pricing.cap_amount(0, "CNY") == 0 and pricing.cap_amount("25", "HKD") == 25


# ---------------------------------------------------------------- what a day costs

ROWS = [
    {"model": "deepseek-flash", "provider": "deepseek", "base_url": "https://api.deepseek.com/v1",
     "input": 1_000_000, "output": 100_000, "cache_read": 10_000_000, "cache_write": 0, "runtime_usd": 0.5},
    {"model": "mystery", "provider": "custom", "base_url": "http://127.0.0.1:8000/v1",
     "input": 200_000, "output": 10_000, "cache_read": 0, "cache_write": 0, "runtime_usd": 0.0},
]


def test_totals_price_every_call_and_name_the_models_nobody_prices(catalog):
    found = spend.totals(ROWS, catalog=catalog)
    assert found["usd"] == pytest.approx(0.15 + 0.06 + 0.03)        # the catalog's price, not the runtime's 0.5
    assert found["tokens"] == 1_310_000                              # cache hits are not counted
    assert found["unpriced"] == ["mystery"]
    priced = spend.totals(ROWS, catalog=catalog, override={"model": "mystery", "currency": "USD", "input": 1, "output": 2})
    assert priced["unpriced"] == [] and priced["usd"] == pytest.approx(0.24 + 0.2 + 0.02)
    assert priced["pricing"] != found["pricing"]
    assert spend.totals(ROWS, catalog=catalog)["pricing"] == found["pricing"]


def test_the_day_counts_against_the_cap_in_the_bosss_currency():
    settings = {"language": "zh", "currency": "", "daily_cap": "", "daily_cap_tokens": 0}
    state = spend.state("2026-12-12", {"spent_usd": 1.5, "spent_tokens": 10}, settings.get)
    assert (state["currency"], state["cap"], state["text"], state["capped"]) == ("CNY", 10.0, "¥10.80 / ¥10", True)
    settings.update(daily_cap=0, daily_cap_tokens=5_000_000)
    held = spend.state("2026-12-12", {"spent_usd": 1.5, "spent_tokens": 5_000_000}, settings.get)
    assert held["text"] == "¥10.80" and held["capped"]                 # no money cap; the token cap holds her


def test_a_change_of_price_is_not_spending(store):
    day = "2026-12-12"
    store.spend_update(day, 10.0, tokens=1000, pricing="a")
    store.spend_update(day, 10.4, tokens=1500, pricing="a")
    assert store.spend_day(day)["spent_usd"] == pytest.approx(0.4) and store.spend_day(day)["spent_tokens"] == 500
    store.spend_update(day, 20.0, tokens=1500, pricing="b")            # the same history priced anew
    assert store.spend_day(day)["spent_usd"] == pytest.approx(0.4)
    store.spend_update(day, 20.5, tokens=1600, pricing="b")
    assert store.spend_day(day)["spent_usd"] == pytest.approx(0.9)
    store.spend_update("2026-12-13", 30.0, tokens=1700, pricing="c")    # prices changed overnight: start afresh
    assert store.spend_day("2026-12-13")["spent_usd"] == 0


# ---------------------------------------------------------------- the checks against a provider

class Fake(BaseHTTPRequestHandler):
    """Answers like a provider: the key "good" works, "poor" has no balance; model "gone" is unknown."""

    def log_message(self, *args):
        pass

    def _key(self):
        return (self.headers.get("Authorization") or "").removeprefix("Bearer ") or self.headers.get("x-api-key") or ""

    def _send(self, status, body, kind="application/json"):
        data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _refused(self):
        if self._key() == "good":
            return False
        if self._key() == "poor":
            self._send(402, {"error": {"message": "Insufficient Balance"}})
        else:
            self._send(401, {"error": {"message": "Authentication Fails, Your api key is invalid"}})
        return True

    def do_GET(self):
        if self._refused():
            return
        if self.path in ("/v1/models", "/models"):
            self._send(200, {"data": [{"id": "models/chat-1"}, {"id": "chat-2"}]})
        else:
            self._send(404, {"error": {"message": "not found"}})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self._refused():
            return
        if body["model"] == "gone":
            self._send(404, {"error": {"message": f"Model {body['model']} does not exist"}})
        elif self.path == "/v1/messages":
            self._send(200, {"content": [{"type": "text", "text": "OK"}]})
        else:
            assert body["stream"] is True
            chunks = [{"choices": [{"delta": {"role": "assistant", "content": ""}}]},
                      {"choices": [{"delta": {"reasoning_content": "thinking"}}]}]
            self._send(200, "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n",
                       "text/event-stream")


@pytest.fixture
def server(monkeypatch):
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def test_the_setup_checks_a_key_and_a_model(server):
    openai = providers.find("deepseek")
    assert client.list_models(openai, "good", server) == ["chat-1", "chat-2"]
    assert client.try_model(openai, "good", "chat-1", server) == ""          # a model that thinks first
    anthropic = providers.find("anthropic")
    assert client.try_model(anthropic, "good", "chat-1", server) == "OK"
    with pytest.raises(LlmError) as refused:
        client.list_models(openai, "wrong", server)
    assert refused.value.kind == "auth" and "invalid" in refused.value.detail
    with pytest.raises(LlmError) as poor:
        client.try_model(openai, "poor", "chat-1", server)
    assert poor.value.kind == "quota"
    with pytest.raises(LlmError) as gone:
        client.try_model(anthropic, "good", "gone", server)
    assert gone.value.kind == "model"
    with pytest.raises(LlmError) as unreachable:
        client.try_model(openai, "good", "chat-1", "http://127.0.0.1:9", timeout=3)
    assert unreachable.value.kind == "connect"


def test_errors_are_sorted_into_what_the_boss_can_do_about_them():
    assert client.classify(429, '{"error": {"message": "余额不足"}}').kind == "quota"
    assert client.classify(429, '{"error": {"message": "Rate limit reached"}}').kind == "rate"
    assert client.classify(403, '{"error": {"message": "account balance is insufficient"}}').kind == "quota"
    assert client.classify(400, '{"error": {"message": "Unknown model: foo"}}').kind == "model"
    assert client.classify(503, "upstream down").kind == "server"
