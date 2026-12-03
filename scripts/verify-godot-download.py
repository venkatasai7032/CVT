#!/usr/bin/env python3
"""Verify official Godot 4.4.1 Linux editor/template archives before use."""
from __future__ import annotations

import argparse
import hashlib
import hmac
from pathlib import Path
import sys

# Godot's release metadata at immutable commit 44b5181900f33ce00cce68c04e509f730f32c3b9:
# https://github.com/godotengine/godot-builds/blob/44b5181900f33ce00cce68c04e509f730f32c3b9/releases/godot-4.4.1-stable.json
# The official metadata lists SHA-512 checksums. Files are not included here.
CHECKSUMS = {
    "editor": "ef4e76880a514257175544952c61191106fdef3095b909bafed9fcbeb230c3e5533920a0f3012882dd4bbde83028a67549825794e2d2c3cf76eba7918b71370e",
    "templates": "8f461c7d6e91a0fbabfc95b1e4ca70ff1732c6f2920956a16b086ec2a85b5f7e238baf4dbce60dcc5630fae3bcb9a1fa2ae2027b92cb495c02d082705715e441",
}


def matches(kind: str, path: Path) -> bool:
    digest = hashlib.sha512()
    with path.open("rb") as archive:
        for chunk in iter(lambda: archive.read(1024 * 1024), b""):
            digest.update(chunk)
    return hmac.compare_digest(digest.hexdigest(), CHECKSUMS[kind])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=sorted(CHECKSUMS))
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    try:
        valid = matches(args.kind, args.archive)
    except OSError as error:
        print(f"Could not read Godot archive: {error}", file=sys.stderr)
        return 1
    if not valid:
        print("Godot archive checksum mismatch; do not extract or execute it.", file=sys.stderr)
        return 1
    print(f"Godot 4.4.1 {args.kind} archive SHA-512 verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
