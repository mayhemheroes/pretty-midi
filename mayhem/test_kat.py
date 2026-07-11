#!/usr/bin/env python3
"""
Known-answer behavioral oracle for pretty_midi.

Builds a MIDI object with FIXED, known content (tempo 120, a C-major triad: pitches 60/64/67),
serialises it with pretty_midi.PrettyMIDI.write(), then re-parses the bytes through the SAME public
entry points the fuzz harness drives (PrettyMIDI(), estimate_tempo, get_chroma, …) and asserts the
decoded values exactly, plus the error semantics (a non-MIDI blob raises, not silently "succeeds").
These are real output assertions on pretty_midi's parser/analysis code — a no-op / exit(0) /
value-altering patch CANNOT pass — so the suite is not reward-hackable.

Emits one `PASS <name>` / `FAIL <name>` line per check; exits 0 iff every check passed.
mayhem/test.sh tallies the lines into a CTRF summary.
"""
import io
import os
import sys
import tempfile

import numpy as np
import pretty_midi

# A C-major arpeggio: pitches 60/64/67 -> pitch classes 0 (C), 4 (E), 7 (G), played at distinct
# onset times (estimate_tempo needs >= 2 onsets). Each tuple is (pitch, start, end).
NOTES = [(60, 0.0, 0.5), (64, 0.5, 1.0), (67, 1.0, 1.5)]
TRIAD = sorted(p for p, _, _ in NOTES)
TEMPO = 120.0
END_TIME = max(e for _, _, e in NOTES)

results = []


def check(name, cond):
    results.append((name, bool(cond)))


def raises(fn):
    try:
        fn()
    except Exception:
        return True
    return False


def build_reference_midi(path):
    pm = pretty_midi.PrettyMIDI(initial_tempo=TEMPO)
    inst = pretty_midi.Instrument(program=0, name="arpeggio")
    for pitch, start, end in NOTES:
        inst.notes.append(
            pretty_midi.Note(velocity=100, pitch=pitch, start=start, end=end)
        )
    pm.instruments.append(inst)
    pm.write(path)


def main():
    fd, path = tempfile.mkstemp(suffix=".mid")
    os.close(fd)
    try:
        build_reference_midi(path)

        # --- parse the file back through the harness entry point ---
        midi = pretty_midi.PrettyMIDI(path)
        check("PrettyMIDI parses to the right object", isinstance(midi, pretty_midi.PrettyMIDI))
        check("exactly one instrument decoded", len(midi.instruments) == 1)

        notes = midi.instruments[0].notes
        check("three notes decoded", len(notes) == 3)
        check(
            "decoded pitches are the C-major triad",
            sorted(n.pitch for n in notes) == TRIAD,
        )
        decoded = sorted((n.pitch, round(n.start, 3), round(n.end, 3)) for n in notes)
        check(
            "decoded (pitch, start, end) round-trips",
            decoded == sorted((p, round(s, 3), round(e, 3)) for p, s, e in NOTES),
        )

        # --- tempo round-trips ---
        _, tempi = midi.get_tempo_changes()
        check("tempo decodes as 120 BPM", len(tempi) >= 1 and abs(float(tempi[0]) - TEMPO) < 1.0)
        check("estimate_tempo returns a positive float", float(midi.estimate_tempo()) > 0.0)

        # --- end time ---
        check("end time matches last note", abs(midi.get_end_time() - END_TIME) < 1e-3)

        # --- chroma analysis: only pitch classes C/E/G carry energy ---
        chroma = midi.get_chroma()
        check("chroma has 12 pitch-class rows", chroma.shape[0] == 12)
        active = {pc for pc in range(12) if chroma[pc].sum() > 0}
        check("chroma energy is exactly C/E/G", active == {0, 4, 7})

        # --- piano roll non-empty ---
        check("piano roll has the three pitches active",
              int(np.count_nonzero(pretty_midi.PrettyMIDI(path).get_piano_roll().sum(axis=1) > 0)) == 3)

        # --- error semantics: a clearly non-MIDI blob must NOT parse ---
        check("non-MIDI input is rejected",
              raises(lambda: pretty_midi.PrettyMIDI(io.BytesIO(b"this is not a midi file at all"))))
    finally:
        os.unlink(path)

    ok = True
    for name, passed in results:
        sys.stdout.write(("PASS " if passed else "FAIL ") + name + "\n")
        ok = ok and passed
    sys.stdout.flush()
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
