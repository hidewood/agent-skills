# 可复用的健身视频命令

以下命令从本 skill 的目录运行。已有清单时从 produce 开始。Python 3.10+，FFmpeg，ffprobe，Pillow。非 Windows 系统用 FITNESS_CJK_FONT 指定中文字体。

```sh
python scripts/fitness.py analyze library.db video_id work
python scripts/fitness.py plan work/candidates.json source.mp4 rec.onnx pose.task audio work --title "动作要点"
python scripts/fitness.py produce work/shotlist.json export
python scripts/fitness.py qa export/wide.mp4
```

1. analyze 只读 video2agent SQLite 的 segments 表（video_id、id、start_ms、end_ms、text），选出约 31–43 秒的候选窗口。plan 需要 OpenCV、MediaPipe Tasks、NumPy、ONNX Runtime、带识别字典的 PP-OCR 和 Pose Landmarker。支持源片下部的黄色硬字幕。其他字幕版式请按 [示例](shotlist.example.json) 编写清单。audio 内提供自有的 100 BPM bed.wav 和 tap.wav。每次新规划用独立目录。
2. 复核 observations.json、shotlist.json 的 ASR、字幕、观察重点与局部框，尤其否定、左右与动作先后。已选语音保持原速。分镜里的字幕从该镜头第一帧计，证据仍记录原片帧号。
3. produce 默认生成 wide.mp4、tall.mp4 和 qa.json，后一个画幅复用前一个画幅的声轨。验证帧数、解码、响度、峰值、黑场、两版音轨一致性，重复运行检查文件哈希。修改素材或参数后换新目录。技术检查之外需要复核人物裁切、字幕和动作时机。

## 重配已有视频

使用 voice-production 的 Python 环境进行配音。mix 还需要 NumPy。输入 job.json 使用 30 fps、48000 Hz，含 fps、sampleRate、frames 和完整连续的 segments。每段含 startFrame、endFrame、role（source 或 narrator）、captions（每句为起帧、止帧、原文，使用成片绝对帧，左闭右开）。existingAudio.dialogue 是完整等长的干声，existingAudio.bed 为等长独立音乐和提示音。缺少干声时先找回工程分轨。

```sh
python scripts/fitness.py voice job profile.json --job job.json --out lines.json
python scripts/fitness.py mix job.json lines.json mix
python scripts/fitness.py replace input.mp4 mix/master.wav redub.mp4
```

mix 只复制 source 区间的人声，对齐旁白，压低音乐并输出短语报告。默认超过 1.15 倍速会报告待重录的帧号。以另一个 seed 重新合成这些短语，核对读音与内容后更新清单。双画幅共用一份完整混音。
