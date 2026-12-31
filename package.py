"""Build from an explicit source list and a verified portable runtime."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
FILES = [
    "LabAPI.exe", "LabAPI.ico", "Launcher.cs", "README.md", "使用说明.txt",
    "LICENSE", "NOTICE.txt", "app/LOBEHUB-LICENSE.txt", "app/requirements.txt",
    "docs/overview.gif", "docs/history.png", "docs/settings.png", "docs/experiments.md", "docs/build.md",
    "packaging/packages.tsv", "packaging/runtime-sha256.json",
]
FILES += ["app/" + n + ".py" for n in
          "agent balance brand confirm core desktop dialogs integration labapi remote runner start style worker".split()]


def build(runtime):
    hashes = json.loads((ROOT / "packaging/runtime-sha256.json").read_text(encoding="utf-8"))
    target = ROOT / "dist/LabAPI-3.1.0-Windows-x64.zip"
    target.parent.mkdir(exist_ok=True)
    temp = target.with_suffix(".part")
    with ZipFile(temp, "w", ZIP_DEFLATED, compresslevel=6) as archive:
        for name in FILES:
            source = ROOT / name
            if source.is_symlink() or not source.resolve().is_relative_to(ROOT):
                raise ValueError(name)
            archive.write(source, "LabAPI3/" + name)
        for name, expected in hashes.items():
            if name.startswith("/") or "\\" in name or ":" in name or ".." in PurePosixPath(name).parts:
                raise ValueError(name)
            source = runtime / name
            if name == "notices/NOTICE.txt":
                source = ROOT / "packaging/runtime-notice.txt"
            data = source.read_bytes()
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError("Unexpected runtime file: " + name)
            archive.writestr("LabAPI3/runtime/" + name, data)
    with ZipFile(temp) as archive:
        if archive.testzip() or len(archive.namelist()) != len(FILES) + len(hashes):
            raise ValueError("Archive integrity check failed")
    temp.replace(target)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    target.with_suffix(".zip.sha256").write_text(digest + "  " + target.name + "\n", encoding="ascii")
    print(target.name, target.stat().st_size, digest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--runtime", type=Path, default=ROOT / "runtime",
                        help="runtime folder extracted from the Windows release")
    build(parser.parse_args().runtime.resolve())
