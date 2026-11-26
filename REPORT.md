# Submission Report: The Fingerprint of the Scar

## What we set out to make and for whom

The project is a short Amharic heritage film about a boy reflecting on his
father's hardship and taking responsibility for continuing the family legacy.
The intended audience is young Ethiopians. The same centered keyframes are
rendered for mobile 9:16 and horizontal 16:9 viewing.

## What the audience said and what changed

The radio-cut test involved at least three listeners from the intended
audience; feedback was consolidated, with no exact count or individual
responses recorded. All understood the boy's reflection on his father's
struggles, his difficulty motivating himself, and the responsibility of
continuing the family legacy. Reported emotions were motivation, curiosity,
and sadness. The narration was generally natural, the scar was memorable, and
“ስማ ራሴ” and “ጅራፉን ትቀምሳለህ” stood out. Listeners considered the story very
good overall once the audio issues are corrected.

The reported issues were the place name (`በቶ`, not `ባቶ`), inconsistent
narrator identity, and pronunciation of the closing line
`እና በሰነፍክበት ቅጽበት ያ የደፈረሰው ጠባሳ ይጠራል`.
The resulting narration revisions remain planned, not verified as complete;
this finalization did not edit Amharic text or regenerate narration. For this
submission render, the selected keyframe attempts are recorded in
`keyframe_selections.json`, and music is disabled because no chosen score or
candidate log is available. The AI end-card text names visuals and narration,
not music, because the render has no music track.

## Hardest problem and solution

The radio cut once measured 7.610 seconds despite ten narration files. In the
small FFmpeg reproduction, concat and sidechain compression retained the full
voice duration, while `amix=duration=first` reduced the result to the first
0.250-second fixture; a repeated-label control did not truncate it. The exact
command from the original 7.610-second run was not recorded, so that run's
specific cause remains unknown. The fix splits the concatenated voice into
separate sidechain and mix branches, with an integration test that checks the
mix against total narration duration. Evidence and limits are in
`FAILURES.md`.

## Suggested practice that helped

TODO: What practice helped, based on the creator's experience.

## Suggested practice that did not

TODO: What practice did not help, based on the creator's experience.

## Ceiling work

Both current MP4 exports were measured at 84.041667 seconds, -14.3 LUFS, and
-1.0 dBFS true peak. The vertical export is H.264 1080x1920 at 24 fps; the
horizontal export is H.264 1920x1080 at 24 fps. Both contain AAC narration,
burned-in English subtitles, and the storyboard's four-second AI-disclosure
end card. They are voice-only: no chosen music candidate was available.

The radio-cut test is the only audience-test evidence; the near-final visual
film has not been audience-tested. Generated media and caches are Git-ignored,
so a clean clone does not contain the narration, keyframes, timing file, or
render caches required to reproduce these exports. In a local no-network clone,
`python -m pipeline.assemble` exited before rendering because
`outputs/timing.json` was absent.

## What I felt

TODO: The creator's feelings about the process and result.

## What next

Listen to the complete current exports, decide whether to implement and verify
the planned narration revisions, and decide whether to resume music generation.
Before sharing from a clean clone, provide the local source assets documented
in `README.md`. Record the creator's practice reflections and feelings in the
TODO sections above.
