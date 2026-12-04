# 码名匣（APP-2026-ZN）第三方许可说明

本说明列出本机命令行原型的运行依赖、测试依赖与构建声明及其许可证。版本与许可证信息以质检环境与本机已安装包元数据、以及 PyPI / 项目随附 LICENSE 可核验结果为准。若后续变更依赖，须重新核验后再更新本说明。

产品开源许可已确认采用 MIT License，详见仓库根目录 LICENSE；权利人江展能，年份 2026。

本说明不是法律意见。分发或再分发时，仍应核对各软件包随附的许可文本。

## 1. 产品运行依赖

**运行时无第三方依赖。**

- `requirements.txt` 为空依赖列表（仅注释说明）
- `pyproject.toml` 中 `dependencies = []`，`requires-python = ">=3.13"`
- 产品包仅使用 Python 3.13+ 标准库（如 `zipfile` / `argparse` / `pathlib` / `struct` / `zlib` 等）
- 不引入额外的第三方 ZIP 文件名编码库；运行时仅用标准库

Python 标准库遵循 PSF License，可商用，与本产品 MIT 许可兼容。

## 2. 测试依赖（仅供测试，不是运行必要依赖）

`requirements-dev.txt` 与 `pyproject.toml` 的 optional-dependencies `dev` 引入 `pytest>=8.0`，**仅用于本机测试**，不进入产品运行路径。

质检环境核验到 **pytest 9.2.0**。下列传递依赖版本与许可，以该环境已安装包的 `License` / `License-Expression` 元数据及随附 LICENSE 文件为准，并与 PyPI 对应发行元数据交叉核对：

| 软件包 | 核验版本 | 许可证 | 核验来源 |
| --- | --- | --- | --- |
| pytest | 9.2.0 | MIT | 安装元数据 `License-Expression: MIT`；随附 `licenses/LICENSE`；[PyPI pytest 9.2.0](https://pypi.org/project/pytest/9.2.0/) |
| iniconfig | 2.3.1 | MIT | 安装元数据 `License-Expression: MIT`；随附 LICENSE；[PyPI iniconfig](https://pypi.org/project/iniconfig/) |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | 安装元数据 `License-Expression: Apache-2.0 OR BSD-2-Clause`；随附 `LICENSE` / `LICENSE.APACHE` / `LICENSE.BSD`；[PyPI packaging 26.4](https://pypi.org/project/packaging/26.4/) |
| pluggy | 1.7.0 | MIT | 安装元数据 `License: MIT` 与 OSI MIT 分类器；随附 LICENSE；[PyPI pluggy 1.7.0](https://pypi.org/project/pluggy/1.7.0/) |
| Pygments | 2.21.0 | BSD-2-Clause | 安装元数据 `License-Expression: BSD-2-Clause`；随附 LICENSE；[PyPI Pygments 2.21.0](https://pypi.org/project/Pygments/2.21.0/) |

依赖关系（pytest 直接要求）：`iniconfig`、`packaging`、`pluggy`、`Pygments`。上述传递包在核验环境中**无再一层运行传递依赖**。

测试依赖不得当作产品运行的必要组成，也不应扩大为未核验的产品依赖。

## 3. 构建系统（不是运行时依赖）

`pyproject.toml` 的 `[build-system]` 声明：

- `requires = ["setuptools>=68"]`
- `build-backend = "setuptools.build_meta"`

**setuptools 仅为构建（build-system）所用，不是产品运行时依赖。** 本机以 `python -m zipnamefix` 直接运行源码树时，不需要先通过 setuptools 安装才能使用 CLI。若自行打包分发 wheel/sdist，请按当时所用 setuptools 版本核验其许可（setuptools 通常为 MIT）。

## 4. 其他说明

- 不要把虚拟环境目录（如 `venv/`）中的软件包拷贝进仓库来代替上述声明。
- 以后新增产品依赖，须在引入前核验许可，不得把未核验许可写成可商用。
- 版权和商标登记由权利人本人办理，不由本说明代为完成。
