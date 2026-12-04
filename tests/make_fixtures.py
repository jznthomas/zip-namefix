#!/usr/bin/env python3
"""构造虚构验收夹具 ZIP（仅开发用，不进入产品运行路径）。

说明：
- 产品运行时代码不依赖本脚本。
- ZipCrypto 夹具只为触发「整包拒绝」；口令仅为构造用虚构值，不写入产品说明。
- 所有文件名与内容均为虚构，不含真实业务/公司名/内部路径。
"""

from __future__ import annotations

import struct
import zlib
import zipfile
from datetime import datetime
from pathlib import Path

# 构造 ZipCrypto 夹具时的虚构口令（仅本脚本使用）
_FIXTURE_PASSPHRASE = "demo-only-pass"

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _dos_time(dt: datetime | None = None) -> tuple[int, int]:
    dt = dt or datetime(2026, 12, 4, 12, 0, 0)
    dos_time = (dt.hour << 11) | (dt.minute << 5) | (dt.second // 2)
    dos_date = ((dt.year - 1980) << 9) | (dt.month << 5) | dt.day
    return dos_time, dos_date


def _crc32(data: bytes) -> int:
    return zlib.crc32(data) & 0xFFFFFFFF


def write_store_zip(
    path: Path,
    entries: list[tuple[bytes, bytes, int]],
) -> None:
    """手写 STORED ZIP。

    entries: list of (filename_bytes, file_data, flag_bits)
    """
    local_parts: list[bytes] = []
    central_parts: list[bytes] = []
    offset = 0
    dos_time, dos_date = _dos_time()

    for name, data, flags in entries:
        crc = _crc32(data)
        csize = usize = len(data)
        method = 0  # STORE
        local = struct.pack(
            "<IHHHHHIIIHH",
            0x04034B50,
            20,  # version needed
            flags,
            method,
            dos_time,
            dos_date,
            crc,
            csize,
            usize,
            len(name),
            0,  # extra len
        )
        local += name + data
        central = struct.pack(
            "<IHHHHHHIIIHHHHHII",
            0x02014B50,
            20,  # version made by
            20,  # version needed
            flags,
            method,
            dos_time,
            dos_date,
            crc,
            csize,
            usize,
            len(name),
            0,  # extra
            0,  # comment
            0,  # disk start
            0,  # internal attr
            0,  # external attr
            offset,
        )
        central += name
        local_parts.append(local)
        central_parts.append(central)
        offset += len(local)

    body = b"".join(local_parts)
    cd = b"".join(central_parts)
    cd_offset = len(body)
    eocd = struct.pack(
        "<IHHHHIIH",
        0x06054B50,
        0,
        0,
        len(entries),
        len(entries),
        len(cd),
        cd_offset,
        0,
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body + cd + eocd)


def make_gbk_no_utf8() -> Path:
    """GBK 中文名、无 UTF-8 标志。"""
    name = "示例文档.txt".encode("gbk")
    data = "这是虚构样例正文。\nhello fixture\n".encode("utf-8")
    path = FIXTURES / "gbk_no_utf8_flag.zip"
    write_store_zip(path, [(name, data, 0x0)])
    return path


def make_utf8_flagged() -> Path:
    """已带 UTF-8 标志的包（固定时间戳，便于哈希复现）。"""
    path = FIXTURES / "utf8_flagged.zip"
    # 手写：非 ASCII 名必须带 UTF-8 标志；ASCII 名按常见工具可不置标志
    entries = [
        ("正确中文名.txt".encode("utf-8"), b"utf-8 payload\n", 0x800),
        (b"notes.txt", b"ascii ok\n", 0x0),
    ]
    write_store_zip(path, entries)
    return path


def make_traversal() -> Path:
    """含 ../ 穿越名。"""
    name = b"../outside.txt"
    data = b"should never extract\n"
    path = FIXTURES / "traversal_dotdot.zip"
    write_store_zip(path, [(name, data, 0x0)])
    return path


def make_collision() -> Path:
    """两个条目 GBK 解码后同名。"""
    name = "汇总.txt".encode("gbk")
    path = FIXTURES / "name_collision.zip"
    write_store_zip(
        path,
        [
            (name, b"content-A\n", 0x0),
            (name, b"content-B\n", 0x0),
        ],
    )
    return path


def make_forced_encoding() -> Path:
    """Big5 繁体名、无 UTF-8 标志（用于 --encoding 强制）。"""
    name = "繁體說明.txt".encode("big5")
    data = b"big5 fixture body\n"
    path = FIXTURES / "big5_no_utf8_flag.zip"
    write_store_zip(path, [(name, data, 0x0)])
    return path


def _zipcrypto_encrypt(data: bytes, password: str) -> tuple[bytes, int]:
    """极简 ZipCrypto 加密，返回 (12字节头+密文, crc)。

    仅用于构造夹具，不进入产品代码。
    """
    # CRC of raw data
    crc = _crc32(data)

    # Keys init
    def _crc32_update(crc_val: int, b: int) -> int:
        return zlib.crc32(bytes([b]), crc_val) & 0xFFFFFFFF

    key0 = 0x12345678
    key1 = 0x23456789
    key2 = 0x34567890

    def update_keys(byte: int) -> None:
        nonlocal key0, key1, key2
        key0 = _crc32_update(key0, byte)
        key1 = (key1 + (key0 & 0xFF)) & 0xFFFFFFFF
        key1 = (key1 * 134775813 + 1) & 0xFFFFFFFF
        key2 = _crc32_update(key2, (key1 >> 24) & 0xFF)

    def decrypt_byte() -> int:
        temp = (key2 | 2) & 0xFFFFFFFF
        return ((temp * (temp ^ 1)) >> 8) & 0xFF

    for ch in password.encode("utf-8"):
        update_keys(ch)

    header = bytearray(b"FIXDEMOHDR!")  # 11 bytes, 确定性虚构头，非密钥
    header.append((crc >> 24) & 0xFF)  # traditional: last byte = high CRC

    out = bytearray()
    for b in bytes(header):
        out.append(b ^ decrypt_byte())
        update_keys(b)

    for b in data:
        out.append(b ^ decrypt_byte())
        update_keys(b)

    return bytes(out), crc


def make_zipcrypto() -> Path:
    """ZipCrypto 加密包（整包应被拒绝）。"""
    name = b"secret.txt"
    plain = b"confidential fixture body\n"
    cipher, crc = _zipcrypto_encrypt(plain, _FIXTURE_PASSPHRASE)
    flags = 0x1  # encrypted
    # 手写：local/central 的 usize 为明文长，csize 为密文长
    path = FIXTURES / "zipcrypto_encrypted.zip"
    dos_time, dos_date = _dos_time()
    method = 0
    csize = len(cipher)
    usize = len(plain)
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
        len(name),
        0,
    )
    local += name + cipher
    central = struct.pack(
        "<IHHHHHHIIIHHHHHII",
        0x02014B50,
        20,
        20,
        flags,
        method,
        dos_time,
        dos_date,
        crc,
        csize,
        usize,
        len(name),
        0,
        0,
        0,
        0,
        0,
        0,
    )
    central += name
    eocd = struct.pack(
        "<IHHHHIIH",
        0x06054B50,
        0,
        0,
        1,
        1,
        len(central),
        len(local),
        0,
    )
    path.write_bytes(local + central + eocd)
    return path


def main() -> None:
    FIXTURES.mkdir(parents=True, exist_ok=True)
    made = [
        make_gbk_no_utf8(),
        make_utf8_flagged(),
        make_traversal(),
        make_collision(),
        make_forced_encoding(),
        make_zipcrypto(),
    ]
    for p in made:
        print(f"wrote {p} ({p.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
