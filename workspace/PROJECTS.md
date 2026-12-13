# 项目开发与交付

在 Codex 里打开开发根目录，让主控创建新项目。已有项目直接打开对应的主仓库。所有命令均在包含 `project.py` 的调度器目录执行。首次运行需要 Git 的提交身份、Python 3.11+ 和 requirements.txt 中的依赖。Node 示例需要 Node.js 22。随公开仓库运行时默认开发根目录为 `workspace/.state/workspaces`。独立安装且调度目录名为 `AgentWorkspace` 时使用旁边的 `Projects`。项目总览在开发根目录的 `index.html`，只在本机打开。

## 开始一个项目

```powershell
python -X utf8 project.py new my-app --goal "面向谁、要解决什么问题"
python -X utf8 project.py list
```

生成独立 Git 仓库、需求和决策文档、AGENTS.md、CLAUDE.md、src、tests、首张任务卡。上面命令只启用本地路径。如已配置并允许客户端，可将 `--clients claude harness` 加到 new 命令。此登记不会触发模型请求。需要离线文档检索教学样例时，在 new 命令附加 `--starter doc-lens`，它生成界面和测试骨架，两份 JS 文件由任务提供者完成。

用小写英文项目名。先把确认过的接口与测试准备成干净的 main 基线。对现有项目新增功能，在 `.agent` 内另存一张不入 Git 的 JSON 卡，使用全局唯一的新 ID。不要把未审阅修改一起提交。每个项目一次只集成一个版本，避免主分支在验收期间移动。

可在本机用 `python project.py clients my-app claude harness` 调整客户端名单，或用 `python project.py clients my-app off` 恢复仅本地执行。不要在任务执行或排队期间切换。

## 分工和并行

以本机教学工程为例，任务文件路径按实际位置替换。`plan` 是只读预检。开发时由主控检查任务内容及范围，执行后续命令。

```powershell
python -X utf8 project.py plan ../Projects/my-app/tasks/first.json
python -X utf8 project.py prepare ../Projects/my-app/tasks/first.json
python -X utf8 project.py run my-app-01
python -X utf8 project.py import my-app-01
python -X utf8 project.py stage my-app-01
```

1. 任务结构见 [示例](examples/doc-lens/tasks/first.json)。一张卡有 1 到 8 项工作，当前每项指定一个文件。允许修改或新增 UTF-8 文本。多文件改造分为多项或多轮，相关项之间的接口需先明确。登记的套件为 python、pytest、node、go、dotnet 或 cargo。其他工具链可以先在已有的调度器动作中登记。
2. prepare 使用 `git worktree add` 创建每个任务的分支与一个集成工作树。统一位于用户主目录下 `.codex/worktrees/aw-任务号-分工名/项目名`。Codex 桌面主控在创建后用工作树附件工具将每个绝对路径关联至当前会话。源代码只在对应工作树修改，不要自行提交或切分支。
3. 在 plan、prepare、run 各命令附加 `--allow-model` 才会按已许可范围使用外部客户端。auto 默认本地交接。显式授权后 code 倾向 Claude Code，test/data 倾向 Harness，design/review 留给 Codex。可用 actor 指定 codex、local、claude 或 harness。每轮最多 3 个外部模型步骤，计费以服务商账单为准。不要把输入令牌数当作总成本上限。
4. 每个客户端只收到当前任务的 instruction 和固定格式说明。要求返回仅含 content 的 JSON 对象。指令中写清最小接口、约束、边界和公开样例。路径和上下文不会从仓库自动上传。客户端有各自的配置和系统提示。导入器只会将结果当作不可信文本。在 import 显示 handoff 时由主控在指定工作树完成文件。codex 代表当前会话接手，没有隐式启动收费客户端。
5. 失败时先看 `dispatch.py status 任务号`。import 可收回已完成任务并生成 `.state/boards/任务号/handoff.json`。由主控补齐缺失内容，不自动再次调用模型。stage 按授权文件收集变更，拒绝其他未忽略的修改。出现冲突请核对原工作树，保留所有用户改动。

## 审查、测试和交付

stage 输出 review.diff、集成工作树和 snapshot。先检查差异，确认可在本机运行后，再传入返回的完整 Git 树哈希。测试会执行项目代码，请在可信环境审查测试、依赖与脚本。工作树提供文件隔离，无法提供系统级沙箱。

```powershell
python -X utf8 project.py test my-app-01 <snapshot>
python -X utf8 project.py deliver my-app-01 <snapshot> "写下验收依据与已知局限"
```

占位符替换为实际值。测试失败时可在原任务工作树修复，再执行 stage、审查、test。未通过测试、主干变化、集成目录改变或任务文件变化均会阻止交付。deliver 将同一测试快照快进到本地 main，保存交付记录。工作树保留供复核。不会自动发布、推送或部署。下轮使用新的任务号，入口为主仓库。

## 队列与监控

```powershell
python -X utf8 job_queue.py start
python -X utf8 job_queue.py status
python -X utf8 job_queue.py put examples/queue-smoke.json
python -X utf8 dispatch.py status queue-check-01
python -X utf8 job_queue.py stop
```

默认 run 在前台完成。需要排队时改用 `project.py run 任务号 --enqueue`。队列运行期间可持续接单，stop 等待在途任务，drain 处理现有队列后退出。启动不注册系统服务、计划任务或开机自启。重启电脑后如需后台处理，重新 start。MCP 的 dispatch_run 需同时设置 execute 和 enqueue 为 true 才入队。每个项目独占执行，同一任务内部按依赖调度。旧任务默认 parallelism=1，显式上限为 4。不同 resource 的本地动作或标记 parallel_safe 的独立动作可并行。新项目允许不同客户端并行，同一客户端有互斥锁。失败后停止派发，已在进行的独立动作可完成。

## 可选网页端入口

本地 Codex 和命令行无需网页账号连接。若要从 ChatGPT 网页触发，使用 [OpenAI Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels) 和有权限的 [ChatGPT 自定义 MCP 连接](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)。需要已关联工作区的隧道、运行凭据和本机 tunnel-client。选择 stdio，目标为本机 Python 解释器和 bridge.py 的绝对路径。不要向网页暴露完整的本地 server.py。

本机先核对一个离线任务和它的输入，运行 `python bridge.py --pin 待办.json` 生成授权码。在连接的应用中仅使用 enqueue(code) 和 progress(code)。远端无法指定新命令、改路径、修改计划、审批交付、查看代码或调用付费客户端。每个码只对应一个任务 ID，重复提交复用记录。将 `.state/pins` 下对应的授权文件移出该目录即可撤销后续调用。状态查询只返回统计。网络隧道与认证需单独配置。
