---
name: oil-content-plan
description: 评估 AI、产品和技术视频选题，比较切入角度，规划演示案例，拆解对标或登记发后复盘。用户问这个题怎么讲、值不值得拍、要求打分或核对低播时使用。不用于写逐字口播、文章和推文，写稿交给 oil-video-script。
license: MIT
compatibility: 本地 Markdown 与 Python 3.10+ 标准库，零外部依赖；已实测 macOS，Windows / Linux 代码兼容、待实机验证。
metadata:
  version: "3.1.0"
---

# 先确定这期观众要学会什么

本 Skill 采用「公开引擎 + 个人数据空间」结构：引擎目录只读，升级不会覆盖你的历史台账与标注数据。

## 数据放在哪里

个人数据保存在独立的数据目录（默认 `~/.oil-content-plan/`，可通过 `--data-dir` 或环境变量 `OIL_CONTENT_PLAN_HOME` 指定）：

- `profile.json`：创作者定位摘要、关注的平台列表、本地数据快照路径（模板见 [profile.example.json](references/examples/profile.example.json)）。
- `angle-labels.csv`：历史作品的任务、系列与开场标签（示例见 [angle-labels.example.csv](references/examples/angle-labels.example.csv)）。
- `post-map.csv`：跨平台不同标题或剪版到同一作品 ID 与受众分层的映射（示例见 [post-map.example.csv](references/examples/post-map.example.csv)）。
- `feedback-ledger.md`：拍前冻结记录与发后回填台账（模板见 [feedback-ledger.example.md](references/examples/feedback-ledger.example.md)）。
- `calibration-cases.md`：用于防误判的本账号正反案例笔记（模板见 [calibration-cases.example.md](references/examples/calibration-cases.example.md)）。
- `snapshots/*.json`：本地按平台导出的表现快照（结构见 [snapshot.example.json](references/examples/snapshot.example.json)）。

开始前若工作区或 `profile.json` 配置了创作者定位文档与数据分析规范，先按配置读取；缺少历史数据或配置时，明说哪些判断暂无数据依据，仍可给出核心主张、切入角度对比与演示案例建议。本人经历、公开资料、拟做实验分开。

## 首次使用（初始化）

如果数据目录里还没有 `profile.json`，先用一条简洁消息询问用户 2 个问题（也可回复「先跳过，直接评估这个选题」）：

1. 平时主要发哪些平台？（默认小红书、抖音、B 站，也支持 `youtube`、`channels` 或自定义平台标识）
2. 是否有本地账号数据快照目录？没有的话可以先创建空白台账，边拍边攒。

运行初始化脚本先预览再写入（加上 `--with-demo` 会在同级独立目录（目录名加 `-demo`）写入脱敏示例标签与合成快照，便于立即试跑基线脚本；以下命令中的 `<skill-dir>` 为本 Skill 安装目录，Windows 将 `python3` 换为 `py -3`）：

```bash
python3 <skill-dir>/scripts/init_workspace.py --data-dir ~/.oil-content-plan --dry-run
python3 <skill-dir>/scripts/init_workspace.py --data-dir ~/.oil-content-plan
```

用户选择跳过时，省去基线命令与台账写入，直接进入评估流程，所有同题历史数据档位按「未知」处理。

## 给了选题或文章时

**核心主张是硬约束。** 评估前先用一句话写出「这期想让观众带走什么」，点明观众看完要能做什么、理解什么或作出什么判断。先读创作者的明确意图，再对照原文的核心问题和结论。区分最终要教会的事、用来讲它的案例和案例里的实现细节。创作者已说明重点时照此执行，不因某个细节方便演示、容易查到数据或看起来新奇而换题。

**默认全平台同发。** 所有平台共用一个标题方向、一段开场和同一讲述方案。平台数据分别核对，只作备注，不让平台差异决定选题或派生多套标题、开场。只有用户明确要求分平台策划才拆分。

1. 只比较同一个核心主张的不同讲法。可以先看完整成品、从创作者为什么做讲起，或先给观众一个能照做的方法。每个候选都要说清如何带回开头那句话。假如观众看完只学会某个局部操作，删掉这个候选，把细节放回正文。只有一种合适的讲法就直接推荐。按 [案例手册](references/angle-and-structure-guide.md) 核对开场、近 60 天重复、亲测依据和新意。
2. 先定筛选条件，再按 [基线说明](references/evidence-and-validation.md) 运行：
   ```bash
   python3 <skill-dir>/scripts/angle_baseline.py --data-dir ~/.oil-content-plan --tier B --task UX改版 --opening 对比 --window D7
   ```
   按实际参数替换（`--tier` 分层定义见 [基线说明](references/evidence-and-validation.md)）。同题比较固定受众、任务、目标和观察窗口，只变讲法，别拿案例里的技术细节当检索主题。无同题保留零，扩大范围另列。详细评估和批量筛选沿用同一方法，停用百分制、平台加权和「拍／高把握」。见 [旧入口说明](references/scoring-rubric.md)。
3. 按下表为每个角度各做一张证据卡。先看题材受众，再看同任务下讲法有无独立依据。核对个人数据目录中的 `calibration-cases.md`（如有）和高播反证。没有具体效果数据也可以因案例更清楚而推荐，讲清理由。
4. 如有安装发前合规预检 Skill，按 [合规预检入口](references/angle-and-structure-guide.md#合规预检入口) 只读核对。看谁决定内容、是否无人值守批量运营分发、是否引导站外交易。人工决定、AI 辅助剪一条与批量起号分开。避免用批量起号、流量承诺做卖点，暂定风险不说成平台已处罚。按平台规则处理外链和付费导流。没看画面写未核，成片另走正式预检。
5. 用户选定后按 [复盘流程](references/feedback-and-calibration.md) 追加到个人数据目录的 `feedback-ledger.md`，冻结拍前原文。只评估、未选定、做演示均不冒填。交给写稿时传核心主张、全平台共用的标题方向与开场、案例、可查首屏或原话、单独的发布限制备注。

## 内部核对每种讲法的证据卡

按 `profile.json` 配置的各平台分列比较历史表现（以下以小红书、抖音、B 站为例），不给不同平台另选讲法，跨平台不合成总分。

| 检查项 | 平台 1（例：小红书） | 平台 2（例：抖音） | 平台 3（例：B 站） |
|---|---|---|---|
| 题材受众 | 谁想解决什么 | 同左，先看需求面 | 同左，区分老用户和新手 |
| 切入角度／开场说法 | 同任务怎样讲 | 同任务怎样讲 | 同任务怎样讲 |
| 上述两层分别统计 | 独立期数、中位、最高、最近反例 | 同口径分列 | 同口径分列 |
| 第 2–3 句 | 普通观众能听懂想做什么、为什么值得学吗？ | 核对同一段开场 | 核对同一段开场 |
| 方向与置信度 | 哪项判断、档位和一句原因 | 独立判断 | 独立判断 |

**未知**指同题、指标或窗口缺失。**弱**指样本少、只有邻题或未核投放、累计背景、单个爆款支撑。**中**需要同端同窗、跨时期独立样本有正有反，方向与多数一致，拿掉任一系列仍成立。只有历史回测最高中。**强**只给拍前冻结后，在后续独立新片重复验证、相对只看题材确有增益的具体判断。正反方向都能有证据，档位不代表成功概率。跨平台不合成总分。

## 给创作者看的输出模板

第一句写「这期要让观众学会……」。下一句说「我建议从……讲起，因为……」，对效果的把握用未知、弱、中、强和一句理由说明。别把推荐理由写成流量预测。

| 讲法 | 先让观众看到什么 | 怎么讲回这期要教的事 | 取舍 |
|---|---|---|---|
| 每种讲法一行 | 一个能听懂的结果、动机或方法 | 具体写如何带回核心主张 | 这样讲有什么好处或缺口 |

**全平台共用方案**只给首选的一条标题方向、一段自然开场。备选只写讲述思路。每种讲法用 3–5 行说清「Case 怎么做」「大概讲什么」「观众怎么用」，核心主张要贯穿到最后。只有一种讲法时省去对比表。

平台差异放在末尾简短备注，有实际影响才展开。默认不贴各端证据卡。缺同题对照说一次即可。需要数字时带上平台、期数、片龄和单位。用平实中文，不给规则编号、内部术语、指标清单和秒级分镜。见 [完整示例和跑题反例](references/example-output.md)。

## 其他入口

已选定讲法时沿用同一句核心主张，只展开共用方案。拆别人的视频看 [对标手册](references/benchmark-audit.md)。发后按 [复盘流程](references/feedback-and-calibration.md) 看数据，先报发现、证据局限和能做的动作。小红书看曝光和收藏率，不用 CTR 判成败。抖音 5 秒完播可参考，题材受众决定能触达谁。B 站看游客、收藏和同类进度。缺数据不推断平台处罚。
