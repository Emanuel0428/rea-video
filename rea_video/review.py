"""Agent-as-VLM: a multimodal agent looks at the shot images and answers the same questions
the VLM would. `build_tasks` writes what to look at; `apply_answers` folds the answers back
into the breakdown so the summary, reports and replication plan reflect what the agent saw.
"""
from __future__ import annotations

import re
import shlex
import time
from pathlib import Path

from .i18n import T
from .classify import LABEL_ZH, LABELS, top
from . import aspects, narrative, performance
from .narrative import ROLE_GUIDE
from .vlm import SHOT_PROMPT, shot_hints

PERF_TEMPLATE = {"who": "", "emotion": "", "intensity": "", "face": "", "body": "", "arc": [], "voice": "", "key": False, "move": "", "movers": 0, "full_body": None, "backdrop": "", "en": ""}
SHOOT_LIKE = ("live_action", "stop_motion")  # shots where "how was it shot / lit" applies
AGENT_WEIGHT = 0.85  # agent answers are softened toward uniform before fusion
IMAGE_SOURCES = ("ai_image", "photo", "graphic", "screenshot", "unknown")
EDIT_KINDS = ("face_swap", "lip_sync", "restyle", "outfit_swap", "bg_replace", "object_edit", "beautify")
ASSET_KINDS = ("real_footage", "photo", "screenshot", "screen_recording", "product_photo", "logo", "ai_image")

# category definitions, taken from the VLM prompt so both paths ask the same question
LABEL_GUIDE = re.search(r"Underlying image categories.*?\n\n", SHOT_PROMPT, re.S).group(0).strip()
CONFUSIONS = re.search(r"Distinguish:.*?\n\n", SHOT_PROMPT, re.S).group(0).strip()
ASPECT_GUIDE = aspects.review_guide()

PERF_GUIDE = performance.GUIDE
INSTRUCTIONS = f"""You are the VLM reviewer for this run. Inspect each shot and determine how the underlying image was produced. Write your answers to review_answers.json, then run
  rea-video apply-review <output-dir> --by <reviewer-name>
to merge your judgments into the results (this rewrites breakdown.json, report.md, and report.html).

How to review:
1. Start with storyboard.jpg for an overall impression. For each shot, inspect the sheet in images (key frames for that shot, including action starts/ends, turns, and elements entering/leaving; one sheet is enough, so do not open separate first/last frames).
   For a closer look, run the top-level zoom_cmd, replacing {{start}}, {{end}}, and {{id}} with that shot's values.
2. Always inspect shots with priority=high (low confidence, close runner-up, or live-action/AI authenticity needing confirmation after transcoding); try to answer for the other shots too.
3. common_evidence contains tool evidence that applies to the whole video (frame rate, transcoding); it is not repeated in each shot's tool.evidence. Make an independent judgment based only on visual evidence (the VLM's prior answer is omitted here and will be included separately during fusion). The tool field contains deterministic evidence and may be wrong, but frame-rate evidence (duplicate frames during 24→30 conversion) and AIGC markers are reliable; do not casually override them when they conflict with the visual impression (see "Platform-transcoded video" in SKILL.md).
4. If uncertain, spread the probabilities, e.g. ai_video 0.55 / live_action 0.45, and state what evidence is missing.
5. Leave uninspected shots blank (keep label_probs as {{}}); apply-review will skip them.

{LABEL_GUIDE}

{CONFUSIONS}

For each shot, fill in: label_probs ({len(LABELS)} classes, summing to 1), image_source ({"|".join(IMAGE_SOURCES)}), evidence (specific visible evidence),
description (subject, action, setting, and camera movement; for code-rendered images, describe the graphic elements (particles/gradients/charts/cards/text/vector shapes), their arrangement and colors, how they move, and where text and number components appear. This is used directly in the report's per-shot "Code compositing" table. Code-rendered shots also have a key-frame strip in images.strip (about one frame every 0.5 seconds); the report's "Per-shot motion timeline" already measures each element's position, appearance time, direction, speed, and color. Just identify each element by number, e.g. "1–12: rounded icon cards popping in one after another"), embedded_assets (real materials visible in the image: screenshots, photos, live-action footage, logos; choose one of {"|".join(ASSET_KINDS)}, and set is_real_material to true/false).
If a shot actually combines multiple cuts (for example, alternating dark-background graphics and talking-head footage may be merged into one long shot when cut scores are low), add split_suggestion:
{{"cuts": [cut timestamps], "labels": [one label per segment, one more label than cuts], "note": "observed alternating structure"}}. The report will flag the suggested split for that shot; omit this for shots that are not merged.
If the video captures text-bearing objects (phone screens, packaging, signs), fill overlay_text with a list of exact text added in post-production during this shot (subtitles, styled text, annotations; do not include text physically present in the image). The report treats other OCR text as image content. Otherwise omit this field.
If the same finished clip appears more than once (a preview near the beginning and the full version at the end, or a replay in the middle), set same_clip_as on the shorter instance to the other shot number (integer); it will be generated only once in a remake. Otherwise omit it.
If live-action or stop-motion footage has been modified by AI, fill ai_edits: [{{"kind": "edit type", "evidence": "visible artifact"}}] (face swap, lip sync, stylization, outfit/background change, object addition/removal, beautification); otherwise leave blank.
For AI-generated, 3D, or live-action shots, also fill replication: image_prompt (a <PROMPT_LANG> image prompt to reproduce the first frame: shot size, camera height and angle, subject position and orientation, and four dimensions of visual texture—(1) rendering medium [clearly distinguish unoutlined 3D CG ray-traced hard-surface/subsurface rendering, real-camera optics, 2.5D painterly illustration, and 2D line art/flat color; never generalize unoutlined 3D CG as anime/illustration], (2) fine material texture [skin, fabric weave, worn metal, fluid/foliage detail], (3) lighting contrast [high-contrast dark backlight, soft diffuse light, rim light], (4) lens characteristics [out-of-focus foreground occlusion, wide-aperture bokeh, edge bloom]; include a natural first-frame expression when people appear),
video_prompt (a <PROMPT_LANG> video prompt to reproduce this shot: inspect the sheet's first/last key-frame changes, then refer to measured per-shot `camera_traj`, `net_zoom_pct`, and `motion_regime` in `motion` (`camera_traj` is only a clue: subject movement toward/away from camera, handheld shake, or a missed cut may cause false positives; defer to the image if they disagree). Specify shot size, camera angle, subject position, action, secondary environmental motion, end state, and camera movement direction/extent; do not confuse push-ins with pull-outs. For `motion_regime=anchored_pose`, state that the subject's core pose and orientation remain anchored while motion comes from 3D parallax camera movement and subtle wind in hair/clothes, particles/fluids, or lighting; describe enough realistic secondary physical tension but do not invent large movements such as turning, stepping, or raising an arm. For `motion_regime=articulated_action`, accurately describe the pose trajectory between the first and last frames and the final composition. Keep facial expressions restrained and natural; describe only desired content, not negatives), video_prompt_en (English version),
motion_prompt (a motion-only prompt for first-frame/first-and-last-frame modes: describe only measured and visible movement, secondary physical motion, end state, and camera movement direction/extent; do not repeat appearance, setting, or lighting already in the first-frame image), and motion_prompt_en (English motion-only version).
These prompts are combined into the multi-shot prompt for each generation unit, so describe only this shot here; put any unified style and setting description in description.

For live-action/photorealistic shots, also fill aspects (how it was shot and lit; omit for purely graphical/interface images). Use visual inspection for details that cannot be measured from pixels:
{ASPECT_GUIDE}
The answer template reserves aspects for shots that may be live-action; if you classify another shot as live-action, add aspects using the top-level shot_aspects_template structure.
Tools already measure shot size, subject lighting ratio, key-light direction (left/right, up/down), softness, color temperature, and background blur (see per-shot aspects). Focus on camera angle, shooting setup (selfie/support), key-light source, catchlights, rim/background lights, and visible light sources; explain any disagreement with measurements.
At the top-level aspects, describe the whole video: camera/setup, inferred equipment, overall lighting, editing techniques, and video format.

For shots with a performance, fill performance (acting and emotion; used in the report's "Performance and emotion" section and generation-unit prompts to reproduce expressions, actions, and vocal delivery).
Inspect key frames in the sheet (including expression peaks and action turns); use zoom_cmd to examine shots with rapidly changing expressions. For shots with said, use the dialogue to inform voice:
{PERF_GUIDE}

For each shot, also fill narrative (what the shot communicates): choose its role in the overall story, and summarize its point in one sentence that remains true if specific people and products are removed, e.g. "opens with a counterintuitive statistic" rather than "says capybaras sleep 12 hours a day." First review storyboard.jpg and each shot's said (subtitles in that shot, or speech recognition when subtitles are absent; speech recognition may contain homophone errors); assign the role relative to the whole video:
{ROLE_GUIDE}
The report connects these into a narrative arc. Preserve that arc in a remake, but replace its examples and materials with your own.

At the top level, fill story with the video's appeal (used in the report's opening "Key appeal" section for people who want to learn from the video): summary in one sentence explaining what the video is and what draws viewers in; hook: how the first few seconds grab attention (specify the time and what the visuals and captions do); highlights: 2–4 key techniques that could make the video popular or sell a product, each with the technique, timestamp, and why it works, e.g. "0–6s: preview the AI-generated result first, so viewers see the payoff and want to watch the tutorial." Avoid vague statements such as "brisk pacing" or "beautiful visuals."
At the top level, fill cast with the video's characters, settings, and props (refer to storyboard.jpg and shot images): one entry per main character (id, name, kind person|animal|cartoon|avatar|product|other, look detailed enough to redraw the same character, role, voice quality, and shot numbers); recognize the same character consistently across shots. Add one entry per location to scenes (id, where, when, look, shots); props for objects/products/logos (name, note, shots); style for overall visual style and grading, specifying all four elements: rendering medium [e.g. unoutlined 3D CG ray-traced hard surface vs. 2.5D illustration vs. 2D flat color vs. live action], key material textures, lighting contrast, and optical characteristics such as depth-of-field bokeh and bloom.

Editing package (only if tasks.packaging is present):
- stickers: for stickers/animations/picture-in-picture detected by tools, inspect image (sticker screenshot) and frames extracted with frame_cmd. Fill packaging.stickers with is_overlay (true = added in post; false = an element in the image itself, such as an object suddenly appearing in 3D) and what (describe the GIF/meme/emoji/arrow or content of the inset).
- text: tools classify styled text/titles/annotations. If a classification is wrong, set kind in packaging.text (subtitle / huazi / title / label / counter / scene; counter is an animated number).
- Add any stickers/animations missed by tools to packaging.missed: {{"t0": seconds, "t1": seconds, "what": "...", "where": "image location"}}."""


def _tiles_cmd(video, t0: float, t1: float, every: float, out: str) -> str:
    """Shell-ready `rea-video tiles` command (paths quoted: file names often have spaces)."""
    return (f"rea-video tiles {shlex.quote(str(video))} --start {t0:.2f} --end {t1:.2f} --every {every:g} "
            f"-o {shlex.quote(out)}")

def _strip_glosses(d):
    """Measured aspect values carry a reader's gloss in brackets; the agent has the
    field guide in the instructions, so keep the value only."""
    if isinstance(d, dict):  # also drop empty values and the code twin of a readable field (support / support_zh)
        return {k: _strip_glosses(v) for k, v in d.items()
                if v is not None and f"{k}_zh" not in d and f"{k}_name" not in d}
    if isinstance(d, str):
        return re.sub(r"（[^（）]*）|\s\([^()]*\)", "", d).strip() or d
    return d


def _priority(rec: dict, ctx: dict) -> tuple[str, list[str]]:
    det = (rec.get("deterministic") or {}).get("probs") or {}
    probs = sorted(det.items(), key=lambda kv: -kv[1])
    label, conf = probs[0] if probs else ("", 1.0)
    why = []
    if conf < 0.65:
        why.append(T(f"low confidence ({conf:.0%})", f"low confidence ({conf:.0%})"))
    if len(probs) > 1 and probs[0][1] - probs[1][1] < 0.25:
        why.append(T(f"runner-up {LABEL_ZH.get(probs[1][0], probs[1][0])} is close ({probs[1][1]:.0%})", f"runner-up {LABEL_ZH.get(probs[1][0], probs[1][0])} is close ({probs[1][1]:.0%})"))
    if (rec.get("base") or {}).get("disputed"):
        why.append(rec["base"]["disputed"])
    facts = (rec.get("deterministic") or {}).get("facts", {})
    if label == "ai_video" and facts.get("pulldown") in ("24→30", "24→60", "25→30?"):
        why.append(T("the only frame-rate evidence is a 24 fps source, which fits both AI and a 24p camera: decide from the picture", "the only frame-rate evidence is a 24 fps source, which fits both AI and a 24p camera: decide from the picture"))
    if facts.get("transcode_degraded") and label in ("ai_video", "live_action"):
        why.append(T("platform transcode: live action vs AI to confirm", "platform transcode: live action vs AI to confirm"))
    unc = (rec.get("base") or {}).get("uncertain")
    if unc and not why:
        why.append(unc)
    return ("high" if why else "normal"), why


def build_tasks(breakdown: dict, out_dir: str) -> tuple[dict, dict]:
    """-> (tasks, empty answer template)."""
    video = breakdown["source"]["path"]
    ctx = breakdown.get("video_context") or {}
    from .memory import hint_for, patterns

    pats = patterns()
    shots = []
    said: dict[int, str] = {}  # subtitles inside each shot: what the shot says, for its place in the story
    subs = [c for c in (breakdown.get("packaging") or {}).get("text_cues", []) if c.get("kind") == "subtitle" and c.get("text")]
    for rec in breakdown["shots"]:
        said[rec["index"]] = " ".join(c["text"] for c in subs if rec["start"] <= (c["t0"] + c["t1"]) / 2 < rec["end"])[:160]
        if not said[rec["index"]]:  # no burned-in subtitles here: what the recognizer heard, when it ran
            said[rec["index"]] = " ".join(ln["text"] for ln in (breakdown.get("speech") or {}).get("lines") or []
                                          if rec["start"] <= (ln["start"] + ln["end"]) / 2 < rec["end"])[:160]
    for rec in breakdown["shots"]:
        # only the deterministic layer is shown: the agent should judge independently of any VLM answer
        ranked = sorted(rec["deterministic"]["probs"].items(), key=lambda kv: -kv[1])
        alt = ranked[1:2]
        prio, why = _priority(rec, ctx)
        dl, dp = top(rec["deterministic"]["probs"])
        past = hint_for(dl, pats)
        if past:
            prio, why = "high", why + [past]
        from .dance import maybe_motion, move_of

        if maybe_motion(rec, breakdown) and not move_of(rec):
            why = why + [T("long shot with big motion, music and few lines: if large full-body movement is the point (dance, fight, fitness), fill in performance.move / movers / full_body / backdrop", "long shot with big motion, music and few lines: if large full-body movement is the point (dance, fight, fitness), fill in performance.move / movers / full_body / backdrop")]
        shoot_like = dl in SHOOT_LIKE or (bool(alt) and alt[0][0] in SHOOT_LIKE and alt[0][1] >= 0.35 and bool(ctx.get("native30")))
        feats = rec.get("features") or {}
        motion_facts = {k: feats[k] for k in ("camera_traj", "net_zoom_pct", "parallax_score", "motion_regime", "pose_change")
                        if feats.get(k) is not None}
        shots.append({
            "id": rec["id"], "index": rec["index"], "start": rec["start"], "end": rec["end"], "duration": rec["duration"],
            "priority": prio, "why": why,
            "tool": {"label": dl, "label_zh": LABEL_ZH[dl], "confidence": round(dp, 3),
                     "second": [alt[0][0], round(alt[0][1], 3)] if alt else None,
                     "evidence": rec["deterministic"]["evidence"][:6]},
            # the tool's top label is already in "tool"; drop it from the raw hints
            "hints": shot_hints(feats, rec["deterministic"]["facts"], dl, dp).split("; 确定性初判=")[0],
            **({"motion": motion_facts} if motion_facts else {}),
            **({"aspects": {k: v["result"] for k, v in (rec.get("aspects") or {}).items() if v.get("result")}} if shoot_like else {}),
            # the sheet already holds the key frames; separate first / last frames would triple the image tokens
            **({"keyframes": [[k["t"], k.get("role", "")] for k in rec["keyframes"]]} if rec.get("keyframes") else {}),
            **({"said": said[rec["index"]]} if said.get(rec["index"]) else {}),
            "images": {"sheet": rec["assets"]["sheet"], **({"strip": rec["assets"]["strip"]} if rec["assets"].get("strip") else {})},
            "_shoot_like": shoot_like,
            "_acting": any(l in performance.ACTING_LABELS for l, _ in ranked[:2]),
        })
    pack = breakdown.get("packaging") or {}
    pk_tasks, pk_answers = None, None
    if pack:
        sts = [st for st in pack.get("stickers", []) if st.get("bbox")]
        txt = [c for c in pack.get("text_cues", []) if c["kind"] not in ("subtitle",)]
        pk_tasks = {"stickers": [{"id": st["id"], "t0": st["t0"], "t1": st["t1"], "kind_zh": st["kind_zh"], "confidence": st.get("confidence"),
                                  "in_picture": bool(st.get("in_picture")), "image": st.get("image"), "bbox": st["bbox"],
                                  "frame_cmd": _tiles_cmd(video, st["t0"], st["t1"], 0.25, f"{out_dir}/check_{st['id']}.jpg")}
                                 for st in sts],
                    "text": [{"id": c["id"], "t0": c["t0"], "t1": c["t1"], "text": c["text"], "kind": c["kind"], "style": c.get("style_zh", "")}
                             for c in txt[:80]]}
        pk_answers = {"stickers": [{"id": st["id"], "is_overlay": None, "what": ""} for st in sts],
                      "text": [{"id": c["id"], "kind": ""} for c in txt[:80]], "missed": []}
    shoot = {s["id"]: s.pop("_shoot_like") for s in shots}
    acting = {s["id"]: s.pop("_acting") for s in shots}
    # whole-video evidence (frame rate, transcode) repeats on most shots: state it once at the top
    from collections import Counter

    seen_in = Counter(e for s in shots for e in set(s["tool"]["evidence"]))
    common = [e for e, n in seen_in.items() if len(shots) >= 4 and n > len(shots) / 2]
    for s in shots:
        s["tool"]["evidence"] = [e for e in s["tool"]["evidence"] if e not in common]
        if "aspects" in s:
            s["aspects"] = _strip_glosses(s["aspects"])
    instructions = INSTRUCTIONS.replace("<PROMPT_LANG>", "English" if breakdown.get("lang") == "en" else "Chinese")
    if breakdown.get("lang") == "en":
        instructions += "\n\nThe report language is English: write evidence, description, image_prompt, video_prompt, and all other free text in English (video_prompt_en may match video_prompt)."
    else:
        instructions += "\n\nThe report language is Chinese: write evidence, description, image_prompt, video_prompt, and all other free text in Chinese, except verbatim dialogue/on-screen text and proper names."
    # run from the package directory: `tiles .` finds the video, so this file carries no local path
    tasks = {"instructions": instructions, "video": Path(str(video)).name, "storyboard": "storyboard.jpg",
             "zoom_cmd_cwd": "package root",
             "zoom_cmd": _tiles_cmd(".", 0, 0, 0.2, "check_ID.jpg")
             .replace("--start 0.00 --end 0.00", "--start {start} --end {end}").replace("check_ID.jpg", "check_{id}.jpg"),
             "shot_aspects_template": aspects.review_template(),
             "video_context": {k: ctx.get(k) for k in ("transcoded", "platform", "native30", "film_hint_share") if k in ctx},
             "aigc": (breakdown.get("provenance") or {}).get("aigc"),
             **({"common_evidence": common} if common else {}),
             "shots": shots}
    if pk_tasks:
        tasks["packaging"] = pk_tasks
    rec_by_id = {r["id"]: r for r in breakdown["shots"]}
    answers = {"by": "", "shots": [{"id": s["id"], "time": f"{s['start']:.2f}-{s['end']:.2f}",
                                     "label_probs": {}, "image_source": "unknown",
                                     "evidence": [], "description": "", "narrative": {"role": "", "point": ""}, "embedded_assets": [],
                                     "ai_edits": list(((rec_by_id.get(s["id"], {}).get("vlm") or {}).get("ai_edits")) or []),
                                     "same_clip_as": None,
                                     "replication": {"image_prompt": "", "video_prompt": "", "video_prompt_en": "", "motion_prompt": "", "motion_prompt_en": ""},
                                     **({"aspects": aspects.review_template()} if shoot[s["id"]] else {}),
                                     **({"performance": dict(PERF_TEMPLATE)} if acting[s["id"]] else {})} for s in shots],
               "aspects": aspects.review_template(video=True),
               "story": {"summary": "", "hook": "", "highlights": [""]},
               "cast": {"style": "", "characters": [{"id": "A", "name": "", "kind": "", "look": "", "role": "", "voice": "", "shots": []}],
                        "scenes": [{"id": "S1", "where": "", "when": "", "look": "", "shots": []}], "props": [{"name": "", "note": "", "shots": []}]}}
    if pk_answers:
        answers["packaging"] = pk_answers
    return tasks, answers


def _clean_split(sp) -> tuple[dict | None, str | None]:
    """Optional reviewer note that a shot is really several cuts: {cuts: [seconds], labels: [classes], note}. Malformed
    input is reported, not raised: the answers file is written by an agent and one bad field must not stop apply-review."""
    if not isinstance(sp, dict) or not sp.get("cuts"):
        return None, None
    cuts_in, labels_in = sp.get("cuts"), sp.get("labels") or []
    if not isinstance(cuts_in, list) or not isinstance(labels_in, list):
        return None, "split_suggestion cuts / labels must be lists"
    try:
        cuts = [float(c) for c in cuts_in]
    except (TypeError, ValueError):
        return None, "split_suggestion.cuts contains a non-numeric timestamp"
    bad = [x for x in labels_in if x not in LABELS]
    if bad:
        return None, f"split_suggestion.labels contains unknown class {bad} (options: {', '.join(LABELS)})"
    return {"cuts": sorted(cuts)[:12], "labels": list(labels_in)[:12], "note": str(sp.get("note", ""))[:300]}, None


def _clean(ans: dict) -> tuple[dict | None, str | None]:
    probs = ans.get("label_probs") or {}
    if not isinstance(probs, dict):
        return None, "label_probs must be an object"
    bad = [k for k in probs if k not in LABELS]
    if bad:
        return None, f"unknown class {bad} (options: {', '.join(LABELS)})"
    vals = {}
    for k in LABELS:
        try:
            vals[k] = max(0.0, float(probs.get(k, 0) or 0))
        except (TypeError, ValueError):
            return None, f"{k} probability must be numeric"
    total = sum(vals.values())
    if total <= 0:
        return None, "all label_probs are 0 (unanswered); skipping"
    u = 1.0 / len(LABELS)
    soft = {k: AGENT_WEIGHT * v / total + (1 - AGENT_WEIGHT) * u for k, v in vals.items()}
    src = ans.get("image_source") if ans.get("image_source") in IMAGE_SOURCES else "unknown"
    rep_in = ans.get("replication") if isinstance(ans.get("replication"), dict) else {}
    rep = {k: str(rep_in.get(k) or "").strip() for k in ("image_prompt", "video_prompt", "video_prompt_en", "motion_prompt", "motion_prompt_en") if str(rep_in.get(k) or "").strip()}
    assets = []
    for e in ans.get("embedded_assets") or []:
        if isinstance(e, dict) and e.get("kind") in ASSET_KINDS:
            assets.append({"kind": e["kind"], "description": str(e.get("description", "")),
                           "is_real_material": bool(e.get("is_real_material", e["kind"] != "ai_image"))})
    split, err = _clean_split(ans.get("split_suggestion"))
    if err:
        return None, err
    ev = ans.get("evidence")
    if isinstance(ev, str):  # a bare string would otherwise be listed one character per line (same as normalize_shot_result)
        ev = [ev] if ev.strip() else []
    elif not isinstance(ev, list):
        ev = []
    raw_same = str(ans.get("same_clip_as") or "").strip()
    m_same = re.fullmatch(r"(?:shot_)?0*(\d+)", raw_same, re.I)
    same_clip = int(m_same.group(1)) if m_same and int(m_same.group(1)) > 0 else None
    return {"label_probs": soft, "raw_probs": {k: round(v / total, 3) for k, v in vals.items()}, "image_source": src,
            "evidence": [str(x) for x in ev][:8], "description": str(ans.get("description", "")),
            "embedded_assets": assets, "replication": rep, "aspects": aspects.clean_answers(ans.get("aspects")),
            "split_suggestion": split, "narrative": narrative.clean(ans.get("narrative")),
            "performance": performance.clean(ans.get("performance")),
            "same_clip_as": same_clip,
            # the words added in post (subtitles, styled text, labels), like the VLM's overlay_text: OCR text in the
            # shot that matches none of them is part of the picture (a filmed phone screen, a gift box)
            "overlay_text": [str(x) for x in ans["overlay_text"] if str(x).strip()] if isinstance(ans.get("overlay_text"), list) else None,
            "ai_edits": [{"kind": e["kind"], "evidence": str(e.get("evidence", ""))} for e in (ans.get("ai_edits") or [])
                         if isinstance(e, dict) and e.get("kind") in EDIT_KINDS]}, None


def apply_answers(breakdown: dict, answers: dict, by: str | None = None) -> dict:
    """Store answers on the shots (rec["review"]) and return a change log. Call finalize() afterwards."""
    applied, problems, changes, unanswered = [], [], [], []
    if not isinstance(answers, dict):  # the answers file is written by an agent: a wrong shape is reported, not raised
        problems.append("answer file is not an object")
        answers = {}
    by = by or answers.get("by") or "agent"
    recs = {r["id"]: r for r in breakdown["shots"]}
    shots_in = answers.get("shots") or []
    if not isinstance(shots_in, list):
        problems.append("shots is not a list; skipping")
        shots_in = []
    for ans in shots_in:
        if not isinstance(ans, dict):
            problems.append("an answer is not an object; skipping")
            continue
        sid = ans.get("id")
        try:
            known = sid in recs
        except TypeError:  # an id that is a list / dict cannot be looked up
            problems.append(f"{sid!r}: shot id is not a string")
            continue
        probs = ans.get("label_probs") or {}
        if not isinstance(probs, dict):
            problems.append(f"{sid}: label_probs is not an object")
            continue
        if known and not any(probs.values()):
            unanswered.append(sid)  # left blank on purpose: listed once, not as a problem per shot
            continue
        if not known:
            problems.append(f"{sid}: shot does not exist")
            continue
        clean, err = _clean(ans)
        if err:
            problems.append(f"{sid}: {err}")
            continue
        clean["_by"] = by
        rec = recs[sid]
        before = rec["base"]["label"]
        rec["review"] = clean
        applied.append(sid)
        changes.append((sid, before))
    pk_applied: dict = {}
    pk = answers.get("packaging")
    if isinstance(pk, dict) and breakdown.get("packaging"):
        kinds = ("subtitle", "huazi", "title", "label", "counter", "scene")
        pk_data = breakdown["packaging"] if isinstance(breakdown["packaging"], dict) else {}
        sticker_ids, text_ids = ({str(c["id"]) for c in rows if isinstance(c, dict) and "id" in c} if isinstance(rows, list) else set()
                                 for rows in (pk_data.get("stickers"), pk_data.get("text_cues")))
        clean_pk = {"stickers": {}, "text": {},
                    "missed": [m for m in pk.get("missed") or [] if isinstance(m, dict) and "t0" in m], "by": by}
        for a in pk.get("stickers") or []:
            if not isinstance(a, dict) or not isinstance(a.get("is_overlay"), bool):
                continue
            if "id" not in a:
                problems.append("a sticker answer has no id; skipping")
                continue
            aid = str(a["id"])
            if aid not in sticker_ids:
                problems.append(f"{aid}: sticker does not exist")
                continue
            clean_pk["stickers"][aid] = {"is_overlay": bool(a["is_overlay"]), "what": str(a.get("what", ""))[:80]}
        for a in pk.get("text") or []:
            if not isinstance(a, dict) or a.get("kind") not in kinds:
                continue
            if "id" not in a:
                problems.append("a packaging-text answer has no id; skipping")
                continue
            aid = str(a["id"])
            if aid not in text_ids:
                problems.append(f"{aid}: packaging text does not exist")
                continue
            clean_pk["text"][aid] = a["kind"]
        if clean_pk["stickers"] or clean_pk["text"] or clean_pk["missed"]:
            breakdown["packaging"]["review"] = clean_pk
            pk_applied = {k: len(clean_pk[k]) for k in ("stickers", "text", "missed") if clean_pk[k]}
    st = answers.get("story") if isinstance(answers.get("story"), dict) else {}
    story = {"summary": str(st.get("summary") or "").strip()[:200], "hook": str(st.get("hook") or "").strip()[:200],
             "highlights": [str(x).strip()[:200] for x in (st.get("highlights") or []) if str(x).strip()][:5]}
    if any(story.values()):
        story["by"] = by
        breakdown["review_story"] = story
    whole = aspects.clean_answers(answers.get("aspects"), video=True)
    if whole:
        breakdown["review_aspects"] = whole
    from .entities import clean_cast

    cast = clean_cast(answers.get("cast"))
    if cast:
        cast["by"] = by
        breakdown["review_cast"] = cast
    breakdown.setdefault("analysis", {})["review"] = {"by": by, "shots": len(applied), "of": len(breakdown["shots"]),
                                                       "time": time.strftime("%Y-%m-%d %H:%M"), "problems": problems}
    return {"applied": applied, "problems": problems, "unanswered": unanswered, "before": dict(changes), "packaging": pk_applied}
