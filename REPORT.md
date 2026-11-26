# Submission Report: The Fingerprint of the Scar

## What we set out to make and for whom

The project is a short Amharic heritage film about a boy reflecting on his
father's hardship and taking responsibility for continuing the family legacy.
The intended audience is young Ethiopians, with 9:16 mobile and 16:9 horizontal
exports.

## What the audience said and what changed

**Radio-cut test:** At least three listeners from the intended audience gave
consolidated feedback; no exact participant count, identities, dates, or
individual quotations were recorded. All understood the boy's reflection on
his father's struggles, his difficulty motivating himself, and his
responsibility for continuing the family legacy. They reported motivation,
curiosity, and sadness. The narration was generally natural, the scar was
memorable, and “ስማ ራሴ” and “ጅራፉን ትቀምሳለህ” stood out. They considered the story
very good overall once the audio issues are corrected.

The reported audio issues were the town name (`በቶ`, not `ባቶ`), inconsistent
narrator identity, and pronunciation of the closing line
`እና በሰነፍክበት ቅጽበት ያ የደፈረሰው ጠባሳ ይጠራል`.

**Second visual test:** 2 people from the intended audience saw the film on a
mobile phone. Their reported words were: “inspiring and motivating”; “the
sadness on the characters' faces is incredible”; “the motivation and the
burden were visible in the boy's eyes”; subtitles were “well placed”; and
“there was no scar on the father's face.”

The second test led to a prompt-only scar fix attempt: the existing scar
wording was moved to the start of the S06 and S07 image prompts. Those images
have not been regenerated in this task, so the visual result is unverified.
The planned narration corrections were not implemented. No story or Amharic
text was changed.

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
- **Audience testing:** Two intended-audience viewers saw the visual film on a
  mobile phone. The S06/S07 prompt change has not been followed by a new
  audience review, so the scar fix's effectiveness is unverified.
- **Character consistency:** The FLUX endpoint did not support keyframe seeds
  or reference-image inputs. Character consistency therefore rests on using
  the same wording in prompts, not on seed reproducibility or image
  conditioning.

## What I would build next

After explicit approval, regenerate only S06 and S07, check whether the scar
is visible, and ask for another visual review. Separately, implement and verify
the planned narration corrections and listen to the complete revised radio
cut. Add a score only after Colab is available or an approved music file is
supplied. These are next steps, not completed work.
