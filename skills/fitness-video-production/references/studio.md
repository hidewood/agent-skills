# 一次动作的原创复盘

针对固定机位、单人、能在画面里辨认出下放和回收的短片。每期解决一个观众能亲自验证的问题。先给不带答案的示范，回到原话，标出参照点，再做慢放、双帧对照和原速暂停挑战。脚本与结论由主控确认。示范必须注明来源。发布权限单独核对。

## 给执行模型的最短路径

1. 有已审核计划、姿态和旁白时，直接运行 `python scripts/fitness.py episode build plan.json result`。需要双版视频才加 `--mp4`。只读取返回摘要和失败项。默认不调用文本模型。
2. 只有待选镜头时，用 `studio check` 读取候选区间和原话。只要规则能唯一确定参照点和原句即可继续。出现多人、连续遮挡、切镜、移动镜头、含义不明或证据不一致时，暂停相关片段，由主控检查。不要通过连续重试猜答案。
3. 需要语义选择时，提供最多三个匿名候选和四个编号选择。只接收四个整数。由本机映射回镜头、台词、图形和限定词。模型不能自填帧号、原句、处方、角度或人物坐标。网络调用只在明确授权下启用。
4. 检查台词里的否定、侧别和条件。轨迹反映画面位置，不能证明发力、接触、关节角度或动作安全。技术验收之外还需人工检查讲解与镜头是否相符。

## 准备一集

从技能目录运行。需要 Python 3.11+、FFmpeg、ffprobe、NumPy。追踪另需 OpenCV、MediaPipe Tasks 和本地 Pose Landmarker 模型。视频导出需要 Playwright、可用 Chrome 和中文字体。用受信的个人工程目录保存片段、音色、选择记录和输出。不要把含原片的 HTML、声音或工作目录提交到公开仓库。

```sh
python scripts/fitness.py studio track take.mp4 pose.task pose.json --start 0 --frames 335
python scripts/fitness.py studio check pose.json evidence.json
python scripts/fitness.py episode build plan.json review
python scripts/fitness.py episode build plan.json publish --mp4
python scripts/fitness.py episode audit publish/master publish/lesson
```

跟踪工具接受 30 fps 恒帧率单镜头。当前复盘模板使用 480 × 852 的竖向底片，上部 624 像素供排版。使用前确认关键部位不被裁掉。横版和竖版分别导出 1920 × 1080 和 1080 × 1920，不代表原片的有效细节增加。其他构图参考 [通用圈注](lesson.md)。跟踪工具还支持 `--point elbows`、`hips` 和 `wrists`，首个复盘模板和判分只适用于双肩中点。

### 数据约定

- [plan.json 样例](study.example.json) 提供 15 个镜头的时间组织。路径相对计划文件。每个镜头包含原片起帧 start、输出帧数 duration、速度 speed、起始定格 hold、旁白延迟 delay 和台词编号 line。line 为 -1 时保留同源原声，-2 为只看动作的测验，其余是旁白清单从 0 开始的索引。源帧和输出帧都从 0 计。新选题应替换每幕的 `heading`，例如 `[2,"观察亮点","方向改变了"]`，首项为 0 到 4 的章节号。不要直接套用样例中的动作结论。
- `spoken.json` 由 [voice-production](../../voice-production/SKILL.md) 生成。items 数组中每项至少含 text 和 file，可用本人的录音。多段字幕的 parts 必须与对应录音文字一致。语音超出槽位 12% 则退回调整。分句时间基于声轨边界与相对字数，未做逐词强制对齐。
- `evidence.json` 保存转写原句与人工复核后的时间段。窗口为左闭右开的本地帧号。单个镜头应覆盖一次动作。示例中的 B 在 186 至 252 帧，原声摘录在 183 至 245 帧。实际工作应先按新素材重定标，而后检查回放、下放与暂停题都指向同一次示范。

```json
{
  "windows":{"A":[270,331],"B":[186,253],"C":[60,103]},
  "quotes":{"1":"往右转","2":"你看下你不需要下到底","3":"腹外斜肌"},
  "anchor":"不需要下到底",
  "quote_frames":{"2":[183,246]}
}
```

本地检查先用可见性与存在性筛除低分点，对关键点作五帧邻域平滑。要求窗口内点位完整，纵坐标极值距两端至少三帧，双向位移均达到画高的 3.5%。多个合格窗口选双向幅度最大的一段。判分区间取极值附近相差不超过 4 个源像素的连续帧，包含两个边界帧。它是针对此机位的剪辑容差，不能推导统一的训练标准。

### 可选的低用量选择

模型只接收脱敏的编号题。优先用本地规则，确需外部语义判断时可以试用附带的单次调用工具。该工具使用独立的 DEEPSEEK_API_KEY 环境变量，固定连接官方 HTTPS 域名，限制请求卡为 1800 UTF-8 字节、输出 96 token，关闭思考，不自动重试。客户端运行技能时本身的上下文和推理消耗另计。[DeepSeek 思考模式](https://api-docs.deepseek.com/zh-cn/guides/thinking_mode/)与[模型接口说明](https://api-docs.deepseek.com/zh-cn/)。

```text
转体卷腹，主题是“下放何时回收”。做四道单选，按题序只输出一个含四个整数的 JSON 数组。每个整数是选中项的编号。不要题干或解释。
1. 哪段能完整回放一次动作？ 1=坐着讲话 2=先下放再回收 3=准备动作
2. 哪句讲下放深度？ 1=往右转 2=不需要下到底 3=腹外斜肌
3. 只有肩部坐标，可以画什么？ 1=肩部轨迹 2=发力热图
4. 哪个字幕和“不需要下到底”完全一致？ 1=需要下到底 2=不要动 3=不需要下到底
```

将问题保存为 card.txt。mapping.json 的四项使用相同的顺序。编号从 1 开始。标记 X 对应可验证的位置轨迹。

```json
{"take":["A","B","C"],"quote":[1,2,3],"visual":["X","Y"],"word":["需要下到底","不要动","不需要下到底"]}
```

```sh
python -X utf8 scripts/flash_pick.py --send-once card.txt > receipt.json
python scripts/fitness.py episode pick pose.json evidence.json card.txt mapping.json receipt.json choice.json
```

上述第一条命令会向外发送题卡并可能计费。在 Windows 上用 PowerShell 7 并将文本输出保存为 UTF-8。第二条在本机验证题卡摘要、选项范围、可见轨迹、原文和否定词。通过后可把 `"choice":"choice.json"` 写进计划。已有回执时跳过第一条。超限、答非所问或校验失败均不得直接用于成片。

## 验收与复用

- `master` 内有片段映射、原声和旁白混合的人声轨、音乐轨、时间轴、交互底片与判分依据。`lesson` 内有单文件播放器，加 `--mp4` 才生成横竖版。浏览器可隐藏标记、倍速、逐帧、暂停判分。拖动编辑只更新显示标记，不会改写原始姿态证据或判分基准。
- 审核音画流时长差小于一帧、响度和真峰值、完整解码、黑场、两版音轨哈希、同期声限定词和原帧到判分窗口的映射。用本机 ASR 复核专有名词和漏字。播放时检查裁切、文字遮挡、时间感与原话条件。
- 复用同一计划和同一输出目录时检查输入、脚本与产物哈希。命中则不重复编码。任一输入变化时，选择新目录保留旧版。需要标记预览优先生成 HTML。只给最终验收版做视频编码。
