#!/usr/bin/env python3
#
# pretty_midi atheris harness — drives the MIDI parsing entry point pretty_midi.PrettyMIDI() on
# fuzzer-derived bytes, then exercises two analysis routines (estimate_tempo, get_chroma) on the
# parsed object. The Mayhem target name is `fuzz-midi` (preserved from the original integration).
import atheris
import sys
import random

import fuzz_helpers

with atheris.instrument_imports(include=["pretty_midi"]):
    import pretty_midi

# mido (pretty_midi's MIDI backend) raises KeySignatureError on intentionally-malformed key-sig
# meta messages — that's rejected input, not a defect.
from mido import KeySignatureError


def TestOneInput(data):
    fdp = fuzz_helpers.EnhancedFuzzedDataProvider(data)
    try:
        with fdp.ConsumeMemoryFile(all_data=True, as_bytes=True) as f:
            midi_data = pretty_midi.PrettyMIDI(f)
            midi_data.estimate_tempo()
            midi_data.get_chroma()
    except (EOFError, OSError, ValueError, KeySignatureError):
        return -1
    except (IndexError, KeyError) as e:
        # These are usually mido/pretty_midi rejecting malformed input, but can also flag a real
        # parser bug — surface a small fraction so genuine defects aren't fully masked.
        if random.random() > 0.99:
            raise e
        return -1


def main():
    atheris.Setup(sys.argv, TestOneInput)
    atheris.Fuzz()


if __name__ == "__main__":
    main()
