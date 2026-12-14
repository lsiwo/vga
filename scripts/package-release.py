"""Собирает ZIP из конкретного коммита Git и проверенного кадра симуляции."""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--ref", default="HEAD")
    cli.add_argument("--example", required=True, type=Path)
    cli.add_argument("--out", required=True, type=Path)
    args = cli.parse_args()
    sha = git("rev-parse", "--verify", args.ref + "^{commit}").decode().strip()
    files = git("ls-tree", "-rz", sha).split(b"\0")
    with ZipFile(args.out, "w") as archive:
        def write(name: str, data: bytes, mode: int = 0o644) -> None:
            entry = ZipInfo("VGA-Capture-Studio/" + name)
            entry.create_system = 3
            entry.external_attr = (0o100000 | mode) << 16
            archive.writestr(entry, data, compress_type=ZIP_DEFLATED)
        for item in files:
            if not item:
                continue
            meta, name = item.split(b"\t", 1)
            permissions, kind, oid = meta.decode().split()
            name = name.decode("utf-8")
            if kind != "blob" or name.startswith(".github/"):
                continue
            if permissions not in ("100644", "100755"):
                raise ValueError(f"Неподдерживаемый тип файла: {name}")
            write(name, git("cat-file", "blob", oid), int(permissions, 8) & 0o777)
        write("examples/simulated-uart-frame.png", args.example.read_bytes())
        write("SOURCE-COMMIT.txt", (sha + "\n").encode("ascii"))
    with ZipFile(args.out) as archive:
        if archive.testzip() is not None:
            raise ValueError("ZIP не прошёл проверку.")
    print(args.out)


if __name__ == "__main__":
    main()
