# AgentWorkspace

在 [项目开发指南](PROJECTS.md) 中了解如何创建 Git 仓库、分配工作树、按依赖并行执行、核对差异、测试和快进交付。支持离线工作台和可选后台队列。

面向本地编程 Agent 的单机任务调度器。GPT 或其他主控提供任务目标和验收条件，Python 负责预检、白名单动作、进程、文件校验和状态。示例包括技能审计、可变参数计算以及独立目录中的补丁验证。默认不调用外部模型。

## 快速试用

从本仓库的 `workspace` 目录运行。建议 Python 3.11 至 3.13 的独立环境，本机需要 Git。

```sh
python -m pip install -r requirements.txt
python -X utf8 dispatch.py catalog
python -X utf8 dispatch.py plan examples/stock.json
python -X utf8 dispatch.py run examples/stock.json
python -X utf8 dispatch.py result stock-6000-01 capacity
python -X utf8 dispatch.py run examples/repair.json
python -X utf8 insights.py dashboard
```

棒料示例的答案为 5 件，间隔损耗 12 mm，余 88 mm。只计算等长零件的相邻间隙。第二个示例复制 `examples/repair` 的指定文件，在副本中运行测试、生成并应用可复核的补丁，随后重测并核对原文件。故意带缺陷的样例只在显式运行该示例时用于复现。查看 `.state/jobs/<id>/candidate/attempt-1` 下的基线、补丁、候选文件和测试日志。示例不会合并到源项目。

## 接入 Agent

在本地 MCP 客户端使用 STDIO，启动程序选择安装依赖的 Python 绝对路径，参数为 `-X utf8 <本仓库中 server.py 的绝对路径>`。用 `python tests/check_mcp.py` 验证本地调用。使用 Codex 的示例命令如下，请先替换路径并避免覆盖已有同名服务。

```sh
codex mcp add agent-workspace -- /absolute/path/python -X utf8 /absolute/path/agent-skills/workspace/server.py
```

| 工具 | 用途 |
|---|---|
| dispatch_catalog | 查询项目、意图、参数限制和客户端 |
| dispatch_route | 按 [路由表](routes.json) 为明确意图选择动作，默认仅预检 |
| dispatch_run | 校验自定义任务图，只有 execute=true 才启动异步运行 |
| dispatch_status / dispatch_result | 查询历史、退出码、用量、文件摘要和单步结果 |
| dispatch_cancel / dispatch_resume | 请求停止或仅续跑未成功的步骤 |
| dispatch_review | 记录验收结论，不执行外部发布或合并 |
| dispatch_context / dispatch_dashboard | 检索项目记忆和技能，刷新离线工作台 |

任务结构参考 [stock.json](examples/stock.json)、[skills.json](examples/skills.json)、[工程验证](examples/engineering.json) 以及 `python dispatch.py schema`。每个 ID 绑定同一计划、动作定义与登记的输入摘要。重复提交同 ID 只返回此前记录。需要改动或重新执行时应当更换 ID。`needs_review` 表示已执行、尚待主控验收。`acceptance` 是提示文字，确定性条件要落实到可返回非零退出码的检查程序。

## 工程接入与权限

1. 复制 `projects.json` 为不入库的 `projects.local.json` 并登记可信项目。私有文件存在时会整体替换默认表。`root` 是进程工作目录。`argv` 使用参数数组，`{python}`、`{home}`、`{base}`、`{inputs}` 和 `{out}` 分别对应解释器、调度根、工程根、直接依赖的 JSON 结果文件和本次尝试目录。任务参数可选固定字符串枚举或有上下界的整数。
2. 用 `watch` 登记决定结果的文件，使用 `artifacts` 声明输出目录内需要核对的产物。未登记的文件变化不会使旧 ID 自动失效。相同项目互斥，跨项目可指定同名 `resource` 保护共享设备。单任务默认串行，也可指定并行度，失败后停止派发新步骤。日志只保留末尾，超长计算宜由脚本把明细写文件。
3. `isolate.py` 使用预先审核的文件列表和唯一文本替换上下文。副本只隔离文件写入位置，**不构成操作系统权限沙箱**。运行测试会执行工程代码。只登记可信程序和变更，勿把不可信模型输出、外来补丁或未经审查的仓库当作可执行输入。
4. 需要视频功能时，参考 [交互讲解](../skills/fitness-video-production/references/lesson.md)，将脚本、已准备的私有剪辑和标记登记到本机动作，传入独立的 `{out}/player` 目录。仓库不附带视频、私有时间轴、声音、浏览器配置或用户记录。

### 可选模型

本仓库仅附 Windows 客户端示例。默认 `engineering.models` 为空。确认服务商、费用、权限后在本机配置加入所需的 `claude` 或 `harness`。任务仍需显式 `allow_model=true`。凭证仅通过客户端自己的配置提供，禁止写入本仓库。Claude Code 适配器默认指定 `deepseek-flash[1m]`，仅适用于已配置对应服务商的用户。可用 `DISPATCH_CLAUDE_EXE` 和 `DISPATCH_DSH_HOME` 指定安装位置。Harness 要将 `harness.example.yml` 复制为 `harness.yml` 并替换已配置的 provider 和 model，客户端升级后应复测内部 CLI 路径和插件 ID。

模型仅接收指令文本，直接依赖的输出不会自动发给外部客户端。模型答复当作不可信数据。远程调用超时仍可能计费。恢复一个已尝试但未成功的模型步骤要显式选择重试。防重逻辑仅针对同一 ID 及本地记录，不承诺跨断电、外部 API 或显式重试的恰好一次语义。

## 工作台与项目记忆

```sh
python -X utf8 insights.py dashboard
python -X utf8 insights.py find 健身
python -X utf8 insights.py memory engineering
python -X utf8 insights.py remember engineering "验收时保留基准输入和原文件摘要"
```

打开生成的 `.state/index.html`。可搜索技能、筛选任务、查看已登记意图、步骤累计耗时、客户端上报的 token 和项目决策。视图为离线快照，运行 dashboard 刷新，已有快照也会在验收后尝试更新。它可能包含任务标题和项目约定，切勿上传。新增顶层 `SKILL.md` 会在下一次检索时被发现，也可通过 `DISPATCH_SKILL_ROOTS` 加入额外根目录。发现只提供索引。授予执行权限需要单独登记本地动作。

费用默认未知。可配置 `pricing.local.json`，顶层字段 `currency` 和 `clients`。`clients[客户端][请求模型]` 的 `input`、`output`、`read`、`write` 均为同币种每百万 token 的单价，`input_includes_reads` 表示输入量是否包含缓存读取。需先核实模型映射和服务商账单定义。缺少任何一笔的用量或单价时不提供合计估价。重试率按同一任务中至少一个步骤重跑的任务占比统计，换 ID 返工另计。

## 测试和独立只读入口

```sh
python -X utf8 -m unittest discover -s tests -v
python -X utf8 tests/check_mcp.py
python -X utf8 tests/check_counts.py
```

`remote_status.py` 是独立的 STDIO 入口，仅暴露返回状态计数的 `counts`。默认不启动网络服务。若需要从远端查询，可另行在可信工作区内配置 [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels)。请勿将可运行本机程序的 `server.py` 直接开放到公网。

本目录的代码采用仓库的 [MIT 许可证](../LICENSE)。外部工具、模型、第三方技能和素材各自遵循其原有条款。
