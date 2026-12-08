# Case Studies

The reports below were generated with this release: after tool measurements, an AI assistant visually reviewed each shot (without a vision model), then generated the report and breakdown package. Each tile in the contact sheet is a shot; the color bar shows its production method, confidence, and time. The full report includes key highlights, the narrative line, shot list, remake steps, and evidence and prompts for each shot.

Sample clips in `docs/cases/videos/` were recompressed to reduce repository size. Platform metadata (Douyin / TikTok / WeChat) was not retained, and the clips have an extra layer of compression. Running them yourself may produce results that differ from the reports, especially when using only the tools without visual review. To reproduce the reports, use the original files downloaded from the platform.

## 1. Original vs. AI Remake: TikTok Live Action → Product Swap

20 s · original: 14 shots / remake: 8 shots, 21 s

![Shot-by-shot breakdown of the original blender video and its AI remake](cases/juicer_pair.jpg)

▶ [TikTok original](cases/videos/v11_tiktok_original.mp4) · [AI remake](cases/videos/v12_oiioii_juicer_remake.mp4) · Full reports: [original](cases/v11/report.md) · [remake](cases/v12/report.md)

| | Original | AI remake |
|---|---|---|
| Production method | Entirely filmed on a phone from a first-person perspective, with human voice-over | Entirely AI-generated |
| Remake approach | 1 location, 2 camera setups | 8 shots combined into 3 Seedance 2.0 generations |
| Materials needed | The physical product | Product reference image (the logo on the cup should be clear) |

- Original: It opens with a verdict (the title “This bottle is a GAME CHANGER”), then demonstrates each step until the drink is ready. The hands, containers on the counter, and background remain consistent across shots, with natural handheld movement.
- Remake: Add ingredients, close the lid, blend, pour—one step per shot. The branding on the cup is garbled in every shot; whole fruit turns into a smoothie in half a second with no blending process; and the glass changes shape three times in two seconds. These are telltale signs of generated footage.
- The remake is organized around generation units: 8 shots in 3 generations, each using reference images to preserve the product’s appearance. The report specifies the inputs for each call, where they come from, and complete prompts in Chinese and English.

<a id="2-混合片ai-人物对话--代码界面--真实录屏"></a>
## 2. Mixed-Media Clip: AI Characters + Code-Rendered UI + Real Screenshots

19 s · 10 shots

![Mixed-media breakdown contact sheet](cases/dual_role/storyboard.jpg)

▶ [Original video](cases/videos/dual_role.mp4) · [Full report](cases/dual_role/report.md)

How it was made: 59% code / template rendering + 41% AI-generated video. Two AI characters take turns asking and answering (5 shots in two rooms at night), interspersed with 5 dark-gray template segments showing screenshots of a diagnosis report, post images, and a GitHub page, each with a push-in. No music or post-production sound effects.

How to remake it: Generate the 5 dialogue shots in 4 calls, using two character reference images to maintain appearance. Build the 5 template segments in one code project and replace the screenshots with your own.

<a id="3-3d-科普片咸鸭蛋为什么会流油"></a>
## 3. 3D Explainer: Why Salted Duck Eggs Release Oil

66 s · 29 shots

![3D explainer breakdown contact sheet](cases/salted_egg/storyboard.jpg)

▶ [Original video](cases/videos/salted_egg.mp4) · [Full report](cases/salted_egg/report.md)

How it was made: all 29 shots are 3D renders. A plush monkey draws viewers in, while a cross-section of a salted duck egg explains the process in four steps; each invisible process is turned into a visible metaphorical animation. The same cross-section model appears in 8 shots, with stable fur and materials across frames. The voice-over uses library music and 6 post-production sound effects timed to animation beats such as salt crystals popping and oil droplets falling.

There are two ways to remake it:

- Use a video model: generate the 29 shots in 14 calls.
- Ask an LLM to write Blender or Three.js code: build the characters and cross-section model once, then set the camera and render each shot. This gives the best multi-angle consistency, and changing the copy requires only code edits.

<a id="4-代码-ui-动效产品宣传片"></a>
## 4. Code-Rendered UI Motion Graphics: Product Promo

70 s · 9 shots

![Code-rendered UI motion breakdown contact sheet](cases/v10/storyboard.jpg)

▶ [Original video](cases/videos/v10_oiioii_gen_coding_first.mp4) · [Full report](cases/v10/report.md)

How it was made: a promo for OiiOii’s “Video Remake” feature, built entirely from code-rendered interface animations. There is no voice-over; the workflow is shown as “upload a hit video → rewrite it in one sentence → generate in batches.” The AI people and products on screen are still images embedded in UI cards, not full-screen AI video. A post-production sound effect plays as particles disperse at the end.

How to remake it: no video model is needed. Build one Remotion project for fully controllable text and UI; changing the copy requires only editing the data. An LLM can write the project, and the report provides a shot-by-shot motion timeline.

<a id="5-ai-音乐-mv歌是-ai-写的还是曲库的"></a>
## 5. AI Music Video: A Historical Figure in the Recording Studio

164 s · 118 shots

![AI music video breakdown contact sheet (first 24 shots)](cases/qing_mv/preview.jpg)

*(The image shows the first 24 shots from an earlier segmentation.)* ▶ [Original video](cases/videos/qing_mv.mp4) · [Full report (118 shots)](cases/qing_mv/report.md)

How it was made: 53% AI-generated video + 32% digital-human lip-sync + 13% still-image motion + 3% code-rendered title. Zeng Guofan wears headphones and sings about his life in a recording studio, with a matching historical image for each lyric. Opening credits name Claude as lyricist and Suno as composer. Five shots reuse the same finished clip twice, so it only needs to be generated once for a remake.

How to remake it:

- First generate a song in Suno with the same style and rhythm.
- For the lip-sync shots in the recording studio, drive a digital human with a portrait and the song.
- Generate the other AI shots in 33 calls.
- Recreate still-image motion locally from one image; no model call is needed.

The “Sound” section of this report is inaccurate for this video: it labels the voice as TTS narration and the music as library music, but the audio is actually an AI-generated song. Visual review checks only the picture; sound analysis requires a model that can listen to audio.

<a id="6-实拍带货沉浸式开箱"></a>
## 6. Live-Action Product Demo: Immersive Unboxing

71 s · 69 shots

![Live-action unboxing breakdown contact sheet](cases/unboxing/storyboard.jpg)

▶ [Original video](cases/videos/unboxing.mp4) (Douyin, Ami 🍓, transcoded to 720p) · [Full report](cases/unboxing/report.md)

How it was made: 99% live action. A phone is fixed to an overhead rig; a pair of hands unwraps 7 cream-colored household items on a rug. There is no voice-over; the recorded packaging sounds and short subtitles carry the pacing, averaging one shot per second. The unwrapping sounds were recorded on set and are not post-production effects.

How to remake it: no model is needed. Use a phone on an overhead rig, lay the products out on a light-colored rug, and bring your hands into frame from below while unwrapping. Add upbeat library music in post and place small subtitles beside the products.
