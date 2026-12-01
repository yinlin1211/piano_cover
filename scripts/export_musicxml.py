"""Export the normalized lead sheet as a two-staff piano MusicXML score."""

from __future__ import annotations

import argparse
import bisect
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from arrange_piano import chord_voicing, pitch_at_or_above


ROOT = Path(__file__).resolve().parents[1]
LEADSHEET = ROOT / "leadsheet_normalized.json"
OUTPUT = ROOT / "棠梨煎雪_钢琴谱.musicxml"
STEPS_PER_QUARTER = 4
STEPS_PER_BAR = 16
DIVISIONS = 4
TICKS_PER_STEP = 1

PITCH_SPELLING = {
    0: ("B", 1),
    1: ("C", 1),
    2: ("D", 0),
    3: ("D", 1),
    4: ("E", 0),
    5: ("E", 1),
    6: ("F", 1),
    7: ("G", 0),
    8: ("G", 1),
    9: ("A", 0),
    10: ("A", 1),
    11: ("B", 0),
}

CHORD_KINDS = {
    "maj": ("major", "maj"),
    "min": ("minor", "m"),
    "7": ("dominant", "7"),
    "maj7": ("major-seventh", "maj7"),
    "min7": ("minor-seventh", "m7"),
    "maj6": ("major-sixth", "6"),
    "min6": ("minor-sixth", "m6"),
    "sus2": ("suspended-second", "sus2"),
    "sus4": ("suspended-fourth", "sus4"),
    "hdim7": ("half-diminished", "m7b5"),
    "dim": ("diminished", "dim"),
    "dim7": ("diminished-seventh", "dim7"),
    "aug": ("augmented", "aug"),
}

NOTATION_DURATIONS = (
    (16, "whole", 0),
    (12, "half", 1),
    (8, "half", 0),
    (6, "quarter", 1),
    (4, "quarter", 0),
    (3, "eighth", 1),
    (2, "eighth", 0),
    (1, "16th", 0),
)

SECTION_NAMES = {
    "intro": "Intro",
    "verse": "Verse",
    "chorus": "Chorus",
    "interlude": "Interlude",
    "outro": "Outro",
}

DYNAMICS = {
    "intro": "p",
    "verse": "mp",
    "chorus": "mf",
    "interlude": "mp",
    "outro": "p",
}


def add(parent, tag, text=None, attrs=None):
    node = ET.SubElement(parent, tag, {
        key: str(value) for key, value in (attrs or {}).items()
    })
    if text is not None:
        node.text = str(text)
    return node


def chord_pitch_class(root: str) -> int:
    letter = root[0]
    base = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}[letter]
    return (base + (1 if root.endswith("#") else -1 if root.endswith("b") else 0)) % 12


def chord_components(symbol: str):
    body, _, bass_interval = symbol.partition("/")
    match = re.fullmatch(r"([A-G](?:#|b)?):(.+)", body)
    if not match:
        raise ValueError(f"Unsupported SheetSage2 chord label: {symbol}")
    root, quality = match.groups()
    if quality not in CHORD_KINDS:
        raise ValueError(f"Unsupported chord quality {quality!r} in {symbol!r}")
    bass_pc = None
    if bass_interval:
        bass_pc = (chord_pitch_class(root) + int(bass_interval)) % 12
    return root, quality, bass_pc


def chord_label(symbol: str) -> str:
    root, quality, bass_pc = chord_components(symbol)
    enharmonic = {
        "C#": "Db",
        "D#": "Eb",
        "F#": "Gb",
        "G#": "Ab",
        "A#": "Bb",
    }
    root_label = enharmonic.get(root, root)
    suffix = {
        "maj": "",
        "min": "m",
        "7": "7",
        "maj7": "maj7",
        "min7": "m7",
        "maj6": "6",
        "min6": "m6",
        "sus2": "sus2",
        "sus4": "sus4",
        "hdim7": "m7b5",
        "dim": "dim",
        "dim7": "dim7",
        "aug": "aug",
    }[quality]
    label = root_label + suffix
    if bass_pc is not None:
        pitch_label = {
            0: "C", 1: "Db", 2: "D", 3: "Eb", 4: "E", 5: "F",
            6: "Gb", 7: "G", 8: "Ab", 9: "A", 10: "Bb", 11: "B",
        }[bass_pc]
        label += f"/{pitch_label}"
    return label


def add_root(parent, tag, pitch_class: int):
    step, alter = PITCH_SPELLING[pitch_class % 12]
    node = add(parent, tag)
    add(node, f"{tag}-step", step)
    if alter:
        add(node, f"{tag}-alter", alter)
    return node


def add_chord_label(measure, chord, relative_offset):
    symbol = chord["symbol"]
    if symbol in {"N", "X", "?"}:
        return
    direction = add(measure, "direction", attrs={"placement": "above"})
    direction_type = add(direction, "direction-type")
    words = add(direction_type, "words", chord_label(symbol))
    words.set("font-weight", "bold")
    if relative_offset:
        add(direction, "offset", relative_offset)
    add(direction, "staff", 1)


def add_direction(measure, offset, section=None, tempo=None):
    direction = add(measure, "direction", attrs={"placement": "above"})
    direction_type = add(direction, "direction-type")
    if section is not None:
        words = add(direction_type, "words", SECTION_NAMES.get(section, section.title()))
        words.set("font-weight", "bold")
        dynamics = add(direction_type, "dynamics")
        add(dynamics, DYNAMICS.get(section, "mp"))
    if tempo is not None:
        metronome = add(direction_type, "metronome")
        add(metronome, "beat-unit", "quarter")
        add(metronome, "per-minute", f"{tempo:.2f}")
        sound = add(direction, "sound")
        sound.set("tempo", f"{tempo:.3f}")
    if offset:
        add(direction, "offset", offset)
    add(direction, "staff", 1)


def split_note(note, start, end):
    """Split at beat boundaries and into standard/dotted note values."""
    cursor = start
    original_start = note["start_subbeat"]
    original_end = note["end_subbeat"]
    pieces = []
    while cursor < end:
        beat_end = min(end, ((cursor // STEPS_PER_QUARTER) + 1) * STEPS_PER_QUARTER)
        remaining = beat_end - cursor
        duration, note_type, dots = next(
            item for item in NOTATION_DURATIONS if item[0] <= remaining
        )
        pieces.append({
            "start": cursor,
            "end": cursor + duration,
            "pitch": note["pitch"],
            "tie_stop": cursor > original_start,
            "tie_start": cursor + duration < original_end,
            "type": note_type,
            "dots": dots,
        })
        cursor += duration
    return pieces


def make_note(parent, pitch, duration, note_type, staff, *, voice=1, dots=0,
              tie_start=False, tie_stop=False, stem=None):
    note = add(parent, "note")
    pitch_node = add(note, "pitch")
    step, alter = PITCH_SPELLING[pitch % 12]
    add(pitch_node, "step", step)
    if alter:
        add(pitch_node, "alter", alter)
    natural_pc = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}[step]
    octave = (pitch - natural_pc - alter) // 12 - 1
    add(pitch_node, "octave", octave)
    add(note, "duration", duration)
    if tie_stop:
        add(note, "tie", attrs={"type": "stop"})
    if tie_start:
        add(note, "tie", attrs={"type": "start"})
    add(note, "voice", voice)
    add(note, "type", note_type)
    for _ in range(dots):
        add(note, "dot")
    if stem:
        add(note, "stem", stem)
    add(note, "staff", staff)
    if tie_start or tie_stop:
        notations = add(note, "notations")
        if tie_stop:
            add(notations, "tied", attrs={"type": "stop"})
        if tie_start:
            add(notations, "tied", attrs={"type": "start"})
    return note


def make_rest(parent, duration, note_type, staff, voice, dots=0):
    note = add(parent, "note")
    add(note, "rest")
    add(note, "duration", duration)
    add(note, "voice", voice)
    add(note, "type", note_type)
    for _ in range(dots):
        add(note, "dot")
    add(note, "staff", staff)
    return note


def fill_staff(measure, notes, measure_start, measure_end, staff, voice, stem):
    pieces = []
    for note in notes:
        start = max(note["start_subbeat"], measure_start)
        end = min(note["end_subbeat"], measure_end)
        if end <= start:
            continue
        pieces.extend(split_note(note, start, end))
    pieces.sort(key=lambda piece: (piece["start"], piece["pitch"]))

    cursor = measure_start
    for piece in pieces:
        if piece["start"] < cursor:
            raise ValueError(
                f"Overlapping notes on staff {staff} near subbeat {piece['start']}"
            )
        if piece["start"] > cursor:
            emit_rest(measure, piece["start"] - cursor, staff, voice)
        make_note(
            measure,
            piece["pitch"],
            piece["end"] - piece["start"],
            piece["type"],
            staff,
            voice=voice,
            dots=piece["dots"],
            tie_start=piece["tie_start"],
            tie_stop=piece["tie_stop"],
            stem=stem,
        )
        cursor = piece["end"]
    if cursor < measure_end:
        emit_rest(measure, measure_end - cursor, staff, voice)


def emit_rest(measure, duration_steps, staff, voice):
    cursor = 0
    while cursor < duration_steps:
        remaining = duration_steps - cursor
        duration, note_type, dots = next(
            item for item in NOTATION_DURATIONS if item[0] <= remaining
        )
        make_rest(measure, duration, note_type, staff, voice, dots=dots)
        cursor += duration


def build_accompaniment_hands(leadsheet):
    chords = leadsheet["chords"]
    chord_starts = [item["start_subbeat"] for item in chords]
    sections = [
        (item["start_subbeat"], item["label"])
        for item in leadsheet["sections"]
    ]
    section_starts = [item[0] for item in sections]
    end = leadsheet["sections"][-1]["end_subbeat"]
    right_hand = []
    left_hand = []
    for step in range(0, end, 2):
        index = bisect.bisect_right(chord_starts, step) - 1
        if index < 0:
            continue
        chord = chord_voicing(chords[index]["symbol"])
        if chord is None:
            continue
        halfbar = (step // 8) % 2
        eighth_position = (step % 8) // 2
        bass_pc = chord["bass"] if halfbar == 0 else (chord["root"] + 7) % 12
        bass = 36 + (bass_pc - 0) % 12
        if bass > 47:
            bass -= 12
        third = pitch_at_or_above(chord["third"], bass + 12)
        fifth = pitch_at_or_above(chord["fifth"], third + 1)
        upper_pc = chord["seventh"] if chord["has_seventh"] else chord["root"]
        upper = pitch_at_or_above(upper_pc, fifth + 1)
        start = {
            "start_subbeat": step,
            "end_subbeat": min(step + 2, end),
        }
        if eighth_position == 0:
            left_hand.append({**start, "pitch": bass})
        else:
            pitch = (bass, third, fifth, upper)[eighth_position]
            right_hand.append({**start, "pitch": pitch})
    return right_hand, left_hand


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args()
    if args.output.exists() and not args.replace:
        raise SystemExit(f"Refusing to overwrite {args.output}")

    leadsheet = json.loads(LEADSHEET.read_text(encoding="utf-8"))
    melody = leadsheet["melody"]
    right_hand, left_hand = build_accompaniment_hands(leadsheet)
    end_subbeat = leadsheet["sections"][-1]["end_subbeat"]
    measure_count = (end_subbeat + STEPS_PER_BAR - 1) // STEPS_PER_BAR

    root = ET.Element("score-partwise", {"version": "4.0"})
    work = add(root, "work")
    add(work, "work-title", "棠梨煎雪 - 钢琴编配")
    identification = add(root, "identification")
    add(add(identification, "encoding"), "software", "piano_cover MusicXML exporter")
    part_list = add(root, "part-list")
    score_part = add(part_list, "score-part", attrs={"id": "P1"})
    add(score_part, "part-name", "Piano")
    add(score_part, "part-abbreviation", "Pno.")
    instrument = add(score_part, "score-instrument", attrs={"id": "P1-I1"})
    add(instrument, "instrument-name", "Acoustic Grand Piano")
    midi_instrument = add(score_part, "midi-instrument", attrs={"id": "P1-I1"})
    add(midi_instrument, "midi-channel", 1)
    add(midi_instrument, "midi-program", 1)
    part = add(root, "part", attrs={"id": "P1"})

    sections = leadsheet["sections"]
    chords = leadsheet["chords"]
    section_index = 0
    previous_section = None
    for measure_index in range(measure_count):
        measure_start = measure_index * STEPS_PER_BAR
        measure_end = min(measure_start + STEPS_PER_BAR, end_subbeat)
        measure = add(part, "measure", attrs={"number": measure_index + 1})
        if measure_end - measure_start < STEPS_PER_BAR:
            measure.set("implicit", "yes")

        if measure_index == 0:
            attributes = add(measure, "attributes")
            add(attributes, "divisions", DIVISIONS)
            key = add(attributes, "key")
            add(key, "fifths", 7)
            add(key, "mode", "major")
            time = add(attributes, "time")
            add(time, "beats", 4)
            add(time, "beat-type", 4)
            add(attributes, "staves", 2)
            clef_g = add(attributes, "clef", attrs={"number": 1})
            add(clef_g, "sign", "G")
            add(clef_g, "line", 2)
            add(clef_g, "clef-octave-change", -1)
            clef_f = add(attributes, "clef", attrs={"number": 2})
            add(clef_f, "sign", "F")
            add(clef_f, "line", 4)

        if measure_index and measure_index % 4 == 0:
            print_node = add(measure, "print", attrs={"new-system": "yes"})
            system = add(print_node, "system-layout")
            add(system, "system-distance", 110)

        while section_index + 1 < len(sections) and sections[section_index + 1]["start_subbeat"] <= measure_start:
            section_index += 1
        current_section = sections[section_index]["label"]
        if current_section != previous_section:
            section_offset = max(
                0, sections[section_index]["start_subbeat"] - measure_start
            )
            add_direction(
                measure,
                section_offset,
                section=current_section,
                tempo=leadsheet["tempo_bpm"] if measure_index == 0 else None,
            )
            previous_section = current_section
        elif measure_index == 0:
            add_direction(measure, 0, tempo=leadsheet["tempo_bpm"])

        previous_chord_offset = 0
        for chord in chords:
            if measure_start <= chord["start_subbeat"] < measure_end:
                chord_offset = chord["start_subbeat"] - measure_start
                add_chord_label(measure, chord, chord_offset - previous_chord_offset)
                previous_chord_offset = chord_offset

        fill_staff(measure, melody, measure_start, measure_end, 1, 1, "up")
        backup = add(measure, "backup")
        add(backup, "duration", (measure_end - measure_start) * TICKS_PER_STEP)
        fill_staff(measure, right_hand, measure_start, measure_end, 1, 2, "down")
        backup = add(measure, "backup")
        add(backup, "duration", (measure_end - measure_start) * TICKS_PER_STEP)
        fill_staff(measure, left_hand, measure_start, measure_end, 2, 3, "down")

        if measure_index == measure_count - 1:
            barline = add(measure, "barline", attrs={"location": "right"})
            add(barline, "bar-style", "light-heavy")

    tree = ET.ElementTree(root)
    ET.indent(tree, space="  ")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    tree.write(args.output, encoding="utf-8", xml_declaration=True)
    print(json.dumps({
        "output": str(args.output),
        "measures": measure_count,
        "right_hand_melody_notes": len(melody),
        "right_hand_accompaniment_notes": len(right_hand),
        "left_hand_bass_notes": len(left_hand),
        "total_notated_notes": len(melody) + len(right_hand) + len(left_hand),
        "tempo_bpm": leadsheet["tempo_bpm"],
        "key": leadsheet["key"],
        "meter": "4/4",
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    raise SystemExit(main())
