# 自动测试

工作流位于 [`.github/workflows/tests.yml`](../.github/workflows/tests.yml)。向仓库推送代码、打开或更新拉取请求时，GitHub Actions 会自动运行测试；也可以从 Actions 页面手动启动。

## 检查的环境

工作流在 `ubuntu-latest` 上分别使用 Python 3.10、3.11、3.12、3.13 和 3.14，覆盖项目声明的最低版本和后续版本。每个版本独立运行，某个版本失败时，其余版本仍会继续执行，方便判断问题是否与版本有关。单个任务的超时时间为 5 分钟。

项目只使用 Python 标准库，无需安装第三方依赖。每个任务运行同一条命令：

```text
python -m unittest discover -s tests -v
```

随后运行安装检查：

```text
python scripts/check_installation.py
```

它使用 pip 构建 wheel，再将该 wheel 离线安装到临时虚拟环境，从仓库目录之外检查真实命令入口、版本、两种输出和退出码。构建时会下载 setuptools；项目仍没有第三方运行依赖。这样可以发现“源码测试通过，但安装后缺少模块或命令入口”的问题。

测试文件放进 `tests/` 后，会随现有测试一起被发现，不需要逐个登记到工作流。

增量 XML 读取的回归测试还会检查根下直接记录、命名空间、未知包装节点、重复身份和文件尾部错误。**Check benchmark runner** 另用 25 条合成记录检查测量脚本，将当前模块同时作为基线，验证两条执行路径的结果一致。它不比较版本优劣、不设置性能阈值。

较大的合成基准单独执行，避免把机器负载造成的耗时波动变成 CI 的失败条件；测量方法见 [性能记录](performance.md)。

其中 `test_real_pit_reports.py` 读取仓库已保存的 Java/PIT 原始报告，检查解析、身份匹配、输出和快照完整性。这套工作流只运行 Python，不会安装 JDK、运行 Maven 或重新生成 PIT 报告；完整生成过程由 [Java 案例的复现脚本](../examples/java-pit/README.md) 单独执行。

## 查看一次运行

1. 打开仓库的 **Actions** 页面，选择 **Python tests**。
2. 找到对应提交或拉取请求的运行记录。
3. 展开某个 Python 版本的任务，查看 **Run tests**、**Check installed command** 或 **Check benchmark runner** 日志中的错误信息。

本地测试通过只说明本地环境中的执行结果。工作流提交后，需要查看该提交的实际运行记录，才能确认五个云端环境是否全部通过。全部通过表示当前测试在这些环境中成立，不能替代真实项目报告和更大规模数据的验证。

## 工作流的维护

工作流只申请读取仓库内容的权限，检出代码后不保留写入凭据，不需要配置密钥，也不执行部署。

两个官方 Action 均固定到完整提交 SHA，旁边的注释标明所对应的发布版本：

- [`actions/checkout` v7.0.1](https://github.com/actions/checkout/releases/tag/v7.0.1)：`3d3c42e5aac5ba805825da76410c181273ba90b1`。
- [`actions/setup-python` v7.1.0](https://github.com/actions/setup-python/releases/tag/v7.1.0)：`6d4fd22b20465ccc0f7354476588e8df7c9ca0e0`。

升级时应核对官方发布记录和标签对应的提交，再一起更新 SHA 与版本注释。Python 版本的写法与安装方式见 [`setup-python` 官方说明](https://github.com/actions/setup-python/blob/main/README.md)，可安装的发行版本见 [官方版本清单](https://github.com/actions/python-versions/blob/main/versions-manifest.json)。
