# 码名匣（zipnamefix）

- **产品名**：码名匣
- **产品码**：APP-2026-ZN
- **包名 / CLI**：`zipnamefix` 0.1.0
- **建议仓库名**：`zip-namefix`

本机命令行小工具：预览 ZIP 条目文件名编码、启发式猜测，并写出带 UTF-8 标志的新包。默认离线、默认不覆盖原包。

许可：MIT License，详见仓库根目录 [`LICENSE`](LICENSE)。Copyright (c) 2026 江展能。

## 为何有用

跨平台互传 ZIP 时，文件内容往往完好，文件名却因编码不一致而乱码或解压失败。Windows 常用工具常按本地代码页（中文环境多为 GBK/GB2312）写入条目名且不设 UTF-8 标志；Linux / macOS 默认解压工具按其他假设解码，会出现乱码，或因文件系统只接受合法 UTF-8 路径而失败。

现有替代多为各平台特有解压开关（例如 `unzip -O`、unar 等），缺少一条以「**先预览，再写出带 UTF-8 标志的新包，默认不覆盖原包**」为主路径的本机小工具。码名匣面向这一通用场景。

## 与 unzip -O / unar 等的差异

| 对比点 | 码名匣 | 常见解压开关 |
| --- | --- | --- |
| 主路径 | 先 `list` / `guess` 预览，再 `repack` 写出**新包** | 多为解压时指定编码 |
| 原包 | **默认不覆盖**输入 ZIP | 通常不改原包，但也不产出标准 UTF-8 名 ZIP |
| 输出 | 条目名以 UTF-8 写入并设置 UTF-8 标志；内容按解压后字节写回 | 得到解压出的文件，不一定留下可互传的 UTF-8 ZIP |
| 安全默认 | 拒绝路径穿越、同名冲突、加密包；输出已存在则拒绝 | 依各工具而定 |

## 要求

- Python **3.13+**
- **运行时无第三方依赖**（仅标准库）
- 测试可选：pytest（见 `requirements-dev.txt` / `pyproject.toml` 的 optional-dependencies）

## 准备

```bash
cd /path/to/zipnamefix   # 克隆或解压后的仓库根目录
python3 -m venv venv
# 运行不需要 pip 安装第三方；若跑测试：
./venv/bin/pip install -r requirements-dev.txt
```

也可在已激活的 Python 3.13+ 环境中直接使用 `python -m zipnamefix`（无需安装第三方包）。

## 用法

```bash
python -m zipnamefix list   <file.zip>
python -m zipnamefix guess  <file.zip>
python -m zipnamefix repack --dry-run <file.zip>
python -m zipnamefix repack <file.zip>
python -m zipnamefix repack --encoding gbk -o out.zip <file.zip>
```

子命令摘要：

| 子命令 | 行为 |
| --- | --- |
| `list` | 列出每条条目是否带 UTF-8 标志、原始字节预览、候选编码解码预览 |
| `guess` | 对未设 UTF-8 标志的条目，在 GBK / GB18030 / Big5 / Shift_JIS / CP437 中打分并推荐；已设标志按 UTF-8，不用候选 |
| `repack` | 写出新的 ZIP：条目名按选定编码解码后以 UTF-8 写入并设 UTF-8 标志；文件内容解压后字节原样写回 |

`repack` 常用选项：

- `--dry-run`：只打印计划写入的 UTF-8 名及检查结果，**不写盘**
- `--encoding ENC`：强制源文件名编码（仅作用于未设 UTF-8 标志的条目）
- `-o` / `--output`：指定输出路径；未指定时默认为与输入同目录的 `<原文件主名>_utf8.zip`

输出路径已存在，或与输入为同一路径时，**拒绝覆盖**并非零退出。无 `--force`。

## 虚构演示样例

`examples/` 目录含两份自行构造的虚构 ZIP（另有 `examples/README.md` 说明）：

- `examples/gbk_no_utf8_flag.zip`：GBK 中文文件名、未设 UTF-8 标志
- `examples/utf8_flagged.zip`：已带 UTF-8 标志的中文/ASCII 名

示例：

```bash
python -m zipnamefix list examples/gbk_no_utf8_flag.zip
python -m zipnamefix guess examples/gbk_no_utf8_flag.zip
python -m zipnamefix repack --dry-run examples/gbk_no_utf8_flag.zip
```

## 测试

在仓库根目录：

```bash
python -m pytest tests/ -v
```

若使用本地虚拟环境：

```bash
./venv/bin/python -m pytest tests/ -v
```

验收用虚构夹具由 `tests/make_fixtures.py` 在测试会话开始时自动生成到 `tests/fixtures/`，不含真实业务资料。

## 使用口径与安全默认（请先阅读）

以下口径与首期质检保留意见一致，使用前请知悉：

1. **编码猜测为启发式，可能误判**（含不同候选编码得分相同的情形）。当前同分按候选表次序决胜（`gbk` → `gb18030` → `big5` → `shift_jis` → `cp437`）。不得用于恢复「已被错误解码后再保存」的文件名。
2. **重要归档请先 `--dry-run`**，核对计划写入的 UTF-8 名；也可用 `--encoding` 强制指定源编码。
3. **加密包检测**首期查看 ZIP general purpose bit 0；一旦判定为加密则**整包拒绝且不破解**。常见 ZipCrypto / AES 通常会置该位；未置位的异常形态首期可能漏检。
4. **非 DEFLATE / STORE** 的压缩方法在重打包时**退回 STORE**（解压后内容一致，压缩方法元数据可能改变）。
5. **默认离线**（不把用户文件上传网络）；**默认不覆盖**原包与已存在输出；拒绝路径穿越与同名冲突。

## 首期不做

- RAR / 7z
- 图形界面
- 密码包解密或处理
- `--force` 覆盖已有输出
- 在线服务化、批量目录监视等

## 许可与第三方

- 产品许可：MIT，见仓库根目录 `LICENSE`（Copyright (c) 2026 江展能）
- 运行时无第三方依赖；测试与构建相关说明见 `THIRD_PARTY_NOTICES.md`
