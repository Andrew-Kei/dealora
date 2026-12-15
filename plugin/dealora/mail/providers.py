"""Which mail service an address belongs to, how to connect to it, and how its owner gets the
password a mail program may use (an app password, an authorisation code, or the mailbox password).

Standard library only: the setup wizard imports this without Hermes.
"""

from __future__ import annotations

import re
import shutil
import socket
import subprocess
from dataclasses import dataclass, field
from typing import Callable

# The languages the wizard speaks. Steps missing in one fall back to the next in this order.
LANGUAGES = ("zh-hant", "zh", "en")


@dataclass(frozen=True)
class Provider:
    key: str
    name: str
    imap_host: str = ""
    imap_port: int = 993
    smtp_host: str = ""
    smtp_port: int = 465
    smtp_security: str = "ssl"            # "ssl" (port 465) or "starttls" (port 587)
    secret: str = "password"              # app_password / auth_code / password
    steps: dict[str, tuple[str, ...]] = field(default_factory=dict)
    supported: bool = True
    why_not: dict[str, str] = field(default_factory=dict)
    imap_id: bool = False                 # NetEase refuses a mail program that does not say who it is
    hint: dict[str, str] = field(default_factory=dict)   # said when the login is refused

    def steps_in(self, language: str) -> tuple[str, ...]:
        return _pick(self.steps, language) or ()

    def why_not_in(self, language: str) -> str:
        return _pick(self.why_not, language) or ""

    def hint_in(self, language: str) -> str:
        return _pick(self.hint, language) or ""


def _pick(texts: dict, language: str):
    for lang in (language, *LANGUAGES):
        if texts.get(lang):
            return texts[lang]
    return None


_GOOGLE_STEPS = {
    "zh-hant": (
        "先確認 Google 帳戶已開啟兩步驟驗證：https://myaccount.google.com/signinoptions/twosv",
        "打開 https://myaccount.google.com/apppasswords",
        "名稱填 Dealora，按「建立」",
        "把畫面上那 16 位的應用程式密碼貼到這裡（有沒有空格都可以）",
    ),
    "zh": (
        "先确认 Google 账号已开启两步验证：https://myaccount.google.com/signinoptions/twosv",
        "打开 https://myaccount.google.com/apppasswords",
        "名称填 Dealora，点“创建”",
        "把页面上那 16 位的应用专用密码贴到这里（带不带空格都行）",
    ),
    "en": (
        "Make sure 2-Step Verification is on for the Google account: https://myaccount.google.com/signinoptions/twosv",
        "Open https://myaccount.google.com/apppasswords",
        "Name it Dealora and click Create",
        "Paste the 16-character app password here (spaces or not)",
    ),
}
_GOOGLE_HINT = {
    "zh-hant": "Gmail 要的是應用程式密碼，不是登入密碼。沒有「應用程式密碼」這一頁的話，先開兩步驟驗證；"
               "開了「進階保護」或只用實體安全金鑰的帳戶建立不了，請換一個郵箱。",
    "zh": "Gmail 要的是应用专用密码，不是登录密码。找不到“应用专用密码”这一页的话，先开两步验证；"
          "开了“高级保护”或只用实体安全密钥的账号生成不了，请换一个邮箱。",
    "en": "Gmail wants an app password, not your sign-in password. If the app passwords page is missing, turn on "
          "2-Step Verification first; accounts with Advanced Protection or security keys only cannot make one.",
}


def _netease_steps(site: str) -> dict[str, tuple[str, ...]]:
    return {
        "zh-hant": (f"登入網頁郵箱 {site}", "設定 → POP3/SMTP/IMAP → 開啟「IMAP/SMTP服務」",
                    "按提示用手機發簡訊驗證，頁面會給一串授權碼", "把授權碼貼到這裡（不是郵箱密碼）"),
        "zh": (f"登录网页邮箱 {site}", "设置 → POP3/SMTP/IMAP → 开启“IMAP/SMTP服务”",
               "按提示用手机发短信验证，页面会给一串授权码", "把授权码贴到这里（不是邮箱密码）"),
        "en": (f"Sign in at {site}", "Settings → POP3/SMTP/IMAP → turn on the IMAP/SMTP service",
               "Confirm by text message as asked; the page then shows an authorisation code",
               "Paste that code here (not the mailbox password)"),
    }


_AUTH_CODE_HINT = {
    "zh-hant": "這裡要的是開啟 IMAP/SMTP 時拿到的授權碼，不是郵箱的登入密碼。",
    "zh": "这里要的是开启 IMAP/SMTP 时拿到的授权码，不是邮箱的登录密码。",
    "en": "This needs the authorisation code you got when turning on IMAP/SMTP, not the mailbox password.",
}

_MICROSOFT_WHY = {
    "zh-hant": "微軟的郵箱（Outlook、Hotmail、Live、MSN、Microsoft 365）已經不能用密碼連線，這一版還接不上，請換一個郵箱。",
    "zh": "微软的邮箱（Outlook、Hotmail、Live、MSN、Microsoft 365）已经不能用密码连接，这一版还接不上，请换一个邮箱。",
    "en": "Microsoft mailboxes (Outlook, Hotmail, Live, MSN, Microsoft 365) no longer accept passwords from mail "
          "programs, and this version cannot sign in to them yet. Please use another mailbox.",
}

PROVIDERS: dict[str, Provider] = {p.key: p for p in (
    Provider("gmail", "Gmail", "imap.gmail.com", 993, "smtp.gmail.com", 465, "ssl", "app_password",
             _GOOGLE_STEPS, hint=_GOOGLE_HINT),
    Provider("google_workspace", "Google Workspace", "imap.gmail.com", 993, "smtp.gmail.com", 465, "ssl",
             "app_password", _GOOGLE_STEPS, hint=_GOOGLE_HINT),
    Provider("qq", "QQ 邮箱", "imap.qq.com", 993, "smtp.qq.com", 465, "ssl", "auth_code", {
        "zh-hant": ("登入 QQ 郵箱網頁版 https://mail.qq.com", "設定 → 帳號 → 找到「POP3/IMAP/SMTP/Exchange/CardDAV/CalDAV服務」",
                    "開啟「IMAP/SMTP服務」，按提示發簡訊驗證", "把頁面給的 16 位授權碼貼到這裡（不是 QQ 密碼）"),
        "zh": ("登录 QQ 邮箱网页版 https://mail.qq.com", "设置 → 账号 → 找到“POP3/IMAP/SMTP/Exchange/CardDAV/CalDAV服务”",
               "开启“IMAP/SMTP服务”，按提示发短信验证", "把页面给的 16 位授权码贴到这里（不是 QQ 密码）"),
        "en": ("Sign in at https://mail.qq.com", "Settings → Account → the POP3/IMAP/SMTP… services section",
               "Turn on the IMAP/SMTP service and confirm by text message", "Paste the 16-character authorisation code here"),
    }, hint=_AUTH_CODE_HINT),
    Provider("netease163", "网易 163 邮箱", "imap.163.com", 993, "smtp.163.com", 465, "ssl", "auth_code",
             _netease_steps("https://mail.163.com"), imap_id=True, hint=_AUTH_CODE_HINT),
    Provider("netease126", "网易 126 邮箱", "imap.126.com", 993, "smtp.126.com", 465, "ssl", "auth_code",
             _netease_steps("https://mail.126.com"), imap_id=True, hint=_AUTH_CODE_HINT),
    Provider("yeah", "网易 yeah.net 邮箱", "imap.yeah.net", 993, "smtp.yeah.net", 465, "ssl", "auth_code",
             _netease_steps("https://mail.yeah.net"), imap_id=True, hint=_AUTH_CODE_HINT),
    Provider("netease_qiye", "网易企业邮箱", "imap.qiye.163.com", 993, "smtp.qiye.163.com", 465, "ssl", "password", {
        "zh-hant": ("用郵箱密碼；管理員開了「客戶端專用密碼」的話，到網頁郵箱的設定裡產生一個再貼到這裡",),
        "zh": ("用邮箱密码；管理员开了“客户端专用密码”的话，到网页邮箱的设置里生成一个再贴到这里",),
        "en": ("Use the mailbox password; if your administrator requires client passwords, make one in the web mail settings",),
    }, imap_id=True),
    Provider("exmail", "腾讯企业邮", "imap.exmail.qq.com", 993, "smtp.exmail.qq.com", 465, "ssl", "password", {
        "zh-hant": ("用郵箱密碼", "開了微信安全登入的話：網頁版 https://exmail.qq.com → 設定 → 帳戶 → 產生「客戶端專用密碼」，貼到這裡",
                    "管理員關了 IMAP/SMTP 的話，請管理員在管理後台打開"),
        "zh": ("用邮箱密码", "开了微信安全登录的话：网页版 https://exmail.qq.com → 设置 → 账户 → 生成“客户端专用密码”，贴到这里",
               "管理员关了 IMAP/SMTP 的话，请管理员在管理后台打开"),
        "en": ("Use the mailbox password", "With WeChat secure login on: https://exmail.qq.com → Settings → Account → "
               "make a client password and paste it here", "If IMAP/SMTP is off, ask your administrator to turn it on"),
    }),
    Provider("aliyun_qiye", "阿里企业邮箱", "imap.qiye.aliyun.com", 993, "smtp.qiye.aliyun.com", 465, "ssl", "password", {
        "zh-hant": ("用郵箱密碼", "管理員要允許第三方客戶端登入；要求「三方客戶端安全密碼」的話，在網頁版設定裡產生一個貼到這裡"),
        "zh": ("用邮箱密码", "管理员要允许第三方客户端登录；要求“三方客户端安全密码”的话，在网页版设置里生成一个贴到这里"),
        "en": ("Use the mailbox password", "Your administrator must allow third-party clients; if a client security "
               "password is required, make one in the web mail settings and paste it here"),
    }),
    Provider("aliyun", "阿里邮箱", "imap.aliyun.com", 993, "smtp.aliyun.com", 465, "ssl", "password", {
        "zh-hant": ("網頁版 https://mail.aliyun.com → 設定 → 開啟 IMAP/SMTP，再用郵箱密碼",),
        "zh": ("网页版 https://mail.aliyun.com → 设置 → 开启 IMAP/SMTP，再用邮箱密码",),
        "en": ("At https://mail.aliyun.com → Settings, turn on IMAP/SMTP, then use the mailbox password",),
    }),
    Provider("sina", "新浪邮箱", "imap.sina.com", 993, "smtp.sina.com", 465, "ssl", "auth_code",
             _netease_steps("https://mail.sina.com.cn"), hint=_AUTH_CODE_HINT),
    Provider("sohu", "搜狐邮箱", "imap.sohu.com", 993, "smtp.sohu.com", 465, "ssl", "auth_code",
             _netease_steps("https://mail.sohu.com"), hint=_AUTH_CODE_HINT),
    Provider("mail139", "139 邮箱", "imap.139.com", 993, "smtp.139.com", 465, "ssl", "auth_code",
             _netease_steps("https://mail.10086.cn"), hint=_AUTH_CODE_HINT),
    Provider("icloud", "iCloud 邮件", "imap.mail.me.com", 993, "smtp.mail.me.com", 587, "starttls", "app_password", {
        "zh-hant": ("打開 https://account.apple.com → 登入與安全性 → App 專用密碼", "產生一個，名稱填 Dealora",
                    "把那串密碼貼到這裡"),
        "zh": ("打开 https://account.apple.com → 登录与安全 → App 专用密码", "生成一个，名称填 Dealora", "把那串密码贴到这里"),
        "en": ("Open https://account.apple.com → Sign-In and Security → App-Specific Passwords",
               "Generate one named Dealora", "Paste it here"),
    }),
    Provider("yahoo", "Yahoo Mail", "imap.mail.yahoo.com", 993, "smtp.mail.yahoo.com", 465, "ssl", "app_password", {
        "zh-hant": ("打開 https://login.yahoo.com/account/security", "「產生應用程式密碼」，名稱填 Dealora", "把那串密碼貼到這裡"),
        "zh": ("打开 https://login.yahoo.com/account/security", "“生成应用密码”，名称填 Dealora", "把那串密码贴到这里"),
        "en": ("Open https://login.yahoo.com/account/security", "Generate an app password named Dealora", "Paste it here"),
    }),
    Provider("zoho", "Zoho Mail", "imap.zoho.com", 993, "smtp.zoho.com", 465, "ssl", "password", {
        "zh-hant": ("用郵箱密碼；開了兩步驟驗證的話，到 https://accounts.zoho.com → 安全 → 應用程式專用密碼 產生一個",
                    "新開的免費帳戶沒有 IMAP，接不上"),
        "zh": ("用邮箱密码；开了两步验证的话，到 https://accounts.zoho.com → 安全 → 应用专用密码 生成一个",
               "新开的免费账号没有 IMAP，接不上"),
        "en": ("Use the mailbox password; with two-factor sign-in on, make an app-specific password at "
               "https://accounts.zoho.com → Security", "New free accounts have no IMAP and cannot be used"),
    }),
    Provider("microsoft", "Outlook / Hotmail", supported=False, why_not=_MICROSOFT_WHY),
    Provider("microsoft365", "Microsoft 365", supported=False, why_not=_MICROSOFT_WHY),
)}

# A custom domain on an unknown host: the servers are guessed, then asked.
CUSTOM_STEPS = {
    "zh-hant": ("用郵箱密碼；你的郵件服務商要求「應用程式密碼」或「客戶端專用密碼」的話，用那個",),
    "zh": ("用邮箱密码；你的邮件服务商要求“应用专用密码”或“客户端专用密码”的话，用那个",),
    "en": ("Use the mailbox password, or the app password your mail host asks mail programs to use",),
}

DOMAINS: dict[str, str] = {
    "gmail.com": "gmail", "googlemail.com": "gmail",
    "qq.com": "qq", "foxmail.com": "qq", "vip.qq.com": "qq",
    "163.com": "netease163", "vip.163.com": "netease163", "126.com": "netease126", "vip.126.com": "netease126",
    "yeah.net": "yeah",
    "aliyun.com": "aliyun",
    "sina.com": "sina", "sina.cn": "sina", "vip.sina.com": "sina",
    "sohu.com": "sohu", "139.com": "mail139",
    "icloud.com": "icloud", "me.com": "icloud", "mac.com": "icloud",
    "yahoo.com": "yahoo", "yahoo.com.hk": "yahoo", "yahoo.com.tw": "yahoo", "yahoo.co.uk": "yahoo",
    "yahoo.co.jp": "yahoo", "ymail.com": "yahoo", "rocketmail.com": "yahoo",
    "zoho.com": "zoho", "zohomail.com": "zoho",
    "outlook.com": "microsoft", "hotmail.com": "microsoft", "live.com": "microsoft", "msn.com": "microsoft",
    "passport.com": "microsoft",
}
# Country variants: outlook.com.hk, hotmail.co.uk, live.cn, outlook.jp...
_MICROSOFT_DOMAIN = re.compile(r"^(outlook|hotmail|live)\.[a-z.]{2,8}$")

# A company's own domain: its MX records say who runs its mail.
MX_PATTERNS: tuple[tuple[str, str], ...] = (
    ("aspmx.l.google.com", "google_workspace"), ("googlemail.com", "google_workspace"), ("google.com", "google_workspace"),
    ("mail.protection.outlook.com", "microsoft365"), ("outlook.com", "microsoft365"),
    ("exmail.qq.com", "exmail"), ("mxbiz1.qq.com", "exmail"), ("mxbiz2.qq.com", "exmail"),
    ("qiye.aliyun.com", "aliyun_qiye"), ("mxhichina.com", "aliyun_qiye"),
    ("qiye.163.com", "netease_qiye"), ("qiye163mx", "netease_qiye"),
    ("zoho.com", "zoho"), ("zoho.eu", "zoho"), ("zoho.com.cn", "zoho"),
    ("icloud.com", "icloud"), ("yahoodns.net", "yahoo"),
)

# Free mailboxes: a reply from one of these domains says nothing about which company wrote.
FREE_DOMAINS = frozenset(DOMAINS) | frozenset({
    "hotmail.co.uk", "outlook.com.hk", "live.cn", "live.hk", "hotmail.com.hk", "gmx.com", "gmx.net", "proton.me",
    "protonmail.com", "mail.com", "yandex.com", "aol.com", "naver.com", "daum.net", "263.net", "21cn.com", "tom.com",
})


@dataclass(frozen=True)
class Guess:
    """What the wizard knows about an address before asking for its password."""
    address: str
    domain: str
    provider: Provider | None             # None: a custom domain on a host we do not know
    mx: tuple[str, ...] = ()
    imap_host: str = ""
    smtp_host: str = ""

    @property
    def known(self) -> bool:
        return self.provider is not None


def split_address(address: str) -> tuple[str, str]:
    address = (address or "").strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", address):
        raise ValueError(address)
    local, domain = address.rsplit("@", 1)
    return local, domain.lower()


def by_domain(domain: str) -> Provider | None:
    domain = domain.lower()
    if domain in DOMAINS:
        return PROVIDERS[DOMAINS[domain]]
    if _MICROSOFT_DOMAIN.match(domain):
        return PROVIDERS["microsoft"]
    return None


def by_mx(hosts: tuple[str, ...] | list[str]) -> Provider | None:
    for host in hosts:
        host = host.lower().rstrip(".")
        for pattern, key in MX_PATTERNS:
            if host == pattern or host.endswith("." + pattern) or pattern in host:
                return PROVIDERS[key]
    return None


def mx_hosts(domain: str, timeout: float = 5.0) -> tuple[str, ...]:
    """The domain's mail exchangers, best first. Uses dnspython when present, else dig or nslookup (on
    Windows, its own nslookup);
    returns () when none of them can answer (no DNS tools in a slim container, no network)."""
    try:
        import dns.resolver  # type: ignore
        answers = dns.resolver.resolve(domain, "MX", lifetime=timeout)
        ranked = sorted((r.preference, str(r.exchange).rstrip(".").lower()) for r in answers)
        return tuple(host for _, host in ranked if host)          # "." is a domain saying it takes no mail
    except ImportError:
        pass
    except Exception:
        return ()
    for command in (["dig", "+short", "MX", domain], ["nslookup", "-type=mx", domain]):
        if not shutil.which(command[0]):
            continue
        try:
            out = subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=timeout).stdout
        except (OSError, subprocess.SubprocessError):
            continue
        ranked = []
        for line in out.splitlines():
            # dig: "10 mx.example.com."; nslookup on macOS and Linux: "mail exchanger = 10 mx.example.com.";
            # on Windows: "MX preference = 10, mail exchanger = mx.example.com".
            match = (re.search(r"(?:^|mail exchanger = )(\d+)\s+(\S+?)\.?\s*$", line.strip())
                     or re.search(r"MX preference = (\d+), mail exchanger = (\S+?)\.?\s*$", line.strip()))
            if match and match.group(2).strip("."):   # "." is a domain saying it takes no mail
                ranked.append((int(match.group(1)), match.group(2).lower()))
        if ranked:
            return tuple(host for _, host in sorted(ranked))
    return ()


def _reachable(host: str, port: int, timeout: float) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def guess_servers(domain: str, reachable: Callable[[str, int, float], bool] = _reachable,
                  timeout: float = 3.0) -> tuple[str, str]:
    """For a domain on an unknown host: the first of the usual server names that answers."""
    imap = next((h for h in (f"imap.{domain}", f"mail.{domain}") if reachable(h, 993, timeout)), "")
    smtp = next((h for h in (f"smtp.{domain}", f"mail.{domain}") if reachable(h, 465, timeout) or reachable(h, 587, timeout)), "")
    return imap, smtp


def identify(address: str, lookup_mx: Callable[[str], tuple[str, ...]] = mx_hosts,
             guess: Callable[[str], tuple[str, str]] = guess_servers) -> Guess:
    """Who runs the mail for this address: by its domain, else by the domain's MX records, else a
    guess at the usual server names (empty when nothing answers; the wizard then asks)."""
    _, domain = split_address(address)
    provider = by_domain(domain)
    if provider:
        return Guess(address, domain, provider, (), provider.imap_host, provider.smtp_host)
    mx = lookup_mx(domain)
    provider = by_mx(mx)
    if provider:
        return Guess(address, domain, provider, tuple(mx), provider.imap_host, provider.smtp_host)
    imap, smtp = guess(domain)
    return Guess(address, domain, None, tuple(mx), imap, smtp)


def smtp_security_for(port: int) -> str:
    return "ssl" if int(port) == 465 else "starttls"
