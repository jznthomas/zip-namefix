"""文件名编码候选与启发式打分。"""

from __future__ import annotations

from dataclasses import dataclass

# 候选顺序即同级打分时的决胜次序：越靠前越优先。
# GBK 排在 GB18030 之前：二者对常见中文 Windows ZIP 名通常同分，
# 取更贴近 Windows 简体中文环境的 GBK，避免无差别时漂到超集。
CANDIDATE_ENCODINGS: tuple[str, ...] = (
    "gbk",
    "gb18030",
    "big5",
    "shift_jis",
    "cp437",
)

UTF8_FLAG = 0x800  # general purpose bit 11


@dataclass(frozen=True)
class EncodingScore:
    encoding: str
    score: float
    decoded: str
    errors: int
    replacements: int
    cjk_count: int
    control_count: int


def has_utf8_flag(flag_bits: int) -> bool:
    return bool(flag_bits & UTF8_FLAG)


def decode_name(raw: bytes, encoding: str) -> tuple[str, int, int]:
    """严格优先；失败则用 replace 得到预览，并统计错误与替换数。

    返回 (decoded, error_count_estimate, replacement_count)。
    """
    try:
        text = raw.decode(encoding)
        return text, 0, 0
    except UnicodeDecodeError as exc:
        text = raw.decode(encoding, errors="replace")
        # 粗估：无法严格解码视为至少一处错误；替换字符数另计
        replacements = text.count("\ufffd")
        # 用异常对象长度信息作下限
        err_span = max(1, (exc.end or 0) - (exc.start or 0))
        return text, max(err_span, replacements, 1), replacements


def _count_cjk(text: str) -> int:
    n = 0
    for ch in text:
        o = ord(ch)
        # CJK Unified + 扩展 A + 兼容 + 假名 + 韩文音节（粗分类）
        if (
            0x4E00 <= o <= 0x9FFF
            or 0x3400 <= o <= 0x4DBF
            or 0xF900 <= o <= 0xFAFF
            or 0x3040 <= o <= 0x30FF
            or 0xAC00 <= o <= 0xD7AF
        ):
            n += 1
    return n


def _count_suspicious_controls(text: str) -> int:
    n = 0
    for ch in text:
        o = ord(ch)
        if ch in ("\t", "\n", "\r"):
            continue
        if o < 32 or o == 127:
            n += 1
    return n


def score_encoding(raw: bytes, encoding: str) -> EncodingScore:
    decoded, errors, replacements = decode_name(raw, encoding)
    cjk = _count_cjk(decoded)
    controls = _count_suspicious_controls(decoded)
    length = max(len(raw), 1)

    # 打分：越高越好。无法严格解码大幅扣分；替换字符与控制字符扣分；CJK 加分。
    score = 100.0
    score -= errors * 40.0
    score -= (replacements / length) * 80.0
    score -= controls * 15.0
    score += min(cjk, 8) * 3.0
    # 全 ASCII 且无错误时给中性分，避免 cp437 等对纯英文虚高霸榜时仍可比较
    if errors == 0 and replacements == 0 and cjk == 0:
        score += 5.0
    if errors == 0 and replacements == 0:
        score += 20.0
    return EncodingScore(
        encoding=encoding,
        score=score,
        decoded=decoded,
        errors=errors,
        replacements=replacements,
        cjk_count=cjk,
        control_count=controls,
    )


def rank_encodings(raw: bytes, candidates: tuple[str, ...] | None = None) -> list[EncodingScore]:
    encs = candidates or CANDIDATE_ENCODINGS
    scored = [score_encoding(raw, enc) for enc in encs]
    # 同分时按 CANDIDATE_ENCODINGS 中的先后次序决胜（稳定排序）
    order = {name: i for i, name in enumerate(encs)}
    scored.sort(key=lambda s: (-s.score, order.get(s.encoding, 999)))
    return scored


def recommend_encoding(raw: bytes, candidates: tuple[str, ...] | None = None) -> EncodingScore:
    ranked = rank_encodings(raw, candidates)
    return ranked[0]


def decode_entry_name(raw: bytes, flag_bits: int, forced: str | None = None) -> tuple[str, str]:
    """返回 (解码后的名字, 实际使用的编码名)。

    已设 UTF-8 标志时强制按 utf-8（除非调用方用 forced 覆盖——产品层对已设标志条目
    不应传 forced 去改写；forced 仅作用于未设标志条目）。
    """
    if has_utf8_flag(flag_bits):
        text, _, _ = decode_name(raw, "utf-8")
        return text, "utf-8"
    if forced:
        text, _, _ = decode_name(raw, forced)
        return text, forced
    best = recommend_encoding(raw)
    return best.decoded, best.encoding
