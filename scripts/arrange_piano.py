"""Build a quantized single-piano arrangement from the Tangli SheetSage2 MIDI."""

from __future__ import annotations

import bisect
import argparse
import hashlib
import json
from pathlib import Path

import mido
import numpy as np
import mir_eval.chord


ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / "source" / "sheetsage2_fullmix"
SOURCE_MELODY = SOURCE_DIR / "melody_vocal.mid"
SOURCE_INSTRUMENTAL = SOURCE_DIR / "melody_instrumental.mid"
SOURCE_CHORDS = SOURCE_DIR / "chord.lab"
SOURCE_BEATS = SOURCE_DIR / "beat.lab"
SOURCE_STRUCTURE = SOURCE_DIR / "structure.lab"
SOURCE_RESULT = SOURCE_DIR / "result.json"
STYLE_MIDI = ROOT / "source" / "style_reference_v01.mid"
ACCOMPANIMENT_SCORE_DIR = ROOT / "source" / "sheetsage2_accompaniment"
PPQ = 480
SUBBEATS_PER_BEAT = 4
TICKS_PER_SUBBEAT = PPQ // SUBBEATS_PER_BEAT


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_intervals(path: Path):
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        start, end, label = line.split(maxsplit=2)
        rows.append((float(start), float(end), label))
    return rows


def midi_tempo_map(midi: mido.MidiFile):
    events = []
    for track in midi.tracks:
        tick = 0
        for msg in track:
            tick += msg.time
            if msg.type == "set_tempo":
                events.append((tick, msg.tempo))
    events.sort()
    if not events or events[0][0] != 0:
        events.insert(0, (0, 500000))
    return events


def tick_to_seconds(tick: int, midi: mido.MidiFile, tempo_map):
    seconds = 0.0
    previous_tick, tempo = tempo_map[0]
    for next_tick, next_tempo in tempo_map[1:]:
        if tick <= next_tick:
            break
        seconds += mido.tick2second(
            next_tick - previous_tick, midi.ticks_per_beat, tempo
        )
        previous_tick, tempo = next_tick, next_tempo
    return seconds + mido.tick2second(tick - previous_tick, midi.ticks_per_beat, tempo)


def read_notes(path: Path):
    midi = mido.MidiFile(path)
    tempos = midi_tempo_map(midi)
    notes = []
    for track in midi.tracks:
        absolute_tick = 0
        active = {}
        for msg in track:
            absolute_tick += msg.time
            if msg.type == "note_on" and msg.velocity > 0:
                active.setdefault(msg.note, []).append((absolute_tick, msg.velocity))
            elif msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0):
                pending = active.get(msg.note, [])
                if pending:
                    start_tick, velocity = pending.pop(0)
                    notes.append((
                        tick_to_seconds(start_tick, midi, tempos),
                        tick_to_seconds(absolute_tick, midi, tempos),
                        msg.note,
                        velocity,
                    ))
    return midi, notes


def grid_mapper(beat_times):
    periods = np.diff(beat_times)
    period = float(np.median(periods))

    def quantize(time_seconds: float) -> int:
        index = bisect.bisect_right(beat_times, time_seconds) - 1
        if index < 0:
            beat_position = (time_seconds - beat_times[0]) / period
        elif index >= len(beat_times) - 1:
            beat_position = len(beat_times) - 1 + (
                time_seconds - beat_times[-1]
            ) / period
        else:
            interval = beat_times[index + 1] - beat_times[index]
            beat_position = index + (time_seconds - beat_times[index]) / interval
        return max(0, int(round(beat_position * SUBBEATS_PER_BEAT)))

    return quantize, period


def chord_voicing(symbol: str):
    if symbol in {"N", "X", "?"}:
        return None
    root, bitmap, bass = mir_eval.chord.encode(
        symbol, reduce_extended_chords=True
    )
    if root < 0:
        return None
    intervals = {int(index) for index in np.flatnonzero(bitmap > 0)}
    if not intervals:
        return None
    root = int(root) % 12
    bass_pc = (root + int(bass)) % 12
    third = next((step for step in (3, 4, 2, 5) if step in intervals), 0)
    fifth = next((step for step in (7, 6, 8) if step in intervals), third)
    seventh = next((step for step in (10, 11, 9) if step in intervals), 0)
    return {
        "root": root,
        "bass": bass_pc,
        "third": (root + third) % 12,
        "fifth": (root + fifth) % 12,
        "seventh": (root + seventh) % 12 if seventh else root,
        "has_seventh": bool(seventh),
    }


def pitch_at_or_above(pitch_class: int, lower_bound: int) -> int:
    return lower_bound + (pitch_class - lower_bound) % 12


def load_chord_grid(quantize):
    chord_events = []
    for start, _end, symbol in read_intervals(SOURCE_CHORDS):
        step = quantize(start)
        if chord_events and step == chord_events[-1][0]:
            chord_events[-1] = (step, symbol)
        elif not chord_events or symbol != chord_events[-1][1]:
            chord_events.append((step, symbol))
    return chord_events


def chord_at(step: int, chord_events, chord_starts):
    index = bisect.bisect_right(chord_starts, step) - 1
    if index < 0:
        return None
    return chord_voicing(chord_events[index][1])


def section_at(step: int, section_events, starts):
    index = bisect.bisect_right(starts, step) - 1
    return section_events[index][1] if index >= 0 else "intro"


def build_track(name: str, notes):
    track = mido.MidiTrack()
    track.append(mido.MetaMessage("track_name", name=name, time=0))
    track.append(mido.Message("program_change", channel=0, program=0, time=0))
    events = []
    for start, end, pitch, velocity in notes:
        events.append((int(start), 1, int(pitch), int(velocity)))
        events.append((int(end), 0, int(pitch), 0))
    events.sort(key=lambda event: (event[0], event[1], event[2]))
    previous_tick = 0
    for tick, is_on, pitch, velocity in events:
        track.append(mido.Message(
            "note_on" if is_on else "note_off",
            channel=0,
            note=pitch,
            velocity=velocity,
            time=tick - previous_tick,
        ))
        previous_tick = tick
    return track


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--replace",
        action="store_true",
        help="replace this package's previously generated MIDI and summary",
    )
    args = parser.parse_args()
    output_path = ROOT / "棠梨煎雪_简易钢琴编配.mid"
    summary_path = ROOT / "arrangement_summary.json"
    leadsheet_path = ROOT / "leadsheet_normalized.json"
    if any(path.exists() for path in (output_path, summary_path, leadsheet_path)) and not args.replace:
        raise SystemExit(f"Refusing to overwrite {output_path}")

    beat_rows = [
        line.split()
        for line in SOURCE_BEATS.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    beat_times = [float(row[0]) for row in beat_rows]
    quantize, median_beat_seconds = grid_mapper(beat_times)
    median_bpm = 60.0 / median_beat_seconds
    source_duration = float(json.loads(SOURCE_RESULT.read_text())["duration_seconds"])

    chord_events = load_chord_grid(quantize)
    chord_starts = [step for step, _ in chord_events]
    section_events = [
        (quantize(start), label)
        for start, _end, label in read_intervals(SOURCE_STRUCTURE)
    ]
    section_starts = [step for step, _ in section_events]

    _, vocal_source = read_notes(SOURCE_MELODY)
    _, instrumental_source = read_notes(SOURCE_INSTRUMENTAL)
    melody_notes = []
    melody_source_counts = {
        "vocal": 0,
        "intro_instrumental": 0,
        "verse_instrumental": 0,
        "interlude_instrumental": 0,
    }
    for source_name, source_notes in (
        ("vocal", vocal_source),
        ("instrumental", instrumental_source),
    ):
        for start, end, pitch, _velocity in source_notes:
            start_step, end_step = quantize(start), quantize(end)
            end_step = max(start_step + 1, end_step)
            section = section_at(start_step, section_events, section_starts)
            normalized_source = f"{section}_instrumental" if source_name == "instrumental" else source_name
            melody_notes.append((start_step, end_step, pitch, start, normalized_source))
            melody_source_counts[normalized_source] += 1

    accompaniment_notes = []
    final_step = max((end for _, end, _, _, _ in melody_notes), default=0)
    song_end_step = max(quantize(source_duration), final_step)
    bpm = (song_end_step / SUBBEATS_PER_BEAT) * 60.0 / source_duration

    normalized_chords = []
    for index, (start_step, symbol) in enumerate(chord_events):
        end_step = chord_events[index + 1][0] if index + 1 < len(chord_events) else song_end_step
        if end_step > start_step:
            normalized_chords.append({
                "start_subbeat": start_step,
                "end_subbeat": end_step,
                "symbol": symbol,
            })
    normalized_sections = []
    raw_sections = read_intervals(SOURCE_STRUCTURE)
    for index, (start, end, label) in enumerate(raw_sections):
        start_step = quantize(start)
        end_step = quantize(end)
        if index + 1 < len(raw_sections):
            end_step = min(end_step, quantize(raw_sections[index + 1][0]))
        if end_step > start_step:
            normalized_sections.append({
                "start_subbeat": start_step,
                "end_subbeat": end_step,
                "label": label,
            })
    normalized_leadsheet = {
        "schema_version": 1,
        "title": "棠梨煎雪",
        "source": {
            "full_mix_score": str((SOURCE_DIR / "score.abc").relative_to(ROOT)),
            "vocal_melody": str(SOURCE_MELODY.relative_to(ROOT)),
            "instrumental_melody": str(SOURCE_INSTRUMENTAL.relative_to(ROOT)),
            "chords": str(SOURCE_CHORDS.relative_to(ROOT)),
            "beat_grid": str(SOURCE_BEATS.relative_to(ROOT)),
            "sections": str(SOURCE_STRUCTURE.relative_to(ROOT)),
        },
        "key": "C# major",
        "meter": [4, 4],
        "tempo_bpm": round(bpm, 3),
        "source_duration_seconds": source_duration,
        "quantization": {
            "unit": "sixteenth_note",
            "subbeats_per_quarter": SUBBEATS_PER_BEAT,
            "subbeats_per_bar": 16,
            "midi_ticks_per_quarter": PPQ,
        },
        "selection_rule": (
            "Retain every SheetSage2 vocal- and instrumental-melody note; "
            "instrumental events are labelled by section."
        ),
        "sections": normalized_sections,
        "melody": [
            {
                "start_subbeat": start,
                "end_subbeat": end,
                "pitch": pitch,
                "source": source_name,
            }
            for start, end, pitch, _source_time, source_name in sorted(
                melody_notes, key=lambda note: (note[0], note[2])
            )
        ],
        "chords": normalized_chords,
    }
    leadsheet_mode = "w" if args.replace else "x"
    with leadsheet_path.open(leadsheet_mode, encoding="utf-8") as stream:
        json.dump(normalized_leadsheet, stream, indent=2, ensure_ascii=False)
        stream.write("\n")

    for step in range(0, song_end_step, 2):
        chord = chord_at(step, chord_events, chord_starts)
        if chord is None:
            continue
        halfbar_position = (step // 8) % 2
        eighth_position = (step % 8) // 2
        section = section_at(step, section_events, section_starts)
        velocity_base = {"intro": 48, "verse": 54, "chorus": 64, "outro": 46}.get(
            section, 52
        )

        root_pc = chord["root"]
        bass_pc = chord["bass"] if halfbar_position == 0 else (root_pc + 7) % 12
        bass = pitch_at_or_above(bass_pc, 36)
        third = pitch_at_or_above(chord["third"], bass + 12)
        fifth = pitch_at_or_above(chord["fifth"], third + 1)
        upper_pc = chord["seventh"] if chord["has_seventh"] else root_pc
        upper = pitch_at_or_above(upper_pc, fifth + 1)
        pattern = (bass, third, fifth, upper)
        pitch = pattern[eighth_position]

        velocity = velocity_base + (10 if eighth_position == 0 else 0)
        if eighth_position == 2:
            velocity += 4
        start_tick = step * TICKS_PER_SUBBEAT
        end_tick = (step + 2) * TICKS_PER_SUBBEAT
        accompaniment_notes.append((start_tick, end_tick, pitch, velocity))

    melody_track_notes = []
    for start_step, end_step, pitch, source_time, _source_name in melody_notes:
        section = section_at(start_step, section_events, section_starts)
        velocity = {"intro": 76, "verse": 82, "chorus": 92, "outro": 74,
                    "interlude": 80}.get(
            section, 80
        )
        melody_track_notes.append((
            start_step * TICKS_PER_SUBBEAT,
            end_step * TICKS_PER_SUBBEAT,
            pitch,
            velocity,
        ))

    midi = mido.MidiFile(type=1, ticks_per_beat=PPQ)
    conductor = mido.MidiTrack()
    conductor.append(mido.MetaMessage("track_name", name="Conductor", time=0))
    conductor.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm), time=0))
    conductor.append(mido.MetaMessage("time_signature", numerator=4, denominator=4, time=0))
    conductor.append(mido.MetaMessage("key_signature", key="C#", time=0))
    song_end_tick = song_end_step * TICKS_PER_SUBBEAT
    conductor.append(mido.MetaMessage("end_of_track", time=song_end_tick))
    midi.tracks.append(conductor)
    midi.tracks.append(build_track("Piano", melody_track_notes + accompaniment_notes))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    midi.save(output_path)

    parsed = mido.MidiFile(output_path)
    parsed_notes = []
    parsed_note_ends = []
    absolute_tick = 0
    for msg in parsed.tracks[1]:
        absolute_tick += msg.time
        if msg.type == "note_on" and msg.velocity > 0:
            parsed_notes.append((absolute_tick, msg.note))
        elif msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0):
            parsed_note_ends.append(absolute_tick)
    if not parsed_notes:
        raise RuntimeError("Generated MIDI has no notes")
    if any(tick % TICKS_PER_SUBBEAT for tick, _ in parsed_notes) or any(
        tick % TICKS_PER_SUBBEAT for tick in parsed_note_ends
    ):
        raise RuntimeError("A note boundary is outside the sixteenth-note grid")
    if any(not 21 <= pitch <= 108 for _, pitch in parsed_notes):
        raise RuntimeError("Generated note falls outside the piano range")
    if abs(parsed.length - source_duration) > 0.005:
        raise RuntimeError("Generated MIDI does not span the full beat grid")

    style = mido.MidiFile(STYLE_MIDI)
    style_count = sum(
        1 for track in style.tracks for msg in track
        if msg.type == "note_on" and msg.velocity > 0
    )
    style_end = max(
        (sum(msg.time for msg in track) for track in style.tracks),
        default=0,
    )
    style_beats = style_end / style.ticks_per_beat
    source_hashes = {
        path.name: sha256(path)
        for path in (
            SOURCE_MELODY, SOURCE_INSTRUMENTAL, SOURCE_CHORDS, SOURCE_BEATS,
            SOURCE_STRUCTURE, SOURCE_RESULT, STYLE_MIDI,
        )
    }
    summary = {
        "source_melody_midi": str(SOURCE_MELODY.relative_to(ROOT)),
        "source_instrumental_midi": str(SOURCE_INSTRUMENTAL.relative_to(ROOT)),
        "source_chord_lab": str(SOURCE_CHORDS.relative_to(ROOT)),
        "source_beat_lab": str(SOURCE_BEATS.relative_to(ROOT)),
        "source_accompaniment_score": str(ACCOMPANIMENT_SCORE_DIR.relative_to(ROOT)),
        "normalized_leadsheet": str(leadsheet_path.relative_to(ROOT)),
        "reference_style_midi": str(STYLE_MIDI.relative_to(ROOT)),
        "input_sha256": source_hashes,
        "tempo_bpm": round(bpm, 3),
        "tempo_basis": (
            f"median beat estimate {median_bpm:.3f} BPM, adjusted slightly to align "
            "the full-song end with the final eighth-note grid position"
        ),
        "source_duration_seconds": source_duration,
        "meter": "4/4",
        "key": "C# major",
        "quantization": "1/16 note; one beat is four subbeats",
        "melody_notes_retained": len(melody_track_notes),
        "melody_source_counts": melody_source_counts,
        "arpeggio_notes": len(accompaniment_notes),
        "total_notes": len(parsed_notes),
        "pitch_range": [
            min(pitch for _, pitch in parsed_notes),
            max(pitch for _, pitch in parsed_notes),
        ],
        "song_beats": round(song_end_tick / PPQ, 3),
        "midi_duration_seconds": round(parsed.length, 3),
        "style_reference_notes": style_count,
        "style_reference_beats": round(style_beats, 3),
        "style_reference_notes_per_beat": round(style_count / style_beats, 3),
        "output": str(output_path.relative_to(ROOT)),
        "arrangement": (
            "All SheetSage2 vocal and instrumental melody events are retained. "
            "Eighth-note broken chords with alternating bass; "
            "chorus velocities are stronger."
        ),
    }
    summary_mode = "w" if args.replace else "x"
    with summary_path.open(summary_mode, encoding="utf-8") as stream:
        json.dump(summary, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
