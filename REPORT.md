# Submission Report: The Fingerprint of the Scar

## What we set out to make and for whom

The project is a short Amharic heritage film about a boy reflecting on his
father's hardship and taking responsibility for continuing the family legacy.
The intended audience is young Ethiopians, with 9:16 mobile and 16:9 horizontal
exports.

## What the audience said and what changed

The radio-cut test included at least three listeners from the intended
audience. Their feedback was consolidated; no exact participant count,
identities, dates, or individual quotations were recorded. All understood the
story of a boy reflecting on his father's struggles, struggling to motivate
himself, and facing responsibility for continuing the family legacy. They
reported motivation, curiosity, and sadness. The narration was generally
natural, the scar was memorable, and “ስማ ራሴ” and “ጅራፉን ትቀምሳለህ” stood out.
They considered the story very good overall once the audio issues are
corrected.

The reported audio issues were the town name (`በቶ`, not `ባቶ`), inconsistent
narrator identity, and pronunciation of the closing line
`እና በሰነፍክበት ቅጽበት ያ የደፈረሰው ጠባሳ ይጠራል`. The planned narration
corrections were not implemented. No story or Amharic text was changed in this
finalization. Production-state changes were recording the selected keyframes,
disabling music because no score exists, and keeping the end-card disclosure
accurate to the voice-only film.

## Hardest problem and how it was handled

The radio cut once measured 7.610 seconds despite all ten narration files
existing. In a three-file FFmpeg reproduction, concat alone measured 3.150000
seconds and concat plus sidechain compression measured 3.149958 seconds.
Adding `amix=duration=first` reduced the result to 0.250000 seconds; a
repeated-label control did not truncate it. The original 7.610-second command
was not recorded, so its specific cause remains unknown. The implementation
splits the concatenated voice into separate sidechain and mix branches, and
the integration test checks that the output preserves total narration
duration. See [FAILURES.md](./FAILURES.md) and
[tests/test_radio_cut.py](./tests/test_radio_cut.py).

## A suggested practice that helped

TODO: Choose a practice that helped and explain why. Evidence options to review:
per-call records in [runs.jsonl](./runs.jsonl), the duration regression test in
[tests/test_radio_cut.py](./tests/test_radio_cut.py), or explicit asset choices
in [keyframe_selections.json](./keyframe_selections.json).

## A suggested practice that did not help

TODO: Choose a practice that did not help and explain why. Evidence options to
review: the Colab outage and missing music candidate in [FAILURES.md](./FAILURES.md)
and [EXPERIMENTS.md](./EXPERIMENTS.md), or the measured placeholder-music
problem in [FAILURES.md](./FAILURES.md). These are evidence options, not
assumptions about your experience.

## Ceiling work

No ceiling work is documented in the repository evidence.

## Limitations

- **No score:** Colab never connected, so ACE-Step was never run and the film
  has no music.
- **Narration:** The corrections planned after the radio-cut feedback were not
  implemented.
- **Audience testing:** The visual film was not audience-tested; no second user
  test took place.
- **Character consistency:** The FLUX endpoint did not support keyframe seeds
  or reference-image inputs. Character consistency therefore rests on using
  the same wording in prompts, not on seed reproducibility or image
  conditioning.

## What I would build next

Implement and verify the planned narration corrections, listen to the complete
revised radio cut, and then run an audience test of the visual film. Add a
score only after Colab is available or an approved music file is supplied.
These are next steps, not completed work.
