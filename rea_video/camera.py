"""The camera's path through each shot, read by a model that watches the clip.

A one-word move ("push in") cannot carry a take that pushes in, orbits behind
the subject and rises: a remake made from it loses the move. This pass asks a
reader that really opens the video (``REA_VLM_VIDEO_READER``) for the path as
timed segments. The clip is slowed down first: such readers look at about one
frame a second, which misses a fast swing.
"""

from __future__ import annotations

import contextvars
import hashlib
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .util import LOG

SLOW = 2.0
MIN_SECONDS = 1.0
MAX_SECONDS = 60.0

PROMPT = """This video is a single shot from the original slowed down by {slow:g}x ({seconds:.1f} seconds total). Analyze only camera movement, not the content.
Describe the camera movement for the entire clip in chronological segments:
- For each segment, give its start and end times (use the slowed video's timestamps), movement (combine types if needed, e.g. "push in + orbit" or "pull out + rise"; options include static, push, pull, pan left/right, tilt up/down, truck left/right, rise, descend, orbit (specify clockwise/counterclockwise and approximate degrees), follow, roll, zoom, handheld shake, whip pan), direction and extent (e.g. "push in to an extreme close-up of the face", "orbit about 180 degrees behind the subject"), speed (slow/medium/fast/accelerating/decelerating), and the shot size and camera angle at the start and end.
- If only the subject moves and the camera does not, write "static"; if the image is completely still, write "freeze".
- Split at cuts or transitions and identify them; otherwise mark it as one continuous take.
- Finally, describe the full camera path in one English sentence for a video-generation model (convert timestamps back to original speed by dividing by {slow:g}).
Output JSON only: {{"one_take": true/false, "segments": [{{"start": 0, "end": 0, "move": "…", "detail": "…", "speed": "…", "from": "shot size/angle", "to": "shot size/angle"}}], "path_en": "…"}}"""


def _slowed(video: Path, start: float, end: float, out: Path) -> Path:
    if not out.is_file():
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.3f}", "-t", f"{end - start:.3f}", "-i", str(video),
                        "-an", "-vf", f"setpts={SLOW}*PTS,scale=-2:480", "-r", "30", "-c:v", "libx264", "-crf", "26",
                        "-preset", "fast", str(out)], check=True)
    return out


def _clean(raw: dict, start: float) -> dict | None:
    segments = []
    for item in raw.get("segments") or []:
        if not isinstance(item, dict):
            continue
        try:
            a, b = float(item.get("start")) / SLOW, float(item.get("end")) / SLOW
        except (TypeError, ValueError):
            continue
        segments.append({"start": round(start + a, 2), "end": round(start + b, 2),
                         **{k: str(item.get(k) or "").strip() for k in ("move", "detail", "speed", "from", "to")}})
    if not segments:
        return None
    return {"segments": segments, "one_take": bool(raw.get("one_take", True)),
            "path_en": str(raw.get("path_en") or "").strip(), "by": raw.get("_model", "")}


def _output_language_note() -> str:
    from .i18n import lang

    language = "English" if lang() == "en" else "Chinese"
    return f"\n\nWrite move, detail, speed, from, to, and why in {language}; path_en must always be in English."


def read_paths(reader, video: Path, shots: list[dict], out: Path, workers: int = 3) -> dict:
    """Sets ``shot["camera_path"]`` on every shot long enough to move; returns counts for the analysis block."""

    asked = [s for s in shots if MIN_SECONDS <= float(s["end"]) - float(s["start"]) <= MAX_SECONDS]
    errors: list[str] = []

    def one(shot: dict) -> None:
        start, end = float(shot["start"]), float(shot["end"])
        tag = hashlib.sha1(f"{video.resolve()}:{start:.3f}:{end:.3f}".encode()).hexdigest()[:10]
        clip = _slowed(video, start, end, out / "camera" / f"{shot.get('id', tag)}_{tag}.mp4")
        try:
            raw = reader.ask_json(PROMPT.format(slow=SLOW, seconds=(end - start) * SLOW) + _output_language_note(),
                                  [(clip, "video/mp4")])
        except Exception as exc:  # noqa: BLE001  the breakdown goes on without the path
            errors.append(f"{shot.get('id')}: {str(exc)[:160]}")
            return
        path = _clean(raw if isinstance(raw, dict) else {}, start)
        if path:
            shot["camera_path"] = path

    LOG.info("camera paths: %d shots, by %s", len(asked), reader.describe())
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        for fut in [pool.submit(contextvars.copy_context().run, one, s) for s in asked]:
            fut.result()
    return {"asked": len(asked), "ok": sum(1 for s in asked if s.get("camera_path")), "by": reader.describe(), "errors": errors}


CUT_PROMPT = """This video is a segment from the original slowed down by {slow:g}x ({seconds:.1f} seconds total). A visual inspection flagged these timestamps (in the slowed video's timebase) as possible cuts: {points}.
For each, decide whether it is a genuine cut/transition (the image switches to another camera angle or scene without a continuous transition) or rapid camera movement within the same shot (push/pull, orbit, whip pan, rise/descend) with continuous imagery. Fast camera movement can make consecutive frames look very different, but if the motion is continuous it is not a cut.
Output JSON only: {{"points": [{{"t": timestamp, "cut": true/false, "why": "brief explanation"}}]}}"""
CUT_PAD = 1.5
CUT_SPAN = 8.0


def check_cuts(reader, video: Path, cuts: list[dict], duration: float, out: Path, workers: int = 3) -> tuple[list[dict], dict]:
    """Survey cuts that only a look at stills found, checked by a reader that watches the clip around them.

    A fast camera move (an orbit, a whip, a push through clouds) changes the picture as much as a cut does
    from one still to the next; a cut the pixels' own detector found ("tool") is kept as it is."""

    doubtful = [c for c in cuts if c.get("by") != "tool" and c.get("kind", "cut") == "cut"]
    if not doubtful:
        return cuts, {"asked": 0, "dropped": []}
    groups: list[list[dict]] = []
    for cut in sorted(doubtful, key=lambda c: c["t"]):
        if groups and cut["t"] + CUT_PAD - (groups[-1][0]["t"] - CUT_PAD) <= CUT_SPAN:
            groups[-1].append(cut)
        else:
            groups.append([cut])
    dropped: list[float] = []
    errors: list[str] = []

    def one(group: list[dict]) -> None:
        a, b = max(0.0, group[0]["t"] - CUT_PAD), min(duration, group[-1]["t"] + CUT_PAD)
        tag = hashlib.sha1(f"{video.resolve()}:cuts:{a:.3f}:{b:.3f}".encode()).hexdigest()[:10]
        clip = _slowed(video, a, b, out / "camera" / f"cuts_{tag}.mp4")
        points = "、".join(f"{(c['t'] - a) * SLOW:.1f}" for c in group)
        try:
            raw = reader.ask_json(CUT_PROMPT.format(slow=SLOW, seconds=(b - a) * SLOW, points=points) + _output_language_note(),
                                  [(clip, "video/mp4")])
        except Exception as exc:  # noqa: BLE001  unchecked cuts stand
            errors.append(str(exc)[:160])
            return
        for item in (raw or {}).get("points") or []:
            try:
                t = a + float(item.get("t")) / SLOW
            except (TypeError, ValueError, AttributeError):
                continue
            if item.get("cut") is False:
                near = min(group, key=lambda c: abs(c["t"] - t))
                if abs(near["t"] - t) <= 0.4:
                    dropped.append(near["t"])

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        for fut in [pool.submit(contextvars.copy_context().run, one, g) for g in groups]:
            fut.result()
    kept = [c for c in cuts if c["t"] not in dropped]
    if dropped:
        LOG.info("camera: %d survey cuts were one moving shot, dropped (%s)", len(dropped), ", ".join(f"{t:.2f}" for t in sorted(dropped)))
    return kept, {"asked": len(doubtful), "dropped": sorted(dropped), "errors": errors}
