"""What her model calls cost, and whether today's cap is reached.

The runtime records every model call by session, model and task: her own turns, her sub-agents,
and its background work (compressing the conversation, titles, reviews). The plugin prices those
tokens itself (llm.pricing), so a provider the runtime has no price for still counts, and keeps
one running total; the first reading of a day is that day's baseline (ops_store.spend_update).

The cap is in the boss's currency. A model with no known price can only be held by a cap on
tokens (daily_cap_tokens); the boss is told once when one is in use without it.
"""

from __future__ import annotations

import hashlib
import json
import logging
from typing import Any, Callable, Iterable

from .llm import pricing

logger = logging.getLogger(__name__)
TOLD = "spend.unpriced_told"


def counted_tokens(row: dict[str, Any]) -> int:
    """Tokens a cap on tokens counts: new input, output and cache writes. Cache hits are left out:
    a long conversation rereads most of itself on every call, cheaply."""
    return int(row.get("input") or 0) + int(row.get("output") or 0) + int(row.get("cache_write") or 0)


def totals(rows: Iterable[dict[str, Any]], *, override: Any = None,
           catalog: dict[str, Any] | None = None) -> dict[str, Any]:
    """The running total over the runtime's usage rows ({model, provider, base_url, input, output,
    cache_read, cache_write, runtime_usd}): US dollars, tokens, a fingerprint of the prices used
    (a change of price must not land on today as spending), and the models with no price."""
    usd, tokens, used, unpriced = 0.0, 0, [], []
    for row in rows:
        model, provider, base_url = str(row.get("model") or ""), str(row.get("provider") or ""), str(row.get("base_url") or "")
        price = pricing.override_for(override, model) or pricing.price_for(provider, model, base_url, catalog)
        if price:
            usd += price.cost(int(row.get("input") or 0), int(row.get("output") or 0),
                              int(row.get("cache_read") or 0), int(row.get("cache_write") or 0))
            used.append([model, provider, base_url, list(price.key())])
        else:
            # The runtime's own estimate, where it has one; nothing at all for a model nobody prices.
            usd += float(row.get("runtime_usd") or 0.0)
            used.append([model, provider, base_url, "runtime"])
            if not float(row.get("runtime_usd") or 0.0) and counted_tokens(row) and model not in unpriced:
                unpriced.append(model or provider or "?")
        tokens += counted_tokens(row)
    fingerprint = hashlib.sha256(json.dumps(sorted(used), ensure_ascii=False).encode()).hexdigest()[:16]
    return {"usd": usd, "tokens": tokens, "pricing": fingerprint, "unpriced": unpriced}


def state(day: str, row: dict[str, Any] | None, setting: Callable[[str], Any],
          unpriced: list[str] | None = None) -> dict[str, Any]:
    """Today's spend in the boss's currency, the cap, and whether it is reached."""
    row = row or {}
    currency = pricing.currency_for(setting("currency"), setting("language"))
    cap = pricing.cap_amount(setting("daily_cap"), currency)
    try:
        cap_tokens = max(0, int(float(setting("daily_cap_tokens") or 0)))
    except (TypeError, ValueError):
        cap_tokens = 0
    usd, tokens = float(row.get("spent_usd") or 0.0), int(row.get("spent_tokens") or 0)
    spent = pricing.from_usd(usd, currency)
    capped = (cap > 0 and spent >= cap) or (cap_tokens > 0 and tokens >= cap_tokens)
    text = pricing.money(spent, currency) + (f" / {pricing.money(cap, currency, trim=True)}" if cap > 0 else "")
    return {"day": day, "currency": currency, "spent": round(spent, 4), "cap": cap, "usd": usd,
            "tokens": tokens, "cap_tokens": cap_tokens, "capped": capped, "unpriced": list(unpriced or []),
            "text": text}


def day_text(row: dict[str, Any] | None, currency: str) -> str:
    """A past day's spend, for the work log: "¥3.20"."""
    return pricing.money(pricing.from_usd(float((row or {}).get("spent_usd") or 0.0), currency), currency)


def tell_unpriced(store: Any, models: list[str], language: Any) -> None:
    """Tell the boss, once per model, that spending on it cannot be capped by money."""
    from . import messages, notifier
    try:
        told = set(json.loads(store.meta_get(TOLD) or "[]"))
    except ValueError:
        told = set()
    new = [model for model in models if model not in told]
    if not new:
        return
    lang = str(language or "zh-hant")
    report = store.report_add("notice", messages.text("spend.unpriced.title", lang),
                              messages.text("spend.unpriced.body", lang, models="、".join(new) if lang.startswith("zh")
                                            else ", ".join(new)))
    try:
        notifier.send(store, report)
    except Exception:
        logger.warning("dealora: could not send the unpriced-model notice", exc_info=True)
    store.meta_set(TOLD, json.dumps(sorted(told | set(new)), ensure_ascii=False))
    logger.warning("dealora: no price known for %s; the daily cap cannot hold it", ", ".join(new))
