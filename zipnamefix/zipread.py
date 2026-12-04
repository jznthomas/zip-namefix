"""读取 ZIP 条目元数据与原始文件名字节。"""

from __future__ import annotations

import struct
import zipfile
from dataclasses import dataclass
from pathlib import Path

from .encoding import has_utf8_flag
from .safety import SafetyError, is_encrypted


@dataclass
class ZipEntry:
    index: int
    filename_raw: bytes
    filename_zipfile: str  # zipfile 按自身规则解出的名字（可能已误解码）
    flag_bits: int
    compress_type: int
    file_size: int
    compress_size: int
    is_dir: bool
    crc: int

    @property
    def utf8_flag(self) -> bool:
        return has_utf8_flag(self.flag_bits)

    @property
    def encrypted(self) -> bool:
        return is_encrypted(self.flag_bits)


def _read_central_filename_bytes(path: Path) -> list[bytes]:
    """直接从中央目录读取每个条目的原始文件名字节（不经 zipfile 解码）。"""
    data = path.read_bytes()
    # 找 EOCD
    eocd_sig = b"PK\x05\x06"
    pos = data.rfind(eocd_sig)
    if pos < 0:
        raise SafetyError("不是合法 ZIP（未找到 EOCD）", code="bad_zip")
    (
        _sig,
        _disk,
        _cd_disk,
        _disk_entries,
        total_entries,
        _cd_size,
        cd_offset,
        _comment_len,
    ) = struct.unpack_from("<IHHHHIIH", data, pos)

    names: list[bytes] = []
    off = cd_offset
    for _ in range(total_entries):
        if data[off : off + 4] != b"PK\x01\x02":
            raise SafetyError("中央目录损坏或偏移不正确", code="bad_zip")
        (
            _sig,
            _ver_made,
            _ver_need,
            _flag,
            _method,
            _time,
            _date,
            _crc,
            _csize,
            _usize,
            fname_len,
            extra_len,
            comment_len,
            _disk_start,
            _int_attr,
            _ext_attr,
            _local_off,
        ) = struct.unpack_from("<IHHHHHHIIIHHHHHII", data, off)
        name_start = off + 46
        names.append(data[name_start : name_start + fname_len])
        off = name_start + fname_len + extra_len + comment_len
    return names


def open_entries(path: Path) -> tuple[zipfile.ZipFile, list[ZipEntry]]:
    """打开 ZIP 并返回 (ZipFile, 条目列表)。调用方负责关闭 ZipFile。"""
    if not path.is_file():
        raise SafetyError(f"输入文件不存在: {path}", code="missing")

    raw_names = _read_central_filename_bytes(path)
    zf = zipfile.ZipFile(path, "r")
    infos = zf.infolist()
    if len(infos) != len(raw_names):
        zf.close()
        raise SafetyError(
            f"中央目录条目数与 zipfile 不一致: {len(raw_names)} vs {len(infos)}",
            code="bad_zip",
        )

    entries: list[ZipEntry] = []
    for i, (info, raw) in enumerate(zip(infos, raw_names)):
        entries.append(
            ZipEntry(
                index=i,
                filename_raw=raw,
                filename_zipfile=info.filename,
                flag_bits=info.flag_bits,
                compress_type=info.compress_type,
                file_size=info.file_size,
                compress_size=info.compress_size,
                is_dir=info.is_dir(),
                crc=info.CRC,
            )
        )
    return zf, entries


def assert_not_encrypted(entries: list[ZipEntry]) -> None:
    encrypted = [e for e in entries if e.encrypted]
    if encrypted:
        sample = encrypted[0].filename_zipfile
        raise SafetyError(
            f"检测到加密条目（ZipCrypto/AES 等），首期整包拒绝处理，不尝试破解。"
            f" 示例条目: {sample!r}（共 {len(encrypted)} 个加密条目）",
            code="encrypted",
        )
