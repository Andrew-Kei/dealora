"""The owner's own mailbox: she writes from it over SMTP and reads the replies over IMAP.

The account (address, servers) is in the plugin's settings; the password (an app password, an
authorisation code or the mailbox password) is EMAIL_PASSWORD in the profile's .env, a name the
agent runtime keeps out of her terminal.

Standard library only, so the setup wizard can import it without Hermes.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Callable

from ..envfile import env_line, read_env_file, write_env_value
from . import providers
from .client import Account, MailError

PASSWORD_ENV = "EMAIL_PASSWORD"

__all__ = ["Account", "MailError", "PASSWORD_ENV", "account_from", "read_env_file", "env_line", "write_env_value",
           "allowed", "providers"]


def account_from(setting: Callable[[str], Any], env_file: Path | str) -> Account | None:
    """The bound mailbox, or None when there is none yet (no address, no password)."""
    address = str(setting("mail_address") or "").strip()
    if not address:
        return None
    password = read_env_file(env_file).get(PASSWORD_ENV, "")
    if not password:
        return None
    provider = providers.PROVIDERS.get(str(setting("mail_provider") or ""))
    imap_host = str(setting("mail_imap_host") or (provider.imap_host if provider else "") or "")
    smtp_host = str(setting("mail_smtp_host") or (provider.smtp_host if provider else "") or "")
    if not imap_host or not smtp_host:
        return None
    smtp_port = int(setting("mail_smtp_port") or (provider.smtp_port if provider else 465))
    return Account(
        address=address, password=password, imap_host=imap_host,
        imap_port=int(setting("mail_imap_port") or (provider.imap_port if provider else 993)),
        smtp_host=smtp_host, smtp_port=smtp_port,
        smtp_security=str(setting("mail_smtp_security") or providers.smtp_security_for(smtp_port)),
        imap_id=bool(provider.imap_id) if provider else False,
        login=str(setting("mail_login") or ""),
    )


def allowed(address: str, allowlist: Any) -> bool:
    """Whether a recipient passes the allowlist (a test setting: empty lets everyone through).
    An entry is an address, or a domain written as @example.com or example.com."""
    entries = _entries(allowlist)
    if not entries:
        return True
    address = (address or "").strip().lower()
    domain = address.rsplit("@", 1)[-1]
    for entry in entries:
        if entry == address or entry.lstrip("@") == domain:
            return True
    return False


def _entries(value: Any) -> list[str]:
    if isinstance(value, str):
        value = re.split(r"[\s,;]+", value)
    if not isinstance(value, (list, tuple)):
        return []
    return [str(v).strip().lower() for v in value if str(v).strip()]


def signature_text(value: Any) -> str:
    """The signature setting: a list of lines, or text."""
    if isinstance(value, (list, tuple)):
        return "\n".join(str(line) for line in value).strip()
    return str(value or "").replace("\\n", "\n").strip()


def env_names() -> tuple[str, ...]:
    return (PASSWORD_ENV,)


def configured(setting: Callable[[str], Any], env_file: Path | str) -> bool:
    return account_from(setting, env_file) is not None


def environment_password() -> str:
    """Only for the wizard's own process: a password handed in by environment (Docker, scripts)."""
    return os.environ.get(PASSWORD_ENV, "")
