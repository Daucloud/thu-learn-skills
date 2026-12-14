# THU Learn Skills

[English](README.en.md) · 非官方清华网络学堂 Skill，面向 Codex。课程资料和任务状态保存在本机，宿主 Agent 负责读题、生成文件与复核。

> **0.1 预览版**：已做离线回归测试。尚未验证真实账号登录、网络学堂页面兼容性或真实提交。先用离线演示或只读同步试用。

## 安装

需要 Git、Python 3.11+ 和 [uv](https://docs.astral.sh/uv/)。在 macOS / Linux 终端执行：

```sh
git clone https://github.com/Daucloud/thu-learn-skills.git
cd thu-learn-skills
python3 scripts/install.py
.venv/bin/learnx doctor
```

脚本使用锁文件创建本地环境，将仓库链接到 Codex 的 skills/thu-learn，不覆盖已有安装。保留此目录，更新用 git pull --ff-only 后重新运行安装脚本。其他支持 SKILL.md 的宿主可传 --skills-dir 指向技能目录；尚未做跨宿主实测。卸载只需移除安装时创建的符号链接。

## 先离线试用

下面的命令创建独立的模拟缓存，最后一条命令可以看到需要教材图 15.3 的题目。没有真实登录或提交。

```sh
demo_dir="$(.venv/bin/python scripts/demo.py)"
LEARNX_HOME="$demo_dir" .venv/bin/learnx hw list --pending
LEARNX_HOME="$demo_dir" .venv/bin/learnx hw show astro-1
```

## 连接网络学堂

在仓库目录运行 `.venv/bin/learnx auth login --user 学号`，在本机终端完成认证。登录由 [thu-cli](https://github.com/zhenghaozhi/thu-cli) 处理，会预热该工具支持的校园服务。每个账号使用独立的 LEARNX_HOME，默认为 ~/LearnX。打开新 Codex 会话：

- `$thu-learn 同步课程，按截止时间列出本周作业。`
- `$thu-learn 把我指定的教材目录关联到天文学，记住以后保留 Markdown 和 PDF。`
- `$thu-learn 沿用上次格式完成德语作业，先让我检查 Word 文件。`

联网读取用 sync、hw prepare 和 feedback sync。其余常用入口：

```sh
.venv/bin/learnx sync --materials
.venv/bin/learnx course list
.venv/bin/learnx hw list --pending --due-within 7d
.venv/bin/learnx hw prepare ID
.venv/bin/learnx hw show ID
.venv/bin/learnx artifact register ID /absolute/path/to/output/result.pdf --reviewed
.venv/bin/learnx submit preview ID
```

将 ID 换为学堂作业 ID。prepare 返回本地目录、原题、历史成品及课程记忆位置；按 [课程工作区](workflows/course.md) 配置。勿把真实课程目录放入本仓库。宿主模型可能接收其读取的内容。

## 提交边界

只支持个人、在线、截止前、单附件首次提交，不支持覆盖或要求另填正文的任务。--reviewed 是操作者的复核声明，CLI 不判断答案正误。preview 不上传；execute 会真实写入，指纹绑定题目、账户和文件，不代表本人授权。按 [提交流程](workflows/submit.md) 使用。未知结果只运行 submit verify ID，核验前不会重发。页面布局变化可能阻止准备或核验。状态、历史哈希和回执保存在本地，文件版本由 Agent 用不同文件名保留。

自动化由[宿主调度和 Skill 约定](workflows/automation.md)执行，不安装后台服务，课程策略不是系统级权限隔离。默认不自动提交。请遵循课程规定。

## 开发

```sh
uv sync --frozen
uv run --frozen pytest -q
uv run --frozen ruff check .
uv run --frozen ruff format --check .
```

SDK 固定到 [cee1f1a](https://github.com/zhenghaozhi/thu-cli/commit/cee1f1a998acc0d7e01f62f07d29d22810a25053)，通过 uv 安装。附件分区参考 [thu-learn-lib](https://github.com/robertying/thu-learn-lib) 的页面协议。MIT，第三方依赖保留各自许可。
