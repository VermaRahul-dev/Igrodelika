"""
base64_codec.py — base64 <-> text (CLI or interactive).

Two modes:

  1) CLI:
        python -m cli.base64_codec encode --src ui/README.md --dst ui/README.md.b64
        python -m cli.base64_codec decode --src ui/README.md.b64 --dst ui/README.md
        python -m cli.base64_codec encode --src ui/README.md --stdout
        python -m cli.base64_codec decode --src ui/README.md.b64 --stdout

  2) Interactive (no args):
        python -m tools.base64_codec

Defaults:
    mode        = encode
    src         = None            (interactive asks; CLI requires --src)
    dst         = src + ".b64"    (encode) / src without ".b64" or ".b64.decoded"
    overwrite   = False
    encoding    = utf-8
    header      = True            (only on encode)
    wrap        = 76              (line width for base64 output; 0 = no wrap)

Encoded output (with header, default):

    # === BASE64 METADATA ===
    # src:        ui/README.md
    # size:       12345 bytes
    # encoding:   utf-8
    # wrapped:    76
    # =======================

    <base64 body, wrapped>

Decoded output: raw bytes (or text if --text is given, then written as
text with `encoding`).

Notes:
    - Header is ignored on decode (lines starting with '#' skipped before
      the first non-comment line; a single blank line after the header
      is allowed).
    - Whitespace inside the body is stripped before b64decode.
    - Round-trip is byte-exact when header=False, and byte-exact when
      header=True because the header is regenerated and skipped on decode.
"""
from __future__ import annotations

import argparse
import base64
import sys
from pathlib import Path

# --------------------------------------------------------------------------- #
#  Defaults
# --------------------------------------------------------------------------- #

DEFAULT_MODE = "encode"                 # "encode" | "decode"
DEFAULT_EXT_ENCODE = ".b64"
DEFAULT_EXT_DECODE = ""                 # strip .b64 if present
DEFAULT_SUFFIX_DECODE = ".decoded"      # else add this
DEFAULT_ENCODING = "utf-8"
DEFAULT_WRAP = 76
DEFAULT_HEADER = True
DEFAULT_OVERWRITE = False

_HEADER_KEYS = ("src", "size", "encoding", "wrapped")


# --------------------------------------------------------------------------- #
#  Helpers
# --------------------------------------------------------------------------- #

def _ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    try:
        val = input(f"{prompt}{suffix}: ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return default
    return val or default


def _ask_bool(prompt: str, default: bool = True) -> bool:
    d = "Y/n" if default else "y/N"
    raw = _ask(f"{prompt} ({d})", "").lower()
    if not raw:
        return default
    return raw in ("y", "yes", "д", "да", "true", "1")


def _ask_int(prompt: str, default: int) -> int:
    raw = _ask(prompt, str(default))
    try:
        return int(raw)
    except ValueError:
        return default


def _resolve_dst(src: Path, dst: str | None, mode: str) -> Path:
    """Default dst: encode -> src + '.b64'; decode -> src without '.b64'
    or src + '.decoded'."""
    if dst:
        return Path(dst)
    if mode == "encode":
        return src.with_name(src.name + DEFAULT_EXT_ENCODE)
    if src.suffix == DEFAULT_EXT_ENCODE:
        return src.with_suffix(DEFAULT_EXT_DECODE)
    return src.with_name(src.name + DEFAULT_SUFFIX_DECODE)


def _wrap_body(body: str, width: int) -> str:
    if width <= 0:
        return body
    return "\n".join(body[i:i + width] for i in range(0, len(body), width))


def _build_header(src: Path, size: int, encoding: str, wrap: int) -> str:
    return (
        "# === BASE64 METADATA ===\n"
        f"# src:        {src.as_posix()}\n"
        f"# size:       {size} bytes\n"
        f"# encoding:   {encoding}\n"
        f"# wrapped:    {wrap}\n"
        "# =======================\n\n"
    )


def _strip_header(text: str) -> str:
    """Drop leading '#'-comment lines and one blank line after them."""
    lines = text.splitlines()
    i = 0
    while i < len(lines) and lines[i].lstrip().startswith("#"):
        i += 1
    if i < len(lines) and not lines[i].strip():
        i += 1
    return "\n".join(lines[i:])


def _read_src(src_arg: str) -> tuple[bytes, Path]:
    """Read from file or '-' for stdin. Returns (bytes, display_path)."""
    if src_arg == "-":
        return sys.stdin.buffer.read(), Path("<stdin>")
    p = Path(src_arg)
    if not p.is_file():
        raise FileNotFoundError(f"Source file not found: {p}")
    return p.read_bytes(), p


def _write_dst(dst_arg: str, data: bytes) -> None:
    if dst_arg == "-":
        sys.stdout.buffer.write(data)
        if not data.endswith(b"\n"):
            sys.stdout.buffer.write(b"\n")
        sys.stdout.flush()
        return
    p = Path(dst_arg)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)


# --------------------------------------------------------------------------- #
#  Commands
# --------------------------------------------------------------------------- #

def cmd_encode(src: str, dst: str | None, wrap: int, header: bool,
               encoding: str, overwrite: bool) -> int:
    try:
        raw, src_path = _read_src(src)
    except FileNotFoundError as e:
        print(f"[encode] {e}", file=sys.stderr)
        return 1

    body = base64.b64encode(raw).decode("ascii")
    wrapped = _wrap_body(body, wrap)

    if header:
        head = _build_header(src_path, len(raw), encoding, wrap)
    else:
        head = ""
    out = (head + wrapped + "\n").encode("ascii")

    out_path = _resolve_dst(src_path, dst, "encode")
    if out_path.exists() and not overwrite and dst != "-":
        print(f"[encode] refusing to overwrite: {out_path} (use --overwrite)",
              file=sys.stderr)
        return 1

    _write_dst(dst or str(out_path), out)
    if dst != "-":
        print(f"[encode] {src_path} -> {out_path} "
              f"({len(raw)} bytes -> {len(out)} bytes)")
    return 0


def cmd_decode(src: str, dst: str | None, header: bool,
               encoding: str, text_mode: bool, overwrite: bool) -> int:
    try:
        raw, src_path = _read_src(src)
    except FileNotFoundError as e:
        print(f"[decode] {e}", file=sys.stderr)
        return 1

    try:
        text = raw.decode("ascii")
    except UnicodeDecodeError as e:
        print(f"[decode] not ASCII text: {e}", file=sys.stderr)
        return 1

    if header:
        text = _strip_header(text)

    compact = "".join(text.split())
    try:
        decoded = base64.b64decode(compact, validate=True)
    except Exception as e:  # binascii.Error, ValueError
        print(f"[decode] invalid base64: {e}", file=sys.stderr)
        return 1

    out_path = _resolve_dst(src_path, dst, "decode")
    if out_path.exists() and not overwrite and dst != "-":
        print(f"[decode] refusing to overwrite: {out_path} (use --overwrite)",
              file=sys.stderr)
        return 1

    if text_mode and dst != "-":
        try:
            decoded.decode(encoding)
        except UnicodeDecodeError as e:
            print(f"[decode] cannot decode as {encoding}: {e}", file=sys.stderr)
            return 1

    _write_dst(dst or str(out_path), decoded)
    if dst != "-":
        print(f"[decode] {src_path} -> {out_path} "
              f"({len(raw)} bytes -> {len(decoded)} bytes)")
    return 0


# --------------------------------------------------------------------------- #
#  Interactive
# --------------------------------------------------------------------------- #

def interactive() -> int:
    print("=== base64 <-> text ===")
    print("  [1] encode  (text -> .b64)")
    print("  [2] decode  (.b64 -> text)")
    choice = _ask("Choose action (1/2)", "1")

    if choice == "1":
        src = _ask("Source file")
        if not src:
            print("Source is required", file=sys.stderr)
            return 1
        dst = _ask("Output file (Enter = src + '.b64', '-' = stdout)", "")
        wrap = _ask_int("Line width (0 = no wrap)", DEFAULT_WRAP)
        hdr = _ask_bool("Write metadata header?", DEFAULT_HEADER)
        ow = _ask_bool("Overwrite existing files?", DEFAULT_OVERWRITE)
        return cmd_encode(src, dst or None, wrap, hdr,
                          DEFAULT_ENCODING, ow)

    if choice == "2":
        src = _ask("Source .b64 file")
        if not src:
            print("Source is required", file=sys.stderr)
            return 1
        dst = _ask("Output file (Enter = auto, '-' = stdout)", "")
        hdr = _ask_bool("Skip metadata header?", True)
        txt = _ask_bool("Validate as text (encoding)?", False)
        ow = _ask_bool("Overwrite existing files?", DEFAULT_OVERWRITE)
        return cmd_decode(src, dst or None, hdr,
                          DEFAULT_ENCODING, txt, ow)

    print(f"Unknown choice: {choice!r}", file=sys.stderr)
    return 1


# --------------------------------------------------------------------------- #
#  CLI
# --------------------------------------------------------------------------- #

def _default_dst_encode(src: str) -> str | None:
    if src == "-":
        return "-"
    return None


def _default_dst_decode(src: str) -> str | None:
    if src == "-":
        return "-"
    return None


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="base64_codec",
        description="Encode/decode base64. Run without args for interactive mode.",
    )
    sub = p.add_subparsers(dest="cmd")

    # ---- encode ----
    e = sub.add_parser("encode", help="text -> base64")
    e.add_argument("--src", required=True, help="source file ('-' = stdin)")
    e.add_argument("--dst", default=None,
                   help="output file (default: src + '.b64', '-' = stdout)")
    e.add_argument("--wrap", type=int, default=DEFAULT_WRAP,
                   help=f"line width, 0 = no wrap (default: {DEFAULT_WRAP})")
    e.add_argument("--encoding", default=DEFAULT_ENCODING,
                   help="encoding label written into header")
    e.add_argument("--no-header", dest="header", action="store_false",
                   help="do not write metadata header")
    e.add_argument("--overwrite", action="store_true",
                   help="overwrite existing output file")
    e.set_defaults(header=DEFAULT_HEADER,
                   func=lambda a: cmd_encode(
                       a.src, a.dst, a.wrap, a.header, a.encoding, a.overwrite))

    # ---- decode ----
    d = sub.add_parser("decode", help="base64 -> text")
    d.add_argument("--src", required=True, help="source .b64 file ('-' = stdin)")
    d.add_argument("--dst", default=None,
                   help="output file (default: strip '.b64' or add '.decoded', '-' = stdout)")
    d.add_argument("--encoding", default=DEFAULT_ENCODING,
                   help="encoding used to validate --text output")
    d.add_argument("--no-header", dest="header", action="store_false",
                   help="do not strip metadata header")
    d.add_argument("--text", action="store_true",
                   help="validate decoded bytes as text in --encoding")
    d.add_argument("--overwrite", action="store_true",
                   help="overwrite existing output file")
    d.set_defaults(header=True,
                   func=lambda a: cmd_decode(
                       a.src, a.dst, a.header, a.encoding, a.text, a.overwrite))

    return p


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        return interactive()
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())