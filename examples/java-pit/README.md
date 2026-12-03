# 从 Java 测试实际生成 PIT 报告

这是用于验证 `Mutation-diff` 的教学案例，不是生产项目。`ShippingCalculator` 按订单金额和会员状态计算运费，金额单位均为分：负数报错，满 `10000` 免运费，其余订单会员收 `500`、非会员收 `1000`。

两份报告都由实际执行 Java 测试和 PIT 生成。`baseline` 使用 1 个普通订单用例；`enhanced` 保留该用例，并补充零值、负数、免邮临界值和会员用例，共 7 个。两次使用同一份生产源码，仅切换测试目录。

## 已记录的结果

| 检查项 | baseline / before | enhanced / after |
| --- | ---: | ---: |
| 通过的 JUnit 测试 | 1 | 7 |
| 变异体总数 | 6 | 6 |
| `KILLED` | 4 | 6 |
| `SURVIVED` | 2 | 0 |

比较得到共同身份中新增杀死 **2** 个，回退、新增身份和消失身份均为 **0**。这说明本例补充的测试发现了两个原先存活的变异体，不能据此推断其他项目的测试质量。

边界用例特别关注 `0` 和 `10000`：把 `< 0` 改成 `<= 0` 会错误拒绝零金额；把 `>= 10000` 改成 `> 10000` 会在恰好达到免邮金额时仍收运费。普通小额订单无法区分这些变化。

原始输出与对比结果：

- [before.xml](recorded/before.xml)、[after.xml](recorded/after.xml)：PIT 实际生成的 XML。
- [comparison.md](recorded/comparison.md)、[comparison.json](recorded/comparison.json)：由 `Mutation-diff` 读取上述报告后生成。
- [manifest.json](recorded/manifest.json)：工具版本、真实测试数量、状态计数，以及源码、字节码和原始报告的 SHA256。

## 只读取现有快照

已有快照的比较只需要 Python 3.10 或以上版本，不需要 Java 或 Maven。在仓库根目录运行：

```powershell
py -3 mutation_diff.py examples/java-pit/recorded/before.xml examples/java-pit/recorded/after.xml
```

加上 `--format json` 可以读取结构化结果。macOS / Linux 将 `py -3` 替换为 `python3`。

## 完整复现

需要 JDK 21 和 Maven 3.9，并确保 `JAVA_HOME` 指向该 JDK。首次运行时 Maven 会下载插件与测试依赖，需要联网。

本次记录使用的固定版本见 [pom.xml](pom.xml) 和 manifest：

| 工具 | 版本 |
| --- | --- |
| Java | OpenJDK 21.0.12.1 |
| Maven | 3.9.16 |
| 编译目标 | Java 17 |
| PIT | 1.30.2 |
| PIT JUnit 5 插件 | 1.2.3 |
| JUnit Jupiter | 5.14.5 |
| Maven Compiler 插件 | 3.16.0 |
| Maven Surefire 插件 | 3.6.1 |

在仓库根目录运行：

```powershell
py -3 scripts/reproduce_java_pit.py
```

如果 Maven 不在 `PATH` 中，传入自己的可执行文件路径：

```powershell
py -3 scripts/reproduce_java_pit.py --maven "C:\path\to\apache-maven\bin\mvn.cmd"
```

默认更新本目录的 `recorded/`。如果希望保留已提交的快照，把新结果放到另一个目录：

```powershell
py -3 scripts/reproduce_java_pit.py --output-dir reports/java-pit-check
```

`--maven` 和 `--output-dir` 可以组合使用。相对输出路径以当前工作目录为准，不能放在 Java 项目的 `target/` 中，因为每轮都会执行 `clean`。

脚本依次执行两套测试和 PIT，在两次运行之间比较生产源码与 `ShippingCalculator.class` 的 SHA256，确保只改变测试。它还检查两份报告的身份集合一致、没有回退，并存在新增杀死；两轮都成功且检查通过后，才更新输出目录中的报告和 manifest。

重跑时，XML 的记录顺序或 `killingTest` 选择可能变化，因此不要求新 XML 与已提交快照逐字节相同。应关注身份集合、状态变化和测试结果；manifest 中的报告 SHA256 用于核对它所对应的那一次输出，而不是要求所有环境生成同一份字节流。
