# Capability Matrix (generated automatically; do not edit by hand)

Generated from `rea_video/capabilities/` with `python3 scripts/validate_capabilities.py --matrix`.
Confidence: ● high ◐ medium ○ low. Shut-down models are omitted.

| Primitive | Name | Available models |
|---|---|---|
| `analyze.video_understanding` | Video understanding | ◐ `doubao-seed-2.0-pro`, ◐ `gemini-3.1-pro`, ◐ `gemini-3.5-flash`, ◐ `pegasus-1.5`, ◐ `qwen3.5-397b-a17b` |
| `analyze.shot_boundary` | Shot-boundary detection | ● `pyscenedetect`, ● `transnetv2` |
| `analyze.asr_word_align` | Speech recognition + word-level alignment | ◐ `funasr-sensevoice`, ● `whisperx` |
| `analyze.ocr_text_track` | In-frame text recognition and tracking | ● `paddleocr` |
| `analyze.segmentation` | Segmentation and tracking | ◐ `sam-video` |
| `analyze.matting` | Video matting (alpha) | ◐ `matanyone-2`, ◐ `robust-video-matting`, ◐ `volcengine-matting` |
| `analyze.camera_motion` | Camera-motion estimation | ◐ `megasam` |
| `analyze.audio_separation` | Audio separation | ● `demucs` |
| `analyze.beat_tempo` | Beat and section analysis | ◐ `librosa-madmom` |
| `analyze.depth_video` | Video-depth estimation | ◐ `video-depth-anything` |
| `analyze.pose_track` | Human-pose tracking | ◐ `dwpose` |
| `analyze.body_mocap` | Monocular video motion capture | ◐ `rokoko-vision` |
| `analyze.image_layer_decompose` | Single-frame layer decomposition | ◐ `seedream-5.0`, ◐ `seedream-5.5` |
| `image.t2i` | Text-to-image | ◐ `flux-3`, ◐ `flux-3-klein`, ● `gpt-image-2.5`, ◐ `gpt-image-2.6`, ◐ `grok-imagine-image-2.0`, ○ `ideogram-4.5`, ◐ `kling-o3-image`, ◐ `mai-image-2.6`, ○ `midjourney-v8.2`, ◐ `minimax-h3-image`, ◐ `nano-banana-2-lite`, ◐ `nano-banana-2.1`, ◐ `qwen-image-2.1`, ◐ `qwen-image-3.0`, ◐ `qwen-image-3.0-pro`, ◐ `seedream-5.0`, ◐ `seedream-5.5` |
| `image.edit_multi_ref` | Multi-reference image editing / compositing | ◐ `flux-3`, ◐ `flux-3-klein`, ● `gpt-image-2.5`, ◐ `gpt-image-2.6`, ◐ `grok-imagine-image-2.0`, ○ `ideogram-4.5`, ◐ `kling-o3-image`, ◐ `mai-image-2.6`, ○ `midjourney-v8.2`, ◐ `minimax-h3-image`, ◐ `nano-banana-2.1`, ◐ `qwen-image-2.1`, ◐ `qwen-image-3.0`, ◐ `qwen-image-3.0-pro`, ◐ `seedream-5.0`, ◐ `seedream-5.5` |
| `image.text_render` | In-frame text rendering | ◐ `flux-3`, ● `gpt-image-2.5`, ◐ `gpt-image-2.6`, ○ `ideogram-4.5`, ◐ `mai-image-2.6`, ◐ `minimax-h3-image`, ◐ `nano-banana-2.1`, ◐ `qwen-image-2.1`, ◐ `qwen-image-3.0`, ◐ `qwen-image-3.0-pro`, ◐ `seedream-5.0`, ◐ `seedream-5.5` |
| `image.storyboard_series` | Storyboard series | ◐ `kling-o3-image`, ◐ `seedream-5.0` |
| `image.tryon` | Virtual try-on | ◐ `fashn-tryon-max`, ◐ `fashn-v1.6`, ◐ `kling-kolors-tryon`, ◐ `kling-virtual-tryon-3`, ◐ `qwen-image-2.1` |
| `video.t2v` | Text-to-video | ◐ `flux-3-video`, ○ `flux-3-video-max`, ◐ `gemini-omni-flash`, ◐ `grok-imagine-video-1.5`, ○ `grok-imagine-video-1.5-lite`, ◐ `hailuo-2.3`, ○ `happyhorse-1.0`, ◐ `heygen-video-1`, ◐ `hunyuanvideo-1.5`, ◐ `kling-3.0`, ◐ `kling-4.0`, ◐ `kling-4.0-flash`, ◐ `kling-o3`, ◐ `ltx-2.5`, ○ `luma-ray3.2`, ● `minimax-h3`, ◐ `minimax-h3-max`, ○ `p-video-2-pro`, ◐ `pika-h3-flex`, ◐ `pixverse-v6`, ◐ `runway-gen-4.5`, ◐ `seedance-2.0`, ● `seedance-2.5`, ○ `seedance-2.5-flash`, ○ `skyreels-v4`, ○ `utopai-x`, ◐ `veo-3.1`, ◐ `vidu-q3`, ● `wan-2.2`, ◐ `wan-3.0` |
| `video.i2v_first_frame` | Image-to-video (first frame) | ◐ `flux-3-video`, ○ `flux-3-video-max`, ◐ `gemini-omni-flash`, ◐ `grok-imagine-video-1.5`, ○ `grok-imagine-video-1.5-lite`, ◐ `hailuo-2.3`, ○ `happyhorse-1.0`, ◐ `heygen-video-1`, ◐ `hunyuanvideo-1.5`, ◐ `kling-3.0`, ◐ `kling-4.0`, ◐ `kling-4.0-flash`, ◐ `kling-o3`, ◐ `ltx-2.5`, ○ `luma-ray3.2`, ● `minimax-h3`, ◐ `minimax-h3-max`, ○ `p-video-2-pro`, ◐ `pika-h3-flex`, ◐ `pixverse-v6`, ◐ `runway-gen-4.5`, ◐ `seedance-2.0`, ● `seedance-2.5`, ○ `seedance-2.5-flash`, ○ `skyreels-v4`, ◐ `veo-3.1`, ◐ `vidu-q3`, ◐ `vidu-q4-preview`, ● `wan-2.2`, ◐ `wan-3.0`, ◐ `wan-vace` |
| `video.i2v_first_last` | First/last-frame generation | ◐ `flux-3-video`, ○ `flux-3-video-max`, ◐ `gemini-omni-flash`, ◐ `grok-imagine-video-1.5`, ◐ `heygen-video-1`, ◐ `kling-3.0`, ◐ `kling-4.0`, ◐ `kling-o3`, ● `minimax-h3`, ◐ `minimax-h3-max`, ○ `p-video-2-pro`, ◐ `pika-h3-flex`, ◐ `pixverse-v6`, ◐ `seedance-2.0`, ● `seedance-2.5`, ○ `seedance-2.5-flash`, ◐ `veo-3.1`, ◐ `vidu-q3`, ◐ `wan-3.0` |
| `video.keyframes` | Multi-keyframe control | ◐ `flux-3-video`, ○ `flux-3-video-max`, ◐ `grok-imagine-video-1.5`, ◐ `kling-4.0`, ◐ `runway-gen-4.5` |
| `video.multi_reference` | Multi-reference video generation (subject consistency) | ◐ `gemini-omni-flash`, ◐ `grok-imagine-video-1.5`, ○ `happyhorse-1.0`, ◐ `heygen-video-1`, ◐ `kling-3.0`, ◐ `kling-4.0`, ◐ `kling-4.0-flash`, ◐ `kling-o3`, ● `minimax-h3`, ◐ `minimax-h3-max`, ◐ `pika-h3-flex`, ◐ `pixverse-v6`, ◐ `seedance-2.0`, ● `seedance-2.5`, ○ `seedance-2.5-flash`, ◐ `veo-3.1`, ◐ `vidu-q3`, ◐ `vidu-q4-preview`, ◐ `wan-3.0` |
| `video.reference_video` | Reference-video generation (motion / camera / effect transfer) | ◐ `gemini-omni-flash`, ◐ `heygen-video-1`, ◐ `kling-4.0`, ◐ `kling-4.0-flash`, ◐ `kling-o3`, ● `minimax-h3`, ◐ `minimax-h3-max`, ◐ `pika-h3-flex`, ◐ `pixverse-v6`, ◐ `seedance-2.0`, ● `seedance-2.5`, ○ `seedance-2.5-flash`, ○ `skyreels-v4`, ◐ `wan-3.0` |
| `video.reference_audio` | Reference-audio generation | ◐ `grok-imagine-video-1.5`, ◐ `heygen-video-1`, ◐ `kling-4.0-flash`, ◐ `ltx-2.5`, ● `minimax-h3`, ◐ `minimax-h3-max`, ◐ `pika-h3-flex`, ◐ `seedance-2.0`, ● `seedance-2.5`, ○ `seedance-2.5-flash`, ◐ `vidu-q4-preview`, ◐ `wan-3.0` |
| `video.multi_shot` | Multi-shot generation | ◐ `flux-3-video`, ◐ `gemini-omni-flash`, ◐ `kling-3.0`, ◐ `kling-4.0`, ◐ `kling-4.0-flash`, ◐ `kling-o3`, ◐ `ltx-2.5`, ● `minimax-h3`, ◐ `pika-h3-flex`, ◐ `pixverse-v6`, ◐ `seedance-2.0`, ● `seedance-2.5`, ◐ `veo-3.1`, ◐ `vidu-q3`, ◐ `vidu-q4-preview`, ◐ `wan-3.0` |
| `video.extend` | Video extension | ◐ `flux-3-video`, ◐ `gemini-omni-flash`, ● `seedance-2.5`, ◐ `veo-3.1` |
| `video.edit_v2v` | Video editing (preserve motion) | ◐ `flux-3-video`, ◐ `gemini-omni-flash`, ○ `happyhorse-1.0`, ○ `higgsfield-genjutsu`, ◐ `kling-4.0`, ◐ `kling-o3`, ◐ `ltx-2.5`, ○ `luma-ray3.2`, ◐ `pika-h3-flex`, ○ `runway-aleph-2`, ◐ `runway-gen-4.5`, ◐ `seedance-2.0`, ● `seedance-2.5`, ○ `skyreels-v4`, ◐ `viggle-animate`, ◐ `wan-2.2-animate`, ○ `wan-2.7-edit`, ◐ `wan-vace` |
| `video.camera_control` | Camera movement and lens-parameter control | ◐ `gemini-omni-flash`, ◐ `kling-3.0`, ◐ `kling-4.0`, ◐ `pixverse-v6`, ○ `runway-aleph-2`, ◐ `runway-gen-4.5`, ● `seedance-2.5` |
| `video.native_audio` | Joint audio-video generation | ◐ `flux-3-video`, ○ `flux-3-video-max`, ◐ `gemini-omni-flash`, ◐ `grok-imagine-video-1.5`, ○ `grok-imagine-video-1.5-lite`, ◐ `heygen-video-1`, ◐ `kling-3.0`, ◐ `kling-4.0`, ◐ `kling-4.0-flash`, ◐ `kling-o3`, ◐ `ltx-2.5`, ● `minimax-h3`, ◐ `minimax-h3-max`, ○ `p-video-2-pro`, ◐ `pika-h3-flex`, ◐ `pixverse-v6`, ◐ `seedance-2.0`, ● `seedance-2.5`, ○ `seedance-2.5-flash`, ○ `skyreels-v4`, ○ `utopai-x`, ◐ `veo-3.1`, ◐ `vidu-q3`, ◐ `vidu-q4-preview`, ◐ `wan-3.0` |
| `video.control_video` | Control-video-driven generation | ◐ `wan-vace` |
| `motion.transfer` | Motion transfer | ○ `dreamactor-m2.0`, ○ `higgsfield-genjutsu`, ◐ `kling-motion-control`, ◐ `runway-gen-4.5`, ◐ `viggle-animate`, ◐ `viggle-v4`, ◐ `wan-2.2-animate`, ◐ `wan-animate-2` |
| `avatar.audio_driven` | Audio-driven avatar | ○ `creatify-aurora`, ○ `hedra-omnia`, ◐ `heygen-avatar-v`, ◐ `kling-avatar-v2`, ◐ `longcat-video-avatar-1.5`, ◐ `ltx-2.3-lipsync`, ◐ `ltx-2.5`, ◐ `mirage-avatar-x`, ◐ `omnihuman-2.0`, ◐ `sync-3`, ◐ `synthesia-express-3`, ○ `veed-fabric-1.0` |
| `lipsync.redub` | Lip-sync redubbing | ◐ `heygen-avatar-v`, ◐ `sync-3`, ◐ `sync-react-1` |
| `threed.image_to_3d` | Image-to-3D | ◐ `hunyuan-3d`, ◐ `rodin-gen-2.5`, ◐ `tripo-p1` |
| `audio.tts` | Text-to-speech | ◐ `cosyvoice-3`, ○ `doubao-tts`, ● `elevenlabs-v3`, ◐ `heygen-avatar-v`, ● `indextts-2`, ● `minimax-speech-2.8`, ◐ `mirage-avatar-x`, ◐ `qwen3-tts`, ◐ `sync-3`, ◐ `synthesia-express-3` |
| `audio.voice_clone` | Voice cloning | ◐ `cosyvoice-3`, ○ `doubao-tts`, ● `elevenlabs-v3`, ◐ `heygen-avatar-v`, ● `indextts-2`, ● `minimax-speech-2.8`, ◐ `mirage-avatar-x`, ◐ `qwen3-tts` |
| `audio.tts_duration_control` | Duration-controlled dubbing | ● `indextts-2` |
| `audio.music_gen` | Music generation | ◐ `lyria-3-pro`, ◐ `minimax-music-2.5`, ◐ `suno-v5.5` |
| `audio.sfx_gen` | Text-to-sound-effects | ◐ `elevenlabs-sfx` |
| `audio.v2a_foley` | Video-to-sound-effects (Foley) | ● `hunyuanvideo-foley`, ● `mmaudio` |
| `render.code_graphics` | Code-rendered motion graphics | ◐ `html-gsap-playwright`, ● `motion-canvas`, ● `remotion` |
| `render.web_capture` | Web / interface capture | ◐ `html-gsap-playwright` |
| `render.3d_scene` | 3D scene rendering | ● `blender` |
| `render.compose` | Compositing and encoding | ● `ffmpeg`, ● `remotion` |
| `post.upscale` | Video upscaling | ◐ `flashvsr`, ◐ `real-esrgan`, ◐ `seedvr2`, ◐ `topaz-video` |
| `post.frame_interp` | Frame interpolation | ● `rife`, ◐ `topaz-video` |

## Model Overview

| Model | Vendor | Category | Status | Max duration (s) | Native audio | Commercial | Verification basis |
|---|---|---|---|---|---|---|---|
| Demucs（htdemucs） | Meta (open source) | analysis | ga |  |  | Yes | knowledge 2026-10-29 |
| Doubao Seed 2.0 Pro (Doubao) | ByteDance | analysis | ga |  |  | Yes | third-party 2026-10-29 |
| DWPose | IDEA Research (open source) | analysis | ga |  |  | Yes | knowledge 2026-11-14 |
| FunASR / SenseVoice | Alibaba (open source) | analysis | ga |  |  | Conditional | knowledge 2026-10-29 |
| Gemini 3.1 Pro | Google | analysis | ga | 10800 |  | Yes | third-party 2026-10-29 |
| Gemini 3.5 Flash | Google | analysis | ga | 10800 |  | Yes | third-party 2026-10-29 |
| librosa / madmom | Open source | analysis | ga |  |  | Yes | knowledge 2026-10-29 |
| MatAnyone 2 | Academic research (open source) | analysis | ga |  |  | Conditional | third-party 2026-10-29 |
| MegaSaM | Academic research (open source; CVPR 2025) | analysis | ga |  |  | Conditional | vendor 2026-10-29 |
| PaddleOCR | Baidu (open source) | analysis | ga |  |  | Yes | knowledge 2026-10-29 |
| Twelve Labs Pegasus 1.5 | Twelve Labs | analysis | ga | 7200 |  | Yes | third-party 2026-10-29 |
| PySceneDetect | Open source | analysis | ga |  |  | Yes | knowledge 2026-10-29 |
| Qwen3.5 397B-A17B (open weights) | Alibaba | analysis | ga |  |  | Conditional | third-party 2026-10-29 |
| RobustVideoMatting（RVM） | Open source | analysis | ga |  |  | Conditional | knowledge 2026-10-29 |
| Rokoko Vision 3.0 | Rokoko | analysis | ga |  |  | Conditional | vendor 2026-11-14 |
| SAM family (SAM 2 / SAM 3) | Meta (open source) | analysis | ga |  |  | Conditional | knowledge 2026-10-29 |
| TransNetV2 | Open source | analysis | ga |  |  | Yes | knowledge 2026-10-29 |
| Video Depth Anything | ByteDance (open source) | analysis | ga |  |  | Conditional | third-party 2026-11-14 |
| Volcengine Portrait Video Matting | ByteDance | analysis | ga |  |  | Yes | third-party 2026-10-29 |
| WhisperX | Open source | analysis | ga |  |  | Yes | knowledge 2026-10-29 |
| CosyVoice 3 (open source) / Bailian CosyVoice v3.5 | Alibaba | audio | ga |  |  | Conditional | third-party 2026-10-29 |
| Doubao Text-to-Speech / Voice Cloning (Volcengine) | ByteDance | audio | ga |  |  | Yes | third-party 2026-10-29 |
| ElevenLabs Sound Effects | ElevenLabs | audio | ga | 30 |  | Yes | third-party 2026-10-29 |
| ElevenLabs Eleven v3 | ElevenLabs | audio | ga |  |  | Yes | third-party 2026-10-29 |
| HunyuanVideo-Foley | Tencent | audio | ga |  |  | Conditional | third-party 2026-10-29 |
| IndexTTS2 / IndexTTS 2.5 (open source; Bilibili) | Bilibili | audio | ga |  |  | Conditional | vendor 2026-10-29 |
| Lyria 3 Pro | Google | audio | ga | 180 |  | Yes | third-party 2026-10-29 |
| MiniMax Music 2.5 | MiniMax | audio | ga | 240 |  | Yes | third-party 2026-10-29 |
| MiniMax Speech 2.8（Turbo / HD） | MiniMax | audio | ga |  |  | Yes | user 2026-10-29 |
| MMAudio | Academic research (open source) | audio | ga | 8 |  | No | third-party 2026-10-29 |
| Qwen3-TTS (open source, 1.7B / 0.6B) | Alibaba | audio | ga |  |  | Yes | third-party 2026-10-29 |
| Suno v5.5 | Suno | audio | ga |  |  | Conditional | third-party 2026-10-29 |
| Creatify Aurora | Creatify | character | ga |  |  | Conditional | third-party 2026-11-12 |
| DreamActor M2.0 | ByteDance | character | ga |  |  | Yes | vendor 2026-11-12 |
| FASHN Try-On Max | FASHN | character | ga |  |  | Yes | vendor 2026-11-12 |
| FASHN Virtual Try-On v1.6 | FASHN | character | ga |  |  | Yes | third-party 2026-10-29 |
| Hedra Omnia (Alpha) | Hedra | character | preview | 8 |  | Conditional | vendor 2026-11-12 |
| HeyGen Avatar V | HeyGen | character | ga |  |  | Yes | vendor 2026-11-12 |
| Kling Avatar v2 | Kuaishou | character | ga |  |  | Yes | third-party 2026-10-29 |
| Kling Kolors Virtual Try-On v1.5 | Kuaishou | character | ga |  |  | Yes | third-party 2026-10-29 |
| Kling Motion Control (2.6 / 3.0) | Kuaishou | character | ga |  |  | Yes | third-party 2026-10-29 |
| Kling Virtual Try-On 3.0 | Kuaishou | character | ga |  |  | Yes | vendor 2026-11-12 |
| LongCat-Video-Avatar-1.5 | Meituan LongCat | character | ga |  |  | Yes | vendor 2026-11-12 |
| LTX 2.3 Lipsync | Lightricks | character | ga |  |  | Conditional | third-party 2026-10-29 |
| Mirage Avatar X (formerly Captions) | Mirage | character | ga |  |  | Conditional | vendor 2026-11-12 |
| OmniHuman 2.0 | ByteDance | character | ga |  |  | Yes | vendor 2026-11-12 |
| Sync 3 (Sync Labs) | Sync Labs | character | ga |  |  | Yes | vendor 2026-11-12 |
| sync react-1 | Sync Labs | character | ga |  |  | Yes | vendor 2026-11-12 |
| Synthesia Express-3 | Synthesia | character | ga |  |  | Yes | vendor 2026-11-12 |
| VEED Fabric 1.0 (includes Fast) | VEED | character | ga |  |  | Conditional | third-party 2026-11-12 |
| Viggle-Animate | Viggle | character | ga |  |  | Conditional | vendor 2026-11-12 |
| Viggle V4 | Viggle | character | ga |  |  | Conditional | vendor 2026-11-12 |
| Wan 2.2 Animate (includes animate-mix person replacement) | Alibaba | character | ga |  |  | Yes | third-party 2026-10-29 |
| Wan-Animate-2 | Alibaba | character | ga |  |  | Yes | vendor 2026-11-12 |
| FLUX 3 Image | Black Forest Labs | image | ga |  |  | Yes | vendor 2026-11-12 |
| FLUX 3 Image Klein | Black Forest Labs | image | ga |  |  | Conditional | vendor 2026-11-12 |
| GPT Image 2.5 | OpenAI | image | ga |  |  | Yes | user 2026-10-29 |
| GPT Image 2.6（Sunburst / Flare） | OpenAI | image | ga |  |  | Yes | vendor 2026-11-12 |
| Grok Imagine Image 2.0 | xAI | image | ga |  |  | Yes | vendor 2026-11-12 |
| Ideogram 4.5 | Ideogram | image | ga |  |  | Conditional | third-party 2026-11-12 |
| Kling Image 3.0 / 3.0 Omni（O3 Image） | Kuaishou | image | ga |  |  | Yes | vendor 2026-11-12 |
| MAI-Image-2.6 (including Flash) | Microsoft AI | image | ga |  |  | Yes | vendor 2026-11-12 |
| Midjourney V8.2 | Midjourney | image | ga |  |  | Conditional | third-party 2026-11-12 |
| MiniMax H3 Image (including Highspeed) | MiniMax | image | ga |  |  | Conditional | vendor 2026-11-12 |
| Nano Banana 2 Lite（Gemini 3.1 Flash Lite Image） | Google | image | ga |  |  | Yes | vendor 2026-11-12 |
| Nano Banana 2.1 | Google | image | ga |  |  | Yes | vendor 2026-11-12 |
| Qwen Image 2.1 (open-source 7B, with Pro / Turbo API) | Alibaba | image | ga |  |  | Conditional | vendor 2026-11-12 |
| Qwen Image 3.0 | Alibaba | image | ga |  |  | Yes | vendor 2026-11-12 |
| Qwen Image 3.0 Pro | Alibaba | image | ga |  |  | Yes | third-party 2026-10-29 |
| Seedream 5.0（Lite / Pro / Flash） | ByteDance Seed | image | ga |  |  | Yes | vendor 2026-11-12 |
| Seedream 5.5 | ByteDance Seed | image | ga |  |  | Yes | vendor 2026-11-12 |
| FlashVSR | Academic research (open source) | post | ga |  |  | Conditional | third-party 2026-10-29 |
| Real-ESRGAN | Open source | post | ga |  |  | Yes | third-party 2026-10-29 |
| RIFE | Open source | post | ga |  |  | Yes | knowledge 2026-10-29 |
| SeedVR2 | ByteDance Seed (open source) | post | ga |  |  | Conditional | third-party 2026-10-29 |
| Topaz Video (including the Starlight series) | Topaz Labs | post | ga |  |  | Yes | third-party 2026-10-29 |
| Blender | Open source | render | ga |  |  | Yes | knowledge 2026-10-29 |
| FFmpeg | Open source | render | ga |  |  | Yes | knowledge 2026-10-29 |
| HTML + GSAP + Playwright recording | Open-source combination | render | ga |  |  | Yes | knowledge 2026-10-29 |
| Motion Canvas | Open source | render | ga |  |  | Yes | knowledge 2026-10-29 |
| Remotion | Remotion (open source; commercial use requires a license) | render | ga |  |  | Conditional | knowledge 2026-10-29 |
| Hunyuan 3D（3.x） | Tencent | threed | ga |  |  | Yes | third-party 2026-10-29 |
| Rodin Gen-2.5 | Hyper3D / Deemos | threed | ga |  |  | Yes | third-party 2026-10-29 |
| Tripo P1 | Tripo | threed | ga |  |  | Yes | third-party 2026-10-29 |
| FLUX 3 Video | Black Forest Labs | video | ga | 20 | Yes | Conditional | vendor 2026-11-12 |
| FLUX 3 Max (video) | Black Forest Labs | video | ga | 20 | Yes | Conditional | vendor 2026-11-12 |
| Gemini Omni Flash | Google | video | ga | 15 | Yes | Yes | vendor 2026-11-12 |
| Grok Imagine Video 1.5 | xAI | video | ga | 15 | Yes | Conditional | vendor 2026-11-12 |
| Grok Imagine Video 1.5 Lite | xAI | video | ga | 15 | Yes | Conditional | vendor 2026-11-12 |
| Hailuo 2.3 / 2.3 Fast | MiniMax | video | ga | 10 | No | Yes | third-party 2026-10-29 |
| HappyHorse 1.0 | Alibaba | video | ga |  |  | Conditional | third-party 2026-11-12 |
| HeyGen Video 1 | HeyGen | video | ga | 30 | Yes | Conditional | vendor 2026-11-12 |
| Higgsfield Genjutsu (includes Lite) | Higgsfield | video | ga |  |  | Conditional | vendor 2026-11-12 |
| HunyuanVideo 1.5 (open source) | Tencent | video | ga |  |  | Conditional | third-party 2026-10-29 |
| Kling 3.0 (includes Turbo) | Kuaishou | video | ga | 15 | Yes | Yes | third-party 2026-10-29 |
| Kling 4.0 | Kuaishou | video | ga | 30 | Yes | Yes | vendor 2026-11-12 |
| Kling 4.0 Flash | Kuaishou | video | ga | 20 | Yes | Yes | vendor 2026-11-12 |
| Kling O3（Omni） | Kuaishou | video | ga | 15 | Yes | Yes | vendor 2026-11-22 |
| LTX-2.5 (open source) | Lightricks | video | ga |  | Yes | Conditional | third-party 2026-11-12 |
| Luma Ray3.2 / Modify | Luma AI | video | ga | 10 | No | Yes | vendor 2026-11-12 |
| MiniMax H3 / H3 Max | MiniMax | video | ga | 15 | Yes | Conditional | vendor 2026-11-22 |
| MiniMax H3 Max | MiniMax | video | ga | 15 | Yes | Conditional | vendor 2026-11-12 |
| P-Video-2-Pro | Pruna AI | video | ga | 15 | Yes | Conditional | third-party 2026-11-12 |
| Pika H3 Flex | Pika | video | ga | 15 | Yes | Conditional | vendor 2026-11-12 |
| PixVerse V6 | PixVerse | video | ga | 15 | Yes | Yes | third-party 2026-10-29 |
| Runway Aleph 2 | Runway | video | ga |  |  | Yes | vendor 2026-11-12 |
| Runway Gen-4.5 (includes Act-Two) | Runway | video | ga | 10 | No | Yes | third-party 2026-10-29 |
| Seedance 2.0 (includes Mini / Fast) | ByteDance Seed | video | ga | 15 | Yes | Yes | third-party 2026-11-11 |
| Seedance 2.5 | ByteDance Seed | video | ga | 30 | Yes | Yes | vendor 2026-11-11 |
| Seedance 2.5 Flash | ByteDance Seed | video | preview |  | Yes | Conditional | third-party 2026-11-12 |
| SkyReels V4 | Kunlun Skywork | video | ga |  |  | Conditional | third-party 2026-11-12 |
| Sora 2 / Sora 2 Pro | OpenAI | video | shutdown | 20 |  | No | third-party 2026-10-29 |
| Utopai X | Utopai Studios | video | ga |  |  | Conditional | vendor 2026-11-12 |
| Veo 3.1 (includes Lite) | Google | video | ga | 8 | Yes | Yes | third-party 2026-10-29 |
| Vidu Q3 | Shengshu Technology | video | ga | 16 | Yes | Yes | vendor 2026-10-29 |
| Vidu Q4 Preview | Shengshu Technology | video | preview | 16 | Yes | Conditional | vendor 2026-11-12 |
| Wan 2.2 (open source, includes TI2V-5B) | Alibaba | video | ga |  | No | Yes | third-party 2026-10-29 |
| Wan 2.7 Video Editing | Alibaba | video | ga |  |  | Yes | third-party 2026-10-29 |
| Wan 3.0 | Alibaba | video | ga | 30 | Yes | Yes | vendor 2026-11-12 |
| Wan VACE（Wan 2.1 VACE / Wan2.2-VACE-Fun） | Alibaba | video | ga |  | No | Yes | third-party 2026-11-14 |
