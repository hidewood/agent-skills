---
name: lesson-planner
description: 把长讲解拆成时长可调的短课，筛选带时间码的证据，安排动作演示与复盘，按营养标签计算实际摄入量。适用于健身、饮食分析和其他有可核对依据的教学视频。
---

# 讲解编排

先用一句话写清观众看完能做什么。每条片只评估一个学习目标。确定画幅、总秒数和必须保留的条件。只有重复信息可合并，涉及不同人群、条件或计量基准的内容分别核对。

1. 有转写时用 `python scripts/index_transcript.py 转写.json 手肘 停顿 --limit 4` 查找邻句。复看命中前后视频，核实原意、说话者和示范是否同屏。文字命中不代表示范成立。
2. 按 [输入协议](references/contract.md) 编写已审核的知识点和版本。给每个知识点准备简短或展开版本，朗读时长以配音和完整演示的较长者为准。可直接运行 `python scripts/lesson_plan.py examples/labels.json --seconds 25`。遇到 `split` 拆题，遇到 `review` 补证据。
3. 动作、饮食或工程问题按 [领域检查](references/domains.md) 逐项验证。将结果交给配音和剪辑工具。已有同一素材的分段时间线时用 `python scripts/recut.py master.json plan.json` 重排整段时间和字幕，按返回的源帧映射重混分轨，重新渲染进度条。
4. 分析饮食日志时用 `python scripts/day_log.py examples/day.json` 核对多餐份量、缺失字段和生熟重。实际记录与用于视频的假设情景分开计算。
5. 交付前比对原意、否定词、数字、遮挡和音画。记录新任务的成本与验收结果。默认只在本地处理，文本模型仅接收无法用规则解决的少量备选项。
