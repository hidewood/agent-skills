---
name: shared-skill-index
description: 在本机共享库中按关键词查找项目 skill、嵌套参考或插件自带 skill，并定位其来源和运行依赖。
---

# 本地 skill 查找

不知道调用名时，可用中文搜「健身」「旁白」「笔记」「论文」等，或省略关键词列出目录。中文名、分类和别名在 [名称表](names.json)，每项从左至右为中文名、类别、搜索词。默认同名只展示首选入口，`--all` 展开来源和不同版本，`--json` 供程序读取。未建私人索引时也能查本仓库里的 skill。

执行 `python scripts/catalog.py find 关键词`，也可以使用 `--catalog 文件路径` 指定个人索引。默认查找本仓库相邻的 `local/catalog.json`。优先读取符合任务的单个入口。插件附带的技能须核对相应 Agent 是否提供它需要的工具。来源为受限或归档的条目仅作定位。

维护索引时，用 `python scripts/catalog.py build --root 标签=目录 --output 目录/catalog.json`。可重复传入根目录。索引记录文件位置，保存在本机。
