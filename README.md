# oil-media-skills

<p align="center">
  <img src="./assets/readme/hero.svg" width="100%" alt="oil-media-skills 全流程自媒体创作 Skill 集合：从选题、口播，到录屏剪辑、字幕、封面、预检与发布。">
</p>

`oil-media-skills` 是一组覆盖自媒体创作全流程的 Skill，串联起**选题与角度 → 口播 → 演示与插图 → 录屏剪辑与字幕 → 封面、预检与发布**的完整流水线。你可以只安装眼前需要的一个环节，也可以把整套流程组合起来使用。

## 完整自媒体流水线

```text
选题与切入角度 (oil-content-plan)
  ↓
口播稿 / 书面润色 (oil-video-script / oil-tone)
  ↓
演示文稿与概念插图 (oil-slide / oil-visual)
  ↓
录屏与自动剪辑 + 字幕 (oil-studio-skill 索引 / screen-studio-editor / video-editor / oil-subtitle)
  ↓
封面制作 + 发前预检 + 多平台草稿发布 (oil-cover / xhs-check 索引 / video-publisher)
```

## 包含的 Skill

### 本仓内置与聚合（10 个，可直接安装）

| 阶段 | Skill | 来源 | 能帮你完成什么 | 了解更多 |
| --- | --- | --- | --- | --- |
| 选题 | `oil-content-plan` | 本仓内置 | 先锁定核心主张，比较同一主题的不同讲法，按同龄窗口核对本地历史基线并维护拍前冻结与发后复盘台账。 | [skills/oil-content-plan](skills/oil-content-plan/README.md) |
| 口播稿 | `oil-video-script` | 本仓内置 | 支持喂入 3–5 份过往字幕建档个人口语风格，按「语音口喷 + 脚本快检 + 隔离盲审（需宿主支持无上下文子 Agent，否则自动降级自审）」产出自然去 AI 腔的逐字口播稿。 | [skills/oil-video-script](skills/oil-video-script/README.md) |
| 书面文案 | `oil-tone` | 聚合子仓 | 根据已有事实材料起草或润色文章、演讲、文档与产品介绍，表达自然清楚、不编造经历。 | [oil-tone](https://github.com/oil-oil/oil-tone) |
| 演示 | `oil-slide` | 聚合子仓 | 把讲述内容做成清楚、可展示的演示文稿，逐页检查；需要时交付 PowerPoint。 | [oil-slide](https://github.com/oil-oil/oil-slide) |
| 插图 | `oil-visual` | 聚合子仓 | 制作解释概念与流程的漫画墨线图，或供文章、演示和封面排版使用的透明角色插图。 | [oil-visual](https://github.com/oil-oil/oil-visual) |
| 工程剪辑 | `screen-studio-editor` | 聚合子仓 | 整理 Screen Studio 录屏里的停顿、重讲和补录，也能让演示画面跟上口播。 | [screen-studio-editor](https://github.com/oil-oil/screen-studio-editor) |
| 成片粗剪 | `video-editor` | 聚合子仓 | 剪掉口播视频里的长停顿与废弃重讲，交付剪好的视频和可复核的剪辑记录。 | [video-editor](https://github.com/oil-oil/video-editor) |
| 字幕 | `oil-subtitle` | 聚合子仓 | 转录并校对中文字幕，预览后加进视频；需要时提供同时间轴的英文字幕文件。 | [oil-subtitle](https://github.com/oil-oil/oil-subtitle) |
| 封面 | `oil-cover` | 聚合子仓 | 根据视频或脚本制作小红书与 B 站封面，输出适配不同展示位置的三种画幅。 | [oil-cover](https://github.com/oil-oil/oil-cover) |
| 发布 | `video-publisher` | 聚合子仓 | 上传并验证小红书、抖音、B 站、视频号和 YouTube 草稿；默认停在最终发布前，用户明确要求时才完成发布。 | [video-publisher-skill](https://github.com/oil-oil/video-publisher-skill) |

### 配套独立仓库索引

以下两个配套 Skill 在独立公开仓库维护，可按需单独安装并无缝接入流水线：

| 阶段 | Skill | 能帮你完成什么 | 独立仓库 |
| --- | --- | --- | --- |
| 录屏与精剪 | `oil-studio-skill` | 控制本机 Oil Studio 完成录屏、口播精剪、自动缩放、遮罩、字幕与多画幅导出。 | [oil-oil/oil-studio-skill](https://github.com/oil-oil/oil-studio-skill) |
| 发前预检 | `xhs-check` | 对小红书、抖音、视频号、B 站、YouTube 等平台的字幕、画面 OCR、标题和封面做发前风险预检与限流诊断。 | [oil-oil/xhs-check](https://github.com/oil-oil/xhs-check) |

`auto-publish` 这条自动串联剪辑、字幕、封面和草稿的流水线仍在整理，暂未收录。

## 安装

### 方式一：让 Agent 安装

直接把下面这句话发给你的 AI 编程 Agent（可按需只装单个 Skill）：

> 请帮我安装 `https://github.com/oil-oil/oil-media-skills` 仓库里的全部 Skill（或只安装 `oil-content-plan`、`oil-video-script`）。

### 方式二：命令行一键安装

```bash
# 安装本仓全部 10 个 Skill
npx skills add oil-oil/oil-media-skills --skill '*'

# 按需安装单个内置 Skill
npx skills add oil-oil/oil-media-skills --skill oil-content-plan
npx skills add oil-oil/oil-media-skills --skill oil-video-script

# 按需安装配套独立仓库 Skill
npx skills add oil-oil/oil-studio-skill
npx skills add oil-oil/xhs-check
```

## 公开引擎 + 个人数据空间

`oil-content-plan`、`oil-video-script`（以及配套的 `xhs-check`）均采用**只读公开引擎 + 本地个人数据空间**分离设计：

- 公开引擎只放通用方法论、去 AI 腔规则、检查脚本与脱敏示例，升级 Skill 不会覆盖你的个人数据。
- 你的历史台账、口播字幕样本、个人风格配置保存在各自独立的本地目录（默认 `~/.oil-content-plan/`、`~/.oil-video-script/`），首次使用可运行各 Skill 对应的初始化脚本（`<skill-dir>` 为该 Skill 安装路径，Windows 请将 `python3` 换为 `py -3`）：

```bash
python3 <skill-dir>/scripts/init_workspace.py --dry-run      # oil-content-plan
python3 <skill-dir>/scripts/init_style_profile.py --dry-run  # oil-video-script
```

## 兼容性与验证

- **内置两件套（`oil-content-plan` / `oil-video-script`）**：仅依赖 Python 3.10+ 标准库，零外部依赖、无需 API Key 或联网；已实测 macOS，Windows / Linux 为纯标准库代码兼容、待实机验证。其余聚合 Skill 的运行环境见各自仓库说明。
- **集合校验与内置 Skill 单测**（在仓库根目录执行，Windows 将 `python3` 换为 `py -3`）：

```bash
python3 -B scripts/verify_collection.py
python3 -B -m unittest discover -s skills/oil-content-plan/tests -v
python3 -B -m unittest discover -s skills/oil-video-script/tests -v
```

---

<p align="center">
  <a href="https://studio.oiloil.org/?utm_source=github&utm_medium=readme&utm_campaign=oil-media-skills">
    <img src="https://raw.githubusercontent.com/oil-oil/oil-studio-skill/main/assets/readme/creator-card.png" width="100%" alt="Oil Studio：给自媒体创作者的 Mac 录屏与口播精剪软件">
  </a>
</p>

<p align="center">
  <strong><a href="https://studio.oiloil.org/?utm_source=github&utm_medium=readme&utm_campaign=oil-media-skills">录屏、自动缩放、按文字剪口播、加字幕，一个 Mac App 搞定 → 了解 Oil Studio</a></strong>
</p>
