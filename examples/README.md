# 虚构演示样例

本目录仅含自行构造的虚构 ZIP，用于本地演示 `list` / `guess` / `repack`。

- `gbk_no_utf8_flag.zip`：GBK 中文文件名、未设 UTF-8 标志
- `utf8_flagged.zip`：已带 UTF-8 标志的中文/ASCII 名

不含真实业务压缩包、公司名或内部路径。验收用夹具在 `tests/fixtures/`（由 `tests/make_fixtures.py` 生成）。
