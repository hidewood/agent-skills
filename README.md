# Agent Skills

面向 Codex、DeepSeek Harness 和 Claude Code 的个人工作流。每个目录有独立的 `SKILL.md`，说明按需加载，重复执行的操作放在脚本中。

| Skill | 用途 |
| --- | --- |
| [fitness-video-production](skills/fitness-video-production/SKILL.md) | 健身原片剪辑、参考片分析、双画幅制作与无视频重编码换声 |
| [obsidian-notes](skills/obsidian-notes/SKILL.md) | 笔记、模板与附件管理 |
| [blog-publish](skills/blog-publish/SKILL.md) | 选定笔记的预览、发布与核验 |
| [shared-skill-index](skills/shared-skill-index/SKILL.md) | 按关键词定位本机项目、插件和嵌套 skill |

## 安装

克隆仓库到准备长期保留的位置，运行 `python tools/install.py --check` 查看状态，运行 `python tools/install.py` 将这些 skill 链接到当前用户的 Agent 发现目录。Windows 使用目录联接，macOS/Linux 使用目录符号链接。重复运行可安装新增的 skill。已有独立同名目录会被报告为冲突并保留。

在新会话中调用 `fitness-video-production`，或请 Agent 帮忙剪辑健身视频。文件系统共享指令与脚本；各 Agent 仍使用自己可访问的 FFmpeg、渲染器和模型服务。换声脚本依赖 Python 3.9+、FFmpeg 和 ffprobe。

可选的个人路径和旧工程约定保存在仓库外、相邻的 `local/profiles/<skill>/`，或者在请求中指定。按 [MIT](LICENSE) 许可发布本仓库的代码与文档。
