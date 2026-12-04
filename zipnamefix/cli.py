"""命令行入口：list / guess / repack。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .encoding import (
    CANDIDATE_ENCODINGS,
    decode_name,
    rank_encodings,
)
from .repack import build_plan, execute_repack
from .safety import SafetyError, default_output_path
from .zipread import open_entries


def _hex_preview(raw: bytes, limit: int = 32) -> str:
    shown = raw[:limit]
    hx = " ".join(f"{b:02x}" for b in shown)
    if len(raw) > limit:
        hx += " …"
    return hx


def cmd_list(args: argparse.Namespace) -> int:
    path = Path(args.zip)
    zf, entries = open_entries(path)
    try:
        print(f"文件: {path}")
        print(f"条目数: {len(entries)}")
        for e in entries:
            flag = "是" if e.utf8_flag else "否"
            enc_mark = "加密" if e.encrypted else "未加密"
            print(f"\n[{e.index}] zipfile名={e.filename_zipfile!r}")
            print(f"  UTF-8标志: {flag}  压缩: {e.compress_type}  {enc_mark}  大小: {e.file_size}")
            print(f"  原始字节: {_hex_preview(e.filename_raw)} ({len(e.filename_raw)} bytes)")
            if e.utf8_flag:
                text, _, _ = decode_name(e.filename_raw, "utf-8")
                print(f"  UTF-8 解码: {text!r}")
            else:
                print("  候选解码预览:")
                for enc in CANDIDATE_ENCODINGS:
                    text, err, repl = decode_name(e.filename_raw, enc)
                    mark = "OK" if err == 0 and repl == 0 else f"err={err},repl={repl}"
                    print(f"    {enc:10s} {text!r}  ({mark})")
        return 0
    finally:
        zf.close()


def cmd_guess(args: argparse.Namespace) -> int:
    path = Path(args.zip)
    zf, entries = open_entries(path)
    try:
        print(f"文件: {path}")
        # guess 也提示加密，但不整包拒绝（只读分析）；repack 才会拒绝
        for e in entries:
            if e.encrypted:
                print(f"[{e.index}] {e.filename_zipfile!r}  — 加密条目，跳过猜测")
                continue
            if e.utf8_flag:
                text, _, _ = decode_name(e.filename_raw, "utf-8")
                print(f"[{e.index}] UTF-8标志已设 → 按 utf-8: {text!r}（不改用候选）")
                continue
            ranked = rank_encodings(e.filename_raw)
            best = ranked[0]
            print(f"[{e.index}] 原始: {_hex_preview(e.filename_raw)}")
            print(f"  推荐: {best.encoding}  分数={best.score:.1f}  → {best.decoded!r}")
            print("  全部候选（高→低）:")
            for s in ranked:
                print(
                    f"    {s.encoding:10s} score={s.score:6.1f}  "
                    f"err={s.errors} repl={s.replacements} cjk={s.cjk_count}  {s.decoded!r}"
                )
        return 0
    finally:
        zf.close()


def cmd_repack(args: argparse.Namespace) -> int:
    path = Path(args.zip)
    out = Path(args.output) if args.output else default_output_path(path)
    forced = args.encoding
    try:
        plan = build_plan(path, output_path=out, forced_encoding=forced)
        report = execute_repack(plan, dry_run=bool(args.dry_run))
        print(report)
        return 0
    except SafetyError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 2


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="zipnamefix",
        description="码名匣：ZIP 文件名编码预览、猜测与 UTF-8 重打包（本机 CLI，默认离线）",
    )
    sub = p.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="列出条目 UTF-8 标志、原始字节与候选解码预览")
    p_list.add_argument("zip", help="输入 ZIP 路径")
    p_list.set_defaults(func=cmd_list)

    p_guess = sub.add_parser("guess", help="对未设 UTF-8 标志的条目猜测编码并打分")
    p_guess.add_argument("zip", help="输入 ZIP 路径")
    p_guess.set_defaults(func=cmd_guess)

    p_repack = sub.add_parser("repack", help="写出条目名为 UTF-8 的新 ZIP（默认不覆盖）")
    p_repack.add_argument("zip", help="输入 ZIP 路径")
    p_repack.add_argument(
        "-o",
        "--output",
        help="输出路径（默认：与输入同目录的 <主名>_utf8.zip）",
    )
    p_repack.add_argument(
        "--encoding",
        help="强制源文件名编码（仅作用于未设 UTF-8 标志的条目）",
    )
    p_repack.add_argument(
        "--dry-run",
        action="store_true",
        help="只打印计划与检查结果，不写盘",
    )
    p_repack.set_defaults(func=cmd_repack)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except SafetyError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 2
    except BrokenPipeError:
        return 0
