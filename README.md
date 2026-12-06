# mutation-diff

Compare two PIT XML reports and see what your new tests changed.

一个用 Python 编写的小工具：比较两次 Java PIT 变异测试报告，把新增杀死、仍存活及其他状态变化导出为 Markdown 或 JSON。

当前版本：**v0.1.1** · Python **3.10+** · MIT

[安装说明](docs/installation.md) · [版本记录](CHANGELOG.md) · [实际 PIT 案例](examples/java-pit/README.md) · [性能记录](docs/performance.md)

XML 解析、变异体匹配和测试验证的整理见 [学习记录](docs/learning-notes.md)。

## 它解决什么问题？

给 Java 项目补充测试以后，除了看总分，还希望知道：

- 哪些原来没有被杀死的变异体，现在变成了 `KILLED`？
- 哪些变异体两次都为 `SURVIVED`？
- 哪些原来为 `KILLED`，现在变成了其他状态？
- 哪些变异体只出现在其中一份报告里？

## 快速体验

需要 Python 3.10 或以上版本，无需安装第三方依赖，也无需先安装 Java 或 PIT。

在 Windows PowerShell 中，进入项目文件夹后运行：

```powershell
py -3 mutation_diff.py examples/before.xml examples/after.xml
```

保存报告：

```powershell
py -3 mutation_diff.py examples/before.xml examples/after.xml --output reports/comparison.md
```

macOS / Linux 将 `py -3` 替换为 `python3`。

也可以安装后使用 `mutation-diff` 命令。Windows PowerShell 中，在项目目录运行：

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\mutation-diff.exe --version
.\.venv\Scripts\mutation-diff.exe examples/before.xml examples/after.xml
```

运行时仍只使用标准库；安装时 pip 需要下载构建工具。安装、更新、macOS / Linux 命令及常见问题见 [安装说明](docs/installation.md)。现有的源码运行方式可以继续使用。

示例预期结果：

| 项目 | 结果 |
| --- | ---: |
| before 变异体总数 | 3 |
| after 变异体总数 | 3 |
| before 的 KILLED 数量 | 1 |
| after 的 KILLED 数量 | 2 |
| 共同变异体中新增 KILLED | 1 |
| 两次都为 SURVIVED | 1 |
| 从 KILLED 变为其他状态 | 0 |
| 新增 / 消失 | 0 / 0 |

`--output` 可以覆盖已有的结果文件，但不能指向任一输入 XML，包括指向同一文件的路径别名或链接；遇到这种情况返回退出码 `2`，保留原始文件。

上面的 `examples/before.xml`、`examples/after.xml` 和 `examples/filtering/` 是手写的演示数据。示例里的 `demo.Calculator` 不代表仓库包含该 Java 项目；实际执行 PIT 生成的报告见下面的 Java 案例。

## 用实际生成的 PIT 报告验证

仓库包含一个可运行的 [Java 运费计算案例](examples/java-pit/README.md)：保持被测源码不变，只把 JUnit 测试从 1 个补充到 7 个。PIT 1.30.2 的两次原始 XML、比较结果和环境清单均保存在 `examples/java-pit/recorded/`。

| 检查项 | 基线测试 | 补充测试后 |
| --- | ---: | ---: |
| JUnit 测试数 | 1 | 7 |
| 变异体总数 | 6 | 6 |
| `KILLED` | 4 | 6 |
| `SURVIVED` | 2 | 0 |

新增杀死的两条共同身份分别来自金额 `0` 和免运费门槛 `10000` 分的边界条件；没有回退、身份新增或消失。这是用于验证工具的教学案例，不代表大型项目的测试效果。

只读取已提交的报告仍然只需要 Python：

```powershell
py -3 mutation_diff.py examples/java-pit/recorded/before.xml examples/java-pit/recorded/after.xml --fail-on-regression
```

重新运行 Java 测试与 PIT 需要额外的 JDK 和 Maven，步骤见 [案例说明](examples/java-pit/README.md)。复现脚本会核对两次生产源码与编译后字节码的 SHA-256，并在两次执行及身份检查全部通过后保存报告。

## 导出 JSON

Markdown 适合直接阅读；其他脚本需要继续统计或处理结果时，可以选择 JSON：

```powershell
py -3 mutation_diff.py examples/before.xml examples/after.xml --format json --output reports/comparison.json
```

省略 `--output` 时，标准输出只包含 JSON，可以传给其他程序。文件扩展名不会自动切换格式，导出 JSON 时需要指定 `--format json`；不指定时仍输出 Markdown。

输出结构见 [JSON 示例](examples/comparison.json)：

- `schema_version`：当前为 `1`，便于消费结果的脚本识别格式版本。
- `totals.before`、`totals.after`：变异体总数，以及各状态的计数，未出现的状态计数为 `0`。
- `changes`：六类比较结果。共同身份保留 `before` 和 `after` 两条记录；新增、消失的身份各自保留单条记录。
- `indexes` 和 `blocks` 使用数字数组；类名、方法名和测试名称保留原始内容，不套用 Markdown 表格转义。

例如，读取共同身份中新增杀死的数量：

```python
import json
from pathlib import Path

report = json.loads(Path("reports/comparison.json").read_text(encoding="utf-8"))
print(len(report["changes"]["newly_killed"]))
```

## 按类和状态缩小报告范围

报告包含多个类时，可用 `--class` 按完整类名筛选，支持区分大小写的 glob 通配符，例如 `demo.*`。同一参数可以重复，多条类名规则之间为“或”。

```powershell
py -3 mutation_diff.py examples/filtering/before.xml examples/filtering/after.xml --class "demo.Calculator" --status KILLED
```

`--status` 也可以重复，状态名不区分大小写。只要同一身份在 before 或 after 中任一侧具有所选状态，就会保留该身份的两侧记录。因此，`--status KILLED` 同时能看到新增杀死和从 `KILLED` 变为其他状态的回退。

```powershell
py -3 mutation_diff.py examples/filtering/before.xml examples/filtering/after.xml --class "demo.Calculator" --class "demo.Strings" --status survived --status NO_COVERAGE --format json --output reports/selected.json
```

- 多个类名规则之间为“或”，多个状态之间为“或”；类名和状态两组条件之间为“且”。
- 筛选后的统计仅针对选中的身份，不能作为整个项目的总数。Markdown 会显示筛选范围，JSON 增加 `filters` 元信息。
- 没有匹配项时，生成有效的空报告。不传筛选参数时，保持完整报告和原有输出结构。
- 筛选发生在 XML 解析校验之后，不会跳过文件中的格式错误或重复身份。

完整的混合类示例及预期结果见 [筛选示例](examples/filtering/README.md)。

## 在自动检查中发现回退

加上 `--fail-on-regression` 后，如果选中范围内的共同身份从 `KILLED` 变为其他状态，程序仍然生成完整报告，但返回退出码 `1`，便于脚本或 CI 判断。

```powershell
py -3 mutation_diff.py examples/filtering/before.xml examples/filtering/after.xml --class "demo.Calculator" --fail-on-regression --format json --output reports/regression.json
$LASTEXITCODE
```

这份手写示例包含一个回退，因此预期退出码为 `1`。默认不加此参数时，成功生成报告仍返回 `0`。

| 退出码 | 含义 |
| --- | --- |
| `0` | 成功；未启用回退检查，或选中范围内没有回退 |
| `1` | 启用回退检查后，选中范围内存在共同身份从 `KILLED` 变为其他状态 |
| `2` | 参数、输入或文件读写出错 |

类名和状态筛选也会限制回退检查的范围。空选择或只有新增、消失身份时不判定回退；这不等于项目中没有问题。该参数不会运行 PIT、计算变异分数或判断等价变异。

## 使用自己的 PIT 报告

在你的 Maven 项目中，为已有的 PIT 插件配置启用 XML 输出：

```xml
<outputFormats>
    <param>XML</param>
    <param>HTML</param>
</outputFormats>
```

这段配置放在 `pitest-maven` 插件的 `<configuration>` 内，不是完整的 `pom.xml`。具体配置见 [PIT 官方文档](https://pitest.org/quickstart/maven/)。

保留第一次运行生成的 `mutations.xml`，补充测试后再生成第二份，分别传给工具：

```powershell
py -3 mutation_diff.py path/to/before/mutations.xml path/to/after/mutations.xml --output reports/comparison.md
```

两次报告应使用**相同的被测源码、编译环境、PIT 版本及配置**，只改变测试。运行工具本身不会执行 Java 测试。

## 比较规则和范围

- 用源文件、类、方法、方法描述、行号、变异算子、指令索引和代码块匹配变异体。状态和杀死该变异体的测试名称不参与身份匹配。
- “新增杀死”指两次都有的变异体，从非 `KILLED` 状态变成 `KILLED`。只在新报告中出现的变异体单独列为新增。
- 按 `status` 分类，不把 `detected="true"` 直接视为 `KILLED`。
- 状态统计与变化清单不等同于 PIT 官方变异分数；当前不计算分数，也不判断等价变异。
- 修改被测源码、编译器或 PIT 配置可能改变变异体身份，此时新增和消失的项目需要人工判断。
- 重复的变异体身份、无效 XML、未知状态会报告错误，不静默忽略。
- 使用增量 XML 读取并释放已处理节点，记录字典仍保存在内存中。合成数据的读取测量见 [性能记录](docs/performance.md)，大型真实项目和完整导出流程的峰值仍需另外验证。

## 项目结构

```text
mutation-diff/
├── mutation_diff.py             # 读取、匹配、比较和命令行入口
├── examples/
│   ├── before.xml               # 修改测试之前的演示数据
│   ├── after.xml                # 修改测试之后的演示数据
│   ├── comparison.md            # Markdown 示例报告
│   ├── comparison.json          # JSON 示例报告
│   ├── filtering/               # 多类、状态变化和范围筛选示例
│   └── java-pit/                # 可运行 Java 案例及 PIT 原始报告
├── pyproject.toml               # 安装元数据与命令行入口
├── scripts/
│   ├── reproduce_java_pit.py    # 重新生成并校验两份 PIT 报告
│   ├── check_installation.py    # 隔离环境验证安装后的命令
│   └── benchmark_reports.py     # 单份报告的时间与 Python 内存基准
├── tests/
│   ├── test_mutation_diff.py    # XML 解析与比较行为测试
│   ├── test_json_output.py      # JSON 输出与命令行兼容性测试
│   ├── test_filtering.py        # 身份级筛选与组合条件测试
│   ├── test_regression_exit.py  # 自动检查的退出码与范围测试
│   ├── test_real_pit_reports.py # 实际 PIT 报告的解析与比较回归测试
│   ├── test_output_safety.py    # 原始输入的路径与链接保护
│   └── test_streaming_reports.py # 增量读取的格式兼容与尾部校验
├── docs/learning-notes.md       # 报告解析、匹配规则与验证记录
└── LICENSE                     # MIT
```

## 运行测试

```powershell
py -3 -m unittest discover -s tests -v
```

提交代码或更新拉取请求后，GitHub Actions 会在 Python 3.10–3.14 上自动运行同一套测试。触发方式、日志查看及工作流维护见 [自动测试说明](docs/ci.md)。

验证安装后的命令：

```powershell
py -3 scripts/check_installation.py
```

此检查会构建 wheel、创建临时虚拟环境，并从源码目录之外运行已安装的命令；首次运行需要联网获取构建工具。

## 测量报告读取开销

使用可重复生成的合成 XML，分开记录解析时间和 Python 追踪到的内存峰值：

```powershell
py -3 scripts/benchmark_reports.py --sizes 1000 10000 50000 --repeat 3 --output reports/current-benchmark.json
```

可以提供改动前的解析器源码作基线；数据生成、校验方式、实际结果和限制见 [性能记录](docs/performance.md)。这不是完整 CLI 的峰值测量，也不是生产项目性能保证。

## 维护范围

第一版的范围是比较同一份被测源码和配置下的两份 PIT XML，提供可检查的变化清单、筛选和脚本退出码。当前功能与示例已完成，后续以修复实际问题、保持 Python 兼容性和完善必要说明为主。

大型真实项目的完整流程内存测量、等价变异判断及自动生成测试不在当前版本范围内。需要反馈问题时，请附上复现命令、工具版本和可分享的最小 XML，避免提交私有项目的完整报告。

## License

[MIT](LICENSE)
