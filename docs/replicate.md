# Remake a Video from Its Report

The report’s “Remake It Yourself” section starts by identifying the video format (talking head, tabletop / unboxing, vlog, live-action story, AI short drama, AI product ad, AI music video, AI avatar, short AI clips, 3D / animation, film commentary / montage, animated explainer, screen-recorded tutorial, still-image motion, beat-synced montage, dance / action performance), then lists the steps in the order used to make that kind of video. The format determines which steps are needed and their order; the details of each step come from the reference video:

- Filming: measured shot sizes, camera setup, lighting (key-light direction, contrast ratio, softness, color temperature), color grading, and a lighting plan inferred from those measurements
- Generation: the number of generation units, how many calls to make to which model, and the first-frame and reference images to provide for each unit
- Editing: shot count, average cut length, jump cuts and punch-in cuts, and transitions other than hard cuts
- Packaging: number and placement of subtitle lines, colors, entrance animation, and the SRT file containing the subtitle timeline
- Sound: voice and music sources, BPM, key, and number of sound effects
- Final step: assemble the finished shots on the original timeline and create a side-by-side comparison with the source

If a detail could not be measured, omit that step. A video often combines several production methods; when another method accounts for at least a quarter of the runtime, include its steps too. The following sections describe how to make each type of shot, then have the agent assemble them on the original timeline.

## Live-Action Shots: Film Them Yourself

1. The report lists filming sessions: the number of locations, camera setups per location, shooting order, shot size, handheld or supported camera, key-light direction, whether fill light is needed, and an equipment list. Shoot shots from the same location together, even if they are separated in the finished video.
2. Film each session, send the footage to the agent, and ask it to “cut my footage in according to the shot list.”
3. The agent places each clip at the corresponding shot’s position and duration, assembles the original timeline, and exports a side-by-side comparison so you can check the pacing. Unfilmed shots are temporarily filled with the source footage, so you can review after each session.

## AI-Generated Shots: Use a Video Model

1. The report lists generation units: consecutive shots in the same scene are grouped into one generation. It specifies the model, reference images to prepare (product and character images), multi-shot prompts (Chinese and English), and how each generation should continue from the previous one.
2. Choose one of two approaches:
   - Manual: paste each unit’s prompt and reference images into a web app such as Jimeng or Kling, generate the clips, then send them to the agent to assemble on the original timeline.
   - Automatic: if [capsule-cinema](https://github.com/JuneYaooo/capsule-cinema) is installed, ask the agent to “remake the AI shots with capsule-cinema.” It will call the video model, assemble the result, and export a comparison. Model calls cost money, so it first runs a free dry run and waits for your approval before generating.
3. Models that support multiple shots or reference videos (such as Seedance 2.5, MiniMax H3, and Kling 3.0) can generate consecutive shots together in one unit, then split them back at the original cut points, reducing subject drift and the number of calls.

## Dance and Action Shots: Drive Them with the Source Video

Dance, combat, and fitness shots depend on large, full-body movements. Product demonstrations, talking heads, and singing or speaking with only small movements do not count; keep them in their original generation units and use lip-sync or an avatar. With only first and last frames, the model has to guess the movement between them, losing choreography and beat sync. The report therefore lists these separately as “motion-driven,” outside the generation units.

1. Ask the agent to run `rea-video drive <report directory>`. It removes subtitles and stickers, then divides the footage into roughly 10-second driving clips at pauses in the movement or near the beat.
2. Prepare a character sheet (full-body front, side, and back views in the same outfit, plus a face close-up) and use it for every clip.
3. In most cases, use the driving video directly as a reference; depth conversion or a clay render is unnecessary. Use Kling motion control for one person, full-body, continuous shots; Seedance 2.5 omni-reference for multiple people, camera movement, or internal cuts; and Wan Animate for local generation. The report recommends an approach for the video and includes prompts:
   - If the source background is cluttered (streets, crowds, objects), or the new scene differs substantially, convert the footage to a depth video (`--depth` or Video Depth Anything) before feeding it to the model. This retains only movement, spatial layout, and camera motion.
   - If the setting and camera setup must change, or the movement will be reused repeatedly, convert motion capture to a clay render, set a new camera in Blender, and generate using the render as a reference.
   - If facial expression is central, use the source video directly. Depth maps, skeletons, and clay renders preserve body movement but lose expression.
   - If the new character is chibi, an animal, or a cartoon with a very different body shape, use a skeletal video (DWPose + Wan VACE).
4. Send the generated clips to the agent. It uses `rea-video drive --join` to restore them to the original timeline and create a side-by-side comparison for checking beat sync against the original music.

## Code / UI Motion Graphics: Write Code

The report provides the text, layout, and motion timing for each segment. Ask the agent to “build a Remotion project from the report”; after that, changing the copy requires editing only the data. The tool does not generate this project automatically, so the agent must write it.

## Still-Image Motion: Generate Locally

Given one image and the measured zoom and pan speeds, the agent can generate the shot locally without calling a model.

## Sound: Build Three Separate Tracks

- Voice-over: use the report’s script to generate speech with TTS or record it yourself.
- Music: find a track by BPM, key, and style, or generate one with Suno.
- Sound effects: add them according to the timestamp list.
