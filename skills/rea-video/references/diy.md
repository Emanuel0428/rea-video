# Do It Yourself

The user shoots and edits their own footage, or manually generates it on another platform (such as Jimeng or Kling's web app), following the report's filming plan and shot list. You then assemble the materials back into the original timeline.

## Cost

- rea-video itself is free.
- Manual generation on other platforms is charged by those platforms; the user supplies any filming equipment and locations.

## When the User Wants to Do It Themselves: Help Them Get Started

1. First provide the steps in “How to recreate it” in the report's second part (see “How to recreate it” in `remake.md`) and the list of materials to prepare (what to shoot, duration of each segment, and where to find generation-unit prompts).
2. Once the user has shot or generated the footage, they only need to send you the file paths; you handle the rest: match footage to shots, write `mine.json`, run `rea-video remake`, show the user `remake/compare.mp4`, and use `remake/status.md` to explain which shots and audio remain.

## Assemble Back into the Original Timeline

1. Match the footage to shots according to the shot list (`report.md` shot numbers and durations). If one long clip spans multiple shots, first split it with ffmpeg at the action changes; if the mapping is unclear, show the user screenshots for confirmation.
2. Write the mapping to `out/ref/remake/mine.json`: `{"results": {"<shot number>": {"video": "<absolute material path>"}, ...}}`. If a manually generated “generation unit” video spans multiple shots, write it as `{"G2": {"unit": "G2", "shots": [4, 5, 6], "video": "<path>", "trim_to": <unit duration in seconds>}}`; `remake` will split it back into shots at the original cut points.
3. Run `rea-video remake out/ref`: fit each clip to the rhythm of its corresponding original shot (action start and end, and peaks should land at the original times; speed up to 3x or slow down to 1.25x at most, trimming any excess; for footage with little action, apply uniform speed changes to the whole clip). Align cut points to original frame numbers so timing does not drift as clips are joined. Shots without supplied footage temporarily use the original; audio remains from the original. Outputs are `remake/remake.mp4`, side-by-side comparison `remake/compare.mp4`, and structural verification `remake/status.md`. Tell the user which shots are still placeholders and that the audio remains to be replaced. If they only want to assemble without redrawing code-rendered shots, use `rea-video assemble out/ref/breakdown.json <results.json path>`.
   - Subtitle overlays (`remake` adds them by default; `assemble` requires `--overlays`): measured subtitles / callouts / titles are overlaid on the replacement shots in their original styles (shots still using the original already contain text and will not be overlaid twice). The font is a generic sans serif, and colors and background boxes are measured values that may differ from the original. Stickers are listed only in `stickers_to_add` in `assemble_log.json`; find the assets and add them manually.
