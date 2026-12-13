#!/usr/bin/env python3
"""Choose the model she thinks with: the provider, its key, the model, and what it costs.

    modelbind.py <profile home> --profile NAME [--lang zh-hant|zh|en]
    modelbind.py <profile home> --profile NAME --provider KEY [--model NAME] [--base-url URL] [--no-test]
    modelbind.py <profile home> --profile NAME --check [--offline]      for dealora doctor / start

It lists the providers (DeepSeek, Qwen, Kimi, GLM, MiniMax, OpenAI, Anthropic, Gemini,
OpenRouter, or any OpenAI-compatible API), asks for the key, checks it, offers the account's
models, makes one short call to the chosen model, and shows the price the daily cap will count
with (a different one can be typed in; a model with no known price is capped by tokens instead).
It saves the key in the profile's .env under the provider's own variable, which the agent runtime
keeps out of her terminal, and the provider and model in the runtime's model settings.

Without a terminal, --provider takes the key from that provider's variable in the environment
(DEEPSEEK_API_KEY, DASHSCOPE_API_KEY, ...; HERMES_MODEL_API_KEY and --base-url for another API).
Needs HERMES (the runtime's command) in the environment, as `dealora model` sets it.
Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Callable, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bindkit import SETTINGS, Config, Terminal, language, make_terminal, phrase, plugin_part  # noqa: E402

llm = plugin_part("llm")
envfile = plugin_part("envfile")
client, pricing, providers = llm.client, llm.pricing, llm.providers
LlmError, Provider = llm.LlmError, llm.Provider

ATTEMPTS = 3                 # wrong keys in a row before giving up
DEFAULT_TOKEN_CAP = 5        # million tokens a day, for a model with no known price
LOCAL_DEFAULT = "http://127.0.0.1:11434/v1"
SHOWN_MODELS = 12            # at most this many of an account's own models are offered

TEXT: dict = {
    "intro": {
        "zh-hant": "選她用來思考的模型：她每一步工作都用它。你在哪家有帳戶就選哪家。",
        "zh": "选她用来思考的模型：她每一步工作都用它。你在哪家有账户就选哪家。",
        "en": "Choose the model she thinks with: she uses it for every step of her work. Pick a provider you have "
              "an account with.",
    },
    "ask_provider": {"zh-hant": "選一家", "zh": "选一家", "en": "Provider"},
    "ask_base_url": {"zh-hant": "介面地址（以 /v1 結尾的那個）", "zh": "接口地址（以 /v1 结尾的那个）",
                     "en": "API address (the one ending in /v1)"},
    "bad_base_url": {"zh-hant": "要以 http:// 或 https:// 開頭。", "zh": "要以 http:// 或 https:// 开头。",
                     "en": "It must start with http:// or https://."},
    "signup": {"zh-hant": "在這裏建立 API key：{url}", "zh": "在这里创建 API key：{url}", "en": "Create an API key at {url}"},
    "ask_key": {"zh-hant": "{name} 的 API key（輸入時不顯示）", "zh": "{name} 的 API key（输入时不显示）",
                "en": "{name} API key (not shown as you type)"},
    "ask_key_kept": {"zh-hant": "{name} 的 API key（輸入時不顯示；直接按 Enter 沿用已保存的）",
                     "zh": "{name} 的 API key（输入时不显示；直接回车沿用已保存的）",
                     "en": "{name} API key (not shown as you type; Enter keeps the saved one)"},
    "ask_key_optional": {"zh-hant": "API key（輸入時不顯示；不需要 key 就直接按 Enter）",
                         "zh": "API key（输入时不显示；不需要 key 就直接回车）",
                         "en": "API key (not shown as you type; Enter if it needs none)"},
    "no_key": {"zh-hant": "沒有輸入，沒有保存任何東西。", "zh": "没有输入，没有保存任何东西。",
               "en": "Nothing entered; nothing saved."},
    "checking_key": {"zh-hant": "檢查 key……", "zh": "检查 key……", "en": "Checking the key…"},
    "key_ok": {"zh-hant": "key 可以用，這個帳戶有 {n} 個模型", "zh": "key 可以用，这个账户有 {n} 个模型",
               "en": "the key works; models on this account: {n}"},
    "key_unlisted": {"zh-hant": "這家不列出模型，下一步試調時再確認 key", "zh": "这家不列出模型，下一步试调时再确认 key",
                     "en": "this provider does not list its models; the key is checked by the test call next"},
    "ask_model": {"zh-hant": "選一個模型", "zh": "选一个模型", "en": "Model"},
    "other_model": {"zh-hant": "其他（自己輸入模型名稱）", "zh": "其他（自己输入模型名）", "en": "Another (type its name)"},
    "ask_model_name": {"zh-hant": "模型名稱", "zh": "模型名", "en": "Model name"},
    "not_listed": {"zh-hant": "這個帳戶的模型清單裏沒有 {model}，照樣試一下。",
                   "zh": "这个账户的模型列表里没有 {model}，照样试一下。",
                   "en": "{model} is not in this account's list of models; trying it anyway."},
    "testing": {"zh-hant": "試調 {model}……", "zh": "试调 {model}……", "en": "Trying {model}…"},
    "test_ok": {"zh-hant": "{model} 回答了：{answer}", "zh": "{model} 回答了：{answer}", "en": "{model} answered: {answer}"},
    "test_thinking": {"zh-hant": "{model} 開始回答了（它先思考再作答）", "zh": "{model} 开始回答了（它先思考再作答）",
                      "en": "{model} started answering (it thinks before it answers)"},
    "price": {
        "zh-hant": "每日花費上限按這個價錢計：每百萬 token 輸入 {input}、命中快取的輸入 {cached}、輸出 {output}（{source}）。",
        "zh": "每日花费上限按这个价计：每百万 token 输入 {input}、命中缓存的输入 {cached}、输出 {output}（{source}）。",
        "en": "The daily cap counts at this price, per million tokens: input {input}, cached input {cached}, "
              "output {output} ({source}).",
    },
    "source_catalog": {"zh-hant": "models.dev 的公開價目", "zh": "models.dev 的公开价目", "en": "list price from models.dev"},
    "source_snapshot": {"zh-hant": "2026 年 12 月的公開價目", "zh": "2026 年 12 月的公开价目",
                        "en": "list price as of December 2026"},
    "source_boss": {"zh-hant": "你填的價錢", "zh": "你填的价", "en": "the price you set"},
    "ask_price_change": {
        "zh-hant": "直接按 Enter 確認；價錢不對就填輸入價和輸出價（{symbol}，每百萬 token，空格隔開）",
        "zh": "直接回车确认；价格不对就填输入价和输出价（{symbol}，每百万 token，空格隔开）",
        "en": "Enter to accept; if it is wrong, type the input and output price ({symbol} per million tokens, "
              "separated by a space)",
    },
    "no_price": {"zh-hant": "查不到 {model} 的價錢。", "zh": "查不到 {model} 的价格。", "en": "No price is known for {model}."},
    "ask_price": {
        "zh-hant": "填輸入價和輸出價（{symbol}，每百萬 token，空格隔開）；本機模型或不想填就直接按 Enter",
        "zh": "填输入价和输出价（{symbol}，每百万 token，空格隔开）；本地模型或不想填就直接回车",
        "en": "Type the input and output price ({symbol} per million tokens, separated by a space); Enter for a "
              "local model or to skip",
    },
    "bad_price": {"zh-hant": "要兩個數字，例如 1 4。", "zh": "要两个数字，例如 1 4。", "en": "Two numbers, for example 1 4."},
    "ask_token_cap": {
        "zh-hant": "那就按 token 數量限制：她每天最多用多少百萬 token",
        "zh": "那就按 token 数量限制：她每天最多用多少百万 token",
        "en": "Then she is capped by tokens: at most how many million tokens a day",
    },
    "token_cap_set": {"zh-hant": "每天最多 {n} 百萬 token。", "zh": "每天最多 {n} 百万 token。",
                      "en": "At most {n} million tokens a day."},
    "ask_keep_token_cap": {
        "zh-hant": "她現在每天還按 token 限量，最多 {n} 百萬。直接按 Enter 保留；填 0 取消，或者填新的上限（百萬）",
        "zh": "她现在每天还按 token 限量，最多 {n} 百万。直接回车保留；填 0 取消，或者填新的上限（百万）",
        "en": "She is also capped at {n} million tokens a day. Enter keeps it; 0 removes it, or type a new cap (millions)",
    },
    "token_cap_kept": {"zh-hant": "她每天還按 token 限量，最多 {n} 百萬；要改就執行 dealora model。",
                       "zh": "她每天还按 token 限量，最多 {n} 百万；要改就运行 dealora model。",
                       "en": "She is still capped at {n} million tokens a day; run dealora model to change it."},
    "bad_number": {"zh-hant": "要一個數字，例如 5。", "zh": "要一个数字，例如 5。", "en": "A number, for example 5."},
    "saving": {"zh-hant": "保存中……", "zh": "保存中……", "en": "Saving…"},
    "bound": {"zh-hant": "模型設好了：{name} 的 {model}。", "zh": "模型设好了：{name} 的 {model}。",
              "en": "Model set: {model} at {name}."},
    "saved_anyway": {
        "zh-hant": "key 和模型都對，所以照樣保存；處理好之後她才能工作。",
        "zh": "key 和模型都对，所以照样保存；处理好之后她才能工作。",
        "en": "The key and the model are right, so this is saved; she can work once that is sorted out.",
    },
    "again": {"zh-hant": "再試一次。", "zh": "再试一次。", "en": "Try again."},
    "gave_up": {"zh-hant": "連續 {n} 次都不行，先停下。弄好之後執行 dealora model。",
                "zh": "连续 {n} 次都不行，先停下。弄好之后运行 dealora model。",
                "en": "{n} tries in a row did not work, so this stops here. Run dealora model once it is sorted out."},
    "not_saved": {"zh-hant": "沒有保存。", "zh": "没有保存。", "en": "Nothing was saved."},
    # what went wrong, in words the boss can act on
    "auth": {"zh-hant": "{name} 不接受這個 key：可能抄錯了，或者已經停用。", "zh": "{name} 不接受这个 key：可能抄错了，或者已经停用。",
             "en": "{name} refused this key: it may be mistyped, or switched off."},
    "model": {"zh-hant": "{model} 用不了：這家沒有這個模型，或者你的帳戶沒有開通它。",
              "zh": "{model} 用不了：这家没有这个模型，或者你的账户没有开通它。",
              "en": "{model} cannot be used: the provider has no such model, or your account does not have it."},
    "quota": {"zh-hant": "帳戶沒有餘額，或者額度用完了：先去 {name} 充值。",
              "zh": "账户没有余额，或者额度用完了：先去 {name} 充值。",
              "en": "The account has no balance or allowance left: top it up at {name}."},
    "rate": {"zh-hant": "{name} 說請求太多，暫時限流。", "zh": "{name} 说请求太多，暂时限流。",
             "en": "{name} says there are too many requests just now."},
    "connect": {"zh-hant": "連不上 {host}：檢查網絡；開了代理的話，確認它能連到這家。",
                "zh": "连不上 {host}：检查网络；开了代理的话，确认它能连到这家。",
                "en": "Could not reach {host}: check the network, and that any proxy lets it through."},
    "timeout": {"zh-hant": "{host} 沒有回應。", "zh": "{host} 没有回应。", "en": "{host} did not answer."},
    "server": {"zh-hant": "{name} 那邊出錯了，等一會兒再試。", "zh": "{name} 那边出错了，等一会儿再试。",
               "en": "{name} had a problem on its side; try again in a while."},
    "other": {"zh-hant": "沒有成功。", "zh": "没有成功。", "en": "It did not work."},
    # dealora doctor
    "check_none": {"zh-hant": "還沒有設好模型：執行 dealora model", "zh": "还没有设好模型：运行 dealora model",
                   "en": "no model set up: run dealora model"},
    "check_foreign": {"zh-hant": "模型 {model}（{provider}）不是用 dealora model 設的，這裏不檢查",
                      "zh": "模型 {model}（{provider}）不是用 dealora model 设的，这里不检查",
                      "en": "model {model} ({provider}) was set up outside dealora model; not checked here"},
    "check_no_key": {"zh-hant": "沒有 {name} 的 API key：執行 dealora model", "zh": "没有 {name} 的 API key：运行 dealora model",
                     "en": "no {name} API key: run dealora model"},
    "check_saved": {"zh-hant": "模型：{name} 的 {model}（key 已保存）", "zh": "模型：{name} 的 {model}（key 已保存）",
                    "en": "model: {model} at {name} (key saved)"},
    "check_ok": {"zh-hant": "模型：{name} 的 {model}，試調成功", "zh": "模型：{name} 的 {model}，试调成功",
                 "en": "model: {model} at {name} answers"},
    "check_failed": {"zh-hant": "模型 {name} 的 {model}：{problem}", "zh": "模型 {name} 的 {model}：{problem}",
                     "en": "model {model} at {name}: {problem}"},
    "check_unpriced": {
        "zh-hant": "查不到 {model} 的價錢，每日花費上限管不住它：執行 dealora model 填上價錢或者按 token 限制",
        "zh": "查不到 {model} 的价格，每日花费上限管不住它：运行 dealora model 填上价格或者按 token 限量",
        "en": "no price known for {model}, so the daily cap cannot hold it: run dealora model to give it a price "
              "or a token cap",
    },
}


def say(key: str, lang: str, **values: Any) -> str:
    text = phrase(TEXT, key, lang, **values)
    # Chinese puts no space after a full-width bracket: "通义千问（国内）的 qwen4-max".
    return text.replace("） ", "）") if lang.startswith("zh") else text


def host_of(url: str) -> str:
    match = re.match(r"^[a-z]+://([^/:]+)", url or "")
    return match.group(1) if match else url


def explain(exc: Any, provider: Any, model: str, api: str, lang: str) -> str:
    name = provider.name_in(lang)
    if exc.kind in ("auth", "quota", "rate", "server"):
        text = say(exc.kind, lang, name=name)
    elif exc.kind == "model":
        text = say("model", lang, model=model)
    elif exc.kind in ("connect", "timeout"):
        text = say(exc.kind, lang, host=host_of(api))
    else:
        text = say("other", lang)
    detail = f"（{exc.detail[:160]}）" if lang.startswith("zh") else f"({exc.detail[:160]})"
    return text + ("" if lang.startswith("zh") else " ") + detail


# ---------------------------------------------------------------- prices

def price_text(price: Any, currency: str, lang: str) -> str:
    def amount(usd: Optional[float]) -> str:
        value = pricing.from_usd(price.input if usd is None else usd, currency)
        return pricing.money(value, currency, digits=4 if 0 < value < 0.01 else 2)
    source = {"catalog": "source_catalog", "snapshot": "source_snapshot"}.get(price.source, "source_boss")
    return say("price", lang, input=amount(price.input), cached=amount(price.cache_read), output=amount(price.output),
               source=say(source, lang))


def parse_price(text: str) -> Optional[List[float]]:
    numbers = re.findall(r"\d+(?:\.\d+)?", text or "")
    if len(numbers) < 2:
        return None
    return [float(n) for n in numbers[:3]]


def label_for(model: str, provider: Any, api: str, catalog: dict, currency: str) -> str:
    price = pricing.price_for(provider.runtime, model, provider.base_url or api, catalog)
    if not price:
        return model
    shown = "/".join(pricing.money(pricing.from_usd(v, currency), currency) for v in (price.input, price.output))
    return f"{model}　{shown}"


def suggestions(provider: Any, live: Optional[List[str]], catalog: dict) -> List[str]:
    """The models offered: the suggested ones the account has, then (for an API we suggest
    nothing for, or when none of ours is there) the account's own, newest-priced first."""
    have = {name.lower(): name for name in live or []}
    offered = [m for m in provider.suggested if live is None or m.lower() in have]
    if not offered and live:
        known = (catalog or {}).get(pricing.catalog_for(provider.runtime, provider.base_url or provider.api) or "") or {}
        offered = [name for name in live if name in known][:SHOWN_MODELS] or list(live)[:SHOWN_MODELS]
    return offered


# ---------------------------------------------------------------- saving

def saved_price(config: Any, settings: dict) -> Optional[dict]:
    """The price the boss set (model_price), which `config get` shows as a block of its own."""
    if "model_price" not in settings:
        return None
    return config.block(SETTINGS + "model_price") or None


def saved_key(home: Path, name: str) -> str:
    return (envfile.read_env_file(home / ".env").get(name) or os.environ.get(name) or "").strip()


def save(home: Path, config: Any, provider: Any, model: str, key: Optional[str], uses_key: bool, base_url: str,
         current: dict, settings: dict, price: Optional[dict], token_cap: Optional[int]) -> None:
    """The key into the profile's .env first (the step that can only fail locally), then the model
    settings, then how the cap counts it. *key* is a new key to write; *uses_key* whether the model
    is called with one (a local model may take none); *token_cap* None leaves the cap on tokens as
    it is, 0 removes it."""
    if key:
        envfile.write_env_value(home / ".env", provider.env, key)
    if current and providers.from_config(current.get("provider", ""), current.get("base_url", "")) is not provider:
        # Another provider's settings must not linger: a new profile copies the host's whole model
        # block, with its endpoint, its API mode and a key of its own.
        config.unset("model")
        current = {}
    if current.get("api_key"):
        config.unset("model.api_key")          # the key is the one in the profile's .env, just checked
    config.set("model.provider", provider.runtime)
    config.set("model.default", model)
    if base_url:
        config.set("model.base_url", base_url)
    elif current.get("base_url"):
        config.unset("model.base_url")
    if provider.key == "custom" and uses_key:
        config.set("model.key_env", provider.env)
    elif current.get("key_env"):
        config.unset("model.key_env")
    if price:
        config.set(SETTINGS + "model_price", json.dumps(price, ensure_ascii=False))
    elif "model_price" in settings:
        config.unset(SETTINGS + "model_price")
    if token_cap:
        config.set(SETTINGS + "daily_cap_tokens", token_cap)
    elif token_cap == 0 and "daily_cap_tokens" in settings:
        config.unset(SETTINGS + "daily_cap_tokens")


def token_cap_of(settings: dict) -> int:
    try:
        return max(0, int(float(settings.get("daily_cap_tokens") or 0)))
    except (TypeError, ValueError):
        return 0


# ---------------------------------------------------------------- binding

class Session:
    """One run of the binder: who is asked, in which language, against which profile."""

    def __init__(self, home: Path, config: Any, lang: str, ui: Any, lister: Callable = client.list_models,
                 tester: Callable = client.try_model, catalog: Optional[dict] = None):
        self.home, self.config, self.lang, self.ui = home, config, lang, ui
        self.lister, self.tester = lister, tester
        self.catalog = catalog if catalog is not None else pricing.load_catalog(home)
        self.current = config.block("model")
        self.settings = config.settings()
        self.price = saved_price(config, self.settings)
        self.currency = pricing.currency_for(self.settings.get("currency"), lang)

    def say(self, key: str, **values: Any) -> None:
        self.ui.say("  " + say(key, self.lang, **values))

    # -- the steps

    def choose_provider(self) -> Any:
        mine = providers.from_config(self.current.get("provider", ""), self.current.get("base_url", ""))
        default = providers.PROVIDERS.index(mine) if mine else 0
        picked = self.ui.choose(say("ask_provider", self.lang), [p.name_in(self.lang) for p in providers.PROVIDERS],
                                default)
        return providers.PROVIDERS[picked]

    def ask_base_url(self, provider: Any) -> str:
        if provider.key != "custom":
            return provider.base_url
        default = self.current.get("base_url") if self.current.get("provider") == "custom" else LOCAL_DEFAULT
        while True:
            url = self.ui.ask(say("ask_base_url", self.lang), default or LOCAL_DEFAULT).strip().rstrip("/")
            if re.match(r"^https?://\S+$", url):
                return url
            self.ui.bad(say("bad_base_url", self.lang))

    def ask_key(self, provider: Any, kept: str) -> Optional[str]:
        """The key typed in; "" to keep the saved one or (for an API that needs none) to use none;
        None when nothing was given."""
        if provider.key_optional:
            prompt = say("ask_key_optional", self.lang)
        else:
            prompt = say("ask_key_kept" if kept else "ask_key", self.lang, name=provider.name_in(self.lang))
        typed = re.sub(r"\s+", "", self.ui.secret(prompt))
        if typed or kept or provider.key_optional:
            return typed
        return None

    def choose_model(self, provider: Any, live: Optional[List[str]], api: str) -> str:
        offered = suggestions(provider, live, self.catalog)
        same = providers.from_config(self.current.get("provider", ""), self.current.get("base_url", "")) is provider
        now = self.current.get("default", "") if same else ""
        if now and now not in offered and (live is None or now in live):
            offered = [now] + offered
        labels = [label_for(m, provider, api, self.catalog, self.currency) for m in offered] + [say("other_model", self.lang)]
        picked = self.ui.choose(say("ask_model", self.lang), labels, offered.index(now) if now in offered else 0)
        if picked < len(offered):
            return offered[picked]
        name = ""
        while not name:
            name = self.ui.ask(say("ask_model_name", self.lang), now).strip()
        if live is not None and name.lower() not in {m.lower() for m in live}:
            self.ui.warn(say("not_listed", self.lang, model=name))
        return name

    def ask_price(self, provider: Any, model: str, api: str) -> tuple:
        """(the price to keep in the settings, or None; the cap on tokens: None to leave it, 0 to
        remove it, else the new one)."""
        found = pricing.override_for(self.price, model) or pricing.price_for(
            provider.runtime, model, provider.base_url or api, self.catalog)
        symbol = pricing.SYMBOLS[self.currency]
        if found:
            self.ui.say("  " + price_text(found, self.currency, self.lang))
            while True:
                answer = self.ui.ask(say("ask_price_change", self.lang, symbol=symbol), "")
                if not answer:
                    return (self.price if found.source == "boss" else None), self.keep_token_cap()
                numbers = parse_price(answer)
                if numbers:
                    return self.price_setting(model, numbers), self.keep_token_cap()
                self.ui.bad(say("bad_price", self.lang))
        self.say("no_price", model=model)
        while True:
            answer = self.ui.ask(say("ask_price", self.lang, symbol=symbol), "")
            if not answer:
                break
            numbers = parse_price(answer)
            if numbers:
                return self.price_setting(model, numbers), self.keep_token_cap()
            self.ui.bad(say("bad_price", self.lang))
        existing = token_cap_of(self.settings)
        while True:
            answer = self.ui.ask(say("ask_token_cap", self.lang), f"{existing / 1e6:g}" if existing else str(DEFAULT_TOKEN_CAP))
            numbers = re.findall(r"\d+(?:\.\d+)?", answer)
            if numbers and float(numbers[0]) > 0:
                millions = float(numbers[0])
                self.say("token_cap_set", n=f"{millions:g}")
                return None, int(millions * 1_000_000)
            self.ui.bad(say("bad_number", self.lang))

    def keep_token_cap(self) -> Optional[int]:
        """A cap on tokens set before, for a model that now has a price: kept (None), changed or removed (0)."""
        existing = token_cap_of(self.settings)
        if not existing:
            return None
        while True:
            answer = self.ui.ask(say("ask_keep_token_cap", self.lang, n=f"{existing / 1e6:g}"), "")
            if not answer:
                return None
            numbers = re.findall(r"\d+(?:\.\d+)?", answer)
            if numbers:
                return int(float(numbers[0]) * 1_000_000)
            self.ui.bad(say("bad_number", self.lang))

    def price_setting(self, model: str, numbers: List[float]) -> dict:
        price = {"model": model, "currency": self.currency, "input": numbers[0], "output": numbers[1]}
        if len(numbers) > 2:
            price["cached"] = numbers[2]
        return price

    def test(self, provider: Any, key: str, model: str, api: str) -> Optional[Any]:
        """One short call; None when it answered, else the LlmError."""
        self.say("testing", model=model)
        try:
            answer = self.tester(provider, key, model, api)
        except LlmError as exc:
            self.ui.bad(explain(exc, provider, model, api, self.lang))
            return exc
        self.ui.ok(say("test_ok", self.lang, model=model, answer=answer) if answer
                   else say("test_thinking", self.lang, model=model))
        return None

    # -- the whole thing

    def run(self) -> bool:
        self.ui.say(say("intro", self.lang))
        self.ui.say()
        provider = self.choose_provider()
        base_url = self.ask_base_url(provider)
        api = base_url or provider.api
        if provider.signup:
            self.say("signup", url=provider.signup)
        kept = saved_key(self.home, provider.env)
        live: Optional[List[str]] = None
        for attempt in range(1, ATTEMPTS + 1):
            typed = self.ask_key(provider, kept)
            if typed is None:
                self.say("no_key")
                return False
            key = typed or ("" if provider.key_optional else kept)
            self.say("checking_key")
            try:
                live = self.lister(provider, key, api)
            except LlmError as exc:
                if exc.kind in ("quota", "rate"):  # the key is good; the call below says the rest
                    live = None
                    self.ui.warn(explain(exc, provider, "", api, self.lang))
                    break
                self.ui.bad(explain(exc, provider, "", api, self.lang))
                if exc.kind != "auth":
                    self.say("not_saved")
                    return False
                if attempt < ATTEMPTS:
                    self.say("again")
                    continue
                self.say("gave_up", n=ATTEMPTS)
                return False
            if live:
                self.ui.ok(say("key_ok", self.lang, n=len(live)))
            else:
                self.say("key_unlisted")
            break
        for attempt in range(1, ATTEMPTS + 1):
            model = self.choose_model(provider, live, api)
            problem = self.test(provider, key, model, api)
            if problem is None or problem.kind in ("quota", "rate"):
                if problem is not None:
                    self.ui.warn(say("saved_anyway", self.lang))
                break
            if problem.kind != "model" or attempt == ATTEMPTS:
                self.say("not_saved")
                return False
            self.say("again")
        price, token_cap = self.ask_price(provider, model, api)
        self.say("saving")
        save(self.home, self.config, provider, model, typed or None, bool(key), base_url if provider.key == "custom"
             else provider.base_url, self.current, self.settings, price, token_cap)
        self.ui.ok(say("bound", self.lang, name=provider.name_in(self.lang), model=model))
        return True

    def run_without_terminal(self, provider: Any, model: str, base_url: str, test: bool) -> bool:
        """For setup scripts and Docker: the key from the provider's variable in the environment."""
        base_url = (base_url or (provider.base_url if provider.key != "custom" else "")).rstrip("/")
        if provider.key == "custom" and not base_url:
            self.ui.bad("another OpenAI-compatible API needs its address: --base-url, or DEALORA_MODEL_BASE_URL")
            return False
        key = (os.environ.get(provider.env) or "").strip()
        if not key and not provider.key_optional:
            key = saved_key(self.home, provider.env)
            if not key:
                self.ui.bad(say("check_no_key", self.lang, name=provider.name_in(self.lang)) + f" ({provider.env})")
                return False
        model = model or (provider.suggested[0] if provider.suggested else "")
        if not model:
            self.ui.bad("another OpenAI-compatible API needs the name of its model: --model, or DEALORA_MODEL")
            return False
        api = base_url or provider.api
        if test:
            problem = self.test(provider, key, model, api)
            if problem is not None and problem.kind not in ("quota", "rate"):
                self.say("not_saved")
                return False
        price = self.price
        keep = price if pricing.override_for(price, model) else None
        known = keep or pricing.price_for(provider.runtime, model, base_url or api, self.catalog)
        token_cap = None
        if not known:
            token_cap = token_cap_of(self.settings) or DEFAULT_TOKEN_CAP * 1_000_000
            self.ui.warn(say("no_price", self.lang, model=model) + " "
                         + say("token_cap_set", self.lang, n=f"{token_cap / 1e6:g}"))
        elif token_cap_of(self.settings):
            self.ui.warn(say("token_cap_kept", self.lang, n=f"{token_cap_of(self.settings) / 1e6:g}"))
        save(self.home, self.config, provider, model, key if os.environ.get(provider.env) else None, bool(key),
             base_url, self.current, self.settings, keep, token_cap)
        self.ui.ok(say("bound", self.lang, name=provider.name_in(self.lang), model=model))
        return True


def check(home: Path, config: Any, lang: str, ui: Any, offline: bool = False,
          tester: Callable = client.try_model, catalog: Optional[dict] = None) -> bool:
    """For dealora doctor (and, offline, dealora start): is a model set up, with its key, and does it answer."""
    current = config.block("model")
    runtime, model = current.get("provider", ""), current.get("default", "")
    if not runtime or runtime == "auto" or not model:
        ui.bad(say("check_none", lang))
        return False
    provider = providers.from_config(runtime, current.get("base_url", ""))
    if provider is None:
        ui.warn(say("check_foreign", lang, model=model, provider=runtime))
        return True
    name = provider.name_in(lang)
    variable = current.get("key_env") or provider.env
    key = saved_key(home, variable)
    if not key and not provider.key_optional:
        ui.bad(say("check_no_key", lang, name=name))
        return False
    api = current.get("base_url") or provider.api
    if not offline:
        try:
            tester(provider, key, model, api)
        except LlmError as exc:
            ui.bad(say("check_failed", lang, name=name, model=model,
                       problem=explain(exc, provider, model, api, lang)))
            return False
        ui.ok(say("check_ok", lang, name=name, model=model))
    else:
        ui.ok(say("check_saved", lang, name=name, model=model))
    settings = config.settings()
    catalog = catalog if catalog is not None else pricing.load_catalog(home)
    priced = pricing.override_for(saved_price(config, settings), model) or pricing.price_for(
        provider.runtime, model, current.get("base_url", "") or api, catalog)
    if not priced and not _positive(settings.get("daily_cap_tokens")):
        ui.warn(say("check_unpriced", lang, model=model))
    return True


def _positive(value: Any) -> bool:
    try:
        return float(value or 0) > 0
    except (TypeError, ValueError):
        return False


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("home", type=Path, help="the employee's profile home")
    parser.add_argument("--profile", required=True, help="the employee's profile name")
    parser.add_argument("--lang", help="zh-hant, zh or en (default: from the terminal's language)")
    parser.add_argument("--provider", help="set up without questions: " + ", ".join(p.key for p in providers.PROVIDERS))
    parser.add_argument("--model", help="with --provider: the model (default: the provider's first suggestion)")
    parser.add_argument("--base-url", default=os.environ.get("DEALORA_MODEL_BASE_URL", ""),
                        help="with --provider custom: the API address")
    parser.add_argument("--no-test", action="store_true", help="with --provider: save without a test call")
    parser.add_argument("--check", action="store_true", help="check what is saved; change nothing")
    parser.add_argument("--offline", action="store_true", help="with --check: only that a model and its key are saved")
    args = parser.parse_args(argv)
    hermes = os.environ.get("HERMES") or ""
    if not hermes:
        print("modelbind: HERMES (the agent runtime's command) is not set; run it as dealora model", file=sys.stderr)
        return 2
    home, lang = args.home.expanduser(), language(args.lang)
    config = Config(hermes, args.profile)
    if args.check:
        return 0 if check(home, config, lang, Terminal(), offline=args.offline) else 1
    ui = Terminal() if args.provider else make_terminal(hermes)
    try:
        session = Session(home, config, lang, ui)
        if args.provider:
            provider = providers.find(args.provider)
            if provider is None:
                print(f"modelbind: no provider called {args.provider}", file=sys.stderr)
                return 2
            return 0 if session.run_without_terminal(provider, args.model or "", args.base_url, not args.no_test) else 1
        return 0 if session.run() else 1
    except KeyboardInterrupt:
        print()
        return 130


if __name__ == "__main__":
    sys.exit(main())
