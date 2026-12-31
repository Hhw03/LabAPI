"""Register the local stdio entrypoint; only migrate recognized portable installs."""

import json
import os
import secrets
from pathlib import Path
import labapi


def codex_config_path():
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "config.toml"



def codex_table(interpreter, script, mode="mcp"):
    return (
        "[mcp_servers.labapi]\ncommand = "
        + json.dumps(interpreter, ensure_ascii=False)
        + "\nargs = "
        + json.dumps(["-I", script, mode], ensure_ascii=False)
        + "\nstartup_timeout_sec = 30\n"
    )


def replace_portable_path(old, current, new, confirm_move):
    """Only migrate the exact generated two-path stanza and ask first. No executables are run here."""
    from pathlib import PureWindowsPath

    if (
        not confirm_move
        or not isinstance(current, dict)
        or set(current) != {"command", "args", "startup_timeout_sec"}
    ):
        return
    cmd, args = current["command"], current["args"]
    if (
        not isinstance(cmd, str)
        or not isinstance(args, list)
        or len(args) != 3
        or args[0] != "-I"
        or args[2] not in ("mcp","mcp-chat")
        or not isinstance(args[1], str)
        or current["startup_timeout_sec"] != 30
    ):
        return
    exe = PureWindowsPath(cmd)
    base = exe.parent.parent
    if (
        not exe.is_absolute()
        or exe not in (base / "runtime" / "python.exe",base / "runtime" / "pythonw.exe")
        or PureWindowsPath(args[1]) != base / "app" / "agent.py"
    ):
        return
    exact = codex_table(cmd, args[1], args[2]).encode("utf-8")
    for token, output in (
        (exact, new.encode("utf-8")),
        (exact.replace(b"\n", b"\r\n"), new.replace("\n", "\r\n").encode("utf-8")),
    ):
        if old.count(token) != 1:
            continue
        if not confirm_move(str(base)):
            raise labapi.Problem("已取消更新，原配置已保留。")
        return old.replace(token, output, 1)


def snippets(chat=False):
    import sys

    py = str(Path(sys.executable).absolute())
    path = str(Path(__file__).with_name("agent.py").absolute())
    quote = lambda arg: "'" + arg.replace("'", "''") + "'"
    return {
        "Codex  /  PowerShell": "codex mcp add labapi -- "
        + quote(py)
        + " -I "
        + quote(path)
        + " mcp\ncodex mcp list",
        "DeepSeek Harness  /  YAML": "- id: mcp-labapi\n  name: '@deepseek-ai/dsh-mcp-client'\n  config:\n    serverName: labapi\n    transport: stdio\n    command: "
        + quote(py)
        + "\n    args: ['-I', "
        + quote(path)
        + ", 'mcp']",
        "其他客户端  /  JSON": json.dumps(
            dict(mcpServers=dict(labapi=dict(command=py, args=["-I", path, "mcp"]))),
            ensure_ascii=False,
            indent=2,
        ),
        "命令行  /  PowerShell": "& " + quote(py) + " -I " + quote(path) + " catalog",
        "Codex  /  config.toml": codex_table(py, path, "mcp-chat" if chat else "mcp"),
    }


def register_codex(target, confirm_move=None, chat=False):
    """Add a new table or migrate a recognized portable version with explicit confirmation."""
    import tempfile

    try:
        import tomllib
    except ImportError:
        import tomli as tomllib
    target = Path(target)
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if target.is_symlink():
        raise labapi.Problem("配置文件是链接，请用复制配置的方式手动合并。")
    old = target.read_bytes() if target.exists() else b""
    before = tomllib.loads(old.decode("utf-8-sig"))
    new = snippets(chat)["Codex  /  config.toml"]
    definition = tomllib.loads(new)["mcp_servers"]["labapi"]
    current = before.get("mcp_servers", {}).get("labapi")
    if current is not None:
        if (
            current.get("command") == definition["command"]
            and current.get("args") == definition["args"]
            and current.get("enabled", True)
        ):
            return "已注册相同配置，无需重复添加。"
        result = replace_portable_path(old, current, new, confirm_move)
        if not result:
            raise labapi.Problem(
                "已存在自定义 labapi 配置，原文件未改动。请使用“复制配置”，仅替换 config.toml 中对应的小节。"
            )
    else:
        result = old + (b"\n\n" if old else b"") + new.encode()
    after = tomllib.loads(result.decode("utf-8-sig"))
    expected = dict(before, mcp_servers={**before.get("mcp_servers", {}), "labapi": definition})
    if after != expected:
        raise labapi.Problem("未能验证新配置，已取消。")
    backup = None
    if old:
        backup = target.with_name("config.toml.before-labapi-" + secrets.token_hex(4) + ".bak")
        with os.fdopen(os.open(backup, os.O_WRONLY | os.O_EXCL | os.O_CREAT, 0o600), "wb") as f:
            f.write(old)
    fd, tmp = tempfile.mkstemp(dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(result)
            f.flush()
            os.fsync(f.fileno())
        if (target.read_bytes() if target.exists() else b"") != old:
            raise labapi.Problem("配置已被其他程序修改。请重试。")
        os.replace(tmp, target)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return (
        "已更新 labapi 配置，请重新打开 Codex 会话。"
        if current is not None
        else "已添加 labapi，请重新打开 Codex 会话。"
    ) + ("\n原配置备份在 " + str(backup) if backup else "")
