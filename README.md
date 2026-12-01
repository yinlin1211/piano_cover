# 棠梨煎雪：简易钢琴编配

本仓库包含 SheetSage2 乐谱、一个疏朗的钢琴编配 MIDI 和对应的编配脚本。未上传原曲音频或 Demucs 分离音轨。

## 文件

- `棠梨煎雪_简易钢琴编配.mid`：钢琴版成品，单钢琴轨，含旋律与分解和弦伴奏。
- `source/sheetsage2_fullmix/`：**全混音 SheetSage2 乐谱**，编配主要来源。包含 `score.abc`、旋律 MIDI、人声/器乐旋律分轨、和弦、节拍、结构和识别事件。
- `source/sheetsage2_accompaniment/`：**Demucs 去人声伴奏的 SheetSage2 乐谱**，用于核对和弦。也包含 ABC、MIDI 和识别事件。
- `source/style_reference_v01.mid`：《眉间雪》PiCoGen2 v01 钢琴 MIDI，作为编曲疏密与织体参考。
- `arrangement_summary.json`：调性、速度、音符数量、量化信息及输入文件哈希。
- `scripts/arrange_piano.py`：可复现的 MIDI 编配脚本。

## 间奏旋律

全混音 SheetSage2 的 `melody_vocal.mid` 在间奏没有识别出人声旋律，但这不代表间奏原本没有旋律。`melody_instrumental.mid` 在约 115.8–139.9 秒识别出 39 个器乐旋律音符；钢琴版在间奏使用这条器乐旋律，其余段落使用人声旋律。和弦/节拍来自全混音 SheetSage2，分离伴奏的转录用于复核和弦走向。

## 编配方式

- C# 大调、4/4 拍，约 90.94 BPM，约 245.76 秒。
- 主旋律量化到十六分音符网格。
- 左手根音与五度交替，右手以八分音符分解和弦连接，形成简单钢琴伴奏。
- 副歌力度较强，前奏、主歌、间奏和尾奏相对轻。
- 成品共 1,135 个音符，约 3.05 音/拍；《眉间雪》v01 约 3.32 音/拍。

这是一份基于自动识别结果制作的简易改编，不是原钢琴伴奏的逐音符复刻；旋律和和弦尚未经人工校谱。

## 复现

需安装 Python 包 `mido`、`numpy`、`mir_eval`，然后运行：

```bash
python scripts/arrange_piano.py
```

加 `--replace` 可在当前检出目录中重新生成 MIDI 和摘要。

原曲及其词曲版权归相应权利人所有。本仓库不包含原曲音频，也不授予底层作品的使用权。
