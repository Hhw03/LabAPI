"""Small windowed entry point. Startup log contains only fixed steps and exception classes."""

import os
import sys

for var in (
    "QT_QPA_PLATFORM",
    "QT_QPA_PLATFORM_PLUGIN_PATH",
    "QT_PLUGIN_PATH",
    "QT_QPA_PLATFORMTHEME",
    "QT_STYLE_OVERRIDE",
    "QT_DEBUG_PLUGINS",
    "QT_LOGGING_RULES",
    "QT_QPA_GENERIC_PLUGINS",
    "QT_QPA_FONTDIR",
    "SSLKEYLOGFILE",
):
    os.environ.pop(var, None)

from pathlib import Path
import time

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root))
start_time = time.monotonic()
log = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "LabAPI3" / "startup.log"


def mark(step, exc=None):
    try:
        log.parent.mkdir(mode=0o700, exist_ok=True, parents=True)
        with log.open("w" if step == "start" else "a", encoding="utf-8") as f:
            info = ""
            if exc is not None:
                info = " " + type(exc).__name__
                if isinstance(exc, ImportError) and exc.name:
                    info += " " + str(exc.name).split(".")[0][:50]
                if getattr(exc, "winerror", None) is not None:
                    info += " winerror=" + str(exc.winerror)
                tb = exc.__traceback__
                while tb:
                    info += " " + Path(tb.tb_frame.f_code.co_filename).name + "#" + str(tb.tb_lineno)
                    tb = tb.tb_next
            print(
                time.strftime("%Y-%m-%d %H:%M:%S"),
                f"+{time.monotonic() - start_time:.2f}s",
                step,
                info,
                file=f,
            )
    except OSError:
        pass


def launch():
    mark("start")
    try:
        mark("load-interface")
        import desktop

        return desktop.main(mark)
    except Exception as exc:
        mark("failed", exc)
        import ctypes

        code = type(exc).__name__
        if isinstance(exc, ImportError) and exc.name:
            code += "  /  " + str(exc.name).split(".")[0][:50]
        ctypes.windll.user32.MessageBoxW(
            None,
            "LabAPI 3 启动失败（"
            + code
            + "）。\n请确认已经全部解压到本地，app 与 runtime 文件夹完整。\n\n启动记录位置\n"
            + str(log),
            "LabAPI  |  启动提示",
            0x10010,
        )
        return 8


if __name__ == "__main__":
    sys.exit(launch())
