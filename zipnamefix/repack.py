"""重打包：条目名 UTF-8 化，内容原样拷贝（解压后字节一致）。"""

from __future__ import annotations

import struct
import zlib
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .encoding import decode_entry_name
from .safety import (
    SafetyError,
    check_entry_name_safe,
    default_output_path,
    detect_name_collisions,
    ensure_output_available,
)
from .zipread import assert_not_encrypted, open_entries


@dataclass
class PlannedEntry:
    index: int
    raw_name: bytes
    source_encoding: str
    utf8_name: str
    utf8_flag_was_set: bool
    file_size: int
    is_dir: bool


@dataclass
class RepackPlan:
    input_path: Path
    output_path: Path
    entries: list[PlannedEntry]
    forced_encoding: str | None


def build_plan(
    input_path: Path,
    output_path: Path | None = None,
    forced_encoding: str | None = None,
) -> RepackPlan:
    zf, entries = open_entries(input_path)
    try:
        assert_not_encrypted(entries)
        planned: list[PlannedEntry] = []
        for e in entries:
            if e.utf8_flag:
                # 已设 UTF-8：按 UTF-8 处理，不用候选、不用 forced 误改
                name, enc = decode_entry_name(e.filename_raw, e.flag_bits, forced=None)
            else:
                name, enc = decode_entry_name(
                    e.filename_raw, e.flag_bits, forced=forced_encoding
                )
            check_entry_name_safe(name)
            planned.append(
                PlannedEntry(
                    index=e.index,
                    raw_name=e.filename_raw,
                    source_encoding=enc,
                    utf8_name=name,
                    utf8_flag_was_set=e.utf8_flag,
                    file_size=e.file_size,
                    is_dir=e.is_dir,
                )
            )

        collisions = detect_name_collisions([p.utf8_name for p in planned])
        if collisions:
            parts = []
            for n, idxs in collisions:
                parts.append(f"{n!r} ← 条目 {', '.join(str(i) for i in idxs)}")
            raise SafetyError(
                "多个条目解码为同一 UTF-8 名，拒绝暗默覆盖/取舍。冲突: "
                + "; ".join(parts),
                code="collision",
            )

        out = output_path if output_path is not None else default_output_path(input_path)
        return RepackPlan(
            input_path=input_path,
            output_path=out,
            entries=planned,
            forced_encoding=forced_encoding,
        )
    finally:
        zf.close()


def format_plan(plan: RepackPlan) -> str:
    lines = [
        f"输入: {plan.input_path}",
        f"输出: {plan.output_path}",
        f"强制编码: {plan.forced_encoding or '（无，按标志/猜测）'}",
        f"条目数: {len(plan.entries)}",
        "计划写入:",
    ]
    for p in plan.entries:
        flag = "UTF-8标志已设" if p.utf8_flag_was_set else f"源编码={p.source_encoding}"
        lines.append(
            f"  [{p.index}] {p.utf8_name!r}  ({flag}, {p.file_size} bytes"
            f"{', dir' if p.is_dir else ''})"
        )
    return "\n".join(lines)


def _dos_time_from_zipinfo(info: zipfile.ZipInfo) -> tuple[int, int]:
    try:
        y, mo, d, h, mi, s = info.date_time
        if y < 1980:
            y, mo, d, h, mi, s = 1980, 1, 1, 0, 0, 0
    except Exception:
        dt = datetime(2026, 12, 4, 12, 0, 0)
        y, mo, d, h, mi, s = dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second
    dos_time = (h << 11) | (mi << 5) | (s // 2)
    dos_date = ((y - 1980) << 9) | (mo << 5) | d
    return dos_time, dos_date


def _compress_payload(data: bytes, compress_type: int) -> tuple[bytes, int]:
    """按源压缩方法重打包；解压后字节与 data 一致。返回 (compressed, method)。"""
    if compress_type == zipfile.ZIP_STORED:
        return data, zipfile.ZIP_STORED
    if compress_type == zipfile.ZIP_DEFLATED:
        # ZIP 用 raw deflate（wbits=-15），与 zipfile 一致
        comp = zlib.compressobj(zlib.Z_DEFAULT_COMPRESSION, zlib.DEFLATED, -15)
        out = comp.compress(data) + comp.flush()
        return out, zipfile.ZIP_DEFLATED
    # 其他方法：退回 STORE，保证内容可还原且不引入未支持格式
    return data, zipfile.ZIP_STORED


def _write_utf8_zip(
    output_path: Path,
    members: list[tuple[str, bytes, zipfile.ZipInfo]],
) -> None:
    """手写 ZIP：文件名为 UTF-8 字节，且一律设置 UTF-8 标志（含纯 ASCII 名）。

    标准库 zipfile._open_to_write 会把 flag_bits 清零，ASCII 名因而丢标志；
    故此处自行写 local/central/EOCD。
    """
    local_parts: list[bytes] = []
    central_parts: list[bytes] = []
    offset = 0
    utf8_flag = 0x800

    for utf8_name, data, src_info in members:
        name_bytes = utf8_name.encode("utf-8")
        dos_time, dos_date = _dos_time_from_zipinfo(src_info)
        payload, method = _compress_payload(data, src_info.compress_type)
        crc = zlib.crc32(data) & 0xFFFFFFFF
        csize = len(payload)
        usize = len(data)
        flags = utf8_flag

        local = struct.pack(
            "<IHHHHHIIIHH",
            0x04034B50,
            20,
            flags,
            method,
            dos_time,
            dos_date,
            crc,
            csize,
            usize,
            len(name_bytes),
            0,
        )
        local += name_bytes + payload

        # 保留外部属性（权限等）；create_system 跟随源
        create_system = src_info.create_system
        create_version = max(20, src_info.create_version)
        extract_version = max(20, src_info.extract_version)
        external_attr = src_info.external_attr
        internal_attr = src_info.internal_attr

        central = struct.pack(
            "<IHHHHHHIIIHHHHHII",
            0x02014B50,
            create_version | (create_system << 8),
            extract_version,
            flags,
            method,
            dos_time,
            dos_date,
            crc,
            csize,
            usize,
            len(name_bytes),
            0,
            0,
            0,
            internal_attr,
            external_attr,
            offset,
        )
        central += name_bytes
        local_parts.append(local)
        central_parts.append(central)
        offset += len(local)

    body = b"".join(local_parts)
    cd = b"".join(central_parts)
    eocd = struct.pack(
        "<IHHHHIIH",
        0x06054B50,
        0,
        0,
        len(members),
        len(members),
        len(cd),
        len(body),
        0,
    )
    output_path.write_bytes(body + cd + eocd)


def execute_repack(plan: RepackPlan, *, dry_run: bool = False) -> str:
    """执行或演练重打包。dry_run 不写盘。"""
    report = format_plan(plan)
    if dry_run:
        return report + "\n[dry-run] 未写盘。"

    ensure_output_available(plan.output_path, plan.input_path)

    with zipfile.ZipFile(plan.input_path, "r") as src:
        infos = src.infolist()
        if len(infos) != len(plan.entries):
            raise SafetyError("计划与源包条目数不一致", code="bad_zip")

        members: list[tuple[str, bytes, zipfile.ZipInfo]] = []
        for info, planned in zip(infos, plan.entries):
            data = src.read(info)  # 解压后字节；写出后保证一致
            members.append((planned.utf8_name, data, info))

        tmp_path = plan.output_path.with_name(plan.output_path.name + ".partial")
        if tmp_path.exists():
            tmp_path.unlink()
        try:
            _write_utf8_zip(tmp_path, members)
            tmp_path.replace(plan.output_path)
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink()
            raise

    return report + f"\n已写入: {plan.output_path}"
