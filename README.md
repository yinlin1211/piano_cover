# 棠梨煎雪：简易钢琴编配

本仓库包含《棠梨煎雪》和《眉间雪》的 SheetSage2 乐谱、双手钢琴编配 MusicXML、MIDI 和复现脚本。未上传原曲音频或 Demucs 分离音轨。

《眉间雪》的独立钢琴编配和数据说明见 [`meijianxue/README.md`](meijianxue/README.md)；两首歌的输入数据与输出目录分开保存，不混用。

## 文件

- `棠梨煎雪_简易钢琴编配.mid`：钢琴版成品，单钢琴轨，含旋律与分解和弦伴奏。
- `棠梨煎雪_钢琴谱.musicxml`：可在 MuseScore 等软件打开的双手钢琴总谱。
- `meijianxue/眉间雪_钢琴谱.musicxml`：《眉间雪》双手钢琴总谱，保留识别到的 9/8 变拍。
- `source/sheetsage2_fullmix/`：**全混音 SheetSage2 乐谱**，编配主要来源。包含 `score.abc`、旋律 MIDI、人声/器乐旋律分轨、和弦、节拍、结构和识别事件。
- `source/sheetsage2_accompaniment/`：**Demucs 去人声伴奏的 SheetSage2 乐谱**，用于核对和弦。也包含 ABC、MIDI 和识别事件。
- `source/style_reference_v01.mid`：《眉间雪》PiCoGen2 v01 钢琴 MIDI，作为编曲疏密与织体参考。
- `leadsheet_normalized.json`：从 SheetSage2 MIDI/LAB 规范到十六分音符网格后的旋律、和弦、段落中间表示。
- `arrangement_summary.json`：调性、速度、音符数量、量化信息及输入文件哈希。
- `scripts/arrange_piano.py`：可复现的 MIDI 编配脚本。
- `scripts/export_musicxml.py`：将规范化 lead sheet 编成右手旋律/和弦填充与左手低音，并导出 MusicXML。
- `WORKFLOW.md`：SheetSage2 输出、lead-sheet 规范化和钢琴编配的完整流程。

《眉间雪》输出：[`meijianxue/眉间雪_钢琴谱.musicxml`](meijianxue/眉间雪_钢琴谱.musicxml)，保留 9/8 变拍。

## 旋律完整性

钢琴版保留全混音 SheetSage2 两条旋律轨的全部 **462 个识别音符**：人声旋律 359 个、器乐旋律 103 个。器乐轨补上前奏 52 个、主歌尾部 12 个和间奏 39 个音符；这些器乐音符与人声轨的原始时段没有重叠。歌曲最开头 0–2.62 秒两条轨都没有旋律事件，所以没有凭空补写音符。分离伴奏的 SheetSage2 转录用于复核和弦走向。

## 编配方式

- C# 大调、4/4 拍，约 90.94 BPM，约 245.76 秒。
- 主旋律量化到十六分音符网格。
- 左手根音与五度交替，右手以八分音符分解和弦连接，形成简单钢琴伴奏。
- MusicXML 总谱将旋律放在高音谱表，右手填充和弦置于同谱表下方声部，低音根音放在低音谱表。
- 副歌力度较强，前奏、主歌、间奏和尾奏相对轻。
- 成品共 1,199 个音符：462 个旋律音符与 737 个分解和弦音符，约 3.22 音/拍；《眉间雪》v01 约 3.32 音/拍。

这是一份基于自动识别结果制作的简易改编，不是原钢琴伴奏的逐音符复刻；旋律和和弦尚未经人工校谱。

## 复现

需安装 Python 包 `mido`、`numpy`、`mir_eval`，然后运行：

```bash
python scripts/arrange_piano.py
```

加 `--replace` 可在当前检出目录中重新生成 MIDI 和摘要。

生成双手 MusicXML：

```bash
python scripts/export_musicxml.py
```

已有文件时加 `--replace`。该 MusicXML 已通过 LilyPond 的 MusicXML 导入与 PDF 排版检查。

原曲及其词曲版权归相应权利人所有。本仓库不包含原曲音频，也不授予底层作品的使用权。
