# 眉间雪：双手钢琴编配

本目录使用《眉间雪》自己的 SheetSage2 全混音结果，并用《眉间雪》PiCoGen2 v01 作简洁钢琴织体参考。未上传原曲 Ogg 音频。

## 文件

- `眉间雪_钢琴谱.musicxml`：双手钢琴总谱，122 小节。
- `leadsheet_normalized.json`：旋律、和弦、段落、小节与拍号规范化后的中间谱。
- `arrangement_summary.json`：调性、速度、旋律来源计数、拍号分布及输入哈希。
- `source/sheetsage2_fullmix/`：原曲的 SheetSage2 全混音 ABC、MIDI 分轨、和弦、节拍、结构和事件。
- `source/style_reference/v01_120BPM.mid`：PiCoGen2 v01 钢琴版，仅作编配疏密参考。

## 编配说明

SheetSage2 输出为 C 大调；旋律轨包含 **482 个人声音符和 79 个器乐音符**，共 561 音，均纳入总谱。拍号以 4/4 为主，识别到一个 9/8 小节；部分异常 downbeat 间隔按识别结果记为 1/4、2/4、3/4 短小节，没有强行补齐到整 4/4。

右手弹完整旋律，并在旋律空隙填入分解和弦；左手弹低音根音与五度交替。全谱共 1,514 个音符：561 个旋律、714 个右手伴奏、239 个左手低音。固定速度按规范化网格对齐全曲时长，约 91.865 BPM，谱长约 315.136 秒。

这是依据自动转录制作的钢琴改编，不是原钢琴伴奏逐音符复刻；SheetSage2 的识别结果未经人工校谱。

## 复现

从仓库根目录运行：

```bash
python scripts/prepare_meijianxue_leadsheet.py
python scripts/export_musicxml.py \
  --leadsheet meijianxue/leadsheet_normalized.json \
  --output meijianxue/眉间雪_钢琴谱.musicxml \
  --title "眉间雪 - 钢琴编配"
```

已有输出时给相应脚本加 `--replace`。MusicXML 已通过 LilyPond 导入和 PDF 排版检查。原曲音频未包含在仓库中。
