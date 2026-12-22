# oil-video-script

将已定选题、文章或实测素材写成自然、去 AI 腔的视频口播稿。支持先用 3–5 份过往视频字幕完成「个人风格建档（Style Onboarding）」，再通过「语音口喷初稿 + `check_script.py` 程序快检 + 8 维度盲审收口」产出贴近本人说话习惯的逐字稿。

## 安装

### 让 Agent 安装

把下面这句话直接发给你的 AI 编程 Agent：

> 请帮我安装 `https://github.com/oil-oil/oil-media-skills` 仓库里的 `oil-video-script` Skill。

### 命令行安装

```bash
npx skills add oil-oil/oil-media-skills --skill oil-video-script
```

## 快速开始

1. **先在对话里试一次**
   - 「把这篇实测笔记写成 3 分钟自然口播稿，先交纯口播。」
   - 「帮我对比两个开场讲法，不要写成文章大纲。」
   - 「用 `check_script.py` 帮我体检一下这份口播稿里的 AI 腔和长难句。」

只改两句或比较开场时可直接跳过建档、完整评分和盲审。

以下命令中的 `<skill-dir>` 为本 Skill 安装目录；macOS / Linux 使用 `python3`，Windows 请将 `python3` 替换为 `py -3`。

2. **可选：用自己的 3–5 份过往 SRT / 口播稿建档**（默认输出到 `~/.oil-video-script/`；输入 `.srt` 时会自动估算语速）：

```bash
python3 <skill-dir>/scripts/init_style_profile.py --data-dir ~/.oil-video-script --inputs ep1.srt ep2.srt ep3.srt
```

如果手头暂时没有素材，可以用 `--with-demo` 在同级独立目录 `~/.oil-video-script-demo/` 试用，正式样本留在原目录：

```bash
python3 <skill-dir>/scripts/init_style_profile.py --data-dir ~/.oil-video-script --with-demo
```

3. **对任意口播稿跑确定性快检**：

```bash
# 使用通用默认配置（默认语速 280 有效字/分）
python3 <skill-dir>/scripts/check_script.py 稿件.md

# 通过 --data-dir 自动加载 <data-dir>/style-profile.json（或传 --profile / 设 OIL_VIDEO_SCRIPT_PROFILE）
python3 <skill-dir>/scripts/check_script.py --data-dir ~/.oil-video-script 稿件.md --target-seconds 240
```

格式错误退出码为 `1`，文件缺失或配置损坏退出码为 `2`，通过或仅含风格提醒退出码为 `0`（支持 `--json` 输出结构化报告）。

## 目录结构

- `SKILL.md`：公开写稿引擎、Style Onboarding 流程与五类题材骨架。
- `scripts/check_script.py`：通用口播脚本确定性检查器，支持 `--data-dir`、`--profile` 与 `OIL_VIDEO_SCRIPT_PROFILE`。
- `scripts/init_style_profile.py`：从 3–5 份 SRT/Markdown 口播样本提取句长、连接词、人称特征与 SRT 估算语速，生成个人风格档。
- `references/default-style-profile.json`：干净通用的默认去 AI 腔配置（零单人习惯绑定）。
- `references/forensic-judge-rubric.md`：8 维度 100 分法医盲审标尺。
- `references/script-templates.md`、`references/viral-pacing-patterns.md`：稿件格式与录屏节奏复核清单。
- `references/example-output.md`、`references/sample-script-example.md`、`references/sample-style-template.md`：脱敏示例与风格建档模板。

## 与相邻 Skill 的分工

- `oil-content-plan`：负责拍前选题评估、核心主张提炼与发后复盘；不写逐字口播稿。
- `oil-tone`：负责书面文章、文档与产品介绍润色；不约束口播节拍与提词格式。
- `oil-subtitle`：负责成片转录、字幕校对与烧录；本 Skill 只产出拍前逐字稿。

## 兼容性与能力边界

- **运行依赖**：Python 3.10+ 标准库，零外部依赖，无需 API Key 或联网。
- **平台验证状态**：已在 macOS 实测通过；Windows / Linux 为纯标准库代码兼容，尚未实机验证。
- **宿主降级说明**：完整隔离盲审需要宿主支持无上下文子 Agent；不支持子 Agent 的宿主自动降级为同会话双向自审（降级路径尚未在弱模型上批量验证）。
- **检查器边界**：`check_script.py` 只检查本地文字格式与风格特征，不能验证产品真实状态、实际画面或播放表现。

## 数据与隐私边界

- 公开引擎目录只读，不包含任何真实创作者的历史全量语料。
- 你的 `style-profile.json`、`my-spoken-style.md` 和 `samples/` 由随附脚本在本地读写，脚本不上传数据。宿主 Agent 和审稿助手可能读取稿件、指定样本及说明书，是否离开设备取决于宿主设置。只授权本次需要的材料。
- `init_style_profile.py` 支持 `--dry-run` 预览；显式传入不存在的 `--inputs` 会直接报错退出且不写盘；已有档案时默认只追加样本。`--force` 按 samples/ 中已有稿件和本次新增样本去重后重建 JSON，并更新说明书语速与自动区。手填内容请放在自动区外，重建前备份手改 JSON。
- 开收场摘录只供参考。有效语速来自至少 30 秒有效 SRT 时间码的估算，否则沿用默认 280 有效字/分钟。字幕行长和正文句长分别统计。

## 测试与排查

运行自带单元测试：

```bash
# macOS / Linux
python3 -B -m unittest discover -s <skill-dir>/tests -v

# Windows (PowerShell / cmd)
py -3 -B -m unittest discover -s <skill-dir>/tests -v
```

常见问题：
- 传入 `--inputs` 路径拼错时，`init_style_profile.py` 会列出全部缺失路径并退出码 `2`（不会写入空配置）。
- 不同目录下的同名样本文件（如 `ep1/sub.srt` 与 `ep2/sub.srt`）会自动加父目录前缀保留在 `samples/` 中，避免覆盖丢弃。
- 稿件路径不存在或 `--profile` JSON 损坏时，`check_script.py` 会输出友好提示并退出码 `2`。
