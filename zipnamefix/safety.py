"""路径穿越、加密与输出冲突检查。"""

from __future__ import annotations

import os
from pathlib import Path


class SafetyError(Exception):
    """可报告给用户的安全/策略拒绝。"""

    def __init__(self, message: str, code: str = "safety"):
        super().__init__(message)
        self.code = code


def is_encrypted(flag_bits: int) -> bool:
    """ZipCrypto（bit 0）或传统加密标志。AES 通常也置 bit 0。"""
    return bool(flag_bits & 0x1)


def check_entry_name_safe(name: str) -> None:
    """拒绝路径穿越、绝对路径、空字节与空名。"""
    if name is None:
        raise SafetyError("条目名为空", code="empty_name")
    if "\x00" in name:
        raise SafetyError(f"条目名含空字节，已拒绝: {name!r}", code="nul")
    # 统一用正斜杠检查；同时检查反斜杠形式
    normalized = name.replace("\\", "/")
    if normalized == "" or normalized.endswith("/"):
        # 目录条目允许以 / 结尾，但主体仍须检查
        body = normalized.rstrip("/")
        if body == "":
            # 根目录占位极少见；若出现也拒绝绝对意味
            return
    else:
        body = normalized

    parts = [p for p in body.split("/") if p != ""]
    if any(p == ".." or p == "." for p in parts):
        raise SafetyError(f"条目名含路径穿越分量，已拒绝: {name!r}", code="traversal")

    # 绝对路径：以 / 开头，或以盘符开头（如 C:/、c:\）
    if name.startswith("/") or name.startswith("\\"):
        raise SafetyError(f"条目名为绝对路径，已拒绝: {name!r}", code="absolute")
    if len(name) >= 2 and name[1] == ":" and name[0].isalpha():
        raise SafetyError(f"条目名为盘符绝对路径，已拒绝: {name!r}", code="absolute")

    # 显式子串（防御：未规范成分量前的原始串）
    raw = name
    if "../" in raw or "..\\" in raw or raw == ".." or raw.endswith("/..") or raw.endswith("\\.."):
        raise SafetyError(f"条目名含路径穿越，已拒绝: {name!r}", code="traversal")


def default_output_path(input_path: Path) -> Path:
    """默认输出：与输入同目录，主名后加 _utf8.zip。"""
    return input_path.with_name(f"{input_path.stem}_utf8.zip")


def ensure_output_available(output_path: Path, input_path: Path) -> None:
    """输出已存在则拒绝；也拒绝与输入同一路径（默认不覆盖原包）。"""
    out = output_path.resolve()
    inp = input_path.resolve()
    if out == inp:
        raise SafetyError(
            f"输出路径与输入包相同，默认拒绝覆盖原包: {output_path}",
            code="overwrite_input",
        )
    if output_path.exists():
        raise SafetyError(
            f"输出路径已存在，拒绝覆盖: {output_path}",
            code="exists",
        )


def detect_name_collisions(names: list[str]) -> list[tuple[str, list[int]]]:
    """找出解码后同名冲突。返回 [(冲突名, [条目下标…]), …]。"""
    buckets: dict[str, list[int]] = {}
    for i, n in enumerate(names):
        # 目录名保留尾部 / 以区分文件
        buckets.setdefault(n, []).append(i)
    return [(n, idxs) for n, idxs in buckets.items() if len(idxs) > 1]
