---
name: skill-auditor
description: 检查共享 skill 的名称、描述、重复项、相对链接和脚本语法，运行行为回归检查并比较两版任务的成功率、耗时与 token。
---

# 技能评测

运行 `python scripts/audit.py check` 体检当前仓库，另一个技能目录使用 `--root 目录`。依赖 PyYAML。目录中每个子目录是一项技能，第三方同名版本通过索引查看各自来源，避免直接删除。

维护本仓库时，从仓库根目录运行 `python -m unittest discover -s evals`。比较同一批任务时用 `python scripts/audit.py compare 旧版.json 新版.json`。每份数据是 JSON 数组，每项含 task（唯一的任务及轮次 ID）、passed（布尔）、seconds 和可选的 tokens。模型、输入、缓存和权限保持一致，缺失 token 数据时保留空值。

回归检查先看失败项、漏字、事实变化和用户反馈，再看成本。将复现材料留在本机。新增通用规则前先确认旧流程确实有问题。
