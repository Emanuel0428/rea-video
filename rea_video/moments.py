"""Special moments: the few seconds a viewer remembers. A magic trick's reveal, a drama's twist or goof, a climax.

What a moment *is* is content, so a reader finds them (the VLM, or an agent that can look at images), coarse to fine:

1. find: the transcript, an overview sheet of the whole video and the tool's hints -> the stretches where something
   special happens, each with its kind and one line on what happens;
2. pin: each stretch as a dense sheet -> the setup, the method window (the move that does it), the change itself and
   the reaction; a change that falls between two tiles gets one more look at every frame in between;
3. explain: each moment from setup to change, close -> 3-6 numbered steps (the key one marked, a point to ring where
   sure), the region to zoom on, what the frames show, what is only a guess, why viewers miss it. These become a frame
   diagram with the change frame by frame, a slow cut of the change and a reveal clip, see reveal.py.

The hints come from sound and picture, measured on what the breakdown already decoded: someone reacting (an
interjection, a surprised / happy voice, laughter, a line louder or higher than that speaker's usual), a short burst
in the vocal stem, a fast move that stops dead (the pose held to show the result). Most candidates are not moments:
they point a reader where to look and are never reported themselves.

Cost: the hints are free (no decode); a reader takes one look at the overview (one sheet per ~4 minutes) and one per
two or three stretches, then one to explain them, so with a VLM about 3-5 calls per video, next to the breakdown's up to 60.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np

from .i18n import LangDict, T
from .util import LOG, fmt_time, read_json, write_json

VERSION = 3
STEP = 0.25            # seconds per hint sample
TOP_HINTS = 24
MAX_MOMENTS = 10
PIN_TILES = (24, 48)   # frames shown for one stretch: up to PIN_LONG s, then longer stretches
PIN_LONG = 8.0
PIN_SPAN = (2.0, 45.0)  # shortest / longest stretch looked at closely (s)
FRAME_TILES = 16       # frames shown when a change falls between two tiles
FIND_EVERY = (0.5, 4.0)  # overview spacing bounds (s)
FIND_TILES = 240
FIND_FINE = 0.25       # candidate spacing for the overview (s); picked from by how much the picture changes
FIND_TIME_SHARE = 0.35  # share of the overview spread evenly in time, so a still stretch keeps a few tiles
FIND_AREA_MAX = 320 * 180
EXPLAIN_TILES = 24
EXPLAIN_LONG = 10.0    # longest stretch shown to explain one moment (s)
MAX_STEPS = 6
WINDOW_MAX = 3.0       # longest frame-by-frame stretch (s)
# a part of the picture that was at rest and changes for good in one frame, with no cut (something appears / is swapped)
SUDDEN_GRID, SUDDEN_PRE, SUDDEN_POST = (16, 25), 3, 3  # blocks across, down (portrait); frames looked at before / after
SUDDEN_STILL, SUDDEN_JUMP, SUDDEN_KEEP = 9.0, 12.0, 0.8  # grey levels: at rest before; the jump; share of it that stays
SUDDEN_AREA = (0.015, 0.30)  # share of the picture
SUDDEN_MAX_ASPECT = 4.0      # wider than this is a line of text popping in
SUDDEN_TOP = 6
SURE = ("seen", "likely", "unknown")
TILE_AREA = {"find": 160 * 90, "pin": 256 * 144, "explain": 320 * 180}

KIND = LangDict({"reveal": "reveal / change", "twist": "twist", "climax": "climax", "goof": "goof"},
                en={"reveal": "reveal / change", "twist": "twist", "climax": "climax", "goof": "goof"})
KIND_CRITERIA = {
    "reveal": "reveal/change: something appears, disappears, or becomes something else (magic reveal, unboxing, before/after comparison)",
    "twist": "twist: the story or claim suddenly reverses, contrary to audience expectations",
    "climax": "climax: the emotional or rhythmic peak (laughter, screaming, music bursting in, decisive sports moment, biggest action)",
    "goof": "goof: something unintended is exposed (a magic method, prop/crew/audio gear in frame, continuity error, or line flub)",
}
ROLE = LangDict({"setup": "setup", "method": "method / key move", "reveal": "the change", "reaction": "reaction"},
                en={"setup": "setup", "method": "method / key move", "reveal": "the change", "reaction": "reaction"})
ROLES = ("setup", "method", "reveal", "reaction")
ROLE_CRITERIA = {
    "setup": "setup: the last clearly visible frame of the 'normal' state shown or described to viewers (empty bowl, empty hands, selected card), before the key action starts",
    "method": "method/key move: the action where the change happens (covering, hand switch, flick, reaching toward camera, lens occlusion, edit point); specify a frame or range such as \"07-09\"",
    "reveal": "reveal: the first clear frame where something appears, disappears, or changes (motion blur alone does not count). Often this is before the shot brightens or anyone reacts, so look earlier. If the result happens between frames, use \"10-11\" for frame-by-frame review.",
    "reaction": "reaction: the frame with the strongest human response (gasping, laughing, leaning in to look); omit if there is none",
}

REACT = re.compile(r"^[\s，。,.!！?？]*(诶|欸|哎|哇|啊|噢|哦|呀|我[靠操去天]|卧槽|握草|天[哪呐啊]|妈呀|什么)|"
                   r"卧槽|我靠|我操|我去|天哪|天呐|怎么(变|做|弄|回事|可能|来的|过去)|哪来的|不可能|牛逼|牛啊|太牛|绝了|厉害|神了|离谱|"
                   r"\b(wow|whoa|what|no way|oh my|holy|how did)\b", re.I)
MAGIC = re.compile(r"魔术|变魔术|魔术师|扑克|纸牌|硬币|三仙归洞|近景魔术|障眼法|\bmagic(ian)?\b|card trick", re.I)
LOUD_DB, HIGH_ST = 4.0, 2.0

FIND_INSTRUCTIONS = """You are a short-form video editor looking for a 'special moment' worth clipping from this video: <FOCUS>
state.lines contains speech recognition (timestamp, speaker, text [emotion], uncorrected and often with homophone errors); state.screen_text contains on-screen captions/styled text with timestamps and is more reliable than dialogue when captions are present. The overview is a timeline of thumbnails for the whole clip, with each tile's timestamp in its upper-left corner.
If tiles are too small to see, use state.zoom_cmd to inspect a larger segment (replace {start}, {end}, {every} with timestamps and {name} with a filename; use larger every for long segments; add --focus to enlarge a small object; output may be split into _1, _2, etc., so use the tiles list printed by the command; writing to look/zoom/ is fine).
If you can view video directly (e.g. Gemini), inspect state.video with audio; it is more accurate than thumbnails. Use timestamps from the full clip.
state.hints are candidate events measured from audio/video (a gasp, sudden voice increase, or fast action followed by a stop); only about 10% are genuine, so use them only to decide where to look.
state.measured contains frame-by-frame measurements: cuts are edit points; sudden marks where a region was absent in one frame and changed in the next without an edit (objects may appear there, but a fast hand movement can trigger it too, so verify visually).
First read the dialogue to understand what the video is doing (what changes and where the story is), then look for visual changes in the overview.

Answer in JEV format, JSON only: {"moments": ["start-end kind probability one-sentence description", ...]}
- Choose a kind from kinds; e.g. "62.0-70.0 reveal .9 a walnut appears in the left bowl from empty hands".
- A segment usually runs 3–15 seconds from the setup before a change through the reaction. Include only one change per segment; write separate chronological segments if a trick has multiple changes.
- Ignore other videos playing in the frame (replays, screen recordings) unless this video is about them.
- If overview tiles are too sparse, make the segment wider; the next step inspects individual frames. If there are no special moments, return {"moments": []}. Select at most <MAX> of the best moments."""
PIN_INSTRUCTIONS = """You are selecting key frames for each special moment. Each panel is one segment (heading gives segment number, type, and time); the tile's upper-left corner has its index (timestamps are in state). state.what is the previous description, state.lines is dialogue, and state.screen_text is on-screen text.

Answer in JEV format, JSON only: {"<segment number>": {"keep": "yes .9", "kind": "reveal", "setup": "02", "method": "05-07", "reveal": "09", "reaction": "14", "what": "what happened in one sentence", "how": "inferred method / continuity error, stated as a guess with confidence"}, ...}
- keep: whether this is truly a special moment (yes / no + probability); for no, provide only keep.
- Choose key frames from roles and write tile indices. If the change occurs between tiles (absent in the first, present in the next), write reveal as "10-11".
- If the change is outside the segment, set reveal to "before" or "after"; it will be inspected again after adjustment.
- In what/how, use timestamps for visual references, not tile indices. In how, state only visible evidence ("at 9.4s the left hand stays over the bowl"); label magic methods and continuity errors as guesses.
- Tile labels are "index timestamp". For a closer look, use state.zoom_cmd to extract denser/larger tiles (replace {start}, {end}, {every}, and {name}; use the tiles listed by the command)."""
FRAME_INSTRUCTIONS = """You are inspecting each special moment frame by frame. Each panel (heading shows segment number and time) contains only the short interval around the change; tile labels are "index timestamp".
Return JSON only: {"<segment number>": {"reveal": "05"}, ...}. reveal is the first frame where the result is clearly visible (motion blur alone does not count).
If the result is already present in the first tile, use "00"; if still absent in the final tile, use "after". If closer inspection disproves the previous what/how, update what/how for that segment using timestamps."""
EXPLAIN_INSTRUCTIONS = """You are an editor explaining a magic reveal or highlight to viewers who missed what happened. The tool uses your answer to create a numbered sequential-frame diagram and a reveal clip: real time → enlarged slow motion → freeze frame.
Each panel is one segment (heading shows its number and time), from setup through the change; tile labels are "index timestamp". state contains the previous what/how and key frames (timestamps).

Answer in JEV format, JSON only: {"<segment number>": {"steps": ["4.0 two empty bowls upside down", "5.0 right hand covers left bowl @.36,.72", "*5.1 a walnut appears under the fingers @.36,.73", "7.6 hand lifts; the camera finally reveals it"], "frames": "4.83-5.37", "focus": ".15,.50,.55,.90", "what": "one-sentence description (optional)", "seen": "one sentence", "before": "what was here in the previous frame", "guess": "inferred: one sentence", "sure": "seen|likely|unknown", "why": "one sentence"}, ...}
- steps: 3–6 chronological entries, each "timestamp one sentence". Keep key actions within frames where possible (e.g. "fingers hold a walnut near the bowl", "hand covers bowl", "walnut clearly visible inside"); describe only visible content, max 20 words per step. Steps may extend beyond the interval if the change occurs earlier/later.
- Prefix the key step with *: the first frame where something clearly appears, disappears, or changes (the clip freezes here; blur does not count, move forward to the first clear frame). The change often happens before the shot brightens or anyone reacts, so look earlier, including when a hand covers, occludes, switches, or shakes the camera away. An earlier blurry frame can be a preceding step. If tiles are unclear, use state.zoom_cmd for denser frames and timestamps to 0.1 seconds.
- Verify previous what/key frames first. If close inspection disproves them (e.g. the object remains in hand), trust what you see now and update both.
- For a small object (tens of pixels), add --focus x0,y0,x1,y1 to zoom_cmd and inspect frame by frame. With --grid and --focus together, grid coordinates are relative to the focused region; convert @x,y back to full-frame coordinates.
- If you can view video directly (e.g. Gemini), inspect this segment in state.video with audio first, then use frame-by-frame tiles to locate the exact frame.
- frames: the continuous change interval "start-end", from the key action (hand holds object near, covers, or blocks it) until the object is fully clear, usually 0.2–1.5 seconds. Inspect frame by frame with state.zoom_cmd, setting every to 0.033 (one frame), and report timestamps to 0.01 seconds. The diagram enlarges every frame in this interval; the clip slows down the same interval so viewers see how the object moves rather than appearing suddenly.
- @x,y: the object's location in the full image, normalized 0–1 with upper-left at 0,0 (including template/header and banner). Use state.grid_cmd to extract a large gridded image for the timestamp (replace {t} with the timestamp and {t_end} with timestamp +0.01). Mark the object itself, not the gap between objects. Add coordinates only when clearly visible and certain; an incorrect circle is worse than none. The circle appears only near this step's frame and must fall inside the focus box.
- Steps are enlarged according to focus by default; add "@full" at the end for a step needing the whole image (e.g. another person's reaction).
- focus: enlargement bounds "x0,y0,x1,y1" (0–1 full-image coordinates). Diagram and clip use this region; smaller boxes magnify more. Include hands and props, exclude templates/banners. Omit for the full image. Aspect ratio is constrained to 0.6–1.8; overly wide/narrow boxes expand, and the enlarged clip preserves aspect ratio with black padding.
- what: required one-sentence description used as diagram title; timestamps should match the key step or be omitted.
- seen: visible evidence (include timestamps). guess: an inferred, unseen part (method or prop source), prefixed with "inferred:"; omit when none. why: why viewers missed it (where attention was drawn); optional for non-magic.
- before: required. Inspect the enlarged frame immediately before the key step and state what is at the same location ("at 0.17s only noodles are in the bowl; no fries visible"). Check the guess against this frame: if a method requires the object to be present but it is not, reject that method and choose another or mark unknown.
- sure: confidence in the method: seen (method itself is visible), likely (supported but not directly visible), or unknown (unclear how it was done). If unclear, use unknown; do not invent an explanation.
- state.measured contains measured cut points and local changes in this segment. Any claimed edit must match cuts. If the key step is on a cut but the explanation omits editing, explain it. Mismatches will be flagged in the report."""
FOCUS = {"magic": "This is a magic video: find each trick's moment of change (an object appears, disappears, or changes), and any exposed methods or continuity errors.",
         "drama": "This is a story video: find twists, emotional climaxes, and continuity errors (props, crew, or discontinuities).",
         "": "Find the most compelling highlights: changes/reveals, twists, climaxes, and continuity errors."}


# ------------------------------------------------------------------ hints (sound + picture) --------------------------

def reactions(lines: list[dict]) -> list[dict]:
    """Lines that sound like a reaction, with a 0-1 strength and why."""
    out = []
    for ln in lines or []:
        text = str(ln.get("text") or "")
        why, s = [], 0.0
        if REACT.search(text):
            s += 0.5
            why.append(T("line “{x}”", "line “{x}”", x=text[:16]))
        emo = ln.get("emotion")
        if emo == "surprised":
            s += 0.4
            why.append(T("surprised voice", "surprised voice"))
        elif emo == "happy":
            s += 0.15
            why.append(T("happy voice", "happy voice"))
        ev = ln.get("event")
        if ev in ("laughter", "applause", "cry"):
            s += 0.4
            why.append({"laughter": T("laughter", "laughter"), "applause": T("applause", "applause"), "cry": T("crying", "crying")}[ev])
        pr = ln.get("prosody") or {}
        if (pr.get("level_rel") or 0) >= LOUD_DB or (pr.get("pitch_rel_st") or 0) >= HIGH_ST:
            s += 0.25
            why.append(T("louder / higher than usual", "louder / higher than usual"))
        if s > 0:
            out.append({"t": float(ln["start"]), "score": min(1.0, s), "why": why})
    return out


def vocal_bursts(vocals: Path | None, dur: float) -> list[dict]:
    """Short bursts in the vocal stem, 6 dB and more over its last ten seconds: a shout or a laugh the recognizer
    often drops."""
    if not vocals or not Path(vocals).is_file():
        return []
    from .media import extract_audio

    x = extract_audio(vocals, 16000)
    if x is None or not len(x):
        return []
    hop = int(16000 * STEP)
    k = len(x) // hop
    db = 20 * np.log10(np.sqrt((x[:k * hop].reshape(k, hop) ** 2).mean(1) + 1e-10))
    w = int(10 / STEP)
    out = []
    for i in range(k):
        ref = float(np.median(db[max(0, i - w):i + 1]))
        jump = db[i] - ref - 6
        if jump > 0 and db[i] > -45 and (i == 0 or db[i] >= db[i - 1]) and (i + 1 >= k or db[i] >= db[i + 1]):
            out.append({"t": i * STEP, "score": min(1.0, jump / 20), "why": [T("voice jumps up", "voice jumps up")]})
    return out


def holds(track) -> list[dict]:
    """A fast move that stops dead: the picture's busiest part moves hard, then holds (a pose held to show a result)."""
    if track is None or not track.n:
        return []
    import cv2

    B = np.stack([cv2.resize(t, (12, 8), interpolation=cv2.INTER_AREA) for t in track.thumbs]).astype(np.float32)
    d = np.zeros(len(B))
    d[1:] = np.abs(B[1:] - B[:-1]).max(axis=(1, 2))
    ts = np.asarray(track.times, dtype=float) if track.times is not None and len(track.times) else np.arange(track.n) / track.fps
    idx = np.clip((ts / STEP).astype(int), 0, None)
    n = int(idx.max()) + 1
    cnt = np.bincount(idx, minlength=n)
    m = np.bincount(idx, weights=d, minlength=n) / np.maximum(cnt, 1)
    r = np.argsort(np.argsort(m)) / max(1, n - 1)  # rank: a busy video and a calm one alike
    out = []
    for i in range(1, n - 4):
        s = float(r[max(0, i - 4):i + 1].max() * (1 - r[i + 1:i + 5].mean()))
        if s >= 0.7:
            out.append({"t": (i + 1) * STEP, "score": s - 0.5, "why": [T("a fast move stops dead", "a fast move stops dead")]})
    return out


def hints(lines: list[dict], vocals: Path | None, track, dur: float, top: int | None = None) -> list[dict]:
    """The tool's candidate times (where something may happen; for the reader to check), in time order; about one
    per 20 s of video, TOP_HINTS at least."""
    top = top or max(TOP_HINTS, int(dur / 20))
    pts: list[dict] = []
    for r in reactions(lines):  # a reaction comes after its cause: point a little before it
        pts.append({"t": max(0.0, r["t"] - 1.0), "score": r["score"], "why": r["why"]})
    for v in vocal_bursts(vocals, dur):
        pts.append({"t": max(0.0, v["t"] - 1.0), "score": 0.5 * v["score"], "why": v["why"]})
    for h in holds(track):
        pts.append({"t": h["t"], "score": 0.5 * h["score"], "why": h["why"]})
    pts.sort(key=lambda p: p["t"])
    merged: list[dict] = []
    for p in pts:  # within 1.5 s: one hint, the signals add up
        if merged and p["t"] - merged[-1]["t"] <= 1.5:
            m = merged[-1]
            m["score"] = min(1.0, m["score"] + p["score"])
            m["why"] += [w for w in p["why"] if w not in m["why"]]
        else:
            merged.append({**p, "why": list(p["why"])})
    best = sorted(merged, key=lambda p: -p["score"])[:top]
    return [{"t": round(float(p["t"]), 2), "score": round(float(p["score"]), 2), "why": p["why"][:3]} for p in sorted(best, key=lambda p: p["t"])]


def sudden_changes(track, bounds: list[int], top: int | None = None,
                   skip: list[tuple[int, int]] | None = None) -> list[dict]:
    """Parts of the picture that were at rest and change for good in a single frame, inside one shot: where something
    appears out of nothing or is swapped. A fast hand can look the same, so these are candidates for a reader."""
    if track is None or not track.thumbs or track.n < SUDDEN_PRE + SUDDEN_POST + 2:
        return []
    import cv2

    h, w = track.thumbs[0].shape[:2]
    grid = SUDDEN_GRID if h >= w else SUDDEN_GRID[::-1]
    B = np.stack([cv2.resize(t, grid, interpolation=cv2.INTER_AREA) for t in track.thumbs]).astype(np.float32)
    ts = np.asarray(track.times, dtype=float) if track.times is not None and len(track.times) else np.arange(track.n) / track.fps
    edges = sorted(int(x) for x in bounds if 0 < int(x) < track.n)
    spans = [(int(a), int(z)) for a, z in (skip or [])]
    found: list[dict] = []
    for a, z in zip([0] + edges, edges + [track.n]):
        for i in range(a + SUDDEN_PRE, z - SUDDEN_POST):
            if any(sa - 1 <= i <= sz + 1 for sa, sz in spans):
                continue
            before = B[i - SUDDEN_PRE:i]
            ref = np.median(before, axis=0)
            mask = ((before.max(axis=0) - before.min(axis=0)) < SUDDEN_STILL) & (np.abs(B[i] - B[i - 1]) > SUDDEN_JUMP) \
                & (np.abs(B[i:i + SUDDEN_POST + 1] - ref).min(axis=0) > SUDDEN_JUMP * SUDDEN_KEEP)
            if not mask.any():
                continue
            mask = cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((2, 2), np.uint8))
            k, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
            for x, y, bw, bh, cells in stats[1:k]:
                area = cells / mask.size
                box = [x / grid[0], y / grid[1], (x + bw) / grid[0], (y + bh) / grid[1]]
                pw, ph = (box[2] - box[0]) * w, (box[3] - box[1]) * h
                if not SUDDEN_AREA[0] <= area <= SUDDEN_AREA[1] or pw / max(ph, 1e-6) > SUDDEN_MAX_ASPECT:
                    continue
                if x == 0 or y == 0 or x + bw >= grid[0] or y + bh >= grid[1]:
                    continue  # reaches the edge of the picture: an arm or a body coming in, not something appearing
                found.append({"t": round(float(ts[i]), 3), "frame": i, "area": round(float(area), 4), "box": [round(float(v), 3) for v in box]})
    keep = sorted(found, key=lambda f: -f["area"])[:top or max(SUDDEN_TOP, int(float(ts[-1]) / 10))]
    return sorted(keep, key=lambda f: f["t"])


def measured(track, bounds: list[int], skip: list[tuple[int, int]] | None = None) -> dict:
    """What the frames say, for the reader to check an explanation against: the cuts and the sudden local changes."""
    if track is None or track.n == 0:
        return {"cuts": [], "sudden": [], "frame_s": 0.04}
    ts = np.asarray(track.times, dtype=float) if track.times is not None and len(track.times) else np.arange(track.n) / track.fps
    return {"cuts": [round(float(ts[int(b)]), 3) for b in bounds if 0 < int(b) < track.n], "sudden": sudden_changes(track, bounds, skip=skip),
            "frame_s": round(float(np.median(np.diff(ts))), 4) if len(ts) > 1 else 0.04}


def _measured_lines(m: dict | None, t0: float = 0.0, t1: float = 1e9) -> dict:
    m = m or {}
    return {"cuts": [f"{c:.2f} cut" for c in m.get("cuts") or [] if t0 <= c <= t1],
            "sudden": [f"{x['t']:.2f} local change, region {','.join(f'{v:.2f}' for v in x['box'])}, {x['area']:.1%} of frame, no cut"
                       for x in m.get("sudden") or [] if t0 <= x["t"] <= t1]}


def shown_guess(ex: dict) -> str:
    """The guess as a viewer reads it: an unsettled one says so on the diagram and in the clip."""
    g = ex.get("guess") or ""
    return T("To confirm | ", "To confirm | ") + g if g and ex.get("doubts") else g


_NEG_CUT = re.compile(
    r"(?:没有?|无|未|并非|不是|不靠|零)\s*(?:剪辑|切镜|跳切|跳剪|转场|剪断|剪了?一刀|切了?一刀|拼接)|一镜到底"
    r"|\b(?:no|without(?:\s+a)?|not\s+a)\s+(?:cut|jump[\s-]?cut|edit)\b", re.I,
)
CUT_WORDS = re.compile(
    r"剪辑|跳切|跳剪|切镜|硬切|暗切|藏剪|剪断|转场|剪了?一刀|切了?一刀|剪掉|剪去|拼接"
    r"|\bjump[\s-]?cut\b|\bhard\s+cut\b|\bhidden\s+cut\b|\bcut\s+(?:away|to|here|at|between|out)\b|\bedit(?:ed|ing)?\b", re.I,
)


def _claims_cut(text: str) -> bool:
    return bool(CUT_WORDS.search(_NEG_CUT.sub(" ", text or "")))


def check_explain(ex: dict, m: dict | None) -> list[str]:
    """Why an explanation is not settled: nobody checked the frame before the change, the reader is not sure, or it
    disagrees with the measured cuts. The answer stays, marked as to be confirmed."""
    doubts = []
    claim = " ".join(str(ex.get(k) or "") for k in ("guess", "why"))
    if not ex.get("before"):
        doubts.append(T("the frame before the change was not checked", "the frame before the change was not checked"))
    if ex.get("sure") != "seen":
        doubts.append({"likely": T("the method is not directly visible", "the method is not directly visible"),
                       "unknown": T("how it is done is unclear", "how it is done is unclear")}.get(ex.get("sure"), T("no confidence given", "no confidence given")))
    key = next((s["t"] for s in ex.get("steps") or [] if s.get("key")), None)
    if m and key is not None and m.get("cuts") is not None:
        near = 1.5 * float(m.get("frame_s") or 0.04)
        at_cut = any(abs(c - key) <= near for c in m["cuts"])
        says_cut = _claims_cut(claim)
        if says_cut and not any(abs(c - key) <= max(near, 0.25) for c in m["cuts"]):
            doubts.append(T("the explanation says there is a cut here, but none was measured", "the explanation says there is a cut here, but none was measured"))
        elif at_cut and not says_cut:
            doubts.append(T("a cut was measured at this frame and the explanation does not mention it", "a cut was measured at this frame and the explanation does not mention it"))
    return doubts


def genre(b: dict) -> str:
    """"magic" when the title, the words or the VLM say so; "drama" for a story; else ""."""
    src = b.get("source") or {}
    meta = b.get("platform_meta") or {}
    w = b.get("whole_video_vlm") or {}
    title = " ".join(str(x) for x in (src.get("filename"), meta.get("title"), meta.get("desc")) if x)
    said = " ".join(str(ln.get("text") or "") for ln in (b.get("speech") or {}).get("lines") or [])
    seen = " ".join(str(w.get(k) or "") for k in ("summary", "format"))
    if MAGIC.search(title) or MAGIC.search(seen) or len(MAGIC.findall(said)) >= 2:
        return "magic"
    if "剧情" in str(w.get("format") or "") or re.search(r"短剧|剧情|drama", title, re.I):
        return "drama"
    return ""


# ------------------------------------------------------------------ answers ----------------------------------------

_P = re.compile(r"^(?:0?\.\d+|1(?:\.0+)?)$")


def _secs(s: str) -> float | None:
    from .vlm import _sec

    return _sec(s)


def parse_found(ans: dict, dur: float) -> list[dict]:
    """{"moments": ["62.0-70.0 reveal .9 what", {...}]} -> [{"t0", "t1", "kind", "p", "what"}]."""
    out = []
    for m in (ans or {}).get("moments") or []:
        if isinstance(m, dict):
            t0, t1 = _secs(m.get("t0", m.get("start"))), _secs(m.get("t1", m.get("end")))
            kind, p, what = str(m.get("kind") or ""), m.get("p", 0.8), str(m.get("what") or "")
        elif isinstance(m, str):
            parts = m.strip().split(None, 3)
            if not parts or "-" not in parts[0].lstrip("-"):
                continue
            a, _, z = parts[0].partition("-")
            t0, t1 = _secs(a), _secs(z)
            kind = parts[1] if len(parts) > 1 else ""
            rest = parts[2:]
            p = 0.8
            if rest and _P.match(rest[0]):
                p = float(rest[0])
                rest = rest[1:]
            what = " ".join(rest)
        else:
            continue
        if t0 is None or t1 is None or kind not in KIND_CRITERIA:
            continue
        t0, t1 = max(0.0, min(t0, t1)), min(dur, max(t0, t1))
        try:
            p = float(p)
        except (TypeError, ValueError):
            p = 0.8
        if t1 - t0 >= 0.3:
            out.append({"t0": round(t0, 2), "t1": round(t1, 2), "kind": kind, "p": round(p, 2), "what": what.strip()[:120]})
    return sorted(out, key=lambda m: m["t0"])[:MAX_MOMENTS]


def _tile(v, n: int) -> tuple[int, int] | str | None:
    """"07" -> (7, 7); "07-09" -> (7, 9); "before" / "after"; anything else None."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        v = str(int(v))
    if not isinstance(v, str):
        return None
    v = v.strip().split()[0] if v.strip() else ""
    if v in ("before", "after"):
        return v
    a, _, z = v.partition("-")
    try:
        i, j = int(a), int(z) if z else int(a)
    except ValueError:
        return None
    if not (0 <= i < n and 0 <= j < n):
        return None
    return (min(i, j), max(i, j))


def _yes(v) -> tuple[bool, float]:
    if isinstance(v, bool):
        return v, 1.0
    s = str(v or "yes").strip().split()
    p = float(s[1]) if len(s) > 1 and _P.match(s[1]) else 0.9
    return s[0].lower() not in ("no", "false", "否"), p


# ------------------------------------------------------------------ sheets -----------------------------------------

def _tile_w(info, look: str, area: float | None = None) -> int:
    import math

    dw, dh = info.display_size if hasattr(info, "display_size") else (info.width, info.height)
    aspect = dw / dh if dw and dh else 16 / 9
    return max(40, int(round(math.sqrt((area or TILE_AREA[look]) * aspect))))


def _thumbs(video: str, step: float) -> np.ndarray | None:
    """16x16 RGB thumbnails every `step` s, one decode pass; None when ffmpeg fails."""
    import subprocess

    r = subprocess.run(["ffmpeg", "-v", "error", "-i", video, "-an", "-vf", f"fps=1/{step:.4f},scale=16:16:flags=area",
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    if r.returncode != 0 or not r.stdout:
        return None
    a = np.frombuffer(r.stdout, dtype=np.uint8)
    n = a.size // (16 * 16 * 3)
    return a[: n * 768].reshape(n, 768).astype(np.float32) if n else None


def overview_times(video: str, dur: float, n: int) -> list[float]:
    """n overview times picked by picture change: dense where things move, sparse where nothing does (near-duplicate
    frames merge), with FIND_TIME_SHARE spread by time; uniform when the thumbnails can't be read."""
    uniform = [round(float(t), 2) for t in np.linspace(0.0, max(dur - 0.05, 0.0), n)]
    step = max(FIND_FINE, dur / (n * 8))
    th = _thumbs(video, step)
    if th is None or len(th) < 3 or len(th) <= n:
        return uniform if th is None or len(th) < 3 else [round(i * step, 2) for i in range(len(th)) if i * step < dur]
    diff = np.r_[0.0, np.abs(np.diff(th, axis=0)).mean(axis=1)]
    total = float(diff.sum())
    if total <= 1e-6:
        return uniform
    c = np.cumsum(diff * (1 - FIND_TIME_SHARE) / total + FIND_TIME_SHARE / len(diff))
    idx = np.unique(np.searchsorted(c, np.linspace(c[0], c[-1], n)).clip(0, len(th) - 1))
    return [round(float(i * step), 2) for i in idx if i * step < dur]


def _blocks_sheets(video: str, info, blocks: list[tuple[str, list[float], list[str]]], look: str, out: Path, stem: str,
                   area: float | None = None) -> list[str]:
    """Titled rows of tiles packed onto as few sheets as the reader takes in unshrunk; -> sheet paths (relative)."""
    from .survey import _cols, _grab, _grid, _pack, _sheet

    tw = _tile_w(info, look, area)
    ims = []
    for title, times, labels in blocks:
        grid = _grid(_grab(video, info, times, width=tw), labels, [0.0] * len(times), [False] * len(times),
                     cols=_cols(tw, len(times)), tile_w=tw)
        ims.append((title, grid))
    paths = []
    for p, rows in enumerate(_pack([im for _, im in ims]), start=1):
        rel = f"moments/look/{stem}_{p:02d}.jpg"
        _sheet([[ims[k] for k in r] for r in rows], out / rel)
        paths.append(rel)
    return paths


def _lines_text(lines: list[dict], t0: float = 0.0, t1: float = 1e9) -> list[str]:
    from .prosody import EMOTION

    out = []
    for ln in lines or []:
        if t0 <= float(ln.get("start", 0)) <= t1:
            tag = EMOTION.get(ln.get("emotion") or "", "") or ""
            ev = ln.get("event") or ""
            extra = " [" + "/".join(x for x in (tag, ev) if x) + "]" if (tag or ev) else ""
            out.append(f"{float(ln['start']):.1f} {ln.get('speaker') or ''} {str(ln.get('text') or '')[:60]}{extra}".replace("  ", " "))
    return out


def _screen_text(b: dict, t0: float = 0.0, t1: float = 1e9, cap: int = 300) -> list[str]:
    """Text read off the frames (subtitles, styled text, labels), once each; it often describes what happens."""
    out, seen = [], set()
    for c in (b.get("packaging") or {}).get("text_cues") or []:
        t, x = c.get("t0"), str(c.get("text") or "").strip()
        if t is None or not x or x in seen or not (t0 <= float(t) <= t1) or c.get("kind") == "scene":
            continue
        seen.add(x)
        out.append(f"{float(t):.1f} {x[:40]}")
    if len(out) > cap:  # spread over the whole video, not its first minutes
        out = [out[int(i)] for i in np.linspace(0, len(out) - 1, cap).round()]
    return out


def _zoom_cmd(video: str, out: Path) -> str:
    # run from the package directory: `tiles .` finds the video, so the task files carry no local path
    return ("rea-video tiles . --start {start} --end {end} --every {every} --cell 320 [--focus x0,y0,x1,y1 --cell 480] "
            "-o 'moments/look/zoom/{name}.jpg'")


def _grid_cmd(video: str, out: Path) -> str:
    return "rea-video tiles . --start {t} --end {t_end} --every 1 --cols 1 --cell 960 --grid -o 'moments/look/zoom/grid_{t}.jpg'"


def find_task(b: dict, out: Path, info) -> dict:
    video, dur = b["source"]["path"], float(b["source"]["duration"])
    every = min(FIND_EVERY[1], max(FIND_EVERY[0], dur / FIND_TILES))
    n = min(FIND_TILES, max(12, int(dur / every)))
    times = overview_times(video, dur, n)
    area = min(FIND_AREA_MAX, TILE_AREA["find"] * FIND_TILES / max(1, len(times)) * 0.5) if len(times) < FIND_TILES else None
    area = max(area, TILE_AREA["find"]) if area else None
    from .survey import _cols

    tw = _tile_w(info, "find", area)
    per_row = _cols(tw, len(times))
    blocks = []
    for k in range(0, len(times), per_row):
        row = times[k:k + per_row]
        blocks.append((f"{fmt_time(row[0])} – {fmt_time(row[-1])}", row, [f"{t:.1f}" for t in row]))
    images = _blocks_sheets(video, info, blocks, "find", out, "find", area=area)
    g = (b.get("moments") or {}).get("genre", "")
    w = b.get("whole_video_vlm") or {}
    state = {"video": video, "zoom_cmd": _zoom_cmd(video, out), "duration": round(dur, 2), "genre": g or None, "lines": _lines_text((b.get("speech") or {}).get("lines")),
             "screen_text": _screen_text(b),
             "hints": [f"{h['t']:.1f} {'、'.join(h['why'])}" for h in (b.get("moments") or {}).get("hints") or []],
             "measured": _measured_lines((b.get("moments") or {}).get("measured")),
             **({"summary": w["summary"]} if w.get("summary") else {}),
             "overview": "Tiles are sampled according to visual change: densely where motion is high and sparsely where the image is still (near-identical frames are merged); timestamps are in the upper-left corner."}
    instr = FIND_INSTRUCTIONS.replace("<FOCUS>", FOCUS.get(g, FOCUS[""])).replace("<MAX>", str(MAX_MOMENTS))
    return {"id": "find", "images": images, "instructions": instr, "state": state,
            "questions": {"moments": {"type": "list", "kinds": KIND_CRITERIA}}, "answer_template": {"filled": True, "moments": []}}


def _pin_times(t0: float, t1: float, fps: float, n: int) -> list[float]:
    step = max(1.0 / max(fps, 1.0), (t1 - t0) / max(1, n - 1))
    return [round(float(t), 3) for t in np.arange(t0, t1 + 1e-6, step)][:n]


def pin_task(b: dict, out: Path, info, found: list[dict], rnd: int, spans: dict[str, tuple[float, float]] | None = None,
             dense: bool = False) -> dict:
    """One look at several stretches; spans overrides a stretch's range (a moved or a frame-by-frame look)."""
    video, dur = b["source"]["path"], float(b["source"]["duration"])
    fps = float(b["source"].get("fps") or 30)
    lines = (b.get("speech") or {}).get("lines")
    blocks, state = [], {}
    for m in found:
        t0, t1 = (spans or {}).get(m["id"], (m["t0"], m["t1"]))
        if not dense:  # the reader's range as given; a very short one widened, a very long one kept to its middle
            mid, half = (t0 + t1) / 2, max(PIN_SPAN[0], min(PIN_SPAN[1], t1 - t0)) / 2
            t0, t1 = max(0.0, mid - half), min(dur, mid + half)
        times = _pin_times(t0, t1, fps, FRAME_TILES if dense else PIN_TILES[0] if t1 - t0 <= PIN_LONG else PIN_TILES[1])
        blocks.append((f"{m['id']} {m['kind']}  {fmt_time(t0)} – {fmt_time(t1)}", times, [f"{j:02d} {t:.2f}" for j, t in enumerate(times)]))
        state[m["id"]] = {"kind": m["kind"], "what": m.get("what", ""), "times": times,
                          "lines": _lines_text(lines, t0 - 1.0, t1 + 1.0), "screen_text": _screen_text(b, t0 - 1.0, t1 + 1.0, cap=20)}
    images = _blocks_sheets(video, info, blocks, "pin", out, f"pin_r{rnd}")
    if dense:
        return {"id": f"pin_r{rnd}", "images": images, "instructions": FRAME_INSTRUCTIONS, "state": state,
                "questions": {"per": "stretch", "reveal": ROLE_CRITERIA["reveal"]},
                "answer_template": {"filled": True, **{m["id"]: {"reveal": ""} for m in found}}}
    return {"id": f"pin_r{rnd}", "images": images, "instructions": PIN_INSTRUCTIONS,
            "state": {"video": video, "zoom_cmd": _zoom_cmd(video, out), **state},
            "questions": {"per": "stretch", "roles": ROLE_CRITERIA, "kinds": KIND_CRITERIA},
            "answer_template": {"filled": True, **{m["id"]: {} for m in found}}}


def explain_task(b: dict, out: Path, info, items: list[dict]) -> dict:
    """Each moment from setup to just after the change, closer than the pin look, for the steps."""
    video, dur = b["source"]["path"], float(b["source"]["duration"])
    fps = float(b["source"].get("fps") or 30)
    lines = (b.get("speech") or {}).get("lines")
    blocks, state = [], {}
    for it in items:
        fr = it["frames"]
        t1 = min(dur, max(it["t"] + 0.8, fr.get("reaction", 0.0)))
        t0 = max(0.0, min(fr.values()) - 0.5, t1 - EXPLAIN_LONG)
        times = _pin_times(t0, t1, fps, EXPLAIN_TILES)
        blocks.append((f"{it['id']} {it['kind']}  {fmt_time(t0)} – {fmt_time(t1)}", times, [f"{j:02d} {t:.2f}" for j, t in enumerate(times)]))
        state[it["id"]] = {"kind": it["kind"], "what": it.get("what", ""), "how": it.get("how", ""),
                           "frames": {r: fr[r] for r in ROLES if r in fr}, "times": times,
                           "measured": _measured_lines((b.get("moments") or {}).get("measured"), t0, t1),
                           "lines": _lines_text(lines, t0 - 1.0, t1 + 1.0), "screen_text": _screen_text(b, t0 - 1.0, t1 + 1.0, cap=20)}
    images = _blocks_sheets(video, info, blocks, "explain", out, "explain")
    return {"id": "explain", "images": images, "instructions": EXPLAIN_INSTRUCTIONS,
            "state": {"video": video, "zoom_cmd": _zoom_cmd(video, out), "grid_cmd": _grid_cmd(video, out), **state},
            "questions": {"per": "moment", "fields": ["steps", "frames", "focus", "what", "seen", "before", "guess", "sure", "why"]},
            "answer_template": {"filled": True, **{it["id"]: {"steps": [], "frames": "", "focus": "", "what": "", "seen": "", "before": "", "guess": "", "sure": "", "why": ""}
                                                for it in items}}}


_STEP = re.compile(r"^\s*(\*)?\s*(\d+(?::\d+)?(?:\.\d+)?)\s*s?\s+(.+?)\s*(?:@\s*([01]?\.\d+|[01])\s*[,，]\s*([01]?\.\d+|[01]))?\s*$")


def _frac(v) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if 0.0 <= x <= 1.0 else None


def parse_steps(v, dur: float) -> list[dict]:
    """Parse steps such as ["*5.1 a walnut appears beneath the fingers @.36,.73", ...] or dicts into [{t, text, key?, at?}] in time order; at most one key step."""
    out = []
    for s in v if isinstance(v, list) else []:
        if isinstance(s, dict):
            t = _secs(str(s.get("t", "")))
            text, key = str(s.get("text") or "").strip(), bool(s.get("key"))
            at = s.get("at") if isinstance(s.get("at"), (list, tuple)) and len(s.get("at")) == 2 else None
            at = (_frac(at[0]), _frac(at[1])) if at else None
        else:
            raw = str(s)
            whole = bool(re.search(r"\s*@\s*(全|full)\s*$", raw, re.I))
            m = _STEP.match(re.sub(r"\s*@\s*(全|full)\s*$", "", raw, flags=re.I))
            if not m:
                continue
            t, text, key = _secs(m.group(2)), m.group(3).strip(), bool(m.group(1))
            at = (_frac(m.group(4)), _frac(m.group(5))) if m.group(4) else None
        if t is None or not text or not (0.0 <= t <= dur):
            continue
        st = {"t": round(float(t), 2), "text": text[:40]}
        if (s.get("whole") if isinstance(s, dict) else whole):
            st["whole"] = True
        if key:
            st["key"] = True
        if at and None not in at:
            st["at"] = [round(at[0], 3), round(at[1], 3)]
        out.append(st)
    out.sort(key=lambda x: x["t"])
    keys = [s for s in out if s.get("key")]
    for s in keys[1:]:
        s.pop("key")
    if len(out) > MAX_STEPS:
        rest = [s for s in out if not s.get("key")][:MAX_STEPS - len(keys[:1])]
        out = sorted(rest + keys[:1], key=lambda x: x["t"])
    return out


def _box(v) -> list[float] | None:
    xs = [_frac(x) for x in re.split(r"[\s,，]+", str(v).strip())] if v else []
    if len(xs) != 4 or None in xs or xs[2] - xs[0] < 0.05 or xs[3] - xs[1] < 0.05:
        return None
    return [round(x, 3) for x in xs]


def _window(v, dur: float) -> list[float] | None:
    """"4.83-5.37" -> [4.83, 5.37]: the change frame by frame, at most WINDOW_MAX s."""
    m = re.match(r"^\s*([\d:.]+)\s*[-–~]\s*([\d:.]+)\s*s?\s*$", str(v or ""))
    if not m:
        return None
    a, z = _secs(m.group(1)), _secs(m.group(2))
    if a is None or z is None or not (0.0 <= a < z <= dur) or z - a > WINDOW_MAX:
        return None
    return [round(a, 3), round(z, 3)]


def apply_explain(it: dict, a: dict, dur: float, m: dict | None = None) -> None:
    """The reader's steps onto a moment; a key step moves the change to it (a closer look than the pin rounds)."""
    steps = parse_steps((a or {}).get("steps"), dur)
    if not steps:
        return
    ex = {"steps": steps}
    if _box(a.get("focus")):
        ex["focus"] = _box(a.get("focus"))
    win = _window(a.get("frames"), dur)
    if win:
        ex["frames"] = win
    for k in ("seen", "before", "guess", "why"):
        if str(a.get(k) or "").strip():
            ex[k] = str(a[k]).strip()[:120]
    sure = str(a.get("sure") or "").strip().lower()
    if sure in SURE:
        ex["sure"] = sure
    if it.get("kind") in (None, "reveal", "goof") or any(ex.get(k) for k in ("guess", "before", "sure")):
        doubts = check_explain(ex, m)
        if doubts:
            ex["doubts"] = doubts
    if str(a.get("what") or "").strip():
        it["what"] = str(a["what"]).strip()[:200]
    it["explain"] = ex
    key = next((s for s in steps if s.get("key")), None)
    if key:
        fr = it["frames"]
        it["t"] = fr["reveal"] = key["t"]
        before = [s["t"] for s in steps if s["t"] < key["t"]]
        if fr.get("method", 0) >= key["t"]:
            fr.pop("method")
            if len(before) >= 2:
                fr["method"] = before[-1]
        if fr.get("setup", 0) >= fr.get("method", key["t"]):
            fr["setup"] = before[0] if before else round(max(0.0, key["t"] - 2.0), 3)
        if fr.get("reaction", 1e9) <= key["t"]:
            fr.pop("reaction")
        if it.get("method_span") and it["method_span"][0] >= key["t"]:
            it.pop("method_span")
    ts = [s["t"] for s in steps]
    it["span"] = [round(max(0.0, min(it["span"][0], min(ts) - 1.0)), 2), round(min(dur, max(it["span"][1], max(ts) + 1.5)), 2)]


# ------------------------------------------------------------------ the loop ---------------------------------------

def _paths(out: Path, tid: str) -> tuple[Path, Path]:
    d = out / "moments" / "look"
    return d / f"{tid}.task.json", d / f"{tid}.answer.json"


def _answer(out: Path, tid: str) -> dict | None:
    _, ap = _paths(out, tid)
    if not ap.is_file():
        return None
    try:
        a = read_json(ap)
    except (ValueError, OSError):
        return None
    return a if isinstance(a, dict) and a.get("filled") else None


def _put(out: Path, task: dict) -> None:
    tp, ap = _paths(out, task["id"])
    st = task.get("state") or {}
    write_json(tp, {**task, "state": {**st, "video": Path(st["video"]).name}} if st.get("video") else task)  # no local path on disk
    if not ap.is_file():
        write_json(ap, {**task["answer_template"], "filled": False})


VIDEO_NOTE = ("The video with audio is also attached, in this order: {list}. Use the video as the source of truth for changes (watch continuous action and listen to audio). "
              "Use image tiles to locate timestamps and report tile indices; video timestamps start at the segment beginning, so convert them to full-clip timestamps by adding the segment start time.")
CLIP_PAD = 0.5


def _wants_video(client) -> bool:
    """Gemini takes video; an OpenAI-compatible VLM does unless REA_VLM_MEDIA=frames."""
    if getattr(client, "video_ok", False):
        return True
    cfg = getattr(client, "cfg", None)
    return bool(cfg) and getattr(cfg, "media", "both") != "frames"


def _task_clips(task: dict, clip_dir: Path) -> list[tuple[Path, str]]:
    """Clips with sound for a task: the whole video (low res) for the overview, each stretch for a closer look."""
    from .media import cut_clip, video_info

    st = task.get("state") or {}
    video = st.get("video")
    if video and not Path(video).is_file():  # task files name the video only: the package knows where it is
        pkg = next((d for d in Path(clip_dir).resolve().parents if (d / "breakdown.json").is_file()), None)
        video = read_json(pkg / "breakdown.json")["source"]["path"] if pkg else None
    if not video or not Path(video).is_file():
        return []
    clip_dir.mkdir(parents=True, exist_ok=True)
    if task["id"] == "find":
        p = clip_dir / "whole_480p.mp4"
        if not p.is_file():
            cut_clip(video, 0.0, video_info(video).duration, p, width=480, audio=True, crf=30)
        return [(p, "full clip, starts at 0s")]
    out = []
    for mid, s in st.items():
        if isinstance(s, dict) and s.get("times"):
            a, z = max(0.0, s["times"][0] - CLIP_PAD), s["times"][-1] + CLIP_PAD
            p = clip_dir / f"{task['id']}_{mid}_{a:.2f}-{z:.2f}.mp4"
            if not p.is_file():
                cut_clip(video, a, z - a, p, width=640, audio=True, crf=24)
            out.append((p, f"{mid}, starts at {a:.2f}s"))
    return out


def vlm_asker(client, lang_note: str = ""):
    def ask(task: dict, images: list[Path]) -> dict:
        q = {k: task[k] for k in ("state", "questions")}
        prompt = (f"{task['instructions']}\n\n{lang_note}\nRequest:\n{json.dumps(q, ensure_ascii=False)}\n\n"
                  f"Output JSON only, in this form: {json.dumps(task['answer_template'], ensure_ascii=False)}.")
        media = [(p, "image/jpeg") for p in images]
        clips = []
        if _wants_video(client) and images:
            try:
                clips = _task_clips(task, Path(images[0]).parent / "clips")
            except Exception as exc:  # noqa: BLE001  the images alone still answer
                LOG.warning("special moments: no clip for %s (%s)", task["id"], str(exc)[:80])
        if clips:
            note = VIDEO_NOTE.format(list="; ".join(f"Video {k} = {lbl}" for k, (_, lbl) in enumerate(clips, start=1)))
            try:
                got = client.ask_json(prompt + "\n\n" + note, [(p, "video/mp4") for p, _ in clips] + media, max_tokens=3000)
                if isinstance(got, dict) and got:
                    return got
            except Exception as exc:  # noqa: BLE001  a reader that refuses video: ask again with the images
                LOG.warning("special moments: the reader refused the clips (%s); images only", str(exc)[:80])
        got = client.ask_json(prompt, media, max_tokens=3000)
        return got if isinstance(got, dict) else {}
    return ask


def run(b: dict, out: Path, asker=None) -> dict:
    """Advance the look as far as the answers allow. With `asker` (a VLM) each task is answered at once; without it
    the waiting answer files are returned for an agent to fill, then this runs again.
    -> {"status": "done" | "waiting", ...}; when done, b["moments"]["items"] holds the moments."""
    from .media import video_info
    import shutil

    out = Path(out)
    video = b["source"]["path"]
    info = video_info(video)
    dur = float(b["source"]["duration"])
    mo = b.setdefault("moments", {})
    meta_p = out / "moments" / "look" / "look.json"
    meta = read_json(meta_p) if meta_p.is_file() else {}
    src = {"sha256_head": b["source"].get("sha256_head"), "version": VERSION}
    if meta.get("source") != src:
        for p in (out / "moments" / "look").glob("*") if (out / "moments" / "look").is_dir() else []:
            shutil.rmtree(p) if p.is_dir() else p.unlink()
        mo.pop("items", None)
        mo["status"] = "pending"
        meta = {"source": src, "rounds": []}

    def step(task: dict) -> dict | None:
        if not _paths(out, task["id"])[0].is_file():
            _put(out, task)
        got = _answer(out, task["id"])
        if got is None and asker is not None:
            got = {"filled": True, "by": "vlm", **(asker(task, [out / im for im in task["images"]]) or {})}
            write_json(_paths(out, task["id"])[1], got)
        return got

    def waiting(task: dict) -> dict:
        mo.pop("items", None)
        mo["status"] = "pending"
        tp, ap = _paths(out, task["id"])
        return {"status": "waiting", "stage": task["id"], "tasks": [str(tp)], "waiting": [str(ap)],
                "images": [str(out / im) for im in task["images"]]}

    # ---- find
    tp, _ = _paths(out, "find")
    task = read_json(tp) if tp.is_file() else find_task(b, out, info)
    ans = step(task)
    if ans is None:
        write_json(meta_p, meta)
        return waiting(task)
    found = parse_found(ans, dur)
    for k, m in enumerate(found, start=1):
        m["id"] = f"M{k}"
    by = ans.get("by") or "agent"
    if not found:
        mo.update(items=[], looked_by=by, status="done")
        write_json(meta_p, meta)
        return {"status": "done", "moments": 0}

    # ---- pin: a round for every stretch, then one closer look where the change fell between tiles or outside
    state: dict[str, dict] = {m["id"]: {"m": m} for m in found}
    spans: dict[str, tuple[float, float]] = {}
    todo = [m for m in found]
    rnd = 0
    dense = False
    while todo and rnd < 3:
        rnd += 1
        tid = f"pin_r{rnd}"
        tp, _ = _paths(out, tid)
        task = read_json(tp) if tp.is_file() else pin_task(b, out, info, todo, rnd, spans, dense=dense)
        ans = step(task)
        if ans is None:
            write_json(meta_p, meta)
            return waiting(task)
        nxt, nspans, ndense = [], {}, False
        for m in todo:
            st = task["state"].get(m["id"]) or {}
            times = st.get("times") or []
            a = ans.get(m["id"]) if isinstance(ans.get(m["id"]), dict) else {}
            s = state[m["id"]]
            if not dense:
                keep, p = _yes(a.get("keep"))
                s.update(keep=keep, p=p)
                if not keep:
                    continue
                kind = str(a.get("kind") or "").split()[0] if str(a.get("kind") or "").strip() else ""
                if kind in KIND_CRITERIA:
                    s["kind"] = m["kind"] = kind
                for k in ("what", "how"):
                    if a.get(k):
                        s[k] = str(a[k]).strip()[:200]
                if s.get("what"):
                    m["what"] = s["what"]  # the next look shows the reader's latest words
                for r in ROLES:
                    v = _tile(a.get(r), len(times))
                    if isinstance(v, tuple):
                        s.setdefault("frames", {})[r] = round((times[v[0]] + times[v[1]]) / 2, 3) if r != "reveal" else times[v[1]]
                        if r == "method" and v[1] > v[0]:
                            s["method_span"] = [times[v[0]], times[v[1]]]
                    if r == "reveal":
                        if v in ("before", "after") and not s.get("moved"):  # outside the stretch: move it once
                            s["moved"] = True
                            w = times[-1] - times[0] if times else 6.0
                            c = (times[0] - w / 2) if v == "before" else (times[-1] + w / 2)
                            nspans[m["id"]] = (max(0.0, c - w / 2), min(dur, c + w / 2))
                            nxt.append(m)
                        elif isinstance(v, tuple) and v[1] > v[0] and v[1] - v[0] <= 2:
                            s["between"] = (times[v[0]], times[v[1]])
            else:
                v = _tile(a.get("reveal"), len(times))
                if isinstance(v, tuple):
                    s.setdefault("frames", {})["reveal"] = times[v[1]] if v[1] > v[0] else times[v[0]]
                elif v in ("before", "after") and times:  # every frame between two tiles: the change is at one end
                    s.setdefault("frames", {})["reveal"] = times[0] if v == "before" else times[-1]
                for k in ("what", "how"):  # a closer look may correct the last one
                    if a.get(k):
                        s[k] = str(a[k]).strip()[:200]
                s.pop("between", None)
        if not nxt and not dense:
            fine = [state[i]["m"] for i in state if state[i].get("between")]
            if fine:
                nxt, ndense = fine, True
                nspans = {m["id"]: state[m["id"]]["between"] for m in fine}
        todo, spans, dense = nxt, nspans, ndense

    items = []
    for s in state.values():
        if not s.get("keep", False) or "reveal" not in (s.get("frames") or {}):
            continue
        m, fr = s["m"], s["frames"]
        rv = fr["reveal"]
        if fr.get("method", 0) > rv:  # a range read the wrong way round: the move comes before the change
            fr.pop("method")
            s.pop("method_span", None)
        if fr.get("setup", 0) > rv:
            fr.pop("setup")
        fr.setdefault("setup", round(max(m["t0"], rv - 2.0), 3))
        fr.setdefault("method", round(max(fr["setup"], rv - 0.5), 3))
        items.append({"kind": s.get("kind") or m["kind"], "t": rv, "frames": {r: fr[r] for r in ROLES if r in fr},
                      **({"method_span": s["method_span"]} if s.get("method_span") else {}),
                      "span": [round(max(0.0, min(m["t0"], min(fr.values()) - 1.0)), 2), round(min(dur, max(m["t1"], max(fr.values()) + 1.5)), 2)],
                      "what": s.get("what") or m.get("what", ""), "how": s.get("how", ""), "p": s.get("p", m.get("p")), "by": by})
    items.sort(key=lambda x: x["t"])
    for k, it in enumerate(items, start=1):
        it["id"] = f"M{k}"

    # ---- explain: the steps, for the diagram and the reveal clip
    if items:
        tp, _ = _paths(out, "explain")
        task = read_json(tp) if tp.is_file() else explain_task(b, out, info, items)
        ans = step(task)
        if ans is None:
            write_json(meta_p, meta)
            return waiting(task)
        for it in items:
            a = ans.get(it["id"])
            if isinstance(a, dict):
                apply_explain(it, a, dur, mo.get("measured"))
    mo.update(items=items, looked_by=by, status="done")
    write_json(meta_p, meta)
    return {"status": "done", "moments": len(items)}


# ------------------------------------------------------------------ export -----------------------------------------

def export(b: dict, out: Path) -> None:
    """Per moment: a clip with sound, the key frames full size and one picture (moments/M1.jpg): the numbered step
    diagram when the moment was explained, else a strip of the key frames; plus the reveal clip (moments/M1_reveal.mp4)."""
    import hashlib

    from .i18n import lang
    from .media import cut_clip, extract_frame
    from . import reveal

    items = (b.get("moments") or {}).get("items") or []
    if not items:
        return
    out = Path(out)
    video = b["source"]["path"]
    if not Path(video).is_file():
        return
    d = out / "moments"
    d.mkdir(parents=True, exist_ok=True)
    rot = b["source"].get("rotation") in (90, 270)
    sw0, sh0 = int(b["source"].get("width") or 0), int(b["source"].get("height") or 0)
    sw, sh = (sh0, sw0) if rot else (sw0, sh0)
    w = min(1080, sw or 1080)
    sig_p = d / ".export.json"
    sigs = read_json(sig_p) if sig_p.is_file() else {}
    for it in items:
        files = {}
        for r, t in it["frames"].items():
            p = d / f"{it['id']}_{r}_{t:.2f}s.jpg"
            if not p.is_file():
                extract_frame(video, t, p, width=w)
            files[r] = p.name
        a, z = it["span"]
        clip = d / f"{it['id']}_{a:.1f}-{z:.1f}s.mp4"
        if not clip.is_file():
            try:
                cut_clip(video, a, min(30.0, z - a), clip, width=720, audio=bool(b["source"].get("has_audio")), crf=23)
            except Exception:  # noqa: BLE001  the frames still stand without the clip
                clip = None
        strip = d / f"{it['id']}.jpg"
        ex = it.get("explain") or {}
        rv = None
        sl = None
        strip.unlink(missing_ok=True)
        if ex.get("steps"):
            box = reveal.zoom_box(ex.get("focus"), [tuple(s["at"]) for s in ex["steps"] if s.get("at") and not s.get("whole")], sw, sh) if sw and sh else None
            steps = [dict(s) for s in ex["steps"]]
            if box:  # a ring outside the zoom would be drawn off the picture: drop it on the copy only
                bx = (box[0] / sw, box[1] / sh, (box[0] + box[2]) / sw, (box[1] + box[3]) / sh)
                for s in steps:
                    if s.get("at") and not s.get("whole") and not (bx[0] <= s["at"][0] <= bx[2] and bx[1] <= s["at"][1] <= bx[3]):
                        s.pop("at")
            notes = [(k, T(lbl, en) + (shown_guess(ex) if k == "guess" else ex[k])) for k, lbl, en in (("seen", "看得到的：", "Seen: "), ("guess", "看不到的：", "Not on screen: "),
                                                                 ("why", "为什么没发现：", "Why it's missed: ")) if ex.get(k)]
            title = f"{it['id']} · {KIND.get(it['kind'], it['kind'])}" + (f" · {it['what'][:60]}" if it.get("what") else "")
            sub = T("{a}–{b}, {z}red ring = where to look", "{a}–{b}, {z}red ring = where to look", a=fmt_time(steps[0]["t"])[:-2],
                    b=fmt_time(steps[-1]["t"])[:-2], z=T("zoomed; ", "zoomed; ") if box else "")
            kt = next((s["t"] for s in steps if s.get("key")), None)
            fps = float(b["source"].get("fps") or 30)
            win = ex.get("frames") or ([max(0.0, kt - reveal.SEQ_DEFAULT[0]), kt + reveal.SEQ_DEFAULT[1]] if kt is not None else None)
            seq = reveal.seq_times(win[0], win[1], fps, kt) if win else []
            step_ms = round((seq[1] - seq[0]) * 1000) if len(seq) > 1 else 0
            seq_title = T("Frame by frame {a:.2f}–{z:.2f}s (about {ms} ms apart{k}; grey tiles: before and after)", "Frame by frame {a:.2f}–{z:.2f}s (about {ms} ms apart{k}; grey tiles: before and after)",
                          a=win[0], z=win[1], ms=step_ms, k=T(", key frame in red", ", key frame in red") if kt is not None else "") if seq else ""
            reveal.diagram(video, steps, box, title, sub, notes, strip, seq=seq, seq_title=seq_title, key=kt,
                           seq_labels=(T("before ", "before "), T("after ", "after ")))
            kt = kt if kt is not None else it["t"]
            sig = hashlib.sha1(json.dumps([lang(), sw, sh, box, steps, shown_guess(ex), win], ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]
            fresh = sigs.get(it["id"]) == sig
            rp = d / (f"{it['id']}_reveal_{kt:.2f}s" + (f"_{win[0]:.2f}-{win[1]:.2f}" if ex.get("frames") else "") + ".mp4")
            if not fresh:
                rp.unlink(missing_ok=True)
            try:
                rv = rp if rp.is_file() else reveal.reveal_clip(
                    video, bool(b["source"].get("has_audio")), (sw, sh), float(b["source"]["duration"]), tuple(it["span"]), steps,
                    box, shown_guess(ex), rp, {"speed": T("Speed", "Speed"), "slow": T("Slow 1/{n}", "Slow 1/{n}"),
                                                   "hold": T("Hold {t:.2f}s", "Hold {t:.2f}s"), "react": T("Reaction", "Reaction")},
                    window=tuple(ex["frames"]) if ex.get("frames") else None)
            except Exception:  # noqa: BLE001  the diagram and the plain clip still stand
                rv = None
            if sw and sh:
                win_s = ex.get("frames") or ([max(0.0, kt - reveal.SEQ_DEFAULT[0]), kt + reveal.SEQ_DEFAULT[1]] if kt is not None else None)
                if win_s:
                    sp = d / f"{it['id']}_slow_{win_s[0]:.2f}-{win_s[1]:.2f}.mp4"
                    if not fresh:
                        sp.unlink(missing_ok=True)
                    key_step = next((s for s in steps if s.get("key")), None)
                    try:
                        sl = sp if sp.is_file() else reveal.slow_clip(
                            video, (sw, sh), float(b["source"]["duration"]), fps, tuple(win_s), kt, box,
                            tuple(key_step["at"]) if key_step and key_step.get("at") else None, sp,
                            {"slow": T("Frame by frame {i}/{n}", "Frame by frame {i}/{n}"), "pre": T("Slow · before", "Slow · before"),
                             "post": T("Slow · after", "Slow · after"),
                             "key": key_step["text"] if key_step else ""})
                    except Exception:  # noqa: BLE001
                        sl = None
            sigs[it["id"]] = sig
        if not strip.is_file():
            _strip([(d / files[r], ROLE[r], it["frames"][r]) for r in ROLES if r in files], strip)
        it["files"] = {"frames": files, "strip": f"moments/{strip.name}", **({"clip": f"moments/{clip.name}"} if clip else {}),
                       **({"reveal": f"moments/{rv.name}"} if rv else {}), **({"slow": f"moments/{sl.name}"} if sl else {})}
        keep = set(files.values()) | {Path(x).name for x in (clip, rv, sl) if x}
        for p in d.glob(f"{it['id']}_*"):  # files of an earlier answer (other times) go
            if p.name not in keep:
                p.unlink()
    write_json(sig_p, sigs)


def _strip(cells: list[tuple[Path, str, float]], out: Path, h: int = 360) -> None:
    from PIL import Image, ImageDraw

    from .visual import _font

    ims = []
    font = _font(20)
    for p, label, t in cells:
        try:
            im = Image.open(p).convert("RGB")
        except OSError:
            continue
        im = im.resize((max(1, int(im.width * h / im.height)), h))
        dr = ImageDraw.Draw(im)
        text = f"{label} {t:.1f}s"
        dr.rectangle([0, 0, int(dr.textlength(text, font=font)) + 10, 28], fill=(0, 0, 0))
        dr.text((5, 3), text, fill=(255, 255, 255), font=font)
        ims.append(im)
    if not ims:
        return
    sheet = Image.new("RGB", (sum(i.width for i in ims) + 6 * (len(ims) - 1), h), (255, 255, 255))
    x = 0
    for im in ims:
        sheet.paste(im, (x, 0))
        x += im.width + 6
    sheet.save(out, quality=88)


# ------------------------------------------------------------------ text -------------------------------------------

def report_md(b: dict) -> list[str]:
    """The report's own block: every moment with its strip, what happens, how, and the clip."""
    mo = b.get("moments") or {}
    items = mo.get("items") or []
    if not items:
        return []
    L = ["", T("## Special moments", "## Special moments"), ""]
    for it in items:
        L += [T("### {id} · {k} · {t}", "### {id} · {k} · {t}", id=it["id"], k=KIND.get(it["kind"], it["kind"]), t=fmt_time(it["t"])[:-2]), ""]
        f = it.get("files") or {}
        if f.get("strip"):
            L += [f"![{it['id']}]({f['strip']})", ""]
        ex = it.get("explain") or {}
        if f.get("slow"):
            L.append(T("- **The change, slowed**: [{c}]({c}) (a second before and after at 1/3 speed, the change itself held 0.2 s a frame, all timed; the key frame ringed and held)",
                       "- **The change, slowed**: [{c}]({c}) (a second before and after at 1/3 speed, the change itself held 0.2 s a frame, all timed; the key frame ringed and held)", c=f["slow"]))
        if f.get("reveal"):
            L += [T("- **Reveal clip**: [{c}]({c}) (at speed → the change slowed and zoomed → held → reaction)", "- **Reveal clip**: [{c}]({c}) (at speed → the change slowed and zoomed → held → reaction)",
                    c=f["reveal"]), ""]
        if it.get("what"):
            L.append(T("- **What happens**: {x}", "- **What happens**: {x}", x=it["what"]))
        for j, st in enumerate(ex.get("steps") or [], start=1):
            L.append(f"  {j}. {st['t']:g}s {'**' + st['text'] + '**' if st.get('key') else st['text']}")
        for k, zh, en in (("seen", "看得到的", "Seen"), ("before", "变化前一帧", "The frame before"), ("guess", "看不到的", "Not on screen"),
                          ("why", "为什么没发现", "Why it's missed")):
            if ex.get(k):
                L.append(f"- **{T(zh, en)}**{T('：', ': ')}{shown_guess(ex) if k == 'guess' else ex[k]}")
        if ex.get("doubts"):
            L.append(T("- **⚠ Method to confirm**: ", "- **⚠ Method to confirm**: ") + T("；", "; ").join(ex["doubts"]))
        if it.get("how") and not ex.get("guess"):
            L.append(T("- **How / detail**: {x}", "- **How / detail**: {x}", x=it["how"]))
        L.append(T("- **Key frames**: ", "- **Key frames**: ") + T("，", ", ").join(f"{ROLE[r]} {it['frames'][r]:.1f}s" for r in ROLES if r in it["frames"])
                 + (T(" (method window {a:.1f}–{z:.1f}s)", " (method window {a:.1f}–{z:.1f}s)", a=it["method_span"][0], z=it["method_span"][1]) if it.get("method_span") else ""))
        if f.get("clip"):
            L.append(T("- **Clip**: [{c}]({c}) ({a:.1f}–{z:.1f}s, with sound)", "- **Clip**: [{c}]({c}) ({a:.1f}–{z:.1f}s, with sound)",
                       c=f["clip"], a=it["span"][0], z=it["span"][1]))
        L.append("")
    L.append(T("_Special moments found by {by} looking at the frames; methods and goofs are guesses._", "_Special moments found by {by} looking at the frames; methods and goofs are guesses._",
               by=_by(mo.get("looked_by"))))
    return L


def _by(by: str | None) -> str:
    return {"vlm": "VLM", "agent": "agent"}.get(by or "", by or "agent")


def videomd(b: dict) -> list[str]:
    """For the model pack: the moments, one line each, or how to find them."""
    mo = b.get("moments") or {}
    items = mo.get("items") or []
    if items:
        L = ["## " + T("Special moments", "Special moments"), ""]
        for it in items:
            fr = " ".join(f"{r} {it['frames'][r]:.2f}" for r in ROLES if r in it["frames"])
            fs = it.get("files") or {}
            L.append(f"- {it['id']} {it['kind']} {it['t']:.2f}s | {fr} | {it.get('what', '')}"
                     + (f" | how~ {it['how']}" if it.get("how") else "") + (f" | {fs['clip']}" if fs.get("clip") else "")
                     + (f" | {fs['reveal']}" if fs.get("reveal") else ""))
            ex = it.get("explain") or {}
            if ex.get("steps"):
                L.append("  - steps: " + (f"frames {ex['frames'][0]:.2f}-{ex['frames'][1]:.2f} | " if ex.get("frames") else "") + "; ".join(("*" if s.get("key") else "") + f"{s['t']:.1f} {s['text']}" for s in ex["steps"])
                         + "".join(f" | {k}~ {ex[k]}" if k == "guess" else f" | {k}: {ex[k]}" for k in ("seen", "before", "guess", "why") if ex.get(k))
                         + (" | to_confirm: " + "; ".join(ex["doubts"]) if ex.get("doubts") else ""))
        return L
    if mo.get("status") == "done":
        return ["## " + T("Special moments", "Special moments"), "", T("- Looked: no special moments found", "- Looked: no special moments found")] if mo.get("genre") == "magic" else []
    if mo.get("genre") != "magic":
        return []
    L = ["## " + T("Special moments", "Special moments"), "",
         T("- Not looked for yet: run `rea-video moments <this dir>` and answer from the images (decompose does it itself with a VLM)",
           "- Not looked for yet: run `rea-video moments <this dir>` and answer from the images (decompose does it itself with a VLM)"),
         T("- This is a magic video: find each trick's reveal", "- This is a magic video: find each trick's reveal")]
    hs = mo.get("hints") or []
    if hs:
        L.append(T("- Tool hints (for reference, about one in ten is real): ", "- Tool hints (for reference, about one in ten is real): ")
                 + "; ".join(f"{h['t']:.1f}s {'/'.join(h['why'])}" for h in hs[:10]))
    return L


def summary_line(b: dict) -> str | None:
    items = (b.get("moments") or {}).get("items") or []
    if not items:
        return None
    return T("Special moments", "Special moments") + ": " + "; ".join(
        f"{it['id']} {fmt_time(it['t'])[:-2]} {KIND.get(it['kind'], it['kind'])}" + (f" {it['what'][:60]}" if it.get("what") else "") for it in items)
