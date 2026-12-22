# oil-content-plan

给一个技术、产品或 AI 视频选题（或一篇文章），先说清观众要学会什么，再比较同一核心主张下的不同讲法。默认全平台共用一个标题方向和一段开场，平台差异放在备注；没有可比历史记录时会明说「把握未知」。定题后可冻结拍前判断并持续做发后复盘校准。

## 安装

### 让 Agent 安装

把下面这句话直接发给你的 AI 编程 Agent：

> 请帮我安装 `https://github.com/oil-oil/oil-media-skills` 仓库里的 `oil-content-plan` Skill。

### 命令行安装

```bash
npx skills add oil-oil/oil-media-skills --skill oil-content-plan
```

## 快速开始

1. **先在对话里试一次**

> 从 0 到 1 理解 UX 怎么讲？先跳过建库，帮我比较两个开场，说明观众能学到什么。

跳过建库时，直接比较讲法和演示案例，历史把握标为未知，不运行基线脚本，也不写台账。见 [输出示例](references/example-output.md)。

2. **用合成数据试跑**（可选）

`<skill-dir>` 是安装目录，Windows 把 `python3` 换成 `py -3`。示例写入同级独立目录，名称自动加 `-demo`。

```bash
python3 <skill-dir>/scripts/init_workspace.py --data-dir ~/.oil-content-plan --with-demo
python3 <skill-dir>/scripts/angle_baseline.py --data-dir ~/.oil-content-plan-demo --tier B --task UX改版 --opening 对比 --window D7 --as-of "2026-06-20T00:00:00+08:00"
```

3. **需要记录自己的选题时再建库**

```bash
python3 <skill-dir>/scripts/init_workspace.py --platforms xiaohongshu,douyin --snapshot-root exports --dry-run
```

核对后去掉 `--dry-run`。两端脚本按 `--data-dir`、`OIL_CONTENT_PLAN_HOME`、`~/.oil-content-plan` 的顺序选目录。快照放在此例的 `exports/` 下。

例如小红书在北京时间 6 月 1 日 18 点发布《删除还是撤销》，在 `post-map.csv` 追加 `xiaohongshu,2026-06-01 18:00,删除还是撤销,EP01,B`，在 `angle-labels.csv` 追加 `EP01,UX改版,待办清单,对比`。跨平台同一期沿用 EP01。实际数据要按相同片龄留存快照。

## 目录结构

- `SKILL.md`：公开评估引擎与全平台共用策划规范。
- `scripts/init_workspace.py`：首次初始化个人数据目录与可选脱敏示例。
- `scripts/angle_baseline.py`：只读读取个人快照与标签，按固定片龄窗口输出同题基线 JSON。
- `scripts/score_topic.py`：保留标题截断长度预览（`--visible-title`）的兼容入口。
- `references/`：案例策划手册、对标拆解、证据口径、复盘流程与脱敏示例模板。

## 与相邻 Skill 的分工

- `oil-video-script`：把定好的核心主张与讲法写成逐字口播稿；不做选题对比与发后数据校准。
- `xhs-check`：负责成片发前合规与限流风险预检；本 Skill 只在策划阶段做轻量避坑提醒。

## 兼容性与能力边界

- **运行依赖**：Python 3.10+ 标准库，零外部依赖，无需 API Key 或联网。
- **平台验证状态**：已在 macOS 实测通过；Windows / Linux 为纯标准库代码兼容，尚未实机验证。
- **判断边界**：仅基于本地已标注快照提供历史基线描述，不做流量预测，也不替代人工复核画面、投放或平台政策变化。复算口径见 [references/evidence-and-validation.md](references/evidence-and-validation.md)。

## 数据与隐私边界

- 引擎目录只读，不包含任何真实创作者的私密数据或后台明细。
- 你的 `profile.json`、`angle-labels.csv`、`post-map.csv`、`feedback-ledger.md`、`calibration-cases.md` 和 `snapshots/` 由随附脚本在本地读写，脚本不上传数据。宿主 Agent 可能读取指定的创作规范、台账和快照，是否离开设备取决于宿主设置。只授权本次需要的文件。
- `init_workspace.py` 支持 `--dry-run` 预览，且默认不覆盖已存在文件（`--force` 仅重写正式配置，保留 CSV、台账和反例笔记）。

## 测试与排查

运行自带单元测试：

```bash
# macOS / Linux
python3 -B -m unittest discover -s <skill-dir>/tests -v

# Windows (PowerShell / cmd)
py -3 -B -m unittest discover -s <skill-dir>/tests -v
```

常见问题：
- `profile.json` JSON 语法错误时，`angle_baseline.py` 会返回退出码 `2` 并指出文件路径，修正 JSON 后重跑即可。
- 示例目录非空时，请换一个新的 `--data-dir`。示例快照根仅接受目录内相对路径。
