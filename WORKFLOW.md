# SheetSage2 到钢琴编配：完整流程

本文件记录仓库中 MIDI 的实际生成步骤、输入文件、时间规范和编配规则。运行脚本不需要原曲音频，因为所需的 SheetSage2 结果已随仓库提供。

## 1. SheetSage2 原始输出

仓库保留了两次转录结果：

- `source/sheetsage2_fullmix/`：全混音转录，是主旋律与和弦的主要来源。
- `source/sheetsage2_accompaniment/`：Demucs 去人声伴奏转录，用于交叉核对和弦，不替代全混音旋律。

两套目录都保留 `score.abc`、`transcription.mid`、`melody_vocal.mid`、`melody_instrumental.mid`、`chords.mid`、`beat.lab`、`chord.lab`、`key.lab`、`structure.lab`、`events.json` 和 `result.json`。其中 MIDI 音符使用模型输出的时间轴；`beat.lab` 是实测拍点；`chord.lab`、`structure.lab` 和 `key.lab` 是模型的和弦、段落和调性标注。原始 `score.abc` 是 SheetSage2 自己生成的记谱；后续使用的 `leadsheet_normalized.json` 则是为编配另建的、统一到固定节拍格的符号化 lead-sheet 中间表示。

自动识别不是人工校谱。去人声转录的和弦根音与全混音大体相符，因此只作为复核来源；编配仍统一采用全混音的 `chord.lab`。

## 2. 规范化为 Lead Sheet

### 2.1 选旋律

脚本将全混音的 `melody_vocal.mid` 与 `melody_instrumental.mid` 都读入。此次两轨共识别 462 个旋律音符：Vocal 359 个、Ins 103 个；对照原始起止时间后，两轨音符之间没有时间重叠，因此全部纳入，不做“只保留人声”过滤。

这一步补回之前漏掉的旋律：Ins 轨在前奏识别到 52 音、主歌尾部识别到 12 音、间奏识别到 39 音。0–2.62 秒内两条旋律轨均无模型音符，成品保留这一空白，不人工猜写旋律。

### 2.2 将演奏时间映射到节拍格

原始 MIDI 的秒数包含演奏速度变化，不直接拿它作为规整谱面的时间。脚本先把 MIDI tick 通过该 MIDI 自带的 tempo map 转成秒，再根据 `beat.lab` 中相邻拍点进行分段线性映射：

1. 在拍点 `b[i]` 与 `b[i+1]` 之间，位置按两点间的线性比例换算为小数拍 `beat_position`。
2. 每四分音符细分为 4 格，即每格为一个十六分音符；格号为 `round(beat_position * 4)`。
3. 音符起点和终点分别映射到格号；若量化后时值小于一格，保留至少一格。
4. 最后一个拍点之后使用全曲拍间隔中位数外推。全曲长度量化到 372.5 拍。

最终 MIDI 使用固定速度，以 `372.5 * 60 / 245.761083` 计算，约为 90.942 BPM，让规整节拍轴与原曲约 245.761 秒的时长对齐。`beat.lab` 的拍间隔中位数直接换算约为 90.909 BPM；两者差异只是为了对齐全曲终点，不代表音频本身是严格恒速。

### 2.3 规范和弦与段落

`chord.lab` 是带起止秒数的和弦区间。脚本将每个和弦起点投到同一十六分网格；连续相同标签合并，每个标签延续到下一个和弦变化，形成 151 个规范化和弦区间。`N` 表示该处没有和弦，因此不生成和弦音。

调性采用全混音 `key.lab` 的 C# 大调，拍号使用 4/4。`structure.lab` 的段落起点同样映射到网格，用于标注前奏、主歌、副歌、间奏、尾奏及设置力度；它不会改变音符音高。

### 2.4 中间产物

`leadsheet_normalized.json` 是上述规范化结果，包含：

- 以十六分格表示的旋律起止位置、MIDI 音高和来源轨道；
- 以十六分格表示的和弦区间及原始和弦标签；
- 调性、拍号、固定速度、段落边界及规范规则。

检查这个文件可确认 Vocal/Ins 两轨是否都被纳入，以及每个和弦和段落的节拍位置。它是编配使用的机器可读 lead sheet；可读的 SheetSage2 ABC 原谱另存于 `source/sheetsage2_fullmix/score.abc`。

## 3. Lead Sheet 到钢琴 MIDI

### 3.1 旋律声部

规范化旋律保持 SheetSage2 音高，不移调。每个音符依十六分格重建起止，按段落设置力度：副歌较强，主歌中等，前奏/间奏/尾奏较轻。Vocal 和 Ins 原本没有时间重叠，合并后作为钢琴旋律层，不会把两条持续音线硬叠在同一时刻。

### 3.2 简易分解和弦伴奏

每隔两个十六分格（一个八分音符）放一个伴奏音。四个八分音符构成两拍型：

1. 低音：小节前半优先使用和弦根音/转位低音，后半切换到根音上方五度。
2. 高音：按三音、五音、七音（没有七音时用根音）轮流组成分解和弦。
3. 高音落在低音上方的钢琴音域。和弦音集由 `mir_eval.chord` 从 SheetSage2 标签解码，低音最低放在 MIDI 36 附近。
4. 前奏、主歌、间奏、尾奏使用较轻力度，副歌提高力度。

这是简化钢琴伴奏型，不是吉他式扫弦的音色模拟，也不是原伴奏逐音符扒带。

### 3.3 MIDI 写出

输出为 type-1 MIDI，包含 Conductor 轨与一条 GM Acoustic Grand Piano（program 0）轨。PPQ 为 480；一拍 480 ticks，十六分音符为 120 ticks。旋律和伴奏在同一钢琴轨中可同时发声。成品共 1,199 音：462 个旋律音符和 737 个分解和弦音符；音域 MIDI 37–94。

## 4. 验证与复现

`scripts/arrange_piano.py` 在写出后重新解析 MIDI，检查：

- 输出有音符且 MIDI 可解析；
- 每个音符起点和终点都落在 120 ticks 的十六分网格；
- 音高位于钢琴可用范围；
- 总时长与源音频时长相差不超过 5 ms。

运行环境需有 `mido`、`numpy` 和 `mir_eval`：

```bash
python scripts/arrange_piano.py
```

脚本默认拒绝覆盖已有结果。更新 MIDI 和 JSON 中间产物时使用：

```bash
python scripts/arrange_piano.py --replace
```

原曲音频未放入仓库。模型的错误音、漏音和和弦误判仍需人工听审；这里的校验只证明文件结构、节拍网格和时长符合设定，不等同于乐理准确性评估。

## 5. 双手 MusicXML

`scripts/export_musicxml.py` 读取规范化 lead sheet，生成标准 piano grand staff：

- 高音谱表 voice 1：完整 SheetSage2 旋律。
- 高音谱表 voice 2：旋律之间的八分音符分解和弦填充。
- 低音谱表 voice 3：每两拍交替根音/五度低音。
- 和弦符号沿旋律声部时间线放置；跨拍延长音拆分为标准音符并加 tie。
- 各曲目使用自己的调性、速度、段落和小节表；眉间雪保留 9/8 与 SheetSage2 downbeat 推得的不完整小节。

以眉间雪为例，从仓库根目录运行：

```bash
python scripts/prepare_meijianxue_leadsheet.py
python scripts/export_musicxml.py \
  --leadsheet meijianxue/leadsheet_normalized.json \
  --output meijianxue/眉间雪_钢琴谱.musicxml \
  --title "眉间雪 - 钢琴编配"
```

MusicXML 用 `musicxml2ly` 解析并通过 LilyPond PDF 排版检查。检查证明文件可以被谱面软件读取和排版，不代表 SheetSage2 音高及和弦已人工校正。
