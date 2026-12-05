# 报告读取的内存与时间测量

读取 PIT XML 后，需要按身份保存 `Mutation` 记录。原先使用 `ElementTree.parse`，解析过程中既有完整 XML 树，又有转换后的记录字典。这里优化的是这部分额外 XML 树开销。

## 读取方式

现在使用 `iterparse` 的 `start` / `end` 事件读取 XML，等一条根下的 `<mutation>` 完整结束后才读取字段。提取记录后，从父节点移除并清空该 XML 元素，避免根继续引用已处理的记录。

字段不能在自己的 `end` 事件时立即清空，否则读取父 `<mutation>` 时会丢失指令索引、代码块或测试名称。未知包装节点中的嵌套 `<mutation>` 仍然忽略，和原来的直接子节点规则一致；没有提前返回，文件末尾的 XML 错误仍然会报告。

文件使用上下文管理器关闭，兼容 Python 3.10，不依赖较新版本才提供的迭代器关闭接口。行为依据见 [ElementTree 官方说明](https://docs.python.org/3.10/library/xml.etree.elementtree.html#xml.etree.ElementTree.iterparse)。

## 复现基准

在仓库根目录运行，只测当前解析器：

```powershell
py -3 scripts/benchmark_reports.py --sizes 1000 10000 50000 --repeat 3 --output reports/current-benchmark.json
```

脚本生成合成 PIT 格式 XML，不运行 Java，也不把合成数据当成真实项目报告。每条记录具有唯一身份，测量前会先生成文件，文件生成时间不计入解析时间。

若要与本次改动之前的完整树解析对比，下载固定提交中的 [mutation_diff.py](https://raw.githubusercontent.com/DDDelicious/Mutation-diff/c08f80e83825d1150b1bf78b69e02cd704d13e20/mutation_diff.py)，保存为 `reports/baseline-c08f80e.py`，然后运行：

```powershell
py -3 scripts/benchmark_reports.py --sizes 1000 10000 50000 --repeat 3 --baseline reports/baseline-c08f80e.py --output reports/parser-benchmark.json
```

`--baseline` 会导入并执行指定 Python 文件，只使用自己检查过的源码文件。基线文件应与上述固定提交一致；原始文件 SHA-256 为 `2a9571636dda7ef6d3647d4d240c30268d9075a57d64798dca83a80fcfe22d10`。

## 测量口径

- 每个样本、每轮测量使用独立子进程，模块导入和输入生成不计时。
- 正常运行计时与开启 `tracemalloc` 的峰值测量分开，避免把追踪器开销当作正常运行时间。
- 峰值表示 Python 追踪到的内存分配，不是整个进程的 RSS。接口含义见 [tracemalloc 官方说明](https://docs.python.org/3.10/library/tracemalloc.html#tracemalloc.get_traced_memory)。
- 比较记录总数和完整内容摘要，确保没有靠遗漏记录降低内存；只比较数量不足以发现字段丢失。
- JSON 保留每轮结果、中位数、输入与解析器源码哈希，便于检查同一次实验使用的数据。

## 实际测量结果

环境为 Windows AMD64、CPython 3.11.9，每种规模、每个解析器各运行 3 个独立样本。基线来自提交 `c08f80e`；当前为 `0.1.1` 的增量读取实现。逐轮数值、输入和源码哈希见 [原始 JSON](benchmarks/parser.json)。

| 合成记录数 | XML 大小 | 完整树峰值 | 增量读取峰值 | 峰值减少 | 完整树耗时 | 增量读取耗时 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 0.42 MiB | 3.11 MiB | 1.02 MiB | 67.1% | 0.015 s | 0.020 s |
| 10,000 | 4.22 MiB | 31.04 MiB | 8.62 MiB | 72.2% | 0.145 s | 0.194 s |
| 50,000 | 21.16 MiB | 156.33 MiB | 43.52 MiB | 72.2% | 0.882 s | 1.014 s |

表中数值取 3 次测量的中位数，内存为 `tracemalloc` 追踪到的 Python 分配峰值。两种实现对三个规模的完整记录摘要均一致。

这次改动主要降低额外 XML 树的内存。在 5 万条记录上，峰值减少约 72%，正常读取耗时却增加约 15%；不能把它描述为速度提升。额外事件处理、节点移除等工作会带来开销，具体耗时仍受环境影响。

脚本按规模依次测当前实现和基线，没有随机交替顺序；文件缓存和后台负载也未完全控制。这组结果用于说明本次改动的取舍，不是严格受控的性能排名。

## 适用边界

记录字典仍然随变异体数量增长，因此这不是常量内存算法。比较两份报告、排序以及 Markdown / JSON 导出仍然在内存中进行，本基准只测单份报告的读取，不代表完整命令的峰值。

重复读取会受到操作系统文件缓存、后台进程、Python 版本和机器环境影响。时间可能有波动，内存减少也不代表必然运行更快；CI 不设置固定的性能通过阈值。大型真实业务项目仍需要另行验证。
