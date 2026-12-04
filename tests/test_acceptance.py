"""APP-2026-ZN-DEV-01 必要验收用例（8 条）。"""

from __future__ import annotations

import hashlib
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from zipnamefix.encoding import has_utf8_flag, recommend_encoding
from zipnamefix.repack import build_plan, execute_repack
from zipnamefix.safety import SafetyError
from zipnamefix.zipread import open_entries

FIXTURES = Path(__file__).resolve().parent / "fixtures"
REPO_ROOT = Path(__file__).resolve().parents[1]


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "zipnamefix", *args],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )


def test_01_gbk_no_utf8_list_guess_repack(tmp_path: Path) -> None:
    """用例1：GBK 中文名且无 UTF-8 标志 → list/guess/repack。"""
    src = FIXTURES / "gbk_no_utf8_flag.zip"
    assert src.is_file()
    src_hash = _sha256(src)

    zf, entries = open_entries(src)
    try:
        assert len(entries) == 1
        e = entries[0]
        assert not e.utf8_flag
        assert not has_utf8_flag(e.flag_bits)
        raw = e.filename_raw
        old_data = zf.read(zf.infolist()[0])
    finally:
        zf.close()

    best = recommend_encoding(raw)
    # 决胜规则：GBK 与 GB18030 兼容同分时取 GBK（候选表次序）
    assert best.encoding in {"gbk", "gb18030"}
    # 对典型简体中文 Windows 名，期望推荐 gbk
    assert best.encoding == "gbk"
    assert best.decoded == "示例文档.txt"

    out = tmp_path / "gbk_out_utf8.zip"
    plan = build_plan(src, output_path=out)
    execute_repack(plan, dry_run=False)
    assert out.is_file()
    assert _sha256(src) == src_hash

    with zipfile.ZipFile(out, "r") as new_zf:
        infos = new_zf.infolist()
        assert len(infos) == 1
        info = infos[0]
        assert has_utf8_flag(info.flag_bits)
        assert info.filename == "示例文档.txt"
        assert new_zf.read(info) == old_data

    r = _run_cli("list", str(src))
    assert r.returncode == 0
    assert "UTF-8标志: 否" in r.stdout

    g = _run_cli("guess", str(src))
    assert g.returncode == 0
    assert "推荐: gbk" in g.stdout


def test_02_utf8_flagged_preserved(tmp_path: Path) -> None:
    """用例2：已带 UTF-8 标志 → 保留正确名与内容，不用候选误改。"""
    src = FIXTURES / "utf8_flagged.zip"
    zf, entries = open_entries(src)
    try:
        flagged = [e for e in entries if e.utf8_flag]
        assert flagged
    finally:
        zf.close()

    out = tmp_path / "utf8_out.zip"
    plan = build_plan(src, output_path=out)
    for p in plan.entries:
        if p.utf8_flag_was_set:
            assert p.source_encoding == "utf-8"
    execute_repack(plan)

    with zipfile.ZipFile(out, "r") as new_zf:
        names = [i.filename for i in new_zf.infolist()]
        assert "正确中文名.txt" in names
        assert "notes.txt" in names
        for info in new_zf.infolist():
            assert has_utf8_flag(info.flag_bits)
        assert new_zf.read("正确中文名.txt") == b"utf-8 payload\n"


def test_03_dry_run_no_write(tmp_path: Path) -> None:
    """用例3：--dry-run 不写盘，并打印计划 UTF-8 名。"""
    src = FIXTURES / "gbk_no_utf8_flag.zip"
    out = tmp_path / "should_not_exist.zip"
    plan = build_plan(src, output_path=out)
    report = execute_repack(plan, dry_run=True)
    assert not out.exists()
    assert "示例文档.txt" in report
    assert "dry-run" in report

    r = _run_cli("repack", str(src), "-o", str(out), "--dry-run")
    assert r.returncode == 0
    assert not out.exists()
    assert "示例文档.txt" in r.stdout


def test_04_refuse_existing_output(tmp_path: Path) -> None:
    """用例4：输出路径已存在时拒绝覆盖并非零退出。"""
    src = FIXTURES / "gbk_no_utf8_flag.zip"
    out = tmp_path / "exists.zip"
    out.write_bytes(b"placeholder")
    before = _sha256(out)
    plan = build_plan(src, output_path=out)
    with pytest.raises(SafetyError) as ei:
        execute_repack(plan, dry_run=False)
    assert ei.value.code == "exists"
    assert _sha256(out) == before

    r = _run_cli("repack", str(src), "-o", str(out))
    assert r.returncode != 0
    assert "已存在" in (r.stderr + r.stdout)


def test_05_refuse_traversal(tmp_path: Path) -> None:
    """用例5：含 ../ 穿越名 → dry-run 与 repack 均拒绝，不写盘。"""
    src = FIXTURES / "traversal_dotdot.zip"
    out = tmp_path / "trav_out.zip"
    with pytest.raises(SafetyError) as ei:
        build_plan(src, output_path=out)
    assert ei.value.code == "traversal"
    assert not out.exists()

    r = _run_cli("repack", str(src), "-o", str(out), "--dry-run")
    assert r.returncode != 0
    assert not out.exists()

    r2 = _run_cli("repack", str(src), "-o", str(out))
    assert r2.returncode != 0
    assert not out.exists()


def test_06_refuse_encrypted(tmp_path: Path) -> None:
    """用例6：ZipCrypto 加密包整包拒绝，不尝试破解。"""
    src = FIXTURES / "zipcrypto_encrypted.zip"
    out = tmp_path / "enc_out.zip"
    with pytest.raises(SafetyError) as ei:
        build_plan(src, output_path=out)
    assert ei.value.code == "encrypted"
    assert not out.exists()

    r = _run_cli("repack", str(src), "-o", str(out))
    assert r.returncode != 0
    assert "加密" in r.stderr
    assert not out.exists()


def test_07_refuse_name_collision(tmp_path: Path) -> None:
    """用例7：两条目解码为同一 UTF-8 名 → 冲突拒绝。"""
    src = FIXTURES / "name_collision.zip"
    out = tmp_path / "col_out.zip"
    with pytest.raises(SafetyError) as ei:
        build_plan(src, output_path=out)
    assert ei.value.code == "collision"
    assert not out.exists()

    r = _run_cli("repack", str(src), "-o", str(out))
    assert r.returncode != 0
    assert not out.exists()


def test_08_force_encoding(tmp_path: Path) -> None:
    """用例8：--encoding 可强制指定编码并作用于 repack。"""
    src = FIXTURES / "big5_no_utf8_flag.zip"
    out = tmp_path / "big5_forced.zip"
    plan = build_plan(src, output_path=out, forced_encoding="big5")
    assert plan.entries[0].source_encoding == "big5"
    assert plan.entries[0].utf8_name == "繁體說明.txt"
    execute_repack(plan)
    with zipfile.ZipFile(out, "r") as zf:
        info = zf.infolist()[0]
        assert info.filename == "繁體說明.txt"
        assert has_utf8_flag(info.flag_bits)

    out2 = tmp_path / "big5_forced_cp437.zip"
    plan2 = build_plan(src, output_path=out2, forced_encoding="cp437")
    assert plan2.entries[0].source_encoding == "cp437"
    assert plan2.entries[0].utf8_name != "繁體說明.txt"

    r = _run_cli(
        "repack",
        str(src),
        "-o",
        str(tmp_path / "cli_forced.zip"),
        "--encoding",
        "big5",
    )
    assert r.returncode == 0
    assert "繁體說明.txt" in r.stdout
