# 本机音色与配音

在独立 Python 环境安装适合设备的 PyTorch、torchaudio 及 `pip install qwen-tts==0.1.1 soundfile`。下载 [Qwen3-TTS 0.6B Base](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-Base) 完整模型目录。GPU 上优先使用 BF16。外部解码与混音需要 FFmpeg。

在仓库外新建 profile.json，字段为 `{"model":"../models/Qwen3-TTS-12Hz-0.6B-Base","audio":"dry.wav","transcript":"参考录音逐字稿"}`。相对路径以该 JSON 为基准。优先使用一个完整句子，剪掉前后其他人的声音和配乐，将参考音频导出为单声道 WAV。以下命令在本 skill 目录运行。

```sh
python scripts/voice.py prepare /path/to/profile.json
python scripts/voice.py speak /path/to/profile.json --text "请看这个动作。"
python scripts/voice.py job /path/to/profile.json --job /path/to/job.json --out /path/to/lines.json
```

每次仅加载一次模型。缓存以权重版本、参考音频、逐字稿、文本和生成参数区分。job 使用视频工作流的帧率与 segments 数组，各槽记录 startFrame、endFrame、role 和 captions（起帧、止帧、文字三元组）。输出清单包含逐句 WAV 的本机路径，复用前检查多音字、漏字和静音。技术方法见 [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS)。
