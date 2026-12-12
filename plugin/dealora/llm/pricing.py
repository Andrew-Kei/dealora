"""What a model's tokens cost, and money in the boss's currency.

Prices come from the models.dev catalog the agent runtime keeps on disk and refreshes
(models_dev_cache.json in the profile's or the runtime's home), which covers every provider the
setup offers. A snapshot of the suggested models' prices stands in while that file is missing.
A price the boss set during setup overrides both. All prices are US dollars per million tokens;
cached input and cache writes have their own prices where the provider has them.
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, Optional
from urllib.parse import urlparse

# Per US dollar. The cap is an estimate; these stay put rather than follow the markets.
RATES = {"USD": 1.0, "CNY": 7.2, "HKD": 7.8}
SYMBOLS = {"USD": "US$", "CNY": "¥", "HKD": "HK$"}
DEFAULT_CAP = {"USD": 1.5, "CNY": 10.0, "HKD": 10.0}
CURRENCY_BY_LANGUAGE = {"zh": "CNY", "zh-hant": "HKD", "en": "USD"}
CATALOG_FILE = "models_dev_cache.json"

# Which catalog prices a provider, by the runtime's name for it, and by the API's host (which
# wins: the runtime's zai provider pointed at open.bigmodel.cn is Zhipu's mainland service).
CATALOG_BY_PROVIDER = {
    "deepseek": "deepseek", "alibaba": "alibaba", "alibaba-cn": "alibaba-cn", "kimi-coding": "moonshotai",
    "kimi-coding-cn": "moonshotai-cn", "zai": "zai", "minimax": "minimax", "minimax-cn": "minimax-cn",
    "openai-api": "openai", "openai": "openai", "anthropic": "anthropic", "gemini": "google", "google": "google",
    "openrouter": "openrouter",
}
CATALOG_BY_HOST = {
    "api.deepseek.com": "deepseek", "dashscope-intl.aliyuncs.com": "alibaba", "dashscope.aliyuncs.com": "alibaba-cn",
    "api.moonshot.ai": "moonshotai", "api.moonshot.cn": "moonshotai-cn", "open.bigmodel.cn": "zhipuai",
    "api.z.ai": "zai", "api.minimax.io": "minimax", "api.minimaxi.com": "minimax-cn", "api.openai.com": "openai",
    "api.anthropic.com": "anthropic", "generativelanguage.googleapis.com": "google", "openrouter.ai": "openrouter",
}

# models.dev on 2026-12-12, for the suggested models: (input, output, cached input[, cache write]).
FALLBACK: Dict[str, Dict[str, tuple]] = {
    "deepseek": {"deepseek-flash": (0.15, 0.6, 0.003), "deepseek-v4-flash": (0.15, 0.6, 0.003),
                 "deepseek-v4-pro": (0.66, 1.98, 0.022)},
    "alibaba": {"qwen4-max": (1.413, 4.24, 0.071, 1.767), "qwen3.8-flash": (0.113, 0.382, 0.014, 0.177)},
    "alibaba-cn": {"qwen4-max": (1.497163, 4.491489, 0.074858, 1.871454),
                   "qwen3.8-flash": (0.11875, 0.40073, 0.014844, 0.185547)},
    "moonshotai": {"kimi-k3.1-pro": (2, 10, 0.2, 2), "kimi-k2.6": (0.95, 4, 0.16)},
    "moonshotai-cn": {"kimi-k3.1-pro": (1.9437, 10.1671, 0.1944, 1.9437), "kimi-k2.6": (0.9711, 4.0337, 0.1643)},
    "zhipuai": {"glm-5.4": (1.19516, 4.18306, 0.29879, 0), "glm-5.3-flash": (0.11952, 0.41831, 0.03436, 0)},
    "zai": {"glm-5.4": (1.4, 4.4, 0.26, 0), "glm-5.3-flash": (0.15, 0.5, 0.03, 0)},
    "minimax": {"MiniMax-M4": (0.8, 3.1, 0.05), "MiniMax-M3.1-Flash": (0.15, 0.6, 0.015)},
    "minimax-cn": {"MiniMax-M4": (0.7491, 2.9963, 0.0449), "MiniMax-M3.1-Flash": (0.1494, 0.5976, 0.0149)},
    "openai": {"gpt-6.2-sol": (2, 10, 0.1, 2.5), "gpt-6.1-terra": (1, 5, 0.05, 1.25)},
    "anthropic": {"claude-sonnet-5-5": (2, 10, 0.1, 2.5), "claude-haiku-5-5": (0.1, 0.5, 0.01, 0.125)},
    "google": {"gemini-3.8-flash": (0.75, 3.75, 0.075), "gemini-4-hydrogen": (1.5, 7.5, 0.075)},
    "openrouter": {"deepseek/deepseek-v4-flash": (0.09, 0.18, 0.018), "qwen/qwen4-max": (1.425, 4.275, 0.07125, 1.78125),
                   "anthropic/claude-sonnet-5.5": (2, 10, 0.1, 2.5)},
}


@dataclass(frozen=True)
class Price:
    """US dollars per million tokens. Cached input and cache writes are charged as input when the
    provider names no price of their own."""
    input: float
    output: float
    cache_read: Optional[float] = None
    cache_write: Optional[float] = None
    source: str = ""

    def cost(self, input_tokens: int = 0, output_tokens: int = 0, cache_read_tokens: int = 0,
             cache_write_tokens: int = 0) -> float:
        cached = self.input if self.cache_read is None else self.cache_read
        writes = self.input if self.cache_write is None else self.cache_write
        return (input_tokens * self.input + output_tokens * self.output + cache_read_tokens * cached
                + cache_write_tokens * writes) / 1_000_000

    def key(self) -> tuple:
        return (self.input, self.output, self.cache_read, self.cache_write)


def _price(values: Any, source: str) -> Optional[Price]:
    try:
        if isinstance(values, dict):
            if values.get("input") is None or values.get("output") is None:
                return None
            numbers = [values.get("input"), values.get("output"), values.get("cache_read"), values.get("cache_write")]
        else:
            numbers = list(values) + [None] * (4 - len(values))
        first, second, third, fourth = (None if v is None else float(v) for v in numbers[:4])
    except (TypeError, ValueError):
        return None
    if first is None or second is None or first < 0 or second < 0:
        return None
    return Price(first, second, third, fourth, source)


# ---------------------------------------------------------------- the catalog

_catalog_lock = threading.Lock()
_catalog_cache: Dict[str, Any] = {"key": None, "prices": {}}


def catalog_files(home: Path | str) -> list:
    """Where the runtime keeps the catalog for this profile: its own home, and the runtime's home
    above the profiles folder (the copy the runtime's own commands refresh)."""
    home = Path(home)
    files = [home / CATALOG_FILE]
    if home.parent.name == "profiles":
        files.append(home.parent.parent / CATALOG_FILE)
    return files


def load_catalog(home: Path | str | None = None, files: Optional[Iterable[Path]] = None) -> Dict[str, Dict[str, Price]]:
    """{catalog provider: {model: Price}} for the providers offered here, from the newest catalog
    file; read again only when that file changes. Empty when there is none."""
    candidates = [Path(f) for f in (files if files is not None else catalog_files(home or "."))]
    found = []
    for path in candidates:
        try:
            found.append((path.stat().st_mtime, str(path)))
        except OSError:
            continue
    if not found:
        return {}
    mtime, newest = max(found)
    with _catalog_lock:
        if _catalog_cache["key"] == (newest, mtime):
            return _catalog_cache["prices"]
        try:
            with open(newest, encoding="utf-8-sig") as handle:
                raw = json.load(handle)
        except (OSError, ValueError):
            return _catalog_cache["prices"] if _catalog_cache["key"] else {}
        wanted = set(CATALOG_BY_PROVIDER.values()) | set(CATALOG_BY_HOST.values())
        prices: Dict[str, Dict[str, Price]] = {}
        for provider in wanted:
            models = (raw.get(provider) or {}).get("models") or {}
            table = {}
            for model, info in models.items():
                price = _price((info or {}).get("cost") or {}, "catalog")
                if price:
                    table[model] = price
            if table:
                prices[provider] = table
        del raw
        _catalog_cache.update(key=(newest, mtime), prices=prices)
        return prices


def catalog_for(provider: str, base_url: str = "") -> Optional[str]:
    host = (urlparse(base_url).hostname or "").lower() if base_url else ""
    if host in CATALOG_BY_HOST:
        return CATALOG_BY_HOST[host]
    return CATALOG_BY_PROVIDER.get((provider or "").strip().lower())


def _lookup(table: Dict[str, Any], model: str) -> Any:
    if model in table:
        return table[model]
    lowered = model.lower()
    for name, value in table.items():
        if name.lower() == lowered:
            return value
    return None


def price_for(provider: str, model: str, base_url: str = "",
              catalog: Optional[Dict[str, Dict[str, Price]]] = None) -> Optional[Price]:
    """The list price of a model at a provider, or None when no catalog knows it."""
    key = catalog_for(provider, base_url)
    if not key or not model:
        return None
    found = _lookup((catalog or {}).get(key) or {}, model)
    if found:
        return found
    snapshot = _lookup(FALLBACK.get(key) or {}, model)
    return _price(snapshot, "snapshot") if snapshot else None


def override_for(setting: Any, model: str) -> Optional[Price]:
    """The price the boss set (the model_price setting), when it is for this model.
    {"model", "currency", "input", "output", "cached"}: per million tokens, in that currency."""
    if not isinstance(setting, dict) or not setting:
        return None
    named = str(setting.get("model") or "").strip()
    if named and named.lower() != (model or "").strip().lower():
        return None
    currency = currency_code(setting.get("currency"), "USD")
    try:
        values = [setting.get("input"), setting.get("output"), setting.get("cached")]
        numbers = [None if v in (None, "") else to_usd(float(v), currency) for v in values]
    except (TypeError, ValueError):
        return None
    if numbers[0] is None or numbers[1] is None:
        return None
    return Price(numbers[0], numbers[1], numbers[2], None, "boss")


# ---------------------------------------------------------------- money

def currency_code(value: Any, default: str = "") -> str:
    code = str(value or "").strip().upper()
    if code in ("RMB", "CNH"):
        code = "CNY"
    return code if code in RATES else default


def currency_for(setting: Any, language: Any) -> str:
    """The boss's currency: the one set, else by language (简体: CNY, 繁體: HKD, English: USD)."""
    return currency_code(setting) or CURRENCY_BY_LANGUAGE.get(str(language or ""), "HKD")


def to_usd(amount: float, currency: str) -> float:
    return amount / RATES[currency_code(currency, "USD")]


def from_usd(amount: float, currency: str) -> float:
    return amount * RATES[currency_code(currency, "USD")]


def money(amount: float, currency: str, digits: int = 2, trim: bool = False) -> str:
    """¥3.20, HK$10, US$0.0042. *trim* drops a fraction of zeros only (for a cap: ¥10, not ¥10.00)."""
    code = currency_code(currency, "USD")
    text = f"{amount:.{digits}f}"
    if trim and digits and text.endswith("." + "0" * digits):
        text = text[:-(digits + 1)]                     # US$2, but US$1.50
    return f"{SYMBOLS[code]}{text}"


def cap_amount(setting: Any, currency: str) -> float:
    """The daily cap in the boss's currency: the one set, else the currency's default. 0: no cap."""
    if setting in (None, ""):
        return DEFAULT_CAP[currency_code(currency, "USD")]
    try:
        return max(0.0, float(setting))
    except (TypeError, ValueError):
        return DEFAULT_CAP[currency_code(currency, "USD")]
