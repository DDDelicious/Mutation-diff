# 第一天：运行项目，完成第一次 GitHub 提交

今天完成一个小闭环：在本地运行工具，理解主要代码，保存一个 Git 版本，再上传到 GitHub。

项目文件已经生成在：

```text
C:\Users\Lenovo\OneDrive\Desktop\github\mutation-diff
```

下文使用 Windows PowerShell。每个代码框按顺序执行；遇到红色错误先停在该步，不要继续执行后面的命令。

## 1. 打开项目并检查环境

打开 Windows PowerShell，复制执行：

```powershell
cd 'C:\Users\Lenovo\OneDrive\Desktop\github\mutation-diff'
py -3 --version
git --version
```

这台电脑已确认安装 Python 3.11.9 和 Git 2.52.0；Codex 自带环境可能显示另一版本，同样可以使用。

`cd` 是切换当前文件夹。后面的命令都在这个项目文件夹里执行。

## 2. 先把工具跑起来

```powershell
py -3 mutation_diff.py examples/before.xml examples/after.xml
```

含义：让 Python 执行 `mutation_diff.py`，把 before 和 after 两份 XML 的路径交给程序。

终端会显示 Markdown 报告。示例中：

- before 和 after 各有 3 个变异体。
- `KILLED` 从 1 个变成 2 个。
- 共同变异体中有 1 个新增 `KILLED`，有 1 个仍为 `SURVIVED`。

变异测试会给被测代码制造微小变化。如果已有测试能发现变化，就称为杀死该变异体。此工具只比较结果，不负责运行 Java 或 PIT。

把报告保存成文件：

```powershell
py -3 mutation_diff.py examples/before.xml examples/after.xml --output reports/comparison.md
```

用编辑器打开 `reports/comparison.md` 即可查看。项目也附有 `examples/comparison.md` 作为已生成的参考结果。

## 3. 理解今天的代码是怎样写出来的

用 VS Code 或其他文本编辑器打开 `mutation_diff.py`。暂时只按下面顺序阅读，不要求一次记住全部语法。

### 第一部分：把一个变异体表示为数据

`Mutation` 保存类名、方法、行号、变异算子、指令索引和状态。

同一行代码可能存在多个变异体，所以不能只用行号匹配。`.key` 把身份字段组成一个元组，不把会变化的 `status` 或 `killing_test` 放进去。

### 第二部分：从 XML 读取数据

`load_report` 用 Python 标准库 `xml.etree.ElementTree` 读取 XML，返回字典：

```python
# 概念示意；实际实现见 mutation_diff.py
report[mutation.key] = mutation
```

字典可以理解成“用身份查找变异体”的表。读取时发现重复身份会报错，防止后面的条目悄悄覆盖前面的条目。

### 第三部分：比较两张表

`compare_reports` 先找到两次都有的身份，再比较状态。新增杀死的核心判断是：

```python
old.status != "KILLED" and new.status == "KILLED"
```

只在 after 出现的变异体单独列为新增，不混进“原有变异体被新测试杀死”的统计。

### 第四部分：把结果交给用户

`render_markdown` 把数据变成表格和清单；`main` 负责接收命令行参数、调用前面的函数，以及把结果显示或写入文件。

整体顺序是：

```text
接收两个文件路径 → 读取 XML → 按身份匹配 → 比较状态 → 生成 Markdown
```

想做一个小练习，可以复制 after.xml 为另一个文件，把第二个变异体的 `status="SURVIVED"` 改成 `status="KILLED"`，再运行对比，观察新增杀死数是否从 1 变为 2。用于演示时也同步把 `detected` 改为 `true`。练习结束后不要把临时数据混入第一次提交。

## 4. 运行测试

```powershell
py -3 -m unittest discover -s tests -v
```

出现 `OK` 表示测试通过。测试会检查身份匹配、状态变化、错误输入和命令行导出等行为。

## 5. 在本地保存第一次提交

先理解三个词：

- 工作目录：你正在编辑的文件。
- 暂存区：你选择放进下一次提交的文件内容。
- commit：保存在本机 Git 历史中的一个版本，包含说明和作者信息。

先在这个新文件夹启用 Git：

```powershell
git init -b main
git config --get user.name
git config --get user.email
git status
```

`main` 是分支名。后两条配置命令只查看作者信息；这台电脑已配置作者。邮箱需要是 GitHub 账号关联的邮箱，或在 [GitHub 邮箱设置](https://github.com/settings/emails) 中显示的 noreply 邮箱，才能正确关联贡献。

如果作者信息缺失或不正确，只在本项目配置。将下面中文内容替换成自己的实际值后再执行：

```powershell
git config user.name "你的GitHub用户名"
git config user.email "你的GitHub关联邮箱或noreply邮箱"
```

选择文件并预览：

```powershell
git add .
git diff --cached --stat
```

`git add .` 把当前文件夹的新增和修改放进暂存区；`.gitignore` 会排除临时报告、缓存等内容。`git diff --cached --stat` 列出本次要提交的文件和改动数量。

确认文件列表符合预期后，保存版本：

```powershell
git commit -m "feat: add PIT mutation report comparison CLI"
git log -1 --oneline
git status
```

说明的意思是“增加 PIT 变异报告对比命令行工具”。正常会看到一条提交记录，最后显示 `nothing to commit, working tree clean`。

**此时只保存在本机，还没有上传 GitHub。**

## 6. 在 GitHub 创建空仓库

浏览器登录你的 GitHub 账号，打开：

[创建 mutation-diff 仓库](https://github.com/new?name=mutation-diff&description=Compare%20two%20PIT%20XML%20reports%20and%20see%20what%20your%20new%20tests%20changed)

设置：

1. Owner：`DDDelicious`。
2. Repository name：`mutation-diff`。
3. Description：`Compare two PIT XML reports and see what your new tests changed.`
4. Visibility：`Public`，这样别人可以看到和使用。
5. README、.gitignore、License 都不要在网页上初始化，本地已经有了。
6. 点击 `Create repository`。

## 7. 上传本地提交

空仓库创建成功后，回到刚才的 PowerShell：

```powershell
git remote add origin https://github.com/DDDelicious/mutation-diff.git
git remote -v
git push -u origin main
```

`origin` 是这个远程仓库的简称；`push` 才是上传。`-u` 记住当前分支对应的远程分支，以后可以直接运行 `git push`。

如果 Git Credential Manager 打开浏览器登录窗口，按页面提示用自己的账号登录并授权。登录操作在 GitHub / Git Credential Manager 中完成，无需把密码或 token 发到聊天里。

如果只出现命令行密码提示或报错，先停在这里，保留错误文字以便继续排查。

上传成功后刷新：

[你的 mutation-diff 仓库](https://github.com/DDDelicious/mutation-diff)

应当可以看到 README、Python 代码、示例和测试文件。点击提交记录可以看到今天的提交说明。

本地还可以核对：

```powershell
git status -sb
```

正常应显示 `main...origin/main`，没有待提交文件或 ahead 提示。

## 8. 明天怎样继续

开始修改前：

```powershell
git pull --ff-only
```

完成一个小改进，运行测试，然后：

```powershell
py -3 -m unittest discover -s tests -v
git diff
git add .
git diff --cached --stat
git commit -m "docs: clarify the report comparison example"
git push
```

最后两步的说明应当按实际工作填写。上面的说明只适用于确实改进了报告示例的文档。

明天可以先把演示换成自己熟悉的小 Java 项目真实产生的 PIT 报告，这样就能验证工具对实际工作有没有帮助。

## 官方参考

- [PIT Maven 配置](https://pitest.org/quickstart/maven/)
- [把本地代码上传 GitHub](https://docs.github.com/en/migrations/importing-source-code/using-the-command-line-to-import-source-code/adding-locally-hosted-code-to-github?platform=windows)
- [Git Credential Manager 登录说明](https://docs.github.com/en/get-started/git-basics/caching-your-github-credentials-in-git?platform=windows)
