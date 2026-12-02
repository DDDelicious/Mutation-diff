# 类名与状态筛选示例

这里的两份 XML 是手动设计的演示数据，不代表真实 Java 项目或测试成绩。

| 类 | 指令索引 | before | after | 含义 |
| --- | ---: | --- | --- | --- |
| `demo.Calculator` | 1 | SURVIVED | KILLED | 共同身份中的新增杀死 |
| `demo.Calculator` | 2 | KILLED | SURVIVED | 共同身份发生回退 |
| `demo.Strings` | 3 | SURVIVED | SURVIVED | 仍存活 |
| `demo.Strings` | 4 | NO_COVERAGE | KILLED | 共同身份中的新增杀死 |
| `demo.Legacy` | 5 | KILLED | 不存在 | 消失身份 |
| `demo.NewFeature` | 6 | 不存在 | KILLED | 新增身份 |

筛选 `demo.Calculator` 中任一侧为 `KILLED` 的身份：

```powershell
py -3 mutation_diff.py examples/filtering/before.xml examples/filtering/after.xml --class "demo.Calculator" --status KILLED --output examples/filtering/calculator.md
py -3 mutation_diff.py examples/filtering/before.xml examples/filtering/after.xml --class "demo.Calculator" --status KILLED --format json --output examples/filtering/calculator.json
```

预期 before 和 after 各保留 2 个变异体；新增杀死 1 个、回退 1 个，没有新增或消失身份。生成结果分别见 [Markdown](calculator.md) 和 [JSON](calculator.json)。

两个方向的状态变化都会保留，因为状态条件匹配任一侧，而不是分别把每份报告中的非 `KILLED` 记录删除。

## 检查回退退出码

```powershell
py -3 mutation_diff.py examples/filtering/before.xml examples/filtering/after.xml --class "demo.Calculator" --fail-on-regression --format json --output reports/regression.json
$LASTEXITCODE
```

预期结果是：报告正常写入，退出码为 `1`，因为索引 2 从 `KILLED` 变成 `SURVIVED`。将类名改为 `demo.Strings` 后退出码为 `0`；该类的共同身份没有从 `KILLED` 回退。
