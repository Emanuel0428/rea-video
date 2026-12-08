"""Human-readable reports from a breakdown: report.md, and report.html rendered from the same Markdown.

Reading order is short-first, long-last: verdict and numbers → what the video says (structure, script) → who / where
(cast) → sound → look and camera → packaging → how to remake it → shot list → open questions → appendix (per-shot
forensics, metadata). Machine-oriented detail (per-shot evidence, measurement tables, 100-row text timelines) is folded
into <details> so it is there when needed and out of the way otherwise. Language: see i18n (breakdown["lang"]).
"""
from __future__ import annotations

import html
import re
from pathlib import Path

from .readings import shot_description, shot_overlay_text
from . import aspects, entities, narrative, performance, playbook
from .classify import LABEL_ZH, mix_text
from .i18n import LangDict, T, join, lang, semi, shot_ids
from .packaging import cue_rows, layer_name, anchor_text
from .production import report_md as production_md
from .plan import shot_prompts
from .sound_source import MUSIC_ZH, SFX_ZH, VOICE_ZH
from .util import fmt_time
from .visual import LABEL_COLOR

KIND_ZH = LangDict({"subtitle": "subtitle", "title": "title", "label": "text", "static_graphic": "graphic", "layout_template": "layout template",
                    "huazi": "styled text", "animated_sticker": "animated sticker / GIF", "static_sticker": "static sticker", "pip": "picture-in-picture"},
                   en={"subtitle": "subtitle", "title": "title", "label": "text", "static_graphic": "graphic", "layout_template": "layout template",
                       "huazi": "styled text", "animated_sticker": "animated sticker / GIF", "static_sticker": "static sticker", "pip": "picture-in-picture"})
CAMERA_ZH = LangDict({"static": "static", "static_with_subject_motion": "static (subject moves)", "planar_zoom_pan": "whole-frame zoom / pan",
                      "handheld_like": "handheld shake", "smooth_move": "smooth move", "unknown": "—"},
                     en={"static": "static", "static_with_subject_motion": "static (subject moves)", "planar_zoom_pan": "whole-frame zoom / pan",
                         "handheld_like": "handheld shake", "smooth_move": "smooth move", "unknown": "—"})
ANIM_ZH = LangDict({"cut": "hard in", "pop": "pop", "fade": "fade in", "slide": "slide in", "reveal": "type-on", "cut_out": "hard out",
                    "pop_out": "shrink out", "fade_out": "fade out", "slide_out": "slide out"},
                   en={"cut": "hard in", "pop": "pop", "fade": "fade in", "slide": "slide in", "reveal": "type-on", "cut_out": "hard out",
                       "pop_out": "shrink out", "fade_out": "fade out", "slide_out": "slide out"})
GENDER_ZH = LangDict({"male": "male-leaning", "female": "female-leaning"}, en={"male": "male-leaning", "female": "female-leaning"})
CONF_ZH = LangDict({"medium": "medium", "low": "low", "vlm": "seen by VLM"}, en={"medium": "medium", "low": "low", "vlm": "seen by VLM"})
MODE_ZH = LangDict({"music": "Music", "voice": "Voice", "sfx": "Sound effects"}, en={"music": "Music", "voice": "Voice", "sfx": "Sound effects"})
# how a shot gets remade, in words (the rule ids stay in breakdown.json for agents)
ROUTE_ZH = LangDict({"ai_video": "AI generation", "live_action": "reshoot", "avatar": "TTS + avatar", "cg_3d": "AI generation / 3D render",
                     "code_render": "code render", "screen_capture": "screen recording", "still_motion": "local ffmpeg move", "static_hold": "static frame",
                     "anim_2d": "AI generation (2D animation)", "stop_motion": "stop motion shoot", "film_footage": "cut from the source film"},
                    en={"ai_video": "AI generation", "live_action": "reshoot", "avatar": "TTS + avatar", "cg_3d": "AI generation / 3D render",
                        "code_render": "code render", "screen_capture": "screen recording", "still_motion": "local ffmpeg move", "static_hold": "static frame",
                        "anim_2d": "AI generation (2D animation)", "stop_motion": "stop motion shoot", "film_footage": "cut from the source film"})
SFX_SRC_ZH = LangDict({"vlm": "heard", "effects_stem": "on the effects track", "deterministic": "signal candidate (low confidence)", "deterministic_anchored": "signal candidate at a text / sticker pop (low confidence)",
                       "review": "agent review", "merged": "heard + signal"},
                      en={"vlm": "heard", "effects_stem": "on the effects track", "deterministic": "signal candidate (low confidence)", "deterministic_anchored": "signal candidate at a text / sticker pop (low confidence)",
                          "review": "agent review", "merged": "heard + signal"})
ENDING_ZH = LangDict({"natural_end": "ends naturally", "fade_out": "fades out", "hard_cut": "cut off hard", "ends_early": "ends before the video"},
                     en={"natural_end": "ends naturally", "fade_out": "fades out", "hard_cut": "cut off hard", "ends_early": "ends before the video"})
NARR_ZH = LangDict({"tts": "TTS", "human": "human", "none": "none", "mixed": "human + TTS"}, en={"tts": "TTS", "human": "human", "none": "none", "mixed": "human + TTS"})

_MIX_MARK = "<!--mix-->"
_STEMS_MARK = "<!--stems-->"
_FOLD_ROWS = 12  # tables longer than this are folded into <details>
PROJECT_URL = "https://github.com/JuneYaooo/rea-video"
PROJECT_PATH = PROJECT_URL.removeprefix("https://")


def _colon() -> str:
    return T("：", ": ")


def _cell(x) -> str:
    return str(x if x not in (None, "") else "—").replace("|", "／").replace("\n", " ")


def _row(*cells) -> str:
    return "| " + " | ".join(_cell(c) for c in cells) + " |"


def _table(header: list[str], rows: list[list], fold_title: str | None = None, fold_over: int = _FOLD_ROWS) -> list[str]:
    """A Markdown table; long ones are folded behind a <details> with `fold_title`."""
    if not rows:
        return []
    L = [_row(*header), "|" + "---|" * len(header)] + [_row(*r) for r in rows]
    if fold_title and len(rows) > fold_over:
        return ["", f'<details class="ref"><summary>{html.escape(fold_title)}</summary>', ""] + L + ["", "</details>"]
    return [""] + L


def _points(points: list[str], cap: int = 5) -> str:
    """What a run of shots says, in order; a long run keeps its first few (every shot's point is in the shot list)."""
    pts = list(dict.fromkeys(p for p in points if p))
    more = T(" → (… {n} points, each shot in the shot list)", " → (… {n} points, each shot in the shot list)", n=len(pts)) if len(pts) > cap else ""
    return " → ".join(pts[:cap]) + more if pts else "—"


def _shots_str(ids) -> str:
    return shot_ids(ids)


def _layers(rec: dict) -> str:
    ks = []
    for l in rec.get("layers", []):
        k = KIND_ZH.get(l["kind"], l["kind"])
        if k not in ks:
            ks.append(k)
    return join(ks) or "—"


def _origin(rec: dict, brief: bool = False) -> str:
    m = rec.get("material") or {}
    if not m:
        return "—"
    kinds = []
    for it in m.get("items", []):
        if it.get("real_material") and it["kind_zh"] not in kinds:
            kinds.append(it["kind_zh"])
    unsure = sorted({it["kind_zh"] for it in m.get("items", []) if it.get("real_material") is None})
    refs = list(dict.fromkeys(x["kind_zh"] for x in m.get("references", [])))
    # The shot list uses the material type as its brief description; include origin only when no live-action footage is present.
    return ((join(kinds) if brief and kinds else m.get("origin_zh", "—") + (f"{_colon()}{join(kinds)}" if kinds else ""))
            + (semi() + T("real or not, to confirm: ", "real or not, to confirm: ") + join(unsure) if unsure else "")
            + (semi() + T("references for the remake: ", "references for the remake: ") + join(refs) if refs else ""))


def _unit_of(b: dict) -> dict[int, str]:
    """shot index -> generation unit / shooting scene / code project id from the production plan."""
    plan = b.get("production_plan") or {}
    out: dict[int, str] = {}
    for u in plan.get("units", []):
        for i in u["shots"]:
            out[i] = u["id"]
        for x in u.get("reused") or []:
            out[x["shot"]] = T("{u} (cut from #{s})", "{u} (cut from #{s})", u=u["id"], s=x["from"])
    for s in plan.get("shoot", []):
        for i in s["shots"]:
            out[i] = s["id"]
    for d in plan.get("drive", []):  # a filmed dance is both shot and driven; the drive unit is the remake route
        for i in d["shots"]:
            out[i] = d["id"]
    for c in plan.get("code", []):
        for i in c["shots"]:
            out[i] = c["id"]
    return out


def _route(r: dict, units: dict[int, str]) -> str:
    base = (T("motion drive", "motion drive") if (r.get("replication") or {}).get("executor") == "motion_drive"
            else ROUTE_ZH.get(r["base"]["label"], r["replication"].get("executor", "")))
    u = units.get(r["index"])
    return f"{base} · {u}" if u else base


def _t(x) -> str:
    try:
        return f"{float(x):.1f}s"
    except (TypeError, ValueError):
        return "—"


def _span(a, z) -> str:
    try:
        return f"{float(a):.1f}–{float(z):.1f}s"
    except (TypeError, ValueError):
        return "—"


# ------------------------------------------------------------------ sections --------------------------------------

TRANS_ZH = LangDict({"cut": "cut", "jump": "jump cut", "flash": "flash cut", "fade": "fade", "dissolve": "dissolve", "wipe": "wipe",
                     "slide": "slide", "whip": "whip pan", "zoom": "zoom transition", "spin": "spin transition", "blur": "blur transition", "glitch": "glitch transition",
                     "shake": "shake transition", "effect": "transition effect", "mg_transition": "layout change", "morph": "morph", "match": "match cut"},
                    en={"cut": "cut", "jump": "jump cut", "flash": "flash cut", "fade": "fade", "dissolve": "dissolve", "wipe": "wipe",
                        "slide": "slide", "whip": "whip pan", "zoom": "zoom transition", "spin": "spin transition",
                        "blur": "blur transition", "glitch": "glitch transition", "shake": "shake transition",
                        "effect": "transition effect", "mg_transition": "layout change", "morph": "morph", "match": "match cut"})
# which way a transition moves: the direction the edge or the picture travels
TRANS_DIR_ZH = LangDict({"left": "leftwards", "right": "rightwards", "up": "upwards", "down": "downwards", "diagonal": "diagonal", "center_out": "opening from the centre",
                         "edges_in": "closing in to the centre"},
                        en={"left": "leftwards", "right": "rightwards", "up": "upwards", "down": "downwards", "diagonal": "diagonal",
                            "center_out": "opening from the centre", "edges_in": "closing in to the centre"})
TRANS_MODE_ZH = LangDict({"push": "both pictures move", "cover": "the new picture slides in over the old one", "reveal": "the old picture slides away"},
                         en={"push": "both pictures move", "cover": "the new picture slides in over the old one",
                             "reveal": "the old picture slides away"})
TRANS_VIA_ZH = LangDict({"black": "through black", "white": "through white"}, en={"black": "through black", "white": "through white"})


def transition_text(tr: dict) -> str:
    """One transition in words: kind, direction / mode, length."""
    bits = [TRANS_ZH[tr["type"]] if tr["type"] in TRANS_ZH else tr["type"]]
    bits += [d[tr[k]] for k, d in (("via", TRANS_VIA_ZH), ("direction", TRANS_DIR_ZH), ("mode", TRANS_MODE_ZH)) if tr.get(k) in d]
    if tr.get("duration"):
        bits.append(T("{d:.1f}s", "{d:.1f}s", d=tr["duration"]) if tr["duration"] >= 0.1 else T("a few frames", "a few frames"))
    return T("，", ", ").join(bits)


_AGENTS = ("agent", "claude", "claude code", "codex", "gpt", "chatgpt", "gemini", "cursor", "copilot", "dsh", "zcode", "deepseek", "kimi", "qwen")


def _readers(b: dict) -> str:
    """Who looked at it, in plain words (no model or service names: those are in breakdown.json)."""
    info, rv = b["analysis"]["vlm"], b["analysis"].get("review") or {}
    bits = [T("tool measurements", "tool measurements")]
    status = info.get("status") or ("ok" if info.get("used") else "off")
    if status in ("ok", "partial"):
        n = sum(1 for r in b["shots"] if r.get("vlm"))
        bits.append(T("AI image reading {n}/{m} shots", "AI image reading {n}/{m} shots", n=n, m=len(b["shots"])))
    if rv.get("shots"):
        by = str(rv.get("by") or "agent")
        # say who looked: an AI assistant's review is not a person checking the shots
        if any(a in by.lower() for a in _AGENTS):
            bits.append(T("AI assistant reviewed {n} shots", "AI assistant reviewed {n} shots", n=rv["shots"]))
        else:
            bits.append(T("{by} reviewed {n} shots", "{by} reviewed {n} shots", by=by, n=rv["shots"]))
    if any(r["base"]["decided_by"] == "user" for r in b["shots"]):
        bits.append(T("user corrections", "user corrections"))
    out = " + ".join(bits)
    if status in ("failed", "not_configured") and not rv.get("shots"):
        out += T(" (AI image reading did not run; tools only)", " (AI image reading did not run; tools only)")
    return out


def _unseen(b: dict) -> bool:
    """Nobody (no VLM, no reviewer, no user) looked at the picture: the kind of each shot is pixel statistics only."""
    info, rv = b["analysis"]["vlm"], b["analysis"].get("review") or {}
    looked = (info.get("status") or ("ok" if info.get("used") else "off")) in ("ok", "partial")
    return not looked and not rv.get("shots") and not any(r["base"]["decided_by"] == "user" for r in b["shots"])


def _mmss(sec: float) -> str:
    sec = float(sec or 0)
    return f"{int(sec // 60)}:{int(sec % 60):02d}"


def _story(b: dict) -> dict:
    """What the video is and why it works: the reviewer's account first, then the whole-video VLM's."""
    rs, w = b.get("review_story") or {}, b.get("whole_video_vlm") or {}
    return {"summary": rs.get("summary") or w.get("summary") or "", "hook": rs.get("hook") or w.get("hook") or "",
            "highlights": [h for h in (rs.get("highlights") or w.get("highlights") or []) if h]}


def _display_size(src: dict) -> tuple[int, int]:
    """(width, height) as shown: a portrait clip stored landscape with rotation metadata is portrait."""
    w, h = int(src["width"]), int(src["height"])
    return (h, w) if int(src.get("rotation") or 0) % 180 == 90 else (w, h)


def _head_md(b: dict) -> list[str]:
    """The card: what it is, how it was made, how sure. Every number here appears nowhere else in the summary part."""
    s, src = b["summary"], b["source"]
    dw, dh = _display_size(src)
    orient = T("vertical", "vertical") if dh > dw else T("horizontal", "horizontal") if dw > dh else T("square", "square")
    L = [T("# How this video was made: {f}", "# How this video was made: {f}", f=src["filename"]), ""]
    said = _story(b)["summary"] or _said_from_story(b)
    if said:
        L.append(T("**In one line**: {x}", "**In one line**: {x}", x=said))
    L.append(T("**How it was made**: {v}", "**How it was made**: {v}", v=s["verdict"].split(T("；", "; "))[0]))
    L += ["", T("- {d} · {o} {ar} · {n} shots, {avg}s each on average", "- {d} · {o} {ar} · {n} shots, {avg}s each on average",
                d=_mmss(src["duration"]), o=orient, ar=src["aspect_ratio"], n=s["shots"], avg=f"{float(s['avg_shot_s']):.1f}"),
          T("- Confidence {c:.0%}, based on: {by}", "- Confidence {c:.0%}, based on: {by}", c=s["confidence"], by=_readers(b))]
    if _unseen(b):
        L.append(T("- ⚠️ **No image model has looked at the picture yet**: live action / AI / 3D / code render come from pixel statistics only and are "
                   "often wrong across the board after platform transcoding. Turn on a VLM or have an agent review the shots "
                   "before remaking from this report",
                   "- ⚠️ **No image model has looked at the picture yet**: live action / AI / 3D / code render come from pixel statistics only and are "
                   "often wrong across the board after platform transcoding. Turn on a VLM or have an agent review the shots "
                   "before remaking from this report"))
    qs = entities.open_questions(b)
    if qs:
        L.append(T("- ⚠️ {n} points are uncertain, see “Open questions”", "- ⚠️ {n} points are uncertain, see “Open questions”", n=len(qs)))
    L += ["", _MIX_MARK, "", "![storyboard](storyboard.jpg)"]
    return L


def _highlights_md(b: dict) -> list[str]:
    """Why it works: the hook and the few moves worth learning, each with where it happens."""
    st = _story(b)
    L = [T("- **The hook**: {h}", "- **The hook**: {h}", h=st["hook"])] if st["hook"] else []
    L += [f"- {h}" for h in st["highlights"]]
    if not L:  # no reader wrote it: what the story line itself shows
        beats = [x for x in narrative.beats(b) if x.get("points")]
        if not beats:
            return []
        L.append(T("- **Opening {t}**: {p}", "- **Opening {t}**: {p}", t=_span(beats[0]["start"], beats[0]["end"]), p=beats[0]["points"][0]))
        pay = next((x for x in beats if x["role"] == "payoff"), None)
        if pay:
            L.append(T("- **Payoff at {t}**: {p}", "- **Payoff at {t}**: {p}", t=_span(pay["start"], pay["end"]), p=pay["points"][0]))
    return ["", T("## What makes it work", "## What makes it work"), ""] + L


_USER_VOICE_HOW = LangDict({"human_recording": "record it yourself: phone or lavalier mic close to the mouth, in a quiet room; rewrite the lines from the script table",
                            "tts": "TTS voice-over: CapCut text-to-speech or another TTS tool, with a similar voice and pace",
                            "ai_video_native": "generated with the AI video: use a video model that speaks, with the lines in the prompt"},
                           en={"human_recording": "record it yourself: phone or lavalier mic close to the mouth, in a quiet room; rewrite the lines from the script table",
                               "tts": "TTS voice-over: CapCut text-to-speech or another TTS tool, with a similar voice and pace",
                               "ai_video_native": "generated with the AI video: use a video model that speaks, with the lines in the prompt"})


def _sound_brief(b: dict) -> tuple[str, str]:
    """(what the sound is, how to make it) in one line each."""
    a, src = b.get("audio") or {}, b.get("sound_sources") or {}
    if not a.get("has_audio"):
        return T("silent", "silent"), "—"
    what, how = [], []
    vs = (src.get("voice") or {}).get("source")
    if (a.get("voice") or {}).get("present"):
        what.append(T("voice", "voice") + (f"（{(src.get('voice') or {}).get('source_zh')}）" if vs and vs != "unknown" else ""))
        if vs in _USER_VOICE_HOW:
            how.append(T("voice: ", "voice: ") + _USER_VOICE_HOW[vs].split(T("：", ": "))[0])
    mu = a.get("music") or {}
    if mu.get("present"):
        bits = [x for x in ((f"{mu['tempo_bpm']:.0f} BPM" if mu.get("tempo_bpm") else ""), (src.get("music") or {}).get("source_zh", "")) if x]
        what.append(T("music", "music") + (f"（{join(bits)}）" if bits and lang() == "zh" else f" ({join(bits)})" if bits else ""))
        how.append(T("music: find a track with the same tempo and mood", "music: find a track with the same tempo and mood"))
    sfx = [e for e in (b.get("audio_plan") or {}).get("sfx_merged", []) if not e.get("in_scene")]
    if sfx:
        kinds = len([g for g in (b.get("audio_plan") or {}).get("sfx_groups") or [] if not g.get("in_scene")])
        what.append(T("{k} distinct effects ({n} hits)", "{k} distinct effects ({n} hits)", k=kinds, n=len(sfx)) if 0 < kinds < len(sfx)
                    else T("{n} sound effects", "{n} sound effects", n=len(sfx)))
        how.append(T("effects: add from a library at the listed times", "effects: add from a library at the listed times"))
    return join(what) or "—", semi().join(how) or "—"


def _overlay_kinds(b: dict) -> list[str]:
    ks: list[str] = []
    for r in b["shots"]:
        for l in r.get("layers", []):
            k = KIND_ZH.get(l["kind"], l["kind"])
            if k not in ks:
                ks.append(k)
    return ks


def _pct(r: float) -> str:
    return "<1%" if 0 < r < 0.01 else f"{r:.0%}"


def _said_from_story(b: dict) -> str:
    """No whole-video read: the format an image reader named, then where the story starts and where it lands."""
    fmt = str(((b.get("review_aspects") or {}).get("format") or {}).get("format") or "")
    beats = [x for x in narrative.beats(b) if x.get("points")]
    arc = ""
    if beats:
        first, last = beats[0]["points"][0], beats[-1]["points"][0]
        arc = first if first == last else f"{first} → … → {last}"
    return T("：", ": ").join(x for x in (fmt, arc) if x)


def _picture_how(b: dict) -> str:
    """How the picture layer gets made, in plain words; the shot counts are in the column beside it."""
    plan = b.get("production_plan") or {}
    bits = []
    if plan.get("shoot"):
        bits.append(T("filmed in {k} scene{s}", "filmed in {k} scene{s}", k=len(plan["shoot"]), s="" if len(plan["shoot"]) == 1 else "s"))
    if plan.get("units"):
        again = any(u.get("reused") for u in plan["units"])
        bits.append(T("AI in {k} generation{s}", "AI in {k} generation{s}", k=plan.get("calls") or len(plan["units"]), s="" if (plan.get("calls") or 1) == 1 else "s")
                    + (T(", repeated clips cut from the result", ", repeated clips cut from the result") if again else ""))
    if plan.get("avatar"):
        bits.append(T("avatar talking head", "avatar talking head"))
    if plan.get("code"):
        bits.append(T("screen recording / motion graphics in code", "screen recording / motion graphics in code"))
    if plan.get("local"):
        bits.append(T("a single image held or moved", "a single image held or moved"))
    if plan.get("footage"):
        bits.append(T("cut from the source film", "cut from the source film"))
    return semi().join(bits)


def _layers_md(b: dict) -> list[str]:
    """Concrete production pipeline summary for this specific video (no generic textbook filler)."""
    s = b["summary"]
    plan = b.get("production_plan") or {}
    n_by: dict[str, int] = {}
    for r in b["shots"]:
        n_by[r["base"]["label_zh"]] = n_by.get(r["base"]["label_zh"], 0) + 1
    pic = join(T("{l} {n} shot{s} ({p})", "{l} {n} shot{s} ({p})", l=m["label_zh"], n=n_by.get(m["label_zh"], 0),
                 s="" if n_by.get(m["label_zh"]) == 1 else "s", p=_pct(m["ratio"]))
               + (T(", to confirm", ", to confirm") if m.get("unconfirmed") else "")
               for m in s["production_mix"] if n_by.get(m["label_zh"]))
    pic_how = _picture_how(b) or s.get("production") or "—"
    rm = s.get("real_material") or {}
    if rm.get("shots"):
        pic += T("; includes real material in {n} shot{s} ({r:.0%})", "; includes real material in {n} shot{s} ({r:.0%})",
                 n=len(rm["shots"]), s="" if len(rm["shots"]) == 1 else "s", r=rm["ratio"])
    pack = b.get("packaging") or {}
    pack_lines = [x for x in (pack.get("summary_zh") or []) if x]
    over = _overlay_kinds(b)
    snd, snd_how = _sound_brief(b)
    L = ["", T("## Production pipeline at a glance", "## Production pipeline at a glance"), ""]
    rows = [[T("**Base picture**", "**Base picture**"), pic, pic_how]]
    if pack_lines or over:
        p_what = semi().join(pack_lines) if pack_lines else join(over)
        files = (pack.get("files") or {})
        f_hint = T("export `{f}` for timeline alignment", "export `{f}` for timeline alignment",
                   f=files.get("srt") or files.get("ass") or "packaging/timeline.json")
        rows.append([T("**Packaging**", "**Packaging**"), p_what, f_hint])
    else:
        rows.append([T("**Packaging**", "**Packaging**"), T("no overlaid subtitles, styled text or stickers", "no overlaid subtitles, styled text or stickers"), T("none needed", "none needed")])
    rows.append([T("**Sound**", "**Sound**"), snd, snd_how])
    L += _table([T("Stage", "Stage"), T("What this video uses", "What this video uses"), T("Remake approach", "Remake approach")], rows)
    return L


def _materials_md(b: dict) -> list[str]:
    """What to have before starting: images the generations need, real files the picture shows, references."""
    plan = b.get("production_plan") or {}
    c = entities.cast(b)
    L: list[str] = []
    refs = list({r["what"]: r for u in plan.get("units") or [] for r in u.get("refs") or [] if r.get("user")}.values())
    gen = {i for u in plan.get("units") or [] for i in u["shots"]} | {x["shot"] for u in plan.get("units") or [] for x in u.get("reused") or []}
    ai_cast = [ch["name"] for ch in c["characters"] if set(ch.get("shots") or []) & gen]
    for r in refs:
        person = any(k in r["what"] for k in ("人物", "character"))
        L.append(f"- `{r['tag']}` {r['what']}" + (T("：{n}", ": {n}", n=join(ai_cast)) if ai_cast and person else ""))
    # footage you shoot is the shoot step; only real files shown in the picture are material to collect
    real = _grouped_assets(b, lambda r: [a for a in r.get("replication", {}).get("user_assets", []) if a.get("kind") != "real_footage"], with_where=True)
    if real:
        L += [T("- Real files shown in the picture (screenshots, photos, recordings; get the originals):", "- Real files shown in the picture (screenshots, photos, recordings; get the originals):")]
        L += ["  " + x for x in real]
    refs2 = _grouped_assets(b, lambda r: (r.get("material") or {}).get("references", []), with_where=False)
    if refs2 and not refs:
        L += [T("- References to shoot or generate from:", "- References to shoot or generate from:")] + ["  " + x for x in refs2]
    return L


def _speakers_md(b: dict) -> list[str]:
    """Who speaks: one line per separated voice, with its share, pitch and track."""
    who = b.get("speakers") or {}
    people = who.get("speakers") or []
    if not who.get("ok") or len(people) < 2:
        return []
    from .entities import speaker_label

    main = [p for p in people if not p.get("minor")]
    tracks = who.get("tracks") or {}
    L = [T("- Speakers: {n} voices told apart by timbre", "- Speakers: {n} voices told apart by timbre", n=len(main) or len(people))
         + (T(", plus {m} heard for a few seconds only", ", plus {m} heard for a few seconds only", m=len(people) - len(main)) if main and len(main) < len(people) else "")]
    for p in people:
        bits = [T("{s:.0f}s ({r:.0%})", "{s:.0f}s ({r:.0%})", s=p["seconds"], r=p["share"]),
                T("{n} turns", "{n} turns", n=p["turns"]), T("first heard at {t:.1f}s", "first heard at {t:.1f}s", t=p["first"])]
        if p.get("f0_median_hz"):
            bits.append(T("pitch about {f:.0f}Hz ({g})", "pitch about {f:.0f}Hz ({g})", f=p["f0_median_hz"],
                          g=GENDER_ZH.get(p.get("gender_hint"), T("gender unclear", "gender unclear"))))
        if tracks.get(p["id"]):
            bits.append(f"`stems/{tracks[p['id']]}`")
        L.append(f"  - {speaker_label(b, p['id'])}{_colon()}" + T("，", ", ").join(bits))
    ov = who.get("overlaps") or []
    if ov:
        L.append(T("  - Two people talk at once in {n} places ({t}); those stay in both speakers' tracks",
                   "  - Two people talk at once in {n} places ({t}); those stay in both speakers' tracks",
                   n=len(ov), t=T("、", ", ").join(_span(a, z) for a, z in ov[:4]) + ("…" if len(ov) > 4 else "")))
    L.append(T("  - Two people with similar voices may be merged, and one person changing tone may be split; listen to the tracks when the head count matters",
               "  - Two people with similar voices may be merged, and one person changing tone may be split; listen to the tracks when the head count matters"))
    return L


def _edit_md(b: dict) -> list[str]:
    s = b["summary"]
    edit = next((x for x in s.get("aspects") or [] if x.startswith(T("Edit", "Edit"))), "")
    trans = join(f"{TRANS_ZH[k] if k in TRANS_ZH else k}×{v}" for k, v in s["transitions"].items() if k != "start")
    how = str(((b.get("review_aspects") or {}).get("editing") or {}).get("editing") or "")
    L = [T("- Cut in the order and lengths of the shot list", "- Cut in the order and lengths of the shot list")]
    if how:
        L.append(T("- Approach: {h}", "- Approach: {h}", h=how))
    L.append(T("- Rhythm: {e}", "- Rhythm: {e}", e=edit.split(T("：", ": "), 1)[-1] if edit else T("{a}s per shot", "{a}s per shot", a=f"{float(s['avg_shot_s']):.1f}"))
             + (T("; transitions {t}", "; transitions {t}", t=trans) if trans else ""))
    # every transition that is more than a cut: where, what kind, which way, how long
    fx = [(r, r["transition"]) for r in b.get("shots", []) if (r.get("transition") or {}).get("type") not in (None, "cut", "jump")]
    if fx:
        L += ["", T("**Transitions**", "**Transitions**")]
        L += _table([T("Time", "Time"), T("Into shot", "Into shot"), T("Transition", "Transition")],
                    [[_span(tr.get("start"), tr.get("end")), f"#{r['index']}", transition_text(tr)] for r, tr in fx],
                    fold_title=T("all {n}", "all {n}", n=len(fx)))
    return L


def _units_needed(b: dict) -> bool:
    """Shots a video model has to make (generated, or driven from the source motion)."""
    p = b.get("production_plan") or {}
    return bool(p.get("units") or p.get("drive"))


def _plan_md(b: dict) -> list[str]:
    """The remake as one section: a short checklist, then the detail of each step in the same order."""
    from .production import report_parts

    plan = b.get("production_plan") or {}
    parts = report_parts(plan) if plan else {}
    chosen = playbook.model_chosen(b)
    if not chosen:  # generation units, prompts and calls belong to a model the user has not picked yet
        for k in ("units", "pre", "drive"):
            parts.pop(k, None)
    steps: list[str] = []
    subs: list[str] = []

    def sub(title: str, body: list[str]) -> None:
        subs.extend(["", f"### {title}", ""] + body)

    steps.append(T("**Plan the content**: write your script on the narrative line under “Content and structure”",
                   "**Plan the content**: write your script on the narrative line under “Content and structure”")
                 if narrative.beats(b) else
                 T("**Plan the content**: go through the shot list, note what each part says, then write your own version",
                   "**Plan the content**: go through the shot list, note what each part says, then write your own version"))
    mats = _materials_md(b)
    if mats:
        steps.append(T("**Collect material**: see “What to prepare” below", "**Collect material**: see “What to prepare” below"))
        sub(T("What to prepare", "What to prepare"), mats)
    shoot = plan.get("shoot") or []
    if parts.get("shoot"):
        steps.append(T("**Shoot**: {sc} scenes, {st} camera setups, see “Shoot” below", "**Shoot**: {sc} scenes, {st} camera setups, see “Shoot” below",
                       sc=len(shoot), st=sum(len(x.get("setups") or []) for x in shoot)))
        body = list(parts["shoot"])
        sp = b.get("shooting_plan") or {}
        if sp.get("gear") and not ((b.get("review_aspects") or {}).get("lighting") or {}).get("lighting_overall"):
            body += [T("Gear (inferred from the measured light):", "Gear (inferred from the measured light):")] + [f"- {g}" for g in sp["gear"]]
        sub(T("Shoot", "Shoot"), body)
    if parts.get("units"):
        steps.append(T("**Generate**: {c} generation{s}, see “AI generation” below", "**Generate**: {c} generation{s}, see “AI generation” below",
                       c=plan.get("calls") or len(plan["units"]), s="" if (plan.get("calls") or 1) == 1 else "s"))
        pre = parts.get("pre", [])
        if pre:  # grouping rules, the model's prompt conventions, the input primer: needed when writing prompts, not to follow the steps
            # local patch: precompute the summary so the f-string stays single-quoted
            # (the apostrophe in "model's" breaks f-string parsing on Python <= 3.11)
            _pre_summary = html.escape(T("Before writing prompts: grouping, the model's conventions, what it takes as input", "Before writing prompts: grouping, the model's conventions, what it takes as input"))
            pre = ["", f'<details class="ref"><summary>{_pre_summary}</summary>', ""] + pre + ["", "</details>", ""]
        m = plan.get("model_name") or T("the video model", "the video model")
        drafts = [u["id"] for u in plan.get("units") or [] if u["id"] not in (plan.get("prompts") or {})]
        shaped = drafts and all(u.get("draft_format") for u in plan["units"] if u["id"] in drafts)
        tip = ((T("> ⚠️ {u}: the prompts are the tool's drafts, already in {m}'s layout. Check them against the model's conventions and good "
                  "prompts for similar shots, then put the finals into `remake/prompts.json` and have the agent check the format.",
                  "> ⚠️ {u}: the prompts are the tool's drafts, already in {m}'s layout. Check them against the model's conventions and good "
                  "prompts for similar shots, then put the finals into `remake/prompts.json` and have the agent check the format.",
                  u=join(drafts), m=m) if shaped else
                T("> ⚠️ {u}: the prompts are still generic drafts. Rewrite them in {m}'s official format (or have the agent write them with that model's "
                  "prompting skill) into `remake/prompts.json`, numbering images in the unit's reference order, and have the agent check the format.",
                  "> ⚠️ {u}: the prompts are still generic drafts. Rewrite them in {m}'s official format (or have the agent write them with that model's "
                  "prompting skill) into `remake/prompts.json`, numbering images in the unit's reference order, and have the agent check the format.",
                  u=join(drafts), m=m)) if drafts else "")
        n_calls = plan.get("calls") or len(plan["units"])
        sub(T("AI generation", "AI generation"), [T("**{c} generation{p}, {s:.0f} s in total**", "**{c} generation{p}, {s:.0f} s in total**", c=n_calls, p="" if n_calls == 1 else "s",
                                              s=sum(float(u.get("duration") or 0) for u in plan["units"])), ""] + ([tip, ""] if tip else []) + parts["units"] + pre)
    if parts.get("drive"):
        steps.append(T("**Motion drive**: the dance / action shots are driven from the source, see “Motion drive” below", "**Motion drive**: the dance / action shots are driven from the source, see “Motion drive” below"))
        sub(T("Motion drive", "Motion drive"), parts["drive"])
    for key, title, step in (("code", T("Code build", "Code build"), T("**Screen and motion graphics**: see “Code build” below", "**Screen and motion graphics**: see “Code build” below")),
                             ("local", T("Local rebuild", "Local rebuild"), T("**Stills / moves**: see “Local rebuild” below", "**Stills / moves**: see “Local rebuild” below")),
                             ("footage", T("Film / TV source", "Film / TV source"), T("**Film / TV clips**: see “Film / TV source” below", "**Film / TV clips**: see “Film / TV source” below"))):
        if parts.get(key):
            steps.append(step)
            sub(title, parts[key])
    acting = _acting_md(b)
    if acting:
        steps.append(T("**Acting and emotion**: each shot's expression, movement and delivery, see “Acting and emotion” below",
                       "**Acting and emotion**: each shot's expression, movement and delivery, see “Acting and emotion” below"))
        sub(T("Acting and emotion", "Acting and emotion"), acting)
    steps.append(T("**Edit**: see “Edit” below", "**Edit**: see “Edit” below"))
    sub(T("Edit", "Edit"), _edit_md(b))
    files = ((b.get("packaging") or {}).get("files") or {})
    if _overlay_kinds(b):
        steps.append(T("**Packaging**: ", "**Packaging**: ")
                     + (T("the subtitle file `{f}` imports straight into an editor; ", "the subtitle file `{f}` imports straight into an editor; ", f=next(iter(files.values()))) if files else "")
                     + T("styles and timeline under “Packaging layer”", "styles and timeline under “Packaging layer”"))
    if (b.get("audio") or {}).get("has_audio"):
        steps.append(T("**Sound**: see “Sound”; every effect can be played first", "**Sound**: see “Sound”; every effect can be played first"))
    steps.append(T("**Compare**: watch yours next to the original: shot lengths, subtitle positions, where the music comes in and drops",
                   "**Compare**: watch yours next to the original: shot lengths, subtitle positions, where the music comes in and drops"))
    from .production import model_facts

    head = ["", T("# Part two · Remake plan", "# Part two · Remake plan"), ""]
    if chosen and plan.get("units"):
        from .generation import check_lines

        it = b.get("intent") or {}
        head += [T("Planned for **{m}**: {f}. Name another model and the split, lengths and prompts are redone for it.",
                   "Planned for **{m}**: {f}. Name another model and the split, lengths and prompts are redone for it.",
                   m=plan.get("model_name") or plan.get("model"), f=model_facts(plan.get("model"), source=False)), ""]
        head += [T("- Swap: {f} → {t}", "- Swap: {f} → {t}", f=x["from"] or "—", t=x["to"] or T("the reference image", "the reference image"))
                 + (T(" (with image)", " (with image)") if x.get("image") else "") for x in it.get("swaps") or []]
        must = [c for c in plan.get("checks") or [] if c["level"] == "error"]  # warnings are for the agent, printed by `plan`
        head += ([""] + [T("**Fix before generating**", "**Fix before generating**"), ""] + check_lines(must) if must else []) + [""]
    elif _units_needed(b):
        head += [T("> No video model chosen yet. How the AI shots are grouped, how long one call can be, whether the source can be fed as a "
                   "reference and how prompts are written all differ by model, so this part is planned for the model you will use: tell the "
                   "agent which model or platform (Seedance, Kling, Veo, Hailuo…); it looks the model up and fills this in.",
                   "> No video model chosen yet. How the AI shots are grouped, how long one call can be, whether the source can be fed as a "
                   "reference and how prompts are written all differ by model, so this part is planned for the model you will use: tell the "
                   "agent which model or platform (Seedance, Kling, Veo, Hailuo…); it looks the model up and fills this in."), ""]
    head += [T("## Remake it yourself: do it in this order", "## Remake it yourself: do it in this order"), "",
             T("Copy the method and the rhythm, not the pictures: keep what each part does and fill it with your own content and material.",
               "Copy the method and the rhythm, not the pictures: keep what each part does and fill it with your own content and material."), ""]
    guide = playbook.md(b)
    if guide:
        return head + guide + subs
    return head + [f"{i}. {x}" for i, x in enumerate(steps, 1)] + subs


def _acting_md(b: dict) -> list[str]:
    """Who acts in which shot, with what emotion, face, body and voice, and how to get it in a remake."""
    rows, kinds = performance.table(b)
    if not rows:
        return []
    L = [T("In a prompt, describe the visible expression and movement rather than words like “happy” or “sad”, and keep it smaller rather "
           "than bigger (strong emotion words tend to give mask faces and forced smiles); get the expression right in the first frame; "
           "for shots with lines, make the voice with its delivery first and let the picture act to it. For generated shots the Face and "
           "Movement below are already in the generation-unit prompts.",
           "In a prompt, describe the visible expression and movement rather than words like “happy” or “sad”, and keep it smaller rather "
           "than bigger (strong emotion words tend to give mask faces and forced smiles); get the expression right in the first frame; "
           "for shots with lines, make the voice with its delivery first and let the picture act to it. For generated shots the Face and "
           "Movement below are already in the generation-unit prompts."), ""]
    L += _table([T("Shot", "Shot"), T("Who", "Who"), T("Emotion (strength)", "Emotion (strength)"), T("Face", "Face"), T("Movement / change", "Movement / change"),
                 T("Delivery", "Delivery"), T("How to get it", "How to get it")], rows, fold_title=T("all {n} shots", "all {n} shots", n=len(rows)))
    L += [""] + [f"- **{performance.ROUTE_ZH[k]}**{_colon()}{performance.route_text(k)}" for k in kinds]
    return L


def _content_md(b: dict, user: bool = False) -> list[str]:
    """user=True: the summary and hook are already at the top of the reader's report."""
    w = b.get("whole_video_vlm") or {}
    lines = entities.script(b)
    L = ["", T("## Content and structure", "## Content and structure"), ""]
    if not w and not lines:
        has_pack = bool(_overlay_kinds(b))
        if narrative.beats(b):
            L.append(T("- The narrative line below comes from reading each shot; the lines were not transcribed separately, subtitle text is under “Packaging layer”",
                       "- The narrative line below comes from reading each shot; the lines were not transcribed separately, subtitle text is under “Packaging layer”")
                     if has_pack else
                     T("- The narrative line below comes from reading each shot; no spoken dialogue or overlaid subtitles",
                       "- The narrative line below comes from reading each shot; no spoken dialogue or overlaid subtitles"))
        else:
            L.append(T("- The whole video's content was not analysed this time (needs AI image reading); subtitle text is under “Packaging layer”",
                       "- The whole video's content was not analysed this time (needs AI image reading); subtitle text is under “Packaging layer”")
                     if has_pack else
                     T("- The whole video's content was not analysed this time (needs AI image reading)",
                       "- The whole video's content was not analysed this time (needs AI image reading)"))
        return L + _narrative_md(b)
    if w.get("summary") and not user:
        L.append(T("- Summary: {s}", "- Summary: {s}", s=w["summary"]))
    bits = []
    if w.get("format"):
        bits.append(T("format: {f}", "format: {f}", f=w["format"]))
    if w.get("hook") and not user:
        bits.append(T("hook: {h}", "hook: {h}", h=w["hook"]))
    if bits:
        L.append("- " + semi().join(bits))
    if w.get("overall_production") and not user:
        L.append(T("- Overall production: {o}", "- Overall production: {o}", o=w["overall_production"]))
    segs = [sg for sg in (w.get("segments") or []) if isinstance(sg, dict)][:30]
    if segs:
        L += ["", T("**Structure**", "**Structure**")]
        L += _table([T("Time", "Time"), T("Beat", "Beat"), T("Copy", "Copy"), T("Audio", "Audio")],
                    [[_span(sg.get("start"), sg.get("end")), sg.get("beat", ""), sg.get("copy", ""), sg.get("audio", "")] for sg in segs])
    L += _narrative_md(b)
    if lines:
        n = w.get("narration") or {}
        head = T("**Script**", "**Script**")
        if n.get("type") and n.get("type") != "none":
            head += T("（{t}{v}）", " ({t}{v})", t=NARR_ZH.get(n["type"], n["type"]), v=(T("，", ", ") + n["voice"]) if n.get("voice") else "")
        if lines[0].get("source") == "asr":
            head += T(" (local speech recognition, unchecked; trust on-screen subtitles for names and homophones)", " (local speech recognition, unchecked; trust on-screen subtitles for names and homophones)")
        L += ["", head]
        tone = any(ln.get("delivery") for ln in lines)
        L += _table([T("Time", "Time"), T("Who", "Who"), T("Line", "Line"), *([T("Delivery", "Delivery")] if tone else [])],
                    [[_span(ln["start"], ln["end"]), ln["speaker"] or T("narration", "narration"), ln["text"], *([ln.get("delivery") or "—"] if tone else [])]
                     for ln in lines], fold_title=T("all {n} lines", "all {n} lines", n=len(lines)))
        if any(ln.get("voice") for ln in lines) and lines[0].get("source") == "asr":
            L.append(T("- The “Who” column is filled from the voices separated by timbre; each one's own track is under “Sound”",
                       "- The “Who” column is filled from the voices separated by timbre; each one's own track is under “Sound”"))
    return L


def _narrative_md(b: dict) -> list[str]:
    """The story as a sequence of jobs (hook, information, conclusion ...), each with the point it makes."""
    steps = narrative.beats(b)
    if not steps:
        return ["", T("- No narrative line this time (what each shot is doing in the story needs AI image reading); the “Picture” column of the shot list is a start",
                      "- No narrative line this time (what each shot is doing in the story needs AI image reading); the “Picture” column of the shot list is a start")]
    L = ["", T("**Narrative line**", "**Narrative line**"), "",
         T("Keep this line in a remake: same order, same job at each step, with the point refilled from your own cases, numbers and material, so it is more than a change of subject.",
           "Keep this line in a remake: same order, same job at each step, with the point refilled from your own cases, numbers and material, so it is more than a change of subject.")]
    L += _table([T("Time", "Time"), T("Shots", "Shots"), T("Job", "Job"), T("What it says", "What it says")],
                [[_span(s["start"], s["end"]), _shots_str(s["shots"]), s["role_zh"] or "—", _points(s["points"])] for s in steps])
    return L


def _cast_md(b: dict) -> list[str]:
    c = entities.cast(b)
    has_reader = bool(((b.get("analysis") or {}).get("vlm") or {}).get("used") or (b.get("analysis") or {}).get("review"))
    non_char_only = bool(b.get("shots")) and all(r["base"]["label"] in ("code_render", "screen_capture") for r in b.get("shots", []))
    if has_reader and non_char_only and not (c["characters"] or c["scenes"] or c["props"] or c.get("style")):
        return []
    L = ["", T("## Cast, scenes and props", "## Cast, scenes and props"), ""]
    if c.get("style"):
        L.append(T("- **Visual style**: {s}", "- **Visual style**: {s}", s=c["style"]))
        L.append("")
    if c["characters"]:
        L += _table([T("Id", "Id"), T("Name", "Name"), T("Kind", "Kind"), T("Look", "Look"), T("Role", "Role"), T("Voice", "Voice"), T("Shots", "Shots")],
                    [[ch["id"], ch["name"], entities.KIND_ZH.get(ch["kind"], ch["kind"]), ch["look"], ch["role"], ch["voice"], _shots_str(ch["shots"])] for ch in c["characters"]])
        rec_names = [ch["name"] for ch in c["characters"] if ch.get("name") and len(ch.get("shots") or []) >= 2]
        if len(c["characters"]) >= 2 and not rec_names:
            L += ["", T("- Cast structure: each shot features a distinct one-off character (anthology / montage); generate frames independently per shot without cross-shot face locking",
                        "- Cast structure: each shot features a distinct one-off character (anthology / montage); generate frames independently per shot without cross-shot face locking")]
        elif rec_names:
            L += ["", T("- Character consistency: {n} appear across multiple shots; lock an anchor image first and feed it as reference in later shots",
                        "- Character consistency: {n} appear across multiple shots; lock an anchor image first and feed it as reference in later shots", n=join(rec_names[:5]))]
    else:
        L.append(T("- No cast extracted this time (needs AI image reading)",
                   "- No cast extracted this time (needs AI image reading)")
                 + (T("; shots where the face detector saw a face (person or character): {s}", "; shots where the face detector saw a face (person or character): {s}", s=_shots_str(c["face_shots"])) if c["face_shots"] else ""))
    if c["scenes"]:
        L += ["", T("**Scenes**", "**Scenes**")]
        L += _table([T("Scene", "Scene"), T("Where", "Where"), T("When", "When"), T("Set / light", "Set / light"), T("Shots", "Shots")],
                    [[sc["id"], sc["where"], sc["when"], sc["look"], _shots_str(sc["shots"])] for sc in c["scenes"]])
    if c["props"]:
        L += ["", T("**Props / products / logos**", "**Props / products / logos**"), ""]
        for p in c["props"]:
            L.append(f"- {p['name']}" + (T(" (shots {s})", " (shots {s})", s=_shots_str(p["shots"])) if p["shots"] else "") + (f"{_colon()}{p['note']}" if p.get("note") else ""))
    return L


_RE_RULE_ID = re.compile(r"（[A-Z]\d\d[^）]*）|\([A-Z]\d\d[^)]*\)")


def _plain_how(h: str) -> str:
    """Remake hints come from the plan, which also feeds the capsule-cinema integration: drop rule ids from what users read."""
    return _RE_RULE_ID.sub("", h or "").strip()


def _audio_md(b: dict) -> list[str]:
    a = b.get("audio", {})
    L = ["", T("## Sound", "## Sound"), ""]
    if not a.get("has_audio"):
        L.append(T("- No audio track", "- No audio track"))
        return L
    w = b.get("whole_video_vlm") or {}
    src = b.get("sound_sources") or {}
    tracks = {t["track"]: t for t in (b.get("audio_plan") or {}).get("plan", [])}
    basis: list[str] = ["![audio](audio.png)", ""]  # measurements and evidence, folded under the plain answer
    basis.append(T("- Loudness {r} dBFS, peak {p} dBFS", "- Loudness {r} dBFS, peak {p} dBFS", r=a.get("rms_dbfs"), p=a.get("peak_dbfs")))
    if w.get("mix"):
        basis.append(T("- Mix: {m}", "- Mix: {m}", m=w["mix"]))
    pc = b.get("per_clip_audio") or {}
    if pc.get("ratio") is not None:
        basis.append("- " + (T("each clip carries its own sound (background jumps {a}dB at cuts vs {w}dB within shots)", "each clip carries its own sound (background jumps {a}dB at cuts vs {w}dB within shots)", a=pc["at_cuts_db"], w=pc["within_shots_db"])
                             if pc.get("resets_at_cuts") else
                             T("sound runs across cuts, laid in post as one bed (background changes {a}dB at cuts vs {w}dB within shots)", "sound runs across cuts, laid in post as one bed (background changes {a}dB at cuts vs {w}dB within shots)", a=pc["at_cuts_db"], w=pc["within_shots_db"])))

    def _source_lines(k: str, title: str) -> list[str]:
        """The source in one line; its odds, evidence and how to confirm go to the folded basis."""
        v = src.get(k) or {}
        if not v:
            return []
        names = {"voice": VOICE_ZH, "music": MUSIC_ZH, "sfx": SFX_ZH}[k]
        probs = T("，", ", ").join(f"{names.get(kk, kk)} {vv:.0%}" for kk, vv in sorted(v["probs"].items(), key=lambda kv: -kv[1])[:3])
        basis.append(f"- {title}{_colon()}{v['source_zh']}（{probs}）" if lang() == "zh" else f"- {title}: {v['source_zh']} ({probs})")
        basis.extend(f"  - {e}" for e in v.get("evidence", [])[:4])
        basis.extend(T("  - How to confirm: {h}", "  - How to confirm: {h}", h=h) for h in v.get("how_to_confirm", [])[:2])
        return [T("- Source: {s}", "- Source: {s}", s=v["source_zh"])]

    # voice
    v = a.get("voice", {})
    n = w.get("narration") or {}
    who = _speakers_md(b)
    if v.get("present") or who or (b.get("speech") or {}).get("lines"):
        L += [T("**Voice**", "**Voice**"), ""]
        bits = []
        if n.get("type") and n["type"] != "none":
            bits.append(NARR_ZH.get(n["type"], n["type"]) + (T("，{v}", ", {v}", v=n["voice"]) if n.get("voice") else "") + (T("，{s}", ", {s}", s=n["style"]) if n.get("style") else ""))
        if v.get("gender_hint") in GENDER_ZH:
            bits.append(GENDER_ZH[v["gender_hint"]])
        if v.get("sung"):
            bits.append(T("sung", "sung"))
        if bits:
            L.append("- " + semi().join(bits))
        if v.get("f0_median_hz"):
            basis.append(T("- Voice on {r:.0%} of the duration, pitch about {f}Hz", "- Voice on {r:.0%} of the duration, pitch about {f}Hz", r=v.get("ratio", 0), f=v["f0_median_hz"]))
        L += who
        L += _source_lines("voice", T("Voice source", "Voice source"))
        vs = (src.get("voice") or {}).get("source")
        if vs in _USER_VOICE_HOW:
            L.append(T("- Remake: {h}", "- Remake: {h}", h=_USER_VOICE_HOW[vs]))
        elif tracks.get("voice"):
            L.append(T("- Remake: {h}", "- Remake: {h}", h=_plain_how(tracks["voice"]["how"])))
        L.append("")

    # music
    mu = a.get("music", {})
    vm = w.get("music") or {}
    if mu.get("present") or vm.get("present"):
        L += [T("**Music**", "**Music**"), ""]
        if vm.get("song_guess"):
            L.append(T("- Song: {s}", "- Song: {s}", s=vm["song_guess"]))
        desc = [x for x in (vm.get("style"), vm.get("genre"), vm.get("mood")) if x]
        if vm.get("instruments"):
            desc.append(join(vm["instruments"][:5]))
        if vm.get("has_vocals") is not None:
            desc.append(T("with vocals", "with vocals") if vm.get("has_vocals") else T("instrumental", "instrumental"))
        if desc:
            L.append(T("- Style: ", "- Style: ") + semi().join(desc))
        if vm.get("lyrics_excerpt"):
            L.append(T("- Lyrics: {l}", "- Lyrics: {l}", l=str(vm["lyrics_excerpt"])[:120])
                     + (T(" (the lyrics describe the video itself)", " (the lyrics describe the video itself)") if vm.get("lyrics_match_content") else ""))
        tempo = []
        if mu.get("no_beat"):
            tempo.append(T("no clear beat", "no clear beat"))
        if mu.get("tempo_bpm"):
            tempo.append(f"{mu['tempo_bpm']:.0f} BPM")
        key = mu.get("key") or {}
        if key:
            tempo.append(f"{key.get('tonic')} {key.get('mode')}")
        if a.get("beat_synced_edit"):
            tempo.append(T("cuts land on the beat", "cuts land on the beat"))
        ending = vm.get("ending") or (src.get("music") or {}).get("ending")
        if ending:
            tempo.append(T("ending: {e}", "ending: {e}", e=ENDING_ZH.get(ending, ending)))
        if tempo:
            L.append(T("- Tempo: ", "- Tempo: ") + semi().join(tempo))
        detail = []
        if mu.get("tempo_alternatives"):
            detail.append(T("tempo may also be {alt} BPM", "tempo may also be {alt} BPM", alt="/".join(str(t) for t in mu["tempo_alternatives"])))
        if mu.get("present"):
            detail.append(T("music on {r:.0%} of the duration ({s}–{e}s)", "music on {r:.0%} of the duration ({s}–{e}s)", r=mu.get("ratio", 0), s=mu.get("start"), e=mu.get("end")))
        if mu.get("section_changes"):
            detail.append(T("section changes at {p}", "section changes at {p}", p=", ".join(str(t) + "s" for t in mu["section_changes"][:8])))
        if "cuts_on_beat_ratio" in a:
            detail.append(T("{r:.0%} of cuts land on a beat (chance: about {c:.0%})", "{r:.0%} of cuts land on a beat (chance: about {c:.0%})", r=a["cuts_on_beat_ratio"], c=a["cuts_on_beat_chance"]))
        if detail:
            basis.append("- " + semi().join(detail))
        L += _source_lines("music", T("Music source", "Music source"))
        if tracks.get("music"):
            L.append(T("- Remake: {h}", "- Remake: {h}", h=_plain_how(tracks["music"]["how"])))
        L.append("")
    elif mu.get("steady_tone"):
        L += [T("**Held tone**", "**Held tone**"), "",
              T("- Not music: one held pitch (about {hz:.0f} Hz), like a test tone, a beep or mains hum",
                "- Not music: one held pitch (about {hz:.0f} Hz), like a test tone, a beep or mains hum", hz=mu["steady_tone"]["hz"]), ""]

    # sfx: only when there are some, one playable row per distinct sound
    sfx = (b.get("audio_plan") or {}).get("sfx_merged", [])
    all_groups = (b.get("audio_plan") or {}).get("sfx_groups") or []
    groups = [g for g in all_groups if not g.get("in_scene")]

    def group_rows(gs: list[dict]) -> list[list]:
        rows = []
        for k, g in enumerate(gs, 1):
            mem = [e for e in sfx if e.get("group") == g["id"]]
            on = list(dict.fromkeys(x for x in (((e.get("on") or {}).get("what") or (T("cut", "cut") if e.get("sync_with_visual") else "")) for e in mem) if x))
            clip = g.get("clip") or next((e.get("clip") for e in mem if e.get("clip")), None)
            rows.append([f"F{k}", f"[{T('listen', 'listen')}]({clip})" if clip else "—", g.get("type") or "—", g["count"],
                         join(f"{t:.1f}s" for t in g["times"]), semi().join(on[:3]) or "—"])
        return rows

    if groups:
        n_add = sum(g["count"] for g in groups)
        count = T("{n} hits, {k} distinct sounds", "{n} hits, {k} distinct sounds", n=n_add, k=len(groups)) if len(groups) < n_add else str(n_add)
        L += [T("**Sound effects** ({c})", "**Sound effects** ({c})", c=count)]
        L += _table([T("Sound", "Sound"), T("Listen", "Listen"), T("Type", "Type"), T("Times used", "Times used"), T("At", "At"), T("On screen", "On screen")],
                    group_rows(groups), fold_title=T("all {n} distinct effects (with audio)", "all {n} distinct effects (with audio)", n=len(groups)))
        L += ["", T("- Remake: play each sound, find a similar one in your editor's library and place it at the times under “At”",
                    "- Remake: play each sound, find a similar one in your editor's library and place it at the times under “At”"), ""]
    elif sfx and not all_groups:
        has_clip = any(e.get("clip") for e in sfx)
        rows = []
        for e in sfx[:60]:
            on = (e.get("on") or {}).get("what") or e.get("sync_with", T("cut", "cut") if e.get("sync_with_visual") else "")
            clip = [f"[{T('listen', 'listen')}]({e['clip']})" if e.get("clip") else "—"] if has_clip else []
            rows.append([f"{float(e.get('t', 0)):.2f}s", *clip, e.get("type", ""), e.get("description", "") or e.get("anchor", ""), on])
        L += [T("**Sound effects** ({n})", "**Sound effects** ({n})", n=len(sfx))]
        L += _table([T("Time", "Time"), *([T("Listen", "Listen")] if has_clip else []), T("Type", "Type"), T("Description", "Description"), T("On screen", "On screen")], rows,
                    fold_title=T("all {n} sound effects", "all {n} sound effects", n=len(rows)))
        _source_lines("sfx", T("Effects source", "Effects source"))
        L += ["", T("- Remake: take a similar effect from your editor's library and place it at that time", "- Remake: take a similar effect from your editor's library and place it at that time"), ""]

    amb = w.get("ambience") or (tracks.get("ambience") or {}).get("what")
    if amb:
        basis.append(T("- Ambience: {a}", "- Ambience: {a}", a=amb))
    if (b.get("audio_plan") or {}).get("mix"):
        L += [T("**Mix**", "**Mix**"), "", f"- {b['audio_plan']['mix']}", ""]
    if (b.get("stems") or {}).get("ok") and _stem_tracks(b):
        L += [T("**Listen to the tracks**", "**Listen to the tracks**"), "", _STEMS_MARK, ""]
    L += [f'<details class="ref"><summary>{html.escape(T("Sound measurements and evidence", "Sound measurements and evidence"))}</summary>', ""] + basis + ["", "</details>"]
    return L


def _visual_md(b: dict, user: bool = False) -> list[str]:
    return aspects.report_md(b, user=user)


def packaging_md(b: dict) -> list[str]:
    """Editing package: subtitles / styled text / titles / labels / stickers and the sound effects that land on them."""
    pack = b.get("packaging")
    if not pack:
        return []
    cues = [c for c in pack.get("text_cues", []) if c["kind"] != "scene" and not c.get("part_of_picture")]
    stickers = [st for st in pack.get("stickers", []) if not st.get("in_picture")]
    if not cues and not stickers and not pack.get("vlm_text_effects"):
        return []
    L = ["", T("## Packaging layer (subtitles / styled text / stickers / sound-effect hits)", "## Packaging layer (subtitles / styled text / stickers / sound-effect hits)"), ""]
    for line in pack.get("summary_zh") or []:
        L.append(f"- {line}")
    if cues:
        sfx_by_ref: dict[str, list[str]] = {}
        for e in [x for x in (b.get("audio_plan") or {}).get("sfx_merged", []) if not x.get("in_scene")]:  # the picture's own sound is not a cue
            ref = (e.get("on") or {}).get("ref")
            if ref:
                sfx_by_ref.setdefault(ref, []).append(str(e.get("type", "")))
        rows = []
        for c in sorted(cues, key=lambda c: c["t0"])[:120]:
            anim = " / ".join(x for x in (ANIM_ZH.get((c.get("anim_in") or {}).get("kind"), ""), ANIM_ZH.get((c.get("anim_out") or {}).get("kind"), "")) if x)
            if c.get("mid_motion"):
                anim += T(" (bounces / changes colour midway)", " (bounces / changes colour midway)")
            kind = c["kind_zh"] + (T(" · follows an object", " · follows an object") if c.get("follows") else "")
            rows.append([f"{c['t0']:.2f}–{c['t1']:.2f}s", kind, " ⏎ ".join(cue_rows(c))[:40], c.get("style_zh", ""), anim or "—", join(sfx_by_ref.get(c["id"], [])) or "—"])
        L += _table([T("Time", "Time"), T("Kind", "Kind"), T("Text", "Text"), T("Style", "Style"), T("In / out", "In / out"), T("SFX", "SFX")], rows,
                    fold_title=T("text timeline ({n} rows)", "text timeline ({n} rows)", n=len(rows)), fold_over=0)
    if stickers:
        rows = []
        for st in stickers:
            where = (T("x{0:.0%} y{1:.0%} w{2:.0%} h{3:.0%}", "x{0:.0%} y{1:.0%} w{2:.0%} h{3:.0%}").format(*st["bbox"]) if st.get("bbox") else (st.get("where") or "—"))
            dyn = (T("loops every {p:.2f}s", "loops every {p:.2f}s", p=st["loop_period_s"]) if st.get("looping")
                   else (T("animated", "animated") if st.get("animated") else T("static", "static")))
            why = []
            if st.get("crosses_cut"):
                why.append(T("unchanged across a cut", "unchanged across a cut"))
            if st.get("disappears_mid_shot"):
                why.append(T("appears and disappears mid-shot", "appears and disappears mid-shot"))
            conf = CONF_ZH.get(st.get("confidence"), st.get("confidence", "")) + (T("（{w}）", " ({w})", w=join(why)) if why else "")
            rows.append([f"{st['t0']:.2f}–{st['t1']:.2f}s", st["kind_zh"], where, dyn, conf, f"![{st['id']}]({st['image']})" if st.get("image") else "—"])
        L += ["", T("**Stickers / GIFs / picture-in-picture**", "**Stickers / GIFs / picture-in-picture**")]
        L += _table([T("Time", "Time"), T("Kind", "Kind"), T("Position", "Position"), T("Motion", "Motion"), T("Confidence", "Confidence"), T("Crop", "Crop")], rows)
        dropped = [st for st in pack.get("stickers", []) if st.get("in_picture")]
        if dropped:
            L.append(T("- {n} more things that pop up in the picture were not counted as stickers (elements appear on their own in 3D / animation / layout shots)",
                       "- {n} more things that pop up in the picture were not counted as stickers (elements appear on their own in 3D / animation / layout shots)", n=len(dropped)))
    anchored = sorted((e for e in cues + stickers if e.get("anchor")), key=lambda e: e["t0"])
    if anchored:
        rows = [[f"{e['t0']:.2f}s", layer_name(e), anchor_text(e["anchor"])] for e in anchored[:80]]
        L += _table([T("Time", "Time"), T("Layer", "Layer"), T("Spoken line", "Spoken line")], rows,
                    fold_title=T("placed by spoken line ({n}; with new wording place each on its line, not the old second)", "placed by spoken line ({n}; with new wording place each on its line, not the old second)", n=len(anchored)))
    if pack.get("vlm_text_effects"):
        fx = pack["vlm_text_effects"][:20]
        L += ["", f"<details class=\"ref\"><summary>{html.escape(T('Text effects seen by the VLM ({n})', 'Text effects seen by the VLM ({n})', n=len(fx)))}</summary>", ""]
        for e in fx:
            L.append(f"- {e.get('t', '')}s {e.get('kind', '')}「{e.get('text', '')}」{e.get('style', '')} {e.get('animation', '')}")
        L += ["", "</details>"]
    files = pack.get("files") or {}
    rem_bits = []
    if files.get("srt"):
        rem_bits.append(T("import `{f}` into your editor and replace the words", "import `{f}` into your editor and replace the words", f=files["srt"]))
    if files.get("ass"):
        rem_bits.append(T("styled version in `{f}`", "styled version in `{f}`", f=files["ass"]))
    if stickers:
        rem_bits.append(T("find matching stickers and GIFs in an asset library", "find matching stickers and GIFs in an asset library"))
    if rem_bits:
        L += ["", T("- Remake: ", "- Remake: ") + semi().join(rem_bits)]
    return L


def _remake_md(b: dict) -> list[str]:
    s = b["summary"]
    L = production_md(b.get("production_plan") or {})
    if not L:
        L = ["", T("## Remake plan", "## Remake plan"), ""]
    guide = playbook.md(b)
    if guide:  # the hands-on steps for this kind of video, before the per-unit detail
        L = L[:3] + [T("### Step by step", "### Step by step"), ""] + guide + L[3:]
    rm = s.get("real_material") or {}
    if rm.get("shots"):
        L += ["", T("### Real material in the picture (the original files are needed)", "### Real material in the picture (the original files are needed)"), "",
              T("{n} shots, {s}s ({r:.0%}) contain real material (screen recordings, screenshots, photos, embedded video); a model cannot stand in for them:",
                "{n} shots, {s}s ({r:.0%}) contain real material (screen recordings, screenshots, photos, embedded video); a model cannot stand in for them:",
                n=len(rm["shots"]), s=rm["seconds"], r=rm["ratio"]), ""]
        L += _grouped_assets(b, lambda r: r.get("replication", {}).get("user_assets", []), with_where=True)
    if s.get("references"):
        L += ["", T("### Reference material to prepare for the remake", "### Reference material to prepare for the remake"), "",
              T("These shots were generated or filmed; the items below appear in them and should be prepared as reference images / props for the remake (they are not embedded real pixels):",
                "These shots were generated or filmed; the items below appear in them and should be prepared as reference images / props for the remake (they are not embedded real pixels):"), ""]
        L += _grouped_assets(b, lambda r: (r.get("material") or {}).get("references", []), with_where=False)
    acting = _acting_md(b)
    if acting:
        L += ["", T("### Acting and emotion", "### Acting and emotion"), ""] + acting
    return L


def _grouped_assets(b: dict, items, with_where: bool) -> list[str]:
    """One line per kind of material, with the shots and seconds it covers, instead of one line per shot."""
    groups: dict[tuple, dict] = {}
    for r in b["shots"]:
        for a in items(r):
            key = (a.get("kind_zh") or a.get("kind"), a.get("where", "") if with_where else "", a.get("description") or "")
            g = groups.setdefault(key, {"shots": [], "s": 0.0})
            if r["index"] not in g["shots"]:
                g["shots"].append(r["index"]); g["s"] += r["duration"]
    return [T("- **{k}**{w}{d}: shots {sh}, {s:.1f}s in all", "- **{k}**{w}{d}: shots {sh}, {s:.1f}s in all",
              k=k, w=(T("（{w}）", " ({w})", w=w) if w else ""), d=(T("，", ", ") + d if d else ""), sh=shot_ids(g["shots"]), s=g["s"])
            for (k, w, d), g in groups.items()]


def _clock(t: float) -> str:
    """0:07.9 — a shot list needs tenths, not milliseconds."""
    m, s = divmod(round(max(0.0, t), 1), 60)  # round to tenths first, so 59.96 is 1:00.0, not 0:60.0
    return f"{int(m)}:{s:04.1f}"


def _shotlist_md(b: dict) -> list[str]:
    told = narrative.shot_roles(b)
    mixed = len({r["base"]["label"] for r in b["shots"]}) > 1  # one kind throughout is already said at the top
    rows = []
    for r in b["shots"]:
        base = r["base"]
        desc = shot_description(r).replace("\n", " ")
        n = told.get(r["index"]) or {}
        says = (n.get("role_zh") or "") + (_colon() if n.get("role_zh") and n.get("point") else "") + (n.get("point") or "")
        a = r.get("assets") or {}
        pic = a.get("first_frame") or a.get("sheet")  # one frame reads at thumbnail size; the contact sheet is in the appendix
        rows.append([r["index"], f"![#{r['index']}]({pic})" if pic else "—", f"{_clock(r['start'])} · {r['duration']:.1f}s", *([says[:60] + ("…" if len(says) > 60 else "") or "—"] if told else []),
                     desc[:60] + ("…" if len(desc) > 60 else "") or "—", CAMERA_ZH.get(r["features"].get("camera", "unknown"), "—"),
                     *([base["label_zh"]] if mixed else [])])
    return ["", T("## Shot list", "## Shot list")] + _table(
        ["#", T("Frame", "Frame"), T("Time", "Time"), *([T("What it says", "What it says")] if told else []),
         T("Picture", "Picture"), T("Camera", "Camera"), *([T("Made with", "Made with")] if mixed else [])], rows)


def _questions_md(b: dict) -> list[str]:
    qs = entities.open_questions(b)
    L = ["", T("## Open questions", "## Open questions"), ""]
    L += [f"- {q}" for q in qs] or [T("- Nothing needs a second look", "- Nothing needs a second look")]
    return L


def _shot_detail_md(r: dict) -> list[str]:
    base = r["base"]
    seen, measured = list(base.get("seen") or []), list(base.get("measured") or [])
    L = [f"![{r['id']}]({r['assets']['sheet']})", ""]
    # what you can check against the frames
    L.append(T("**Visible on screen** (check against the frames)", "**Visible on screen** (check against the frames)"))
    desc = shot_description(r)
    if desc:
        L.append(T("- Picture: {d}", "- Picture: {d}", d=desc))
    act = performance.of(r)
    if act:
        L.append(T("- Acting: {a}", "- Acting: {a}", a=performance.summary(act))
                 + (T("; delivery: {v}", "; delivery: {v}", v=act["voice"]) if act.get("voice") else ""))
    if base["label"] in aspects.OWN_FILMED:
        cl = aspects.shot_text(r)
        if cl:
            L.append(T("- Camera / lighting: {c}", "- Camera / lighting: {c}", c=cl))
    elif base["label"] in aspects.PHOTOGRAPHIC:
        vl = aspects.visual_shot_text(r)
        if vl:
            L.append(T("- Framing / light: {c}", "- Framing / light: {c}", c=vl))
    if base.get("scene_text"):
        L.append(T("- Text on objects in the scene (not subtitles): ", "- Text on objects in the scene (not subtitles): ") + join(base["scene_text"][:6]))
    intrinsic = base["label"] in ("code_render", "screen_capture")
    said = shot_overlay_text(r)
    from .classify import _same_words

    for tr in r.get("text", {}).get("tracks", [])[:4]:
        texts = tr["texts"]
        if isinstance(said, list) and not intrinsic:  # a reader listed the post words: the rest is in the scene line above
            texts = [t for t in texts if any(_same_words(t, str(o)) for o in said)]
            if not texts:
                continue
        kind = T("text in the picture", "text in the picture") if intrinsic else KIND_ZH.get(tr["kind"], tr["kind"])
        L.append(T("- Text track ({k}/{b}): ", "- Text track ({k}/{b}): ", k=kind, b=tr["band"]) + " / ".join(t[:40] for t in texts[:4]))
    if r.get("beats"):
        L.append(T("- Motion beats within the shot: ", "- Motion beats within the shot: ") + join(f"{t:.2f}s" for t in r["beats"]))
    L += [f"- {e}" for e in seen[:8]]
    if len(L) == 3:
        L.append(T("- No image description (no VLM or agent image review in this run)", "- No image description (no VLM or agent image review in this run)"))
    # what the tools concluded about how it was made, and on what basis
    L += ["", T("**How it was made, as inferred by the tools** (inferred, not seen)", "**How it was made, as inferred by the tools** (inferred, not seen)")]
    probs = sorted(base["probs"].items(), key=lambda kv: -kv[1])[:3]
    L.append(T("- Inference: ", "- Inference: ") + T("，", ", ").join(f"{LABEL_ZH[k]} {v:.0%}" for k, v in probs) + T("（{d}）", " ({d})", d=base["decided_by"]))
    for key, name in (("uncertain", T("To confirm", "To confirm")), ("disputed", T("Disputed", "Disputed"))):
        if base.get(key):
            L.append(f"- ⚠️ {name}{_colon()}{base[key]}")
    if base.get("image_source"):
        L.append(T("- Still source: {s}", "- Still source: {s}", s=base["image_source"]))
    L.append(T("- Material: {o}", "- Material: {o}", o=_origin(r)))
    for it in (r.get("material") or {}).get("items", []):
        if it.get("real_material") and it.get("evidence"):
            L.append(f"  - {it['kind_zh']}{_colon()}{it['evidence']}")
    if base.get("generator_guess") and base["generator_guess"] != "unknown":
        L.append(T("- Likely tool: {g}", "- Likely tool: {g}", g=base["generator_guess"]))
    if measured:
        L.append(T("- Basis (tool measurements, not necessarily visible to the eye):", "- Basis (tool measurements, not necessarily visible to the eye):"))
        L += [f"  - {e}" for e in measured[:8]]
    rep = r["replication"]
    L += ["", T("- Remake: {n}", "- Remake: {n}", n=rep["note"])]
    p = shot_prompts(r)
    if p.get("image_prompt"):
        L.append(T("  - First-frame image prompt: {p}", "  - First-frame image prompt: {p}", p=p["image_prompt"]))
    if p.get("motion_prompt"):
        L.append(T("  - Image-to-video motion prompt: {p}", "  - Image-to-video motion prompt: {p}", p=p["motion_prompt"]))
    if p.get("video_prompt"):
        L.append(T("  - Full video prompt: {p}", "  - Full video prompt: {p}", p=p["video_prompt"]))
    return L


def _appendix_md(b: dict) -> list[str]:
    L = ["", T("## Appendix", "## Appendix"), "", T("### Shot by shot", "### Shot by shot"), "",
         T("Each shot has two parts: what is visible on screen, and how the tools infer it was made (with the basis); remake prompts last. Folded by default.", "Each shot has two parts: what is visible on screen, and how the tools infer it was made (with the basis); remake prompts last. Folded by default."), ""]
    for r in b["shots"]:
        title = f"#{r['index']} {fmt_time(r['start'])}–{fmt_time(r['end'])} · {r['verdict']}"
        L += [f'<details class="ref"><summary>{html.escape(title)}</summary>', ""] + _shot_detail_md(r) + ["", "</details>", ""]
    prov = b.get("provenance", {})
    if prov.get("hints") or prov.get("encoder"):
        L += [T("### Metadata clues", "### Metadata clues"), ""]
        if prov.get("encoder"):
            L.append(T("- Encoder: `{e}`", "- Encoder: `{e}`", e=prov["encoder"]))
        for k, v in (prov.get("hints") or {}).items():
            L.append(f"- {k}{_colon()}{', '.join(v)}")
        L.append("")
    L += [T("### Notes", "### Notes"), "",
          T("- Deterministic forensics is reliable on motion, whole-frame pan/zoom, rendered texture and 24→30 fps conversion; telling live action from AI from 3D needs image reading (a VLM or an AI assistant's review), and a look at the frames yourself.",
            "- Deterministic forensics is reliable on motion, whole-frame pan/zoom, rendered texture and 24→30 fps conversion; telling live action from AI from 3D needs image reading (a VLM or an AI assistant's review), and a look at the frames yourself."),
          T("- Platform transcoding usually strips metadata; missing metadata proves nothing.", "- Platform transcoding usually strips metadata; missing metadata proves nothing."),
          T("- The full data is in `breakdown.json`; the package for models starts at `VIDEO.md`.", "- The full data is in `breakdown.json`; the package for models starts at `VIDEO.md`."), ""]
    return L


def _expand_md_marks(lines: list[str], b: dict) -> list[str]:
    out = []
    for ln in lines:
        if ln == _MIX_MARK:
            continue
        if ln == _STEMS_MARK:
            out.extend(f"- {name}{_colon()}[stems/{f}](stems/{f})" for f, name in _stem_tracks(b))
        else:
            out.append(ln)
    return out


def markdown(b: dict, credit: bool = True, html_marks: bool = False) -> str:
    # what it is and why it works, how it is told and cut, how to remake it, then the reference detail
    # part one is the breakdown (what is there and how it was made, the same whatever model you use); part two is the
    # remake, planned for one model; the reference detail closes the report
    part1 = ["", T("# Part one · Breakdown: how this video is built", "# Part one · Breakdown: how this video is built"), ""]
    from .moments import report_md as _moments_md

    L = (_head_md(b) + part1 + _highlights_md(b) + _moments_md(b) + _layers_md(b) + _content_md(b, user=True) + _shotlist_md(b)
         + _cast_md(b) + _visual_md(b, user=True) + packaging_md(b) + _audio_md(b) + _questions_md(b)
         + _plan_md(b) + _appendix_md(b))
    if not html_marks:
        L = _expand_md_marks(L, b)
    if credit:
        L += ["", "---", "", T("Made with [REA-VIDEO]({u}) · {u}", "Made with [REA-VIDEO]({u}) · {u}", u=PROJECT_URL)]
    text = re.sub(r"\[[\w.-]*agent 看图\]", "[AI 看图]", "\n".join(L))  # who reviewed it is in breakdown.json
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"


# ------------------------------------------------------------------ HTML ------------------------------------------

_RE_IMG = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)\)")
# Only these report-generated lines may pass through to HTML unchanged; labels introduced by newlines in VLM/OCR text must be escaped.
# class="ref": reference data (timelines, per-shot evidence) that stays folded when the report is printed
_RE_RAW_OK = re.compile(r'<details(?: class="ref")?><summary>[^<>]*</summary>|</details>|<!--[^<>]*-->')


def _safe_url(url: str) -> bool:
    """Links / images only to http(s) or relative paths (no javascript:, data: ...)."""
    return ":" not in url.split("/", 1)[0] or url.lower().startswith(("http://", "https://"))


# code, bold, image and link in one pass: every piece is escaped once, and no rule sees HTML another rule wrote
_RE_INLINE = re.compile(r"`([^`]+)`|\*\*(.+?)\*\*|(!?)\[([^\]]*)\]\(([^)\s]+)\)")
_RE_SEP = re.compile(r"^\|(\s*:?-+:?\s*\|)+\s*$")


def _inline(s: str) -> str:
    esc = lambda x: html.escape(x, quote=True)  # noqa: E731
    out, pos = [], 0
    for m in _RE_INLINE.finditer(s):
        out.append(esc(s[pos:m.start()]))
        pos = m.end()
        code, bold, image, text, url = m.groups()
        if code is not None:
            out.append(f"<code>{esc(code)}</code>")
        elif bold is not None:
            out.append(f"<b>{_inline(bold)}</b>")
        elif not _safe_url(url) or not (image or text):
            out.append(esc(m.group(0)))
        elif image:
            out.append(f'<img src="{esc(url)}" alt="{esc(text)}" loading="lazy">')
        elif re.fullmatch(r"[\w./-]+\.(wav|mp3|m4a)", url):  # a link to a local sound clip plays in place
            out.append(f'<audio controls preload="none" src="{esc(url)}" title="{esc(text)}"></audio>')
        else:
            out.append(f'<a href="{esc(url)}">{_inline(text)}</a>')
    out.append(esc(s[pos:]))
    return "".join(out)


def _md_to_html(lines: list[str], b: dict) -> str:
    """Just enough Markdown for our own reports: headings, lists (2 levels), tables, fences, images, bold, code, raw <details>."""
    out: list[str] = []
    lists: list[tuple[str, int]] = []  # (tag, indent)
    table: list[str] = []
    para: list[str] = []
    in_code = False
    in_section = False
    in_hero = False
    seen_h1 = False
    stats_done = False
    n_section = 0
    skip_table = False

    def close_lists(to_indent: int = -1):
        while lists and lists[-1][1] > to_indent:
            out.append(f"</{lists.pop()[0]}>")

    def flush():
        nonlocal table, para, skip_table
        close_lists()
        if para:
            if in_hero:
                out.append("<div class='says'>" + "".join(_hero_line(x) for x in para) + "</div>")
            else:
                out.append("<p>" + "<br>".join(para) + "</p>")
            para = []
        if table:
            if not skip_table:
                head, *body = table
                out.append("<div class='tw'><table><thead><tr>" + "".join(f"<th>{_inline(c.strip())}</th>" for c in head.strip().strip("|").split("|")) + "</tr></thead><tbody>"
                           + "".join("<tr>" + "".join(f"<td>{_inline(c.strip())}</td>" for c in row.strip().strip("|").split("|")) + "</tr>" for row in body) + "</tbody></table></div>")
            table = []
            skip_table = False

    for raw in lines:
        line = raw.rstrip()
        if in_code:
            if line.startswith("```"):
                in_code = False
                out.append("</pre>")
            else:
                out.append(html.escape(line))
            continue
        if line.startswith("```"):
            flush()
            in_code = True
            out.append("<pre class='prompt'>")
            continue
        if line == _MIX_MARK:
            flush()
            out.append(_mix_bar(b))
            continue
        if line == _STEMS_MARK:
            flush()
            out.append(_stems_html(b))
            continue
        if _RE_RAW_OK.fullmatch(line):  # our own details / summary / comments pass through
            flush()
            out.append(line)
            continue
        if not line.strip():
            flush()
            continue
        if line.startswith("#"):
            flush()
            level = len(line) - len(line.lstrip("#"))
            text = _inline(line[level:].strip())
            if level == 1:
                if in_section:
                    out.append("</section>")
                    in_section = False
                if in_hero:
                    out.append("</header>")
                    in_hero = False
                if not seen_h1:
                    title, _, name = text.partition(T("：", ": "))
                    out.append(f"<header class='hero'><h1>{title}</h1>" + (f"<div class='src'>{name}</div>" if name else ""))
                    in_hero = True
                else:
                    no, _, title = text.partition(" · ")
                    out.append(f"<div class='part'><span>{no}</span><h1>{title or no}</h1></div>")
                seen_h1 = True
            elif level == 2:
                if in_section:
                    out.append("</section>")
                if in_hero:
                    out.append("</header>")
                    in_hero = False
                n_section += 1
                out.append(f"<section class='card' id='s{n_section}'><h2>{text}</h2>")
                in_section = True
            else:
                out.append(f"<h{level}>{text}</h{level}>")
            continue
        if line.lstrip().startswith("|"):
            if _RE_SEP.match(line.strip()):
                continue
            if para:
                flush()
            table.append(line)
            continue
        m = re.match(r"^(\s*)(?:[-*]|\d+\.)\s+(.*)$", line)
        if m:
            if table or para:
                flush()
            if in_hero and not stats_done:  # the hero's first bullet (length, frame, shots) becomes the stat row
                stats_done = True
                out.append(_hero_stats(b))
                continue
            indent = len(m.group(1))
            tag = "ol" if re.match(r"^\s*\d+\.", line) else "ul"
            if lists and lists[-1][1] == indent:
                pass
            elif not lists or indent > lists[-1][1]:
                lists.append((tag, indent))
                out.append(f"<{tag}>")
            else:
                close_lists(indent)
                if not lists or lists[-1][1] != indent:
                    lists.append((tag, indent))
                    out.append(f"<{tag}>")
            out.append(f"<li>{_inline(m.group(2))}</li>")
            continue
        if table:
            flush()
        if _RE_IMG.fullmatch(line.strip()):
            flush()
            out.append(_inline(line.strip()).replace("<img ", "<img class='sb' "))
            continue
        close_lists()
        para.append(_inline(line.strip()))
    flush()
    if in_section:
        out.append("</section>")
    if in_hero:
        out.append("</header>")
    return "\n".join(out)


def _hero_line(x: str) -> str:
    """`<b>label</b>：text` from the report head, as a label above its sentence."""
    m = re.fullmatch(r"<b>([^<]+)</b>\s*[：:]\s*(.*)", x)
    return f"<div class='say'><span>{m.group(1)}</span><p>{m.group(2)}</p></div>" if m else f"<p>{x}</p>"


def _hero_stats(b: dict) -> str:
    s, src = b["summary"], b["source"]
    dw, dh = _display_size(src)
    orient = T("Vertical", "Vertical") if dh > dw else T("Horizontal", "Horizontal") if dw > dh else T("Square", "Square")
    cells = ((T("Length", "Length"), _mmss(src["duration"])), (orient, src["aspect_ratio"]), (T("Shots", "Shots"), s["shots"]),
             (T("Avg shot", "Avg shot"), f"{float(s['avg_shot_s']):.1f}s"))
    return "<div class='stats'>" + "".join(f"<div><b>{html.escape(str(v))}</b><span>{k}</span></div>" for k, v in cells) + "</div>"


def _toc(body: str) -> str:
    items = []
    for m in re.finditer(r"<div class='part'><span>([^<]*)</span>|<section class='card' id='(s\d+)'><h2>(.*?)</h2>", body):
        if m.group(2):
            label = re.split(r"[（(]", re.sub(r"<[^>]+>", "", m.group(3)))[0].strip()
            items.append(f"<a href='#{m.group(2)}'>{label}</a>")
        else:
            items.append(f"<div>{m.group(1)}</div>")
    return "<nav class='toc' aria-label='contents'>" + "".join(items) + "</nav>"


def _mix_bar(b: dict) -> str:
    esc = html.escape
    return "<div class='mix'>" + "".join(
        f"<div class='bar' style='flex:{m['ratio']};background:rgb({','.join(str(c) for c in LABEL_COLOR.get(m['label'], (80, 80, 80)))})' title='{esc(m['label_zh'])}'>{esc(mix_text(m))}</div>"
        for m in b["summary"]["production_mix"]) + "</div>"


def _stems_html(b: dict) -> str:
    if not (b.get("stems") or {}).get("ok"):
        return ""
    return "<div class='stems'>" + "".join(
        f"<div>{html.escape(name)}{_colon()}<audio controls preload='none' src='stems/{html.escape(f, quote=True)}'></audio></div>"
        for f, name in _stem_tracks(b)) + "</div>"


def _stem_tracks(b: dict) -> list[tuple[str, str]]:
    """The separated tracks worth listening to: only what this video has. Effects are played one by one in their table."""
    a, w = b.get("audio") or {}, b.get("whole_video_vlm") or {}
    voice = (a.get("voice") or {}).get("present") or (b.get("speech") or {}).get("lines")
    music = (a.get("music") or {}).get("present") or (w.get("music") or {}).get("present")
    return ([("vocals.wav", T("voice", "voice")), *_speaker_tracks(b)] if voice else []) + ([("music.wav", T("music", "music"))] if music else [])


def _speaker_tracks(b: dict) -> list[tuple[str, str]]:
    from .entities import speaker_label

    return [(f, speaker_label(b, sid)) for sid, f in ((b.get("speakers") or {}).get("tracks") or {}).items()]


_WATERMARK = ("url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='520' height='300'%3E"
              "%3Cg transform='rotate(-24 260 150)' fill='{c}' text-anchor='middle' font-family='Helvetica,Arial,sans-serif'%3E"
              "%3Ctext x='260' y='146' font-size='25' font-weight='800' letter-spacing='5'%3EREA-VIDEO%3C/text%3E"
              "%3Ctext x='260' y='170' font-size='11' letter-spacing='.6'%3Egithub.com/JuneYaooo/rea-video%3C/text%3E%3C/g%3E%3C/svg%3E\")")

_CSS = """
:root{--bg:#f4f2ec;--fg:#191b20;--muted:#6b6d75;--card:#fffefb;--line:#e3dfd5;--soft:#f1eee6;--accent:#e8452c;--accent-soft:#fdeae5;--ink:#14161b;--wm:WM_LIGHT;--wm-hero:WM_HERO}
@media (prefers-color-scheme:dark){:root{--bg:#101216;--fg:#ecebe7;--muted:#9a9ca5;--card:#191c22;--line:#2b2f37;--soft:#22262d;--accent:#ff6b4f;--accent-soft:#3a211c;--ink:#07080a;--wm:WM_DARK;--wm-hero:none}}
*{box-sizing:border-box} html{scroll-behavior:smooth;scroll-padding-top:72px}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.72 -apple-system,BlinkMacSystemFont,"PingFang SC","Noto Sans CJK SC","Microsoft YaHei","Segoe UI",sans-serif;-webkit-font-smoothing:antialiased}
a{color:var(--accent);text-decoration:none} a:hover{text-decoration:underline}
.wm{position:fixed;inset:0;z-index:30;pointer-events:none;background-image:var(--wm);background-size:520px 300px}
.brand{position:sticky;top:0;z-index:20;display:flex;align-items:center;gap:12px;height:54px;padding:0 24px;background:var(--ink);color:#f5f3ee}
.brand .logo{color:#fff;font-weight:800;letter-spacing:.14em;font-size:14px} .brand .logo i{display:inline-block;width:9px;height:9px;margin-right:9px;border-radius:50%;background:#ff5a3c}
.brand span{color:#a4a6ae;font-size:12px} .brand .path{margin-left:auto;color:#d9d7d1;font-size:12px}
.layout{display:grid;grid-template-columns:216px minmax(0,1fr);gap:32px;max-width:1320px;margin:auto;padding:24px}
.toc{position:sticky;top:78px;align-self:start;max-height:calc(100vh - 100px);overflow:auto;font-size:13px}
.toc div{margin:16px 0 5px;color:var(--muted);font-size:11px;font-weight:700;letter-spacing:.06em} .toc a{display:block;padding:5px 10px;border-left:2px solid var(--line);color:var(--fg);line-height:1.4}
.toc a:hover{border-color:var(--accent);color:var(--accent);text-decoration:none}
main{min-width:0}
.hero{padding:34px 36px 30px;border-radius:16px;background:var(--wm-hero) 0 0/520px 300px,var(--ink);color:#f5f3ee}
.hero h1{margin:0;color:#ff7a5f;font-size:13px;font-weight:700;letter-spacing:.1em} .hero .src{margin-top:3px;color:#8f919a;font-size:12px;word-break:break-all}
.says{margin:20px 0 22px} .say span{display:block;color:#9b9da6;font-size:12px} .say p{margin:2px 0 14px;font-size:17px;line-height:1.55}
.say:first-child p{font-size:27px;line-height:1.38;font-weight:700;letter-spacing:-.01em;color:#fff}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:1px;margin:0 0 16px;border-radius:10px;overflow:hidden;background:#30333b}
.stats div{padding:12px 16px;background:#1e2127} .stats b{display:block;color:#fff;font-size:22px;line-height:1.25} .stats span{color:#9b9da6;font-size:12px}
.hero ul{list-style:none;padding:0;color:#c9c8c3;font-size:13px} .hero code{background:#2a2d34;color:#ffd5ca}
.hero img.sb{margin:16px 0 0;width:100%;border-radius:10px}
.part{display:flex;align-items:baseline;gap:14px;margin:42px 0 6px;padding-bottom:10px;border-bottom:2px solid var(--fg)}
.part span{color:var(--accent);font-size:13px;font-weight:800;white-space:nowrap} .part h1{margin:0;font-size:25px;line-height:1.3;letter-spacing:-.01em}
h2{position:relative;margin:0 0 14px;padding-left:13px;font-size:20px;line-height:1.35} h2:before{content:"";position:absolute;left:0;top:.2em;bottom:.2em;width:4px;border-radius:2px;background:var(--accent)}
h3{margin:22px 0 7px;font-size:16px} h4{margin:14px 0 3px;color:var(--muted);font-size:13px}
.card{margin:16px 0;padding:24px 26px;border:1px solid var(--line);border-radius:14px;background:var(--card)}
.mix{display:flex;height:30px;margin:14px 0;border-radius:7px;overflow:hidden;-webkit-print-color-adjust:exact;print-color-adjust:exact}
.bar{padding:0 10px;color:#fff;font-size:12px;font-weight:600;line-height:30px;white-space:nowrap;overflow:hidden}
img{max-width:100%;border-radius:8px} img.sb{display:block;margin:10px 0}
.tw{margin:10px 0;overflow-x:auto;border:1px solid var(--line);border-radius:10px}
table{width:100%;border-collapse:collapse;font-size:13px;line-height:1.6}
th,td{padding:8px 11px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top;min-width:3.2em}
th{background:var(--soft);color:var(--muted);font-size:12px;font-weight:700;white-space:nowrap} tbody tr:last-child td{border-bottom:0} tbody tr:hover{background:var(--soft)}
td img{max-height:96px} td audio{width:150px;height:30px}
ul,ol{margin:6px 0;padding-left:21px} li{margin:4px 0} li::marker{color:var(--accent)} p{margin:8px 0}
pre.prompt{margin:10px 0;padding:13px 15px;border-left:3px solid var(--accent);border-radius:8px;background:var(--soft);font:13px/1.65 ui-monospace,SFMono-Regular,Menlo,"PingFang SC",monospace;white-space:pre-wrap;word-break:break-word}
code{padding:1px 5px;border-radius:4px;background:var(--soft);font-size:.88em}
details{margin:10px 0;padding:9px 14px;border:1px solid var(--line);border-radius:10px;background:var(--card)} details[open]{background:transparent}
summary{cursor:pointer;color:var(--accent);font-weight:600}
.stems div{margin:6px 0} audio{vertical-align:middle;max-width:100%}
.credit{display:flex;flex-wrap:wrap;justify-content:space-between;gap:6px;margin:28px 0 8px;padding:16px 2px;border-top:1px solid var(--line);color:var(--muted);font-size:12px} .credit b{color:var(--fg);letter-spacing:.12em}
@media screen and (max-width:920px){.layout{display:block;padding:12px}.toc{display:none}.brand{padding:0 16px}.brand span{display:none}.hero{padding:24px 20px}.say:first-child p{font-size:22px}.stats{grid-template-columns:repeat(2,1fr)}.card{padding:18px 16px}.part h1{font-size:21px}}
@page{size:A4;margin:15mm 13mm 17mm;@bottom-left{content:"REA-VIDEO  ·  PATH";color:#85878f;font-size:8pt}@bottom-right{content:counter(page) " / " counter(pages);color:#85878f;font-size:8pt}}
@media print{:root{--bg:#fff;--fg:#191b20;--muted:#5d5f67;--card:#fff;--line:#dcd8ce;--soft:#f4f1ea;--accent:#d63d25;--ink:#14161b;--wm:WM_LIGHT;--wm-hero:WM_HERO}
*{-webkit-print-color-adjust:exact;print-color-adjust:exact} html{scroll-behavior:auto} body{font-size:11.5px;line-height:1.62}
.brand,.toc,audio,.stems{display:none}.layout{display:block;max-width:none;padding:0}
.hero{break-inside:avoid;padding:24px 26px}.say:first-child p{font-size:21px}.card{margin:9px 0;padding:0;border:0;border-radius:0}
.part{break-after:avoid;margin-top:20px} .part h1{font-size:20px} h2{font-size:15px}h3{font-size:13px} h2,h3,h4{break-after:avoid}
img.sb{max-height:160mm;width:auto;margin:8px auto} tr,img,pre{break-inside:avoid}.tw{overflow:visible} table{font-size:10px} th,td{padding:5px 7px}
details{padding:0;border:0} summary{color:var(--fg)} a{color:inherit}}
""".replace("WM_LIGHT", _WATERMARK.format(c="%2314161b12")).replace("WM_DARK", _WATERMARK.format(c="%23ffffff10")).replace("WM_HERO", _WATERMARK.format(c="%23ffffff14")).replace("PATH", PROJECT_PATH)


# the report is a static page: nothing in it runs script, embeds plugins or frames, or submits a form
_CSP = "script-src 'none'; object-src 'none'; frame-src 'none'; base-uri 'none'; form-action 'none'"


def html_report(b: dict) -> str:
    body = _md_to_html(markdown(b, credit=False, html_marks=True).split("\n"), b)
    tagline = T("Video breakdown report", "Video breakdown report")
    return (f"<!doctype html><html lang=\"{lang()}\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            f"<meta http-equiv=\"Content-Security-Policy\" content=\"{_CSP}\">"
            f"<meta name=\"generator\" content=\"REA-VIDEO\"><title>{T('Breakdown: ', 'Breakdown: ')}{html.escape(b['source']['filename'])} · REA-VIDEO</title><style>{_CSS}</style></head><body>"
            f"<div class='wm' aria-hidden='true'></div><div class='brand'><a class='logo' href='{PROJECT_URL}'><i></i>REA-VIDEO</a><span>{tagline}</span>"
            f"<a class='path' href='{PROJECT_URL}'>{PROJECT_PATH}</a></div><div class='layout'>{_toc(body)}<main>\n{body}\n"
            f"<footer class='credit'><span><b>REA-VIDEO</b> · {tagline}</span><a href='{PROJECT_URL}'>{PROJECT_PATH}</a></footer></main></div></body></html>")


def write_reports(b: dict, out: Path) -> None:
    from .i18n import set_lang

    set_lang(b.get("lang", "zh"))
    (out / "report.md").write_text(markdown(b), encoding="utf-8")
    (out / "report.html").write_text(html_report(b), encoding="utf-8")
    from .videomd import write as write_videomd

    write_videomd(b, out)  # the same breakdown laid out for models: VIDEO.md + video/
