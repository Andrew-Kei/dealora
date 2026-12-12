"""The model providers the setup offers: what the agent runtime calls each one, which variable
holds its key, where its API answers, and which catalog has its prices.

Listed flat, in no order of preference. Within a provider the suggested models come first, the
first of them the default; the setup also offers every model the account can list, or a name typed in.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

# The variable a custom endpoint's key is kept in: a name the runtime treats as one of its own
# secrets, so her terminal never sees it.
CUSTOM_KEY_ENV = "HERMES_MODEL_API_KEY"
LANGUAGES = ("zh-hant", "zh", "en")


@dataclass(frozen=True)
class Provider:
    key: str                          # our name for it: what `dealora model --provider` takes
    names: Tuple[str, str, str]       # zh-hant, zh, en
    runtime: str                      # the runtime's model.provider
    env: str                          # the variable the runtime reads the key from
    api: str                          # where the model list and the test call go
    style: str = "openai"             # openai: chat completions; anthropic: the messages API
    base_url: str = ""                # model.base_url, when the runtime's own default endpoint is another
    catalog: str = ""                 # the models.dev provider whose prices apply
    signup: str = ""                  # where the key is made
    suggested: Tuple[str, ...] = ()   # offered first; the first is the default
    key_optional: bool = False        # a local model may need no key

    def name_in(self, lang: str) -> str:
        return self.names[LANGUAGES.index(lang)] if lang in LANGUAGES else self.names[2]


PROVIDERS: Tuple[Provider, ...] = (
    Provider("deepseek", ("DeepSeek", "DeepSeek", "DeepSeek"), "deepseek", "DEEPSEEK_API_KEY",
             "https://api.deepseek.com/v1", catalog="deepseek", signup="https://platform.deepseek.com/api_keys",
             suggested=("deepseek-flash", "deepseek-v4-pro")),
    Provider("qwen", ("通義千問（國際）", "通义千问（国际）", "Qwen (international)"), "alibaba", "DASHSCOPE_API_KEY",
             "https://dashscope-intl.aliyuncs.com/compatible-mode/v1", catalog="alibaba",
             signup="https://modelstudio.console.alibabacloud.com/", suggested=("qwen4-max", "qwen3.8-flash")),
    Provider("qwen-cn", ("通義千問（中國內地）", "通义千问（国内）", "Qwen (mainland China)"), "alibaba-cn",
             "DASHSCOPE_API_KEY", "https://dashscope.aliyuncs.com/compatible-mode/v1", catalog="alibaba-cn",
             signup="https://bailian.console.aliyun.com/", suggested=("qwen4-max", "qwen3.8-flash")),
    Provider("kimi", ("Kimi（國際）", "Kimi（国际）", "Kimi (international)"), "kimi-coding", "KIMI_API_KEY",
             "https://api.moonshot.ai/v1", catalog="moonshotai", signup="https://platform.moonshot.ai/console/api-keys",
             suggested=("kimi-k3.1-pro", "kimi-k2.6")),
    Provider("kimi-cn", ("Kimi（中國內地）", "Kimi（国内）", "Kimi (mainland China)"), "kimi-coding-cn", "KIMI_CN_API_KEY",
             "https://api.moonshot.cn/v1", catalog="moonshotai-cn",
             signup="https://platform.moonshot.cn/console/api-keys", suggested=("kimi-k3.1-pro", "kimi-k2.6")),
    Provider("glm", ("智譜 GLM（中國內地）", "智谱 GLM（国内）", "Zhipu GLM (mainland China)"), "zai", "GLM_API_KEY",
             "https://open.bigmodel.cn/api/paas/v4", base_url="https://open.bigmodel.cn/api/paas/v4",
             catalog="zhipuai", signup="https://open.bigmodel.cn/usercenter/apikeys",
             suggested=("glm-5.4", "glm-5.3-flash")),
    Provider("glm-intl", ("Z.ai GLM（國際）", "Z.ai GLM（国际）", "Z.ai GLM (international)"), "zai", "GLM_API_KEY",
             "https://api.z.ai/api/paas/v4", catalog="zai", signup="https://z.ai/manage-apikey/apikey-list",
             suggested=("glm-5.4", "glm-5.3-flash")),
    Provider("minimax", ("MiniMax（國際）", "MiniMax（国际）", "MiniMax (international)"), "minimax", "MINIMAX_API_KEY",
             "https://api.minimax.io/anthropic", style="anthropic", catalog="minimax",
             signup="https://www.minimax.io/platform", suggested=("MiniMax-M4", "MiniMax-M3.1-Flash")),
    Provider("minimax-cn", ("MiniMax（中國內地）", "MiniMax（国内）", "MiniMax (mainland China)"), "minimax-cn",
             "MINIMAX_CN_API_KEY", "https://api.minimaxi.com/anthropic", style="anthropic", catalog="minimax-cn",
             signup="https://platform.minimaxi.com/", suggested=("MiniMax-M4", "MiniMax-M3.1-Flash")),
    Provider("openai", ("OpenAI", "OpenAI", "OpenAI"), "openai-api", "OPENAI_API_KEY", "https://api.openai.com/v1",
             catalog="openai", signup="https://platform.openai.com/api-keys", suggested=("gpt-6.2-sol", "gpt-6.1-terra")),
    Provider("anthropic", ("Anthropic（Claude）", "Anthropic（Claude）", "Anthropic (Claude)"), "anthropic",
             "ANTHROPIC_API_KEY", "https://api.anthropic.com", style="anthropic", catalog="anthropic",
             signup="https://console.anthropic.com/settings/keys", suggested=("claude-sonnet-5-5", "claude-haiku-5-5")),
    Provider("gemini", ("Google Gemini", "Google Gemini", "Google Gemini"), "gemini", "GEMINI_API_KEY",
             "https://generativelanguage.googleapis.com/v1beta/openai", catalog="google",
             signup="https://aistudio.google.com/apikey", suggested=("gemini-3.8-flash", "gemini-4-hydrogen")),
    Provider("openrouter", ("OpenRouter", "OpenRouter", "OpenRouter"), "openrouter", "OPENROUTER_API_KEY",
             "https://openrouter.ai/api/v1", catalog="openrouter", signup="https://openrouter.ai/keys",
             suggested=("deepseek/deepseek-v4-flash", "qwen/qwen4-max", "anthropic/claude-sonnet-5.5")),
    Provider("custom", ("其他 OpenAI 相容介面（豆包、硅基流動、本機 Ollama 等）",
                        "其他 OpenAI 兼容接口（豆包、硅基流动、本地 Ollama 等）",
                        "Another OpenAI-compatible API (Doubao, SiliconFlow, a local Ollama, …)"),
             "custom", CUSTOM_KEY_ENV, "", key_optional=True),
)

BY_KEY = {provider.key: provider for provider in PROVIDERS}


def find(key: str) -> Optional[Provider]:
    return BY_KEY.get((key or "").strip().lower())


def from_config(runtime: str, base_url: str = "") -> Optional[Provider]:
    """The provider a profile's model settings (model.provider, model.base_url) amount to, or None
    when they were set up some other way (an OAuth sign-in, a provider not offered here)."""
    runtime, base = (runtime or "").strip().lower(), (base_url or "").strip().rstrip("/")
    if runtime == "custom":
        return BY_KEY["custom"]
    for provider in PROVIDERS:
        if provider.runtime != runtime:
            continue
        own = provider.base_url.rstrip("/")
        if base == own or (not own and base in ("", provider.api.rstrip("/"))):
            return provider
    return None
