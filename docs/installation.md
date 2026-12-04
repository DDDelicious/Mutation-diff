# 安装与使用

需要 Python 3.10 或以上版本。工具读取已有 PIT XML，不需要先安装 Java、Maven 或第三方运行库。

## 从源码目录安装

在 GitHub 仓库选择 **Code → Download ZIP**，解压后打开包含 `pyproject.toml` 和 `mutation_diff.py` 的目录。也可以使用已经下载的仓库副本。

建议使用虚拟环境，让这个工具与其他 Python 项目分开。在 Windows PowerShell 中运行：

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\mutation-diff.exe --version
.\.venv\Scripts\mutation-diff.exe --help
```

这些命令不需要激活虚拟环境，也不需要修改 PowerShell 执行策略。安装过程使用 pip 获取构建工具 `setuptools`，因此通常需要联网；安装完成后的报告比较可以离线运行。

macOS / Linux：

```sh
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/mutation-diff --version
.venv/bin/mutation-diff --help
```

当前分发包名为 `pit-mutation-diff`，生成的命令名为 `mutation-diff`。以上命令从本地目录安装，不依赖 PyPI 上有同名项目，也不会把项目发布到 PyPI。

## 运行报告比较

在仓库目录下使用已安装的命令读取真实案例：

```powershell
.\.venv\Scripts\mutation-diff.exe examples/java-pit/recorded/before.xml examples/java-pit/recorded/after.xml --format json --output reports/java-pit.json --fail-on-regression
$LASTEXITCODE
```

预期退出码为 `0`，JSON 中有 2 条 `newly_killed`、没有 `regressed`。输入相对路径以当前终端所在目录为准；在其他目录运行时，使用可执行文件与两份 XML 的绝对路径即可，命令不要求工作目录中有源码。

也可以使用同一虚拟环境的模块入口：

```powershell
.\.venv\Scripts\python.exe -m mutation_diff --version
```

原来的 `py -3 mutation_diff.py ...` 仍然可用，不想安装时直接使用即可。参数、筛选和退出码规则见 [README](../README.md)。

## 更新与卸载

下载或更新源码后，在同一目录、使用原来的虚拟环境重新安装：

```powershell
.\.venv\Scripts\python.exe -m pip install --force-reinstall --no-deps .
```

本地修改源码不会自动改变已安装的副本，需要重新安装。卸载时：

```powershell
.\.venv\Scripts\python.exe -m pip uninstall pit-mutation-diff
```

## 常见问题

| 现象 | 检查方法 |
| --- | --- |
| 提示找不到 `mutation-diff` | 使用上面的虚拟环境可执行文件路径；只有激活环境或将其脚本目录加入 `PATH` 后，才能省略路径。 |
| 安装时下载失败 | 检查联网状态与 pip 的索引配置；工具运行无第三方依赖，但构建环境需要下载 setuptools。 |
| 提示找不到 XML | 输入路径相对于当前工作目录；检查文件位置、引号和后缀。 |
| 输出提示会覆盖输入 | 给 `--output` 换一个独立结果文件，不要使用原始 XML、路径别名或它的链接。 |
| 退出码为 `1` | 启用了 `--fail-on-regression`，且选中范围中有共同身份从 `KILLED` 变为其他状态；报告仍会生成。 |
| 退出码为 `2` | 检查标准错误中的参数、格式或文件读写错误，不要当作测试回退。 |

`--version` 显示工具版本；JSON 的 `schema_version` 表示输出格式版本，两者用途不同。

## 验证安装流程

在源码目录运行：

```powershell
py -3 scripts/check_installation.py
```

脚本会构建 wheel、在临时虚拟环境中离线安装该 wheel，再从仓库之外验证真正安装后的命令。它检查命令入口、版本、JSON / Markdown、筛选、输入保护和退出码；临时环境结束后自动清理，不会安装到全局 Python。

打包元数据与命令入口使用 [setuptools 的 pyproject.toml 配置](https://setuptools.pypa.io/en/stable/userguide/pyproject_config.html)，构建过程使用 [pip wheel](https://pip.pypa.io/en/stable/cli/pip_wheel/)。
