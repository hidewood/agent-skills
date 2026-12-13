# Agent Skills · 技能目录

[![技能检查](https://github.com/hidewood/agent-skills/actions/workflows/skills.yml/badge.svg)](https://github.com/hidewood/agent-skills/actions/workflows/skills.yml)　[安装](#安装) · [按名称查找](#按名称查找) · [添加与同步](#添加与同步) · [版本记录](https://github.com/hidewood/agent-skills/releases) · [English](README.en.md)

剪辑健身视频、制作中文配音、维护笔记与博客，或核对论文改稿。每个技能有独立的调用名和操作说明。可直接在 Agent 中用中文描述任务，或指定目录中的英文调用名。

### 本机工具

| 入口 | 可以完成的工作 |
| --- | --- |
| [AgentWorkspace 调度器](workspace/) | 预检任务、调用登记的技能、在独立目录复现补丁、记录验收与用量 |
| [交互视频与标记编辑器](skills/fitness-video-production/references/lesson.md) | 跟随动作画圈、局部放大、分段复习、拖动关键点，导出横竖版视频 |
| [动作复盘与低用量制作](skills/fitness-video-production/references/studio.md) | 自动分析双肩轨迹，保留同期声，生成慢放、双帧对照、停帧挑战和两版 1080p 视频。默认在本地制作 |
| [本地工作台](workspace/README.md#工作台与项目记忆) | 检索技能、筛选任务、查看估算用量和项目决策。运行记录仅保存在本机 |

<!-- SKILLS:BEGIN -->

**8 个可安装技能** · Codex · DeepSeek Harness · Claude Code

### 视频

技能与调用名 | 什么时候用 | 包含内容
--- | --- | ---
**[健身视频剪辑](skills/fitness-video-production/SKILL.md)**<br><code>fitness-video-production</code> | 剪辑有同期声和旁白的健身视频，自动跟踪动作轨迹，制作慢放、圈注、停帧挑战与横竖版复盘，或为成片更换配音。 | [15 个脚本](skills/fitness-video-production/scripts/)<br>[7 个参考](skills/fitness-video-production/references/)
**[讲解编排](skills/lesson-planner/SKILL.md)**<br><code>lesson-planner</code> | 把长讲解拆成时长可调的短课，筛选带时间码的证据，安排动作演示与复盘，按营养标签计算实际摄入量。适用于健身、饮食分析和其他有可核对依据的教学视频。 | [7 个脚本](skills/lesson-planner/scripts/)<br>[2 个参考](skills/lesson-planner/references/)
**[旁白配音](skills/voice-production/SKILL.md)**<br><code>voice-production</code> | 从已授权干声创建本地音色，按文稿或指定的旁白时间槽合成中文配音。已有视频的混音与封装交给 fitness-video-production。 | [1 个脚本](skills/voice-production/scripts/)<br>[1 个参考](skills/voice-production/references/)

### 知识

技能与调用名 | 什么时候用 | 包含内容
--- | --- | ---
**[博客发布](skills/blog-publish/SKILL.md)**<br><code>blog-publish</code> | 按现有导出器将选定的 Obsidian 笔记发布到静态博客，检查资源、预览差异、验证部署。 | [1 个脚本](skills/blog-publish/scripts/)
**[Obsidian 笔记](skills/obsidian-notes/SKILL.md)**<br><code>obsidian-notes</code> | 将已确认的笔记和附件写入 Obsidian 库，按库内约定选模板、路由、查重，或只读巡检近期变化。 | [1 个脚本](skills/obsidian-notes/scripts/)

### 学术

技能与调用名 | 什么时候用 | 包含内容
--- | --- | ---
**[论文改稿核对](skills/academic-review/SKILL.md)**<br><code>academic-review</code> | 核对论文两版稿件的数字、单位、DOI 与引用键，定位润色后丢失或新增的证据。需要一份原稿和一份改稿。 | [1 个脚本](skills/academic-review/scripts/)

### 管理

技能与调用名 | 什么时候用 | 包含内容
--- | --- | ---
**[技能查找](skills/shared-skill-index/SKILL.md)**<br><code>shared-skill-index</code> | 在本机共享库中按关键词查找项目 skill、嵌套参考或插件自带 skill，并定位其来源和运行依赖。 | [1 个脚本](skills/shared-skill-index/scripts/)
**[技能评测](skills/skill-auditor/SKILL.md)**<br><code>skill-auditor</code> | 检查共享 skill 的名称、描述、重复项、相对链接和脚本语法，运行行为回归检查并比较两版任务的成功率、耗时与 token。 | [1 个脚本](skills/skill-auditor/scripts/)

### 展开查看关键词与文件

通过关键词或英文调用名定位。点击文件名查看源码和示例。

<details>
<summary>论文改稿核对 · 改稿核对 / 论文校对 / 论文数字 / 引用保真</summary>

- [SKILL.md](skills/academic-review/SKILL.md)
- [agents/openai.yaml](skills/academic-review/agents/openai.yaml)
- [scripts/compare.py](skills/academic-review/scripts/compare.py)

</details>

<details>
<summary>博客发布 · 博客 / 发布 / 建站 / 笔记发布</summary>

- [SKILL.md](skills/blog-publish/SKILL.md)
- [agents/openai.yaml](skills/blog-publish/agents/openai.yaml)
- [scripts/preview.py](skills/blog-publish/scripts/preview.py)

</details>

<details>
<summary>健身视频剪辑 · 剪辑 / 健身 / 上斜卧推 / 讲解视频</summary>

- [SKILL.md](skills/fitness-video-production/SKILL.md)
- [agents/openai.yaml](skills/fitness-video-production/agents/openai.yaml)
- [references/commands.md](skills/fitness-video-production/references/commands.md)
- [references/lesson.md](skills/fitness-video-production/references/lesson.md)
- [references/production.md](skills/fitness-video-production/references/production.md)
- [references/redub.md](skills/fitness-video-production/references/redub.md)
- [references/shotlist.example.json](skills/fitness-video-production/references/shotlist.example.json)
- [references/studio.md](skills/fitness-video-production/references/studio.md)
- [references/study.example.json](skills/fitness-video-production/references/study.example.json)
- [scripts/analyze.py](skills/fitness-video-production/scripts/analyze.py)
- [scripts/assemble.py](skills/fitness-video-production/scripts/assemble.py)
- [scripts/episode.py](skills/fitness-video-production/scripts/episode.py)
- [scripts/fitness.py](skills/fitness-video-production/scripts/fitness.py)
- [scripts/flash_pick.py](skills/fitness-video-production/scripts/flash_pick.py)
- [scripts/lesson.py](skills/fitness-video-production/scripts/lesson.py)
- [scripts/lesson/check_player.py](skills/fitness-video-production/scripts/lesson/check_player.py)
- [scripts/lesson/player.html](skills/fitness-video-production/scripts/lesson/player.html)
- [scripts/lesson/scene.js](skills/fitness-video-production/scripts/lesson/scene.js)
- [scripts/lesson/study.js](skills/fitness-video-production/scripts/lesson/study.js)
- [scripts/mix_slots.py](skills/fitness-video-production/scripts/mix_slots.py)
- [scripts/plan.py](skills/fitness-video-production/scripts/plan.py)
- [scripts/render_shots.py](skills/fitness-video-production/scripts/render_shots.py)
- [scripts/replace_mix.py](skills/fitness-video-production/scripts/replace_mix.py)
- [scripts/studio.py](skills/fitness-video-production/scripts/studio.py)

</details>

<details>
<summary>讲解编排 · 长片压缩 / 饮食分析 / 讲解时长 / 教学视频</summary>

- [SKILL.md](skills/lesson-planner/SKILL.md)
- [agents/openai.yaml](skills/lesson-planner/agents/openai.yaml)
- [examples/day.json](skills/lesson-planner/examples/day.json)
- [examples/labels.json](skills/lesson-planner/examples/labels.json)
- [references/contract.md](skills/lesson-planner/references/contract.md)
- [references/domains.md](skills/lesson-planner/references/domains.md)
- [scripts/day_log.py](skills/lesson-planner/scripts/day_log.py)
- [scripts/desk.html](skills/lesson-planner/scripts/desk.html)
- [scripts/index_transcript.py](skills/lesson-planner/scripts/index_transcript.py)
- [scripts/lesson_plan.py](skills/lesson-planner/scripts/lesson_plan.py)
- [scripts/measure.py](skills/lesson-planner/scripts/measure.py)
- [scripts/recut.py](skills/lesson-planner/scripts/recut.py)
- [scripts/visibility.py](skills/lesson-planner/scripts/visibility.py)

</details>

<details>
<summary>Obsidian 笔记 · 笔记 / 知识库 / 附件 / 双链</summary>

- [SKILL.md](skills/obsidian-notes/SKILL.md)
- [agents/openai.yaml](skills/obsidian-notes/agents/openai.yaml)
- [scripts/inspect_note.py](skills/obsidian-notes/scripts/inspect_note.py)

</details>

<details>
<summary>技能查找 · 技能 / 目录 / 名字 / 查找</summary>

- [SKILL.md](skills/shared-skill-index/SKILL.md)
- [agents/openai.yaml](skills/shared-skill-index/agents/openai.yaml)
- [names.json](skills/shared-skill-index/names.json)
- [scripts/catalog.py](skills/shared-skill-index/scripts/catalog.py)

</details>

<details>
<summary>技能评测 · 检查技能 / 评测 / 体检 / 评估</summary>

- [SKILL.md](skills/skill-auditor/SKILL.md)
- [agents/openai.yaml](skills/skill-auditor/agents/openai.yaml)
- [scripts/audit.py](skills/skill-auditor/scripts/audit.py)

</details>

<details>
<summary>旁白配音 · 音色 / 旁白 / 换声 / 配音</summary>

- [SKILL.md](skills/voice-production/SKILL.md)
- [agents/openai.yaml](skills/voice-production/agents/openai.yaml)
- [references/usage.md](skills/voice-production/references/usage.md)
- [scripts/voice.py](skills/voice-production/scripts/voice.py)

</details>

<details>
<summary>其他可识别的工具与别名 · 安装后可检索</summary>

名称 | 调用名 | 分类与关键词
--- | --- | ---
Streamlit 应用 | <code>developing-with-streamlit</code> | 开发 · 数据看板 / 交互看板 / 网页应用 / 仪表盘
Word 文档编辑 | <code>docx</code> | 办公 · Word / 文档编辑
中文学术润色 | <code>humanizer-zh-academic</code> | 学术 · 中文润色 / 改写 / 学术润色 / 中文学术
学术文档与答辩 | <code>office-academic-skill</code> | 学术 · 答辩 / 组会 / PPT / Word
PDF 阅读与编辑 | <code>pdf</code> | 办公 · 文档 / PDF / 提取表格
本地应用启动 | <code>pinokio</code> | 开发 · 本地工具 / 启动应用 / 本地应用 / 应用启动
PPT 生成与配图 | <code>ppt-master-comfyui</code> | 演示 · 配图 / PPT / 幻灯片配图 / 演示配图
论文写作 | <code>research-writing-skill</code> | 学术 · 论文 / 学术 / 论文正文 / 论文润色
科研计算 | <code>scientific-toolkit-skill</code> | 学术 · 计算 / 科研 / MATLAB / 信号处理
网页幻灯片 | <code>slides</code> | 演示 · 幻灯片 / 演示文稿 / 网页演示 / HTML

</details>

<!-- SKILLS:END -->

## 安装

Python 3.10+，Git。将仓库保留在固定位置，安装程序使用 Windows 目录联接或 Unix 目录符号链接。已有同名目录会报告冲突。重新运行可补齐新入口。

```sh
git clone https://github.com/hidewood/agent-skills.git
cd agent-skills
python tools/install.py
python tools/install.py --check
```

Codex、DeepSeek Harness 和 Claude Code 分别通过 `.agents/skills`、`.dsh/skills` 和 `.claude/skills` 发现各项技能。各自需要能访问相应的运行环境。视频默认依赖 FFmpeg、ffprobe 和 Pillow。姿态分析、语音合成与目录维护的额外依赖见各技能说明。

## 按名称查找

```sh
python skills/shared-skill-index/scripts/catalog.py find 健身
python skills/shared-skill-index/scripts/catalog.py find 旁白 --json
python skills/shared-skill-index/scripts/catalog.py find slides --all
```

同名项默认展示首选来源。私有索引保存在仓库同级的 `local/catalog.json`，缺省时搜索公开技能。别名表也能识别一些可选的外部工具，实际结果以已安装内容为准。

| 可以这样交代任务 | 将使用的入口 |
| --- | --- |
| 从这张剪辑清单导出横竖两版，检查声音是否一致 | [视频制作命令](skills/fitness-video-production/references/commands.md) |
| 用已授权的声音生成新旁白，保留同期声 | [音色与配音](skills/voice-production/references/usage.md) |
| 找出这篇 Markdown 中丢失和重名的附件 | [笔记检查](skills/obsidian-notes/SKILL.md) |
| 对照两版论文，列出变化的数值和引用键 | [改稿核对](skills/academic-review/SKILL.md) |

## 添加与同步

1. 在 `skills/<id>/SKILL.md` 写 YAML 头部，包含与文件夹一致的小写英文 `name` 和描述任务触发条件的 `description`。正文用中文一级标题。可在 [名称表](skills/shared-skill-index/names.json) 增加同一 ID 的中文名、分类和搜索别名。
2. 运行以下命令更新目录、执行回归检查并安装新增入口。核对 Git 差异，只提交可公开的技能文件。
3. 合并或推送到 main 后，GitHub Actions 自动检查技能，并按需更新首页及 [机器可读目录](catalog.json)。其他设备用 `git pull --ff-only` 和 `python tools/install.py` 取得新版。公有目录只读取仓库的 skills 路径。

```sh
python -m pip install PyYAML
python tools/directory.py
python -m unittest discover -s evals
python tools/install.py
```

个人工程、配置、音色参考与缓存可放在仓库外相邻的 `local/`。本仓库的代码和说明按 [MIT](LICENSE) 授权。外部软件和模型遵循各自的许可。

## 实现参考

字幕时间保留原片坐标，输出阶段单独换算成片帧号。技能评测按同一批案例比较成功率、时间与可得的 token 用量。[Remotion 字幕](https://github.com/remotion-dev/skills) · [Anthropic Skill Creator](https://github.com/anthropics/skills/tree/main/skills/skill-creator) · [Obsidian Skills](https://github.com/kepano/obsidian-skills) · [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS)
