"""LabAPI • a process-scoped OpenAI-compatible bridge. Python 3.10+."""

from __future__ import annotations

import argparse
import base64
import contextlib
import ctypes
import getpass
import http.client
import http.server
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import warnings
from pathlib import Path
from urllib.parse import urlsplit

VERSION = "3.1.0"


def local_python():
    if os.name == "nt" and Path(sys.executable).with_name("python313._pth").is_file():
        return sys.executable
    return "python"


PRESETS = {
    "1": ("OpenAI", "https://api.openai.com/v1"),
    "2": ("DeepSeek", "https://api.deepseek.com"),
    "3": ("Gemini", "https://generativelanguage.googleapis.com/v1beta/openai"),
    "4": ("Claude", "https://api.anthropic.com/v1"),
    "5": ("自定义 OpenAI 兼容地址", None),
}
HOME = (
    Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "LabAPI"
    if os.name == "nt"
    else Path.home() / ".local" / "share" / "labapi"
)
VAULT = HOME / "profiles.bin"


class Problem(Exception):
    """A user-facing message that contains no secrets."""


def hidden(label):
    if not sys.stdin.isatty():
        raise Problem("请在交互终端中输入凭证。不要把 Key 作为参数或通过管道传入。")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            return getpass.getpass(label)
        except getpass.GetPassWarning:
            raise Problem("这里无法隐藏输入。请换用系统终端。") from None


def dpapi(data, decrypt):
    """Use the current Windows user's DPAPI context, never machine scope."""
    from ctypes import wintypes as w

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", w.DWORD), ("pbData", ctypes.c_void_p)]

    crypt = ctypes.WinDLL("crypt32.dll", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32.dll", use_last_error=True)
    call = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    ptr = ctypes.POINTER(Blob)
    call.argtypes = [ptr, ctypes.c_void_p, ptr, ctypes.c_void_p, ctypes.c_void_p, w.DWORD, ptr]
    call.restype = w.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    buf = ctypes.create_string_buffer(data)
    src = Blob(len(data), ctypes.addressof(buf))
    out = Blob()
    try:
        if not call(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(out)):
            raise Problem("Windows 无法处理凭证。请确认使用创建凭证时的电脑和个人账户。")
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.memset(ctypes.addressof(buf), 0, len(data))
        if out.pbData:
            ctypes.memset(out.pbData, 0, out.cbData)
            kernel.LocalFree(out.pbData)


def pass_cipher(salt, first):
    try:
        from cryptography.fernet import Fernet
        from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
    except ImportError:
        raise Problem("缺少加密组件。请检查 runtime 文件夹是否完整解压。") from None
    password = hidden("创建本机密钥库口令（至少 12 位）> " if first else "本机密钥库口令 > ")
    if first:
        if len(password) < 12 or password != hidden("确认口令 > "):
            raise Problem("口令过短或两次输入不同，未保存。")
    kdf = Argon2id(salt=salt, length=32, iterations=3, lanes=4, memory_cost=65536)
    return Fernet(base64.urlsafe_b64encode(kdf.derive(password.encode())))


def valid_name(name):
    if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,47}", name):
        raise Problem("别名用小写字母开头，限 48 位，可含小写字母、数字、下划线和连字符。")
    return name


def valid_base(url):
    # Only accept an HTTPS origin plus simple API path segments. No credentials or query.
    if not isinstance(url, str) or not re.fullmatch(
        r"https://[A-Za-z0-9.-]+(?::[0-9]{1,5})?(?:/[A-Za-z0-9._~-]+)*/?", url
    ):
        raise Problem("请填写 HTTPS Base URL，不能含账号、查询参数、空格或片段。")
    u = urlsplit(url)
    try:
        if u.port == 0:
            raise ValueError
    except ValueError:
        raise Problem("端口号无效。") from None
    if (
        not u.hostname
        or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", s) for s in u.hostname.split("."))
        or any(s in (".", "..") for s in u.path.split("/"))
        or u.path.rstrip("/").endswith(("/chat/completions", "/embeddings", "/responses"))
    ):
        raise Problem("请填写正确的 API 根地址，去掉末尾的具体接口路径。")
    return url.rstrip("/")


def valid_profile(info):
    if not isinstance(info, dict) or set(info) != {"url", "model", "key"}:
        raise Problem("配置格式错误。")
    valid_base(info["url"])
    if not re.fullmatch(r"[!-~]{1,300}", info["model"]):
        raise Problem("请填写平台提供的模型 ID，不能含空格或控制符。")
    if not re.fullmatch(r"[!-~]{1,4096}", info["key"]):
        raise Problem("Key 为空或含非预期字符。请重新输入。")
    return info


class Vault:
    """Encrypt the entire mapping so that endpoints and secrets remain paired."""

    def __init__(self, path, create=False):
        self.path = Path(path)
        self.original = self.path.read_bytes() if self.path.exists() else None
        first = self.original is None
        if first and not create:
            raise Problem("还没有配置。请先运行 labapi add ds。")
        self.entries = {}
        if first:
            self.prefix = b"LAB1D" if os.name == "nt" else b"LAB1P" + secrets.token_bytes(16)
        elif self.original.startswith(b"LAB1P") and len(self.original) > 21:
            self.prefix = self.original[:21]
        elif self.original.startswith(b"LAB1D") and os.name == "nt":
            self.prefix = b"LAB1D"
        else:
            raise Problem("无法识别密钥库或账户不匹配。未修改原文件。")
        self.cipher = pass_cipher(self.prefix[5:], first) if self.prefix.startswith(b"LAB1P") else None
        if first:
            return
        try:
            payload = self.original[len(self.prefix) :]
            raw = self.cipher.decrypt(payload) if self.cipher else dpapi(payload, True)
            obj = json.loads(raw)
            self.entries = {valid_name(k): valid_profile(v) for k, v in obj.items()}
        except Exception:
            raise Problem("无法解锁密钥库。请检查账户、口令及文件完整性。") from None

    def save(self):
        raw = json.dumps(self.entries, separators=(",", ":")).encode()
        data = self.prefix + (self.cipher.encrypt(raw) if self.cipher else dpapi(raw, False))
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(dir=self.path.parent, prefix=".saving-")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            existing = self.path.read_bytes() if self.path.exists() else None
            if existing != self.original:
                raise Problem("另一窗口已修改密钥库。请重试。")
            os.replace(name, self.path)
            self.original = data
        finally:
            Path(name).unlink(missing_ok=True)



def provider_connection(u):
    # Only use an existing local HTTP proxy for OpenAI. CONNECT retains
    # end-to-end TLS verification against the provider hostname.
    if os.name == "nt" and u.hostname == "api.openai.com" and u.port in (None, 443):
        from urllib.request import getproxies, proxy_bypass

        proxy = urlsplit(getproxies().get("https", ""))
        if (proxy.scheme == "http" and proxy.hostname in {"127.0.0.1", "::1", "localhost"}
                and proxy.port and not proxy.username and not proxy.password
                and not proxy_bypass(u.hostname)):
            conn = http.client.HTTPSConnection(proxy.hostname, proxy.port, timeout=300)
            conn.set_tunnel(u.hostname, 443)
            return conn
    return http.client.HTTPSConnection(u.hostname, u.port, timeout=300)
