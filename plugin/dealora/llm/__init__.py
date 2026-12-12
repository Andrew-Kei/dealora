"""The model she thinks with: the providers the setup offers, what their tokens cost, and the
checks that a key and a model work.

Standard library only (Python 3.9+), so `dealora model` and `dealora doctor` can load it without
the agent runtime. The runtime makes her real model calls.
"""

from __future__ import annotations

from . import client, pricing, providers
from .client import LlmError
from .pricing import Price
from .providers import CUSTOM_KEY_ENV, PROVIDERS, Provider

__all__ = ["CUSTOM_KEY_ENV", "LlmError", "PROVIDERS", "Price", "Provider", "client", "pricing", "providers"]
