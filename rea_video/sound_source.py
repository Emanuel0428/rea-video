"""Where did each sound come from?  AI-generated vs existing material.

music : ai_generated (Suno/Udio/MiniMax Music...) | existing_library (stock/editor library BGM)
        | popular_song (a known commercial track) | unknown
sfx   : library_editor (added in the edit from a sound library) | ai_native (generated together
        with an AI video clip, e.g. Seedance/Veo/Kling native audio) | live_sync (camera sound)
voice : tts | ai_video_native (generated with the clip, lip-synced) | human_recording

The audio alone rarely proves AI vs existing, so the decision combines a *format prior*
(an AI music-MV almost always carries an AI song; an ordinary video's BGM is usually a
library track), content evidence (lyrics written about this very video => custom song),
how the music was fitted (hard cut at the end => trimmed library track), platform music
metadata when supplied, per-clip audio resets at cuts (native audio of generated clips), and
the VLM's listening judgement. Every verdict carries probabilities, evidence and the cheapest
way to confirm it."""
from __future__ import annotations

from .i18n import LangDict, T, semi

import numpy as np

from .audio import SR, N_FFT, T_HOP, _stft
from .media import extract_audio

MUSIC_ZH = LangDict({"ai_generated": "AI-generated music", "existing_library": "stock library music", "popular_song": "well-known song", "unknown": "to confirm"},
                    en={"ai_generated": "AI-generated music", "existing_library": "stock library music", "popular_song": "well-known song", "unknown": "to confirm"})
SFX_ZH = LangDict({"library_editor": "added in post from an SFX library / editor", "ai_native": "generated with the picture by the video model (native audio)", "live_sync": "location sound", "unknown": "to confirm"},
                  en={"library_editor": "added in post from an SFX library / editor", "ai_native": "generated with the picture by the video model (native audio)",
                      "live_sync": "location sound", "unknown": "to confirm"})
VOICE_ZH = LangDict({"tts": "TTS voice-over", "ai_video_native": "native dialogue from the AI video model", "human_recording": "human recording", "unknown": "to confirm"},
                    en={"tts": "TTS voice-over", "ai_video_native": "native dialogue from the AI video model", "human_recording": "human recording", "unknown": "to confirm"})


def _norm(d: dict) -> dict:
    s = sum(max(0.0, v) for v in d.values()) or 1.0
    return {k: round(max(0.0, v) / s, 3) for k, v in d.items()}


def per_clip_audio(path: str, cuts: list[float], duration: float) -> dict:
    """Does the background sound (noise floor spectrum) jump at picture cuts?  Clips that carry
    their own audio (AI video native sound, camera sound) reset at cuts; a voice-over + BGM
    laid over the whole edit does not."""
    if len(cuts) < 2:
        return {"ratio": None}
    x = extract_audio(path, SR)
    if x is None:
        return {"ratio": None}
    S = _stft(x)
    f = np.fft.rfftfreq(N_FFT, 1 / SR)
    edges = np.geomspace(60, 10000, 25)
    B = np.stack([10 * np.log10((S[:, (f >= a) & (f < b)] ** 2).sum(1) + 1e-12) for a, b in zip(edges[:-1], edges[1:])], 1)
    w = int(0.6 / T_HOP)

    def floor(a, b):
        a, b = max(0, a), min(len(B), b)
        return np.percentile(B[a:b], 15, axis=0) if b - a > 10 else None

    def jump(t):
        c = int(t / T_HOP)
        p, q = floor(c - w, c - 2), floor(c + 2, c + w)
        return None if p is None or q is None else float(np.mean(np.abs(p - q)))

    at = [v for v in (jump(t) for t in cuts) if v is not None]
    bounds = [0.0] + list(cuts) + [duration]
    mids = [(a + b) / 2 for a, b in zip(bounds[:-1], bounds[1:]) if b - a > 1.4]
    within = [v for v in (jump(t) for t in mids) if v is not None]
    if not at or not within:
        return {"ratio": None}
    r = float(np.median(at) / (np.median(within) + 1e-6))
    return {"ratio": round(r, 2), "at_cuts_db": round(float(np.median(at)), 1), "within_shots_db": round(float(np.median(within)), 1),
            "resets_at_cuts": r > 1.6}


def mt_title(meta: dict) -> str:
    """Title of the platform music tag (Douyin / Xiaohongshu post metadata), or ''."""
    mt = meta.get("music") if isinstance(meta.get("music"), dict) else {}
    return str(mt.get("title") or "")


def music_ending(audio: dict, duration: float) -> str:
    m = audio.get("music") or {}
    ec = audio.get("energy_curve") or []
    if not m.get("present") or len(ec) < 8:
        return "unknown"
    end = m.get("end") or 0
    body = np.median(ec[: max(1, len(ec) - 6)])
    tail = ec[-2:]
    if duration - end < 1.0 and min(tail) > body - 6:
        return "hard_cut"         # music still at full level when the video stops
    if duration - end < 3.0 and min(ec[-4:]) < body - 15:
        return "ends_with_video"  # faded / resolved right at the end of the video
    return "ends_early"


def classify_sound_sources(b: dict, meta: dict | None = None) -> dict:
    audio = b.get("audio") or {}
    if not audio.get("has_audio"):
        return {}
    whole = b.get("whole_video_vlm") or {}
    wm = whole.get("music") or {}
    nar = whole.get("narration") or {}
    meta = meta or b.get("platform_meta") or {}
    shots = b["shots"]
    dur = b["source"]["duration"]
    labels = [s["base"]["label"] for s in shots]
    ai_share = sum(s["duration"] for s in shots if s["base"]["label"] in ("ai_video", "avatar")) / max(dur, 1e-6)
    live_share = sum(s["duration"] for s in shots if s["base"]["label"] == "live_action") / max(dur, 1e-6)
    live_unconfirmed = any(s["base"].get("unconfirmed") for s in shots if s["base"]["label"] == "live_action")
    music = audio.get("music") or {}
    voice = audio.get("voice") or {}
    clip = b.get("per_clip_audio") or {}
    out: dict = {}

    # ---------------- format context --------------------------------------------------
    fmt = str(whole.get("format", ""))
    has_vocals = wm.get("has_vocals")
    vlm_mv = fmt.upper() == "MV" or "MV" in fmt.upper()
    # without the VLM: wall-to-wall music that also carries a voice, and no separate narration
    # sung vocals sit inside the mix, so HPSS finds only part of them (ratio 0.15+ is enough)
    # the voice must actually be sung/rapped (held pitches or beat-locked syllables), not TTS narration over BGM
    style = voice.get("style")
    sung = bool(voice.get("sung")) or style in ("singing", "rap_or_rhythmic")
    det_mv = bool(sung and music.get("ratio", 0) > 0.85 and voice.get("ratio", 0) > 0.15 and nar.get("type") in (None, "", "none"))
    is_mv = bool(vlm_mv or (has_vocals and music.get("ratio", 0) > 0.8 and nar.get("type") in (None, "", "none")))
    ctx = {"format": fmt or None, "music_mv": is_mv, "vocal_style": style, "music_mv_maybe": (not is_mv) and det_mv and not whole,
           "ai_picture_share": round(ai_share, 3), "live_picture_share": round(live_share, 3)}
    out["format_context"] = ctx

    # ---------------- music -------------------------------------------------------------
    if music.get("present") or wm.get("present"):
        ev: list[str] = []
        p = {"ai_generated": 0.2, "existing_library": 0.6, "popular_song": 0.2}
        if is_mv:
            p = {"ai_generated": 0.6, "existing_library": 0.1, "popular_song": 0.3}
            ev.append(T("The piece is a music video (one sung track over the whole thing): songs in this format are most likely AI-generated (prior)",
                        "The piece is a music video (one sung track over the whole thing): songs in this format are most likely AI-generated (prior)"))
        elif ctx["music_mv_maybe"]:
            p = {"ai_generated": 0.45, "existing_library": 0.25, "popular_song": 0.3}
            ev.append(T("Music runs wall-to-wall and the voice is sung (sustained-pitch ratio {r:.2f}): looks like a song with vocals / music video, so an AI song is likely (no VLM; music-video prior, down-weighted)",
                        "Music runs wall-to-wall and the voice is sung (sustained-pitch ratio {r:.2f}): looks like a song with vocals / music video, so an AI song is likely (no VLM; music-video prior, down-weighted)",
                        r=voice.get('sustained_note_ratio', 0)))
        else:
            ev.append(T("The music is a bed under the picture: in a regular video the bed usually comes from a stock library (prior)",
                        "The music is a bed under the picture: in a regular video the bed usually comes from a stock library (prior)"))
            if voice.get("present") and style == "speech":
                ev.append(T("The voice is speech / narration, not singing (sustained-pitch ratio {r:.2f}): a regular \"voice-over + music bed\" video",
                            "The voice is speech / narration, not singing (sustained-pitch ratio {r:.2f}): a regular \"voice-over + music bed\" video",
                            r=voice.get('sustained_note_ratio', 0)))
        # something about this very track: a sung music video, what the VLM heard, or the platform's music tag.
        # The bed-under-a-video prior, the ending shape and a whole-file AIGC marker are not enough on their own
        heard = bool(is_mv or ctx["music_mv_maybe"] or wm.get("lyrics_match_content") is True or wm.get("song_guess")
                     or wm.get("source_guess") in ("ai_generated", "popular_song", "stock_library") or mt_title(meta))
        if wm.get("lyrics_match_content") is True:
            p["ai_generated"] += 1.2
            ev.append(T("The lyrics are about this very video's content / characters / product: a song written for this piece, almost certainly AI-generated or commissioned",
                        "The lyrics are about this very video's content / characters / product: a song written for this piece, almost certainly AI-generated or commissioned"))
        if wm.get("song_guess"):
            p["popular_song"] += 1.2
            ev.append(T("The VLM recognised the song: {s}", "The VLM recognised the song: {s}", s=wm['song_guess']))
        sg = wm.get("source_guess")
        if sg in ("ai_generated", "popular_song", "stock_library"):
            key = {"stock_library": "existing_library"}.get(sg, sg)
            p[key] += 0.8  # what was heard outweighs the format prior plus the ending shape
            ev.append(T("VLM listening judgement: {s}", "VLM listening judgement: {s}",
                        s={'ai_generated': T('AI-generated', 'AI-generated'), 'popular_song': T('well-known song', 'well-known song'), 'stock_library': T('stock library music', 'stock library music')}[sg]))
        mt = (meta.get("music") or {}) if isinstance(meta.get("music"), dict) else {}
        if mt_title(meta):
            original = bool(mt.get("is_original")) or any(k in str(mt.get("title")) for k in ("原声", "original sound"))
            if original:
                p["ai_generated"] += 0.3 if (is_mv or ctx["music_mv_maybe"]) else 0.0
                ev.append(T("Platform music tag is the creator's original sound \"{t}\": not a track from the platform library", "Platform music tag is the creator's original sound \"{t}\": not a track from the platform library", t=mt.get('title')))
                p["popular_song"] *= 0.4
            else:
                p["popular_song" if mt.get("popular") else "existing_library"] += 1.5
                ev.append(T("Platform music tag: \"{t}\"{a} (existing track)", "Platform music tag: \"{t}\"{a} (existing track)",
                            t=mt.get('title'), a=('— ' + str(mt.get('author'))) if mt.get('author') else ''))
        ending = music_ending(audio, dur)
        if ending == "hard_cut":
            if is_mv or ctx["music_mv_maybe"]:  # a sung song cut mid-phrase: a clip of a released song, or just a trimmed AI song
                p["existing_library"] += 0.1
                p["popular_song"] += 0.1
            else:
                p["existing_library"] += 0.35
                p["popular_song"] += 0.15
            ev.append(T("The music is hard-cut at the end (still at full level when the video stops): typical of a trimmed existing track",
                        "The music is hard-cut at the end (still at full level when the video stops): typical of a trimmed existing track"))
        elif ending == "ends_with_video":
            p["ai_generated"] += 0.15
            ev.append(T("Music and video end together: edited to length or custom-made (either source possible, weak evidence)",
                        "Music and video end together: edited to length or custom-made (either source possible, weak evidence)"))
        prov = (b.get("provenance") or {}).get("aigc") or {}
        if prov.get("label") == "1":
            p["ai_generated"] += 0.15
            ev.append(T("The file carries an implicit AIGC marker (the whole piece declares AI-generated content, which may include the music; weak evidence)",
                        "The file carries an implicit AIGC marker (the whole piece declares AI-generated content, which may include the music; weak evidence)"))
        probs = _norm(p)
        lab = max(probs, key=probs.get)
        conf = probs[lab]
        decided = conf >= 0.45 and heard
        if not heard:
            ev.append(T("Nothing about this track beyond the format prior and weak cues like the ending (no source heard, no platform music tag): source to confirm; an AI-generated bed cannot be told from a library bed here",
                        "Nothing about this track beyond the format prior and weak cues like the ending (no source heard, no platform music tag): source to confirm; an AI-generated bed cannot be told from a library bed here"))
        out["music"] = {
            "source": lab if decided else "unknown", "source_zh": MUSIC_ZH[lab if decided else "unknown"],
            "leaning": lab, "probs": probs, "ending": ending, "evidence": ev,
            "how_to_confirm": [
                T("Check the music tag on the original Douyin / Xiaohongshu / TikTok post: a song title → existing track; \"original sound - @creator\" → uploaded by the creator (for music videos, usually an AI song)",
                  "Check the music tag on the original Douyin / Xiaohongshu / TikTok post: a song title → existing track; \"original sound - @creator\" → uploaded by the creator (for music videos, usually an AI song)"),
                T("Run it through Shazam / ACRCloud or another song-ID service: a hit means an existing song",
                  "Run it through Shazam / ACRCloud or another song-ID service: a hit means an existing song"),
                T("Listen: AI songs tend to have mushy diction, a thin metallic top end and lyrics that track the picture; library beds are mostly instrumental, standard in structure, and truncated or faded at the end",
                  "Listen: AI songs tend to have mushy diction, a thin metallic top end and lyrics that track the picture; library beds are mostly instrumental, standard in structure, and truncated or faded at the end"),
            ],
        }

    # ---------------- voice -------------------------------------------------------------
    if voice.get("present") or nar.get("type") not in (None, "", "none"):
        ev = []
        p = {"tts": 0.3, "ai_video_native": 0.1, "human_recording": 0.3}
        nt = nar.get("type")
        if nt == "tts":
            p["tts"] += 1.0
            ev.append(T("The VLM hears a TTS voice", "The VLM hears a TTS voice"))
        elif nt == "human":
            p["human_recording"] += 0.8
            ev.append(T("The VLM hears a human voice", "The VLM hears a human voice"))
        if live_share > 0.5:
            p["human_recording"] += 0.8
            ev.append(T("{s:.0%} of the picture leans live footage (not yet confirmed by an image reader): the voice is most likely location sound or a human voice-over", "{s:.0%} of the picture leans live footage (not yet confirmed by an image reader): the voice is most likely location sound or a human voice-over", s=live_share)
                      if live_unconfirmed else
                      T("{s:.0%} of the picture is live footage: the voice is most likely location sound or a human voice-over", "{s:.0%} of the picture is live footage: the voice is most likely location sound or a human voice-over", s=live_share))
        if ai_share > 0.4 and clip.get("resets_at_cuts"):
            p["ai_video_native"] += 1.0
            ev.append(T("The background sound jumps at every cut and the picture is AI video: the voice was most likely generated with the picture by the video model (e.g. Seedance / Veo / H3 native audio)",
                        "The background sound jumps at every cut and the picture is AI video: the voice was most likely generated with the picture by the video model (e.g. Seedance / Veo / H3 native audio)"))
        elif clip.get("ratio") is not None and not clip.get("resets_at_cuts") and live_share < 0.3:
            p["tts"] += 0.4
            ev.append(T("Voice and background sound run across cuts: the voice-over was laid on separately in post (TTS or a human voice-over)",
                        "Voice and background sound run across cuts: the voice-over was laid on separately in post (TTS or a human voice-over)"))
        if voice.get("f0_cv") is not None and voice["f0_cv"] < 0.12:
            p["tts"] += 0.2
            ev.append(T("Pitch contour is flat (coefficient of variation {cv}), leaning TTS (weak evidence)", "Pitch contour is flat (coefficient of variation {cv}), leaning TTS (weak evidence)", cv=voice['f0_cv']))
        probs = _norm(p)
        lab = max(probs, key=probs.get)
        out["voice"] = {"source": lab if probs[lab] >= 0.45 else "unknown", "source_zh": VOICE_ZH[lab if probs[lab] >= 0.45 else "unknown"],
                        "leaning": lab, "probs": probs, "evidence": ev}

    # ---------------- sfx ---------------------------------------------------------------
    sfx = (b.get("audio_plan") or {}).get("sfx_merged", [])
    if sfx or clip.get("resets_at_cuts"):
        ev = []
        p = {"library_editor": 0.4, "ai_native": 0.2, "live_sync": 0.1}
        synced = [e for e in sfx if e.get("sync_with") in ("cut", "text_pop", "transition") or e.get("sync_with_visual")]
        if sfx and len(synced) / len(sfx) >= 0.4:
            p["library_editor"] += 0.8
            ev.append(T("{a}/{b} sound effects land on cuts / text pops / transitions: added from an SFX library in the edit", "{a}/{b} sound effects land on cuts / text pops / transitions: added from an SFX library in the edit", a=len(synced), b=len(sfx)))
        if clip.get("resets_at_cuts") and ai_share > 0.4:
            p["ai_native"] += 1.0
            ev.append(T("Background / ambience jumps at cuts ({a}dB at cuts vs {w}dB within shots) and the picture is AI video: each clip's own SFX / ambience was generated natively by the video model",
                        "Background / ambience jumps at cuts ({a}dB at cuts vs {w}dB within shots) and the picture is AI video: each clip's own SFX / ambience was generated natively by the video model",
                        a=clip.get('at_cuts_db'), w=clip.get('within_shots_db')))
        if live_share > 0.5:
            p["live_sync"] += 1.0
            ev.append(T("The picture is mostly live footage: the ambience is most likely location sound", "The picture is mostly live footage: the ambience is most likely location sound"))
        if b["source"]["path"] and any(l == "cg_3d" for l in labels) and sfx and not clip.get("resets_at_cuts"):
            ev.append(T("Cartoon SFX in 3D / animated videos are also often procedurally synthesised or added from a library (e.g. the capsule-cinema plush recipe synthesises them)",
                        "Cartoon SFX in 3D / animated videos are also often procedurally synthesised or added from a library (e.g. the capsule-cinema plush recipe synthesises them)"))
        probs = _norm(p)
        lab = max(probs, key=probs.get)
        out["sfx"] = {"source": lab if probs[lab] >= 0.45 else "unknown", "source_zh": SFX_ZH[lab if probs[lab] >= 0.45 else "unknown"],
                      "leaning": lab, "probs": probs, "evidence": ev}

    # ---------------- one-line answer: video type -> where each sound comes from ---------------
    vt = video_type(ctx, voice, music, clip, ai_share, live_share)
    ctx["video_type"], ctx["video_type_zh"] = vt, VIDEO_TYPE_ZH[vt]
    parts = []
    for k, name in (("voice", T("voice", "voice")), ("music", T("music", "music")), ("sfx", T("SFX", "SFX"))):
        v = out.get(k)
        if v:
            z = {"voice": VOICE_ZH, "music": MUSIC_ZH, "sfx": SFX_ZH}[k][v["leaning"]]
            parts.append(T("{n}{z}", "{n}: {z}", n=name, z=z) + ("" if v["source"] != "unknown" and v["probs"][v["leaning"]] >= 0.6 else T(" (leaning, to confirm)", " (leaning, to confirm)")))
    out["summary_zh"] = T("Video type: {t} → ", "Video type: {t} → ", t=VIDEO_TYPE_ZH[vt]) + semi().join(parts)
    return out


VIDEO_TYPE_ZH = LangDict({"music_mv": "music video / song (one sung track over the whole piece)", "ai_native_audio": "AI video with native audio (each clip carries its own sound)",
                          "live": "live footage (location sound + music added in post)", "narrated": "voice-over / talking head + music", "music_bed": "music bed only (no voice)", "other": "other"},
                         en={"music_mv": "music video / song (one sung track over the whole piece)", "ai_native_audio": "AI video with native audio (each clip carries its own sound)",
                             "live": "live footage (location sound + music added in post)", "narrated": "voice-over / talking head + music",
                             "music_bed": "music bed only (no voice)", "other": "other"})


def video_type(ctx: dict, voice: dict, music: dict, clip: dict, ai_share: float, live_share: float) -> str:
    if ctx.get("music_mv") or ctx.get("music_mv_maybe"):
        return "music_mv"
    if clip.get("resets_at_cuts") and ai_share > 0.4:
        return "ai_native_audio"
    if live_share > 0.5:
        return "live"
    if voice.get("present"):
        return "narrated"
    if music.get("present"):
        return "music_bed"
    return "other"
