"""Normalize the checked-in Meijianxue SheetSage2 events for piano notation."""

from __future__ import annotations

import argparse
import bisect
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SONG_DIR = ROOT / "meijianxue"
SOURCE = SONG_DIR / "source" / "sheetsage2_fullmix"
EVENTS = SOURCE / "events.json"
RESULT = SOURCE / "result.json"
OUTPUT = SONG_DIR / "leadsheet_normalized.json"
SUMMARY = SONG_DIR / "arrangement_summary.json"
STYLE_REFERENCE = SONG_DIR / "source" / "style_reference" / "v01_120BPM.mid"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args()
    if any(path.exists() for path in (OUTPUT, SUMMARY)) and not args.replace:
        raise SystemExit(f"Refusing to overwrite {OUTPUT} or {SUMMARY}")

    events = json.loads(EVENTS.read_text(encoding="utf-8"))["events"]
    result = json.loads(RESULT.read_text(encoding="utf-8"))
    melody = []
    raw_chords = []
    raw_sections = []
    downbeats = []
    meter = [4, 4]
    for event in events:
        values = event.get("values", {})
        step = int(event["global_subbeat"])
        rhythm = values.get("rhythm") or {}
        if rhythm.get("meter"):
            meter = [int(x) for x in rhythm["meter"]]
        if rhythm.get("eighth_position") == 0:
            downbeats.append({
                "start_subbeat": step,
                "numerator": meter[0],
                "denominator": meter[1],
            })
        if values.get("chord") is not None:
            symbol = values["chord"]
            if not raw_chords or symbol != raw_chords[-1]["symbol"]:
                raw_chords.append({"start_subbeat": step, "symbol": symbol})
        if values.get("structure") is not None:
            label = values["structure"]
            if not raw_sections or label != raw_sections[-1]["label"]:
                raw_sections.append({"start_subbeat": step, "label": label})
        for note in values.get("melody") or []:
            duration = max(1, int(note.get("duration_steps", 1)))
            melody.append({
                "start_subbeat": step,
                "end_subbeat": step + duration,
                "pitch": int(note["pitch"]),
                "source": "vocal" if int(note.get("track", 0)) == 0 else "instrumental",
            })

    if len(downbeats) < 2:
        raise ValueError("SheetSage2 beat events do not define complete measures")
    end_subbeat = max(
        downbeats[-1]["start_subbeat"],
        max((note["end_subbeat"] for note in melody), default=0),
    )
    bars = []
    for current, following in zip(downbeats, downbeats[1:]):
        start, end = current["start_subbeat"], following["start_subbeat"]
        if end > start:
            denominator = current["denominator"]
            beat_steps = 16 // denominator
            width = end - start
            numerator = width // beat_steps if width % beat_steps == 0 else current["numerator"]
            bars.append({
                "start_subbeat": start,
                "end_subbeat": end,
                "numerator": numerator,
                "denominator": denominator,
                "source_meter_numerator": current["numerator"],
            })
    if bars and bars[-1]["end_subbeat"] != end_subbeat:
        end_subbeat = bars[-1]["end_subbeat"]

    chords = []
    for index, current in enumerate(raw_chords):
        start = current["start_subbeat"]
        end = raw_chords[index + 1]["start_subbeat"] if index + 1 < len(raw_chords) else end_subbeat
        if start < end:
            chords.append({
                "start_subbeat": start,
                "end_subbeat": end,
                "symbol": current["symbol"],
            })

    sections = []
    for index, current in enumerate(raw_sections):
        start = current["start_subbeat"]
        end = raw_sections[index + 1]["start_subbeat"] if index + 1 < len(raw_sections) else end_subbeat
        if start < end:
            sections.append({
                "start_subbeat": start,
                "end_subbeat": end,
                "label": current["label"],
            })

    counts = {
        name: sum(note["source"] == name for note in melody)
        for name in ("vocal", "instrumental")
    }
    if sum(counts.values()) != result["melody_notes"]:
        raise ValueError(
            f"Event melody count {sum(counts.values())} does not match "
            f"SheetSage2 result {result['melody_notes']}"
        )
    melody.sort(key=lambda note: (note["start_subbeat"], note["pitch"], note["source"]))

    source_duration = float(result["duration_seconds"])
    tempo_bpm = 60 * (end_subbeat / 4) / source_duration
    chord_starts = [chord["start_subbeat"] for chord in chords]
    right_hand_accompaniment_notes = 0
    left_hand_bass_notes = 0
    for step in range(0, end_subbeat, 2):
        chord_index = bisect.bisect_right(chord_starts, step) - 1
        if chord_index < 0 or chords[chord_index]["symbol"] in {"N", "X", "?"}:
            continue
        if (step % 8) // 2 == 0:
            left_hand_bass_notes += 1
        else:
            right_hand_accompaniment_notes += 1
    normalized = {
        "schema_version": 1,
        "title": "眉间雪",
        "source": {
            "full_mix_score": "source/sheetsage2_fullmix/score.abc",
            "events": "source/sheetsage2_fullmix/events.json",
            "melody_vocal": "source/sheetsage2_fullmix/melody_vocal.mid",
            "melody_instrumental": "source/sheetsage2_fullmix/melody_instrumental.mid",
            "chords": "source/sheetsage2_fullmix/chord.lab",
            "beat_grid": "source/sheetsage2_fullmix/beat.lab",
            "structure": "source/sheetsage2_fullmix/structure.lab",
        },
        "key": "C major",
        "meter": "variable",
        "tempo_bpm": round(tempo_bpm, 3),
        "source_duration_seconds": source_duration,
        "quantization": {
            "unit": "sixteenth_note",
            "subbeats_per_quarter": 4,
            "midi_ticks_per_quarter": 480,
            "position_source": "SheetSage2 events.global_subbeat",
            "bars_from": "SheetSage2 rhythm.eighth_position == 0",
        },
        "melody_source_counts": counts,
        "bars": bars,
        "sections": sections,
        "melody": melody,
        "chords": chords,
        "input_sha256": {
            name: sha256(SOURCE / name)
            for name in (
                "events.json", "score.abc", "beat.lab", "chord.lab",
                "structure.lab", "result.json",
            )
        },
        "style_reference_sha256": sha256(STYLE_REFERENCE),
    }
    mode = "w" if args.replace else "x"
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open(mode, encoding="utf-8") as stream:
        json.dump(normalized, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    meter_counts = {
        f"{numerator}/{denominator}": sum(
            bar["numerator"] == numerator and bar["denominator"] == denominator
            for bar in bars
        )
        for numerator, denominator in sorted({
            (bar["numerator"], bar["denominator"]) for bar in bars
        })
    }
    summary = {
        "title": "眉间雪",
        "source_score": "source/sheetsage2_fullmix/score.abc",
        "normalized_leadsheet": "leadsheet_normalized.json",
        "style_reference": "source/style_reference/v01_120BPM.mid",
        "duration_seconds": source_duration,
        "tempo_bpm": round(tempo_bpm, 3),
        "key": normalized["key"],
        "bars": len(bars),
        "meter_counts": meter_counts,
        "source_melody_notes": len(melody),
        "note_sources": counts,
        "chords": len(chords),
        "sections": len(sections),
        "grid_end_subbeat": end_subbeat,
        "right_hand_accompaniment_notes": right_hand_accompaniment_notes,
        "left_hand_bass_notes": left_hand_bass_notes,
        "total_notated_notes": (
            len(melody) + right_hand_accompaniment_notes + left_hand_bass_notes
        ),
        "output_musicxml": "眉间雪_钢琴谱.musicxml",
        "arrangement": (
            "Retain all SheetSage2 melody notes; right hand carries melody and "
            "broken-chord fill, left hand plays alternating bass."
        ),
    }
    summary_mode = "w" if args.replace else "x"
    with SUMMARY.open(summary_mode, encoding="utf-8") as stream:
        json.dump(summary, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
