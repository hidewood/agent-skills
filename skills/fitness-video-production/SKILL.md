---
name: fitness-video-production
description: 剪辑有同期声和旁白的健身视频，自动跟踪动作轨迹，制作慢放、圈注、停帧挑战与横竖版复盘，或为成片更换配音。
---

# 健身教学剪辑

制作原创动作复盘、自动标记双肩轨迹、加停帧挑战或要求 Flash 低消耗时，先读 [动作复盘流程](references/studio.md)。先跑本地证据检查，已审核的计划直接用 episode build。不要把整段转写、姿态数组、视频或私人配置发给文本模型。

需要圈注、局部放大、逐帧编辑或观众点击回看时，读 [交互讲解](references/lesson.md)。

已有剪辑清单时运行 `python scripts/fitness.py produce shotlist.json 新目录`，同时输出两种画幅和 QA 报告。运行 `python scripts/fitness.py schema` 查命令。先读 [自动化接口](references/commands.md) 选择分析、规划、配音或混音入口。

先确定任务是读参考、出新片，还是给已有成片换声。复用已有的素材索引、剪辑清单、字幕和分轨，只读本次涉及的时间段。

- **读参考**：记录源时间码、谁在说话、动作关键帧、叠层变化和声音事件。区分烧录画面与独立图层。将配方差异交用户确认后再写笔记。
- **剪新片**：逐句选择原声或旁白，将动作、字幕和面板绑定到同一事件。原话保留条件和否定词，动作、组次和功效要能回到原片。危险负重动作保留必要安全提示。执行与验收读 [制作流程](references/production.md)。
- **换声**：先确认要替换解说还是整条混音。锁定原声摘录与字幕，按时间槽准备新音轨，再复用原视频码流。步骤和命令见 [换声](references/redub.md)。

本机已配置的资源可从本仓库相邻的 `local/profiles/fitness-video-production/paths.json` 定位（从目录链接进入时先解析真实路径）。需要既有 DrawAI 工程的具体命令时才读该目录的 `original.md`。公开发布使用可发布的素材，并在发布前按项目约定确认。
