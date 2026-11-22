"""CLI: `python -m sfsandbox build-images | run | reap`."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

from sfsandbox.judge import Judge
from sfsandbox.languages import load_languages
from sfsandbox.runner import make_runner

IMAGES_DIR = Path(__file__).with_name("images")


def build_images(prefix: str, only: list[str] | None) -> int:
    for key, lang in load_languages().items():
        if only and key not in only:
            continue
        tag = lang.image(prefix)
        print(f"==> building {tag} from {lang.base_image}", flush=True)
        rc = subprocess.call(
            ["docker", "build", "-q", "--build-arg", f"BASE={lang.base_image}", "-t", tag, str(IMAGES_DIR)]
        )
        if rc != 0:
            return rc
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="sfsandbox")
    ap.add_argument("--prefix", default="sandboxforge/runner")
    ap.add_argument("--runner", default="docker", choices=["docker", "gvisor"])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build-images")
    b.add_argument("languages", nargs="*")
    r = sub.add_parser("run", help="run a source file with stdin from this process")
    r.add_argument("--lang", required=True)
    r.add_argument("--time", type=float, default=2.0)
    r.add_argument("--mem", type=int, default=256)
    r.add_argument("file")
    sub.add_parser("reap")
    args = ap.parse_args(argv)

    if args.cmd == "build-images":
        return build_images(args.prefix, args.languages)
    runner = make_runner(args.runner)
    if args.cmd == "reap":
        print(runner.reap_orphans(older_than_s=0, all_owners=True))  # type: ignore[call-arg]
        return 0
    judge = Judge(runner, image_prefix=args.prefix)
    stdin = b"" if sys.stdin.isatty() else sys.stdin.buffer.read()
    res = judge.run_playground(
        language=args.lang,
        source=Path(args.file).read_text(encoding="utf-8"),
        stdin=stdin,
        time_limit_s=args.time,
        memory_mb=args.mem,
    )
    print(json.dumps({**asdict(res), "verdict": res.verdict.value}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
