"""Choosing her model: which provider, which key, which model, what the cap counts it at, and what is saved."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]          # <repo>/employee
sys.path.insert(0, str(HERE))

import modelbind  # noqa: E402

S = modelbind.SETTINGS
LlmError, providers = modelbind.LlmError, modelbind.providers


class FakeConfig:
    """The runtime's settings as `config get/set/unset` treat them: a JSON object is a block."""

    def __init__(self, **values):
        self.values = {}
        for key, value in values.items():
            self.set(key.replace("__", "."), value)

    def set(self, key, value):
        if isinstance(value, str) and value.startswith("{"):
            for sub, item in json.loads(value).items():
                self.values[f"{key}.{sub}"] = str(item)
            self.values[key] = ""
        else:
            self.values[key] = str(value)

    def unset(self, key):
        for name in [k for k in self.values if k == key or k.startswith(key + ".")]:
            del self.values[name]

    def block(self, prefix):
        prefix = prefix.rstrip(".") + "."
        return {k[len(prefix):]: v for k, v in self.values.items() if k.startswith(prefix) and "." not in k[len(prefix):]}

    def settings(self):
        return self.block(S)


class Script:
    """The terminal: answers come from lists (None takes the default); everything shown is kept."""

    def __init__(self, choices=(), answers=(), secrets=()):
        self.choices, self.answers, self.secrets, self.lines = list(choices), list(answers), list(secrets), []

    def say(self, text=""):
        self.lines.append(text)

    ok = bad = warn = say

    def ask(self, prompt, default=""):
        self.lines.append(f"? {prompt} [{default}]")
        answer = self.answers.pop(0)
        return default if answer is None else answer

    def secret(self, prompt):
        self.lines.append(f"? {prompt}")
        return self.secrets.pop(0)

    def choose(self, prompt, options, default=0):
        self.lines.append(f"? {prompt}: " + " | ".join(options) + f" [{default + 1}]")
        picked = self.choices.pop(0)
        return default if picked is None else picked

    @property
    def text(self):
        return "\n".join(self.lines)


class Provider:
    """The model provider: the key "good" works; *refuse* holds errors the next calls get."""

    def __init__(self, models=("qwen4-max", "qwen3.8-flash", "qwen-old")):
        self.models, self.refuse, self.calls = list(models) if models is not None else None, [], []

    def lister(self, provider, key, api):
        self.calls.append(("list", provider.key, key, api))
        if key != "good" and not provider.key_optional:
            raise LlmError("auth", "invalid api key", 401)
        return self.models

    def tester(self, provider, key, model, api):
        self.calls.append(("try", provider.key, key, model, api))
        if self.refuse:
            raise self.refuse.pop(0)
        return "OK"


def index(key):
    return [p.key for p in providers.PROVIDERS].index(key)


def run(tmp_path, ui, fake, config=None, lang="zh"):
    config = config or FakeConfig()
    session = modelbind.Session(tmp_path, config, lang, ui, lister=fake.lister, tester=fake.tester, catalog={})
    return session.run(), config


def env(tmp_path):
    return modelbind.envfile.read_env_file(tmp_path / ".env")


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for provider in providers.PROVIDERS:
        monkeypatch.delenv(provider.env, raising=False)


def test_a_provider_is_chosen_its_key_checked_and_the_model_tried_before_anything_is_saved(tmp_path):
    ui, fake = Script(choices=[index("qwen-cn"), None], answers=[""], secrets=["good"]), Provider()
    done, config = run(tmp_path, ui, fake)
    assert done and env(tmp_path) == {"DASHSCOPE_API_KEY": "good"}
    assert config.block("model") == {"provider": "alibaba-cn", "default": "qwen4-max"}
    assert fake.calls == [("list", "qwen-cn", "good", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
                          ("try", "qwen-cn", "good", "qwen4-max", "https://dashscope.aliyuncs.com/compatible-mode/v1")]
    assert "qwen4-max　¥10.78/¥32.34" in ui.text and "qwen-old" not in ui.text   # suggestions, with prices
    assert "每日花费上限按这个价计：每百万 token 输入 ¥10.78、命中缓存的输入 ¥0.54、输出 ¥32.34" in ui.text
    assert "模型设好了：通义千问（国内）的 qwen4-max。" in ui.text and "model_price" not in config.settings()


def test_a_refused_key_is_asked_for_again_and_three_refusals_save_nothing(tmp_path):
    ui, fake = Script(choices=[index("deepseek")], secrets=["typo", "old", "also-wrong"]), Provider()
    done, config = run(tmp_path, ui, fake)
    assert not done and config.values == {} and not (tmp_path / ".env").exists()
    assert ui.text.count("DeepSeek 不接受这个 key") == 3 and "连续 3 次都不行" in ui.text


def test_zhipus_mainland_service_points_the_runtime_at_its_address_and_another_provider_clears_it(tmp_path):
    fake = Provider(models=None)                                        # a provider that does not list
    done, config = run(tmp_path, Script(choices=[index("glm"), None], answers=[""], secrets=["good"]), fake)
    assert done and config.block("model") == {"provider": "zai", "default": "glm-5.4",
                                              "base_url": "https://open.bigmodel.cn/api/paas/v4"}
    ui = Script(choices=[index("deepseek"), None], answers=[""], secrets=["good"])
    done, config = run(tmp_path, ui, Provider(models=None), config)
    assert done and config.block("model") == {"provider": "deepseek", "default": "deepseek-flash"}
    assert env(tmp_path) == {"GLM_API_KEY": "good", "DEEPSEEK_API_KEY": "good"}


def test_a_local_model_with_no_key_and_no_price_is_capped_by_tokens(tmp_path):
    ui = Script(choices=[index("custom"), 0], answers=[None, "", "8"], secrets=[""])
    done, config = run(tmp_path, ui, Provider(models=["llama-4-8b"]))
    assert done and config.block("model") == {"provider": "custom", "default": "llama-4-8b",
                                              "base_url": "http://127.0.0.1:11434/v1"}
    assert config.settings() == {"daily_cap_tokens": "8000000"} and not (tmp_path / ".env").exists()
    assert "查不到 llama-4-8b 的价格" in ui.text and "每天最多 8 百万 token" in ui.text


def test_a_price_typed_in_is_kept_for_that_model_in_the_bosss_currency(tmp_path):
    ui = Script(choices=[index("deepseek"), None], answers=["1 4"], secrets=["good"])
    done, config = run(tmp_path, ui, Provider(models=None), lang="zh-hant")
    assert done and config.block(S + "model_price") == {"model": "deepseek-flash", "currency": "HKD",
                                                        "input": "1.0", "output": "4.0"}
    # run again and accept: the boss's price stays
    ui = Script(choices=[None, None], answers=[""], secrets=[""])
    done, config = run(tmp_path, ui, Provider(models=None), config, lang="zh-hant")
    assert done and config.block(S + "model_price")["input"] == "1.0" and "你填的價錢" in ui.text
    assert "直接按 Enter 沿用已保存的" in ui.text                          # the saved key is offered


def test_a_model_the_account_lacks_is_offered_again_and_no_balance_still_saves(tmp_path):
    fake = Provider()
    fake.refuse = [LlmError("model", "Model not exist", 400), LlmError("quota", "Arrearage", 400)]
    ui = Script(choices=[index("qwen"), 1, 0], answers=[""], secrets=["good"])
    done, config = run(tmp_path, ui, fake)
    assert done and config.block("model")["default"] == "qwen4-max"
    assert "qwen3.8-flash 用不了" in ui.text and "账户没有余额" in ui.text and "照样保存" in ui.text


def test_without_a_terminal_the_key_comes_from_the_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("KIMI_CN_API_KEY", "good")
    fake, ui, config = Provider(models=None), Script(), FakeConfig()
    session = modelbind.Session(tmp_path, config, "en", ui, lister=fake.lister, tester=fake.tester, catalog={})
    assert session.run_without_terminal(providers.find("kimi-cn"), "", "", test=True)
    assert config.block("model") == {"provider": "kimi-coding-cn", "default": "kimi-k3.1-pro"}
    assert env(tmp_path) == {"KIMI_CN_API_KEY": "good"} and "Model set: kimi-k3.1-pro at Kimi (mainland China)." in ui.text
    monkeypatch.delenv("KIMI_CN_API_KEY")
    assert not session.run_without_terminal(providers.find("openai"), "", "", test=False)
    assert "no OpenAI API key" in ui.text
    # a model nobody prices gets a cap on tokens; a priced one keeps it, and says so
    monkeypatch.setenv("HERMES_MODEL_API_KEY", "good")
    # another OpenAI-compatible API needs its address and its model's name, by flag or by variable
    assert not session.run_without_terminal(providers.find("custom"), "chat-1", "", test=False)
    assert "--base-url, or DEALORA_MODEL_BASE_URL" in ui.text
    assert not session.run_without_terminal(providers.find("custom"), "", "http://127.0.0.1:8000/v1", test=False)
    assert "--model, or DEALORA_MODEL" in ui.text
    assert session.run_without_terminal(providers.find("custom"), "chat-1", "http://127.0.0.1:8000/v1", test=False)
    assert config.settings() == {"daily_cap_tokens": "5000000"} and "At most 5 million tokens a day." in ui.text
    session = modelbind.Session(tmp_path, config, "en", ui, lister=fake.lister, tester=fake.tester, catalog={})
    monkeypatch.setenv("DEEPSEEK_API_KEY", "good")
    assert session.run_without_terminal(providers.find("deepseek"), "", "", test=False)
    assert config.block("model") == {"provider": "deepseek", "default": "deepseek-flash"}
    assert config.settings() == {"daily_cap_tokens": "5000000"} and "still capped at 5 million tokens" in ui.text


def test_doctor_checks_the_model_and_says_what_is_wrong(tmp_path):
    ui, fake = Script(), Provider()
    assert not modelbind.check(tmp_path, FakeConfig(), "en", ui, tester=fake.tester, catalog={})
    assert "no model set up: run dealora model" in ui.text
    assert modelbind.check(tmp_path, FakeConfig(model__provider="nous", model__default="x"), "en", ui, catalog={})
    assert "set up outside dealora model" in ui.text
    config = FakeConfig(model__provider="deepseek", model__default="deepseek-flash")
    assert not modelbind.check(tmp_path, config, "en", ui, tester=fake.tester, catalog={})
    assert "no DeepSeek API key: run dealora model" in ui.text
    modelbind.envfile.write_env_value(tmp_path / ".env", "DEEPSEEK_API_KEY", "good")
    assert modelbind.check(tmp_path, config, "en", ui, offline=True, catalog={}) and fake.calls == []
    fake.refuse = [LlmError("quota", "Insufficient Balance", 402)]
    assert not modelbind.check(tmp_path, config, "en", ui, tester=fake.tester, catalog={})
    assert "The account has no balance or allowance left: top it up at DeepSeek." in ui.text
    local = FakeConfig(model__provider="custom", model__default="llama", model__base_url="http://127.0.0.1:11434/v1")
    assert modelbind.check(tmp_path, local, "en", ui, tester=fake.tester, catalog={})
    assert "no price known for llama" in ui.text


def test_the_hosts_model_settings_a_new_profile_copied_do_not_linger(tmp_path):
    seeded = FakeConfig(model__provider="openrouter", model__default="anthropic/claude-opus-4.6",
                        model__api_mode="anthropic_messages", model__api_key="${HERMES_MODEL_API_KEY}")
    done, config = run(tmp_path, Script(choices=[index("deepseek"), None], answers=[""], secrets=["good"]),
                       Provider(models=None), seeded)
    assert done and config.block("model") == {"provider": "deepseek", "default": "deepseek-flash"}
    inline = FakeConfig(model__provider="deepseek", model__default="deepseek-flash", model__context_length="65536",
                        model__api_key="sk-inline")
    done, config = run(tmp_path, Script(choices=[None, None], answers=[""], secrets=[""]), Provider(models=None), inline)
    assert done and config.block("model") == {"provider": "deepseek", "default": "deepseek-flash",
                                              "context_length": "65536"}   # same provider: its tuning stays


def test_a_token_cap_set_before_stays_unless_the_boss_changes_it(tmp_path):
    config = FakeConfig(**{S.replace(".", "__") + "daily_cap_tokens": 8_000_000})
    ui = Script(choices=[index("deepseek"), None], answers=["", ""], secrets=["good"])
    done, config = run(tmp_path, ui, Provider(models=None), config)
    assert done and config.settings() == {"daily_cap_tokens": "8000000"} and "最多 8 百万。直接回车保留" in ui.text
    ui = Script(choices=[None, None], answers=["", "0"], secrets=[""])
    done, config = run(tmp_path, ui, Provider(models=None), config)
    assert done and config.settings() == {}
