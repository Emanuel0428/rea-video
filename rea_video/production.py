"""From per-shot breakdown to a production plan: how the shots would actually be made again.

Edit shots (cut detection) are the facts; making them is organised differently:
  AI shots      -> generation units: consecutive same-scene shots one model call can produce together,
                   sized by the chosen model's limits (duration, multi-shot, references) and routing rules S01-S06
  filmed shots  -> shooting setups: shots grouped by scene (not only adjacent ones) and, inside a scene,
                   by camera setup (shot size + support), so each setup is lit and shot once
  code / screen -> one code composition per contiguous run
  still motion  -> rebuilt locally from one image
"""
from __future__ import annotations

from .readings import shot_description
from .i18n import LangDict, T, join, lang, model_name, semi, shot_ids

import json
import re
from pathlib import Path

import cv2

from .util import read_image
from .classify import LABEL_ZH
from .aspects.camera import SUPPORT_ZH
from .aspects.vocab import canon, show
from .plan import CODE_STYLES, Planner, code_scene, shot_prompts, with_acting
from . import performance

from .generation import ALL_GEN_LABELS, GEN_LABELS  # noqa: E402  what a video model makes, per remake intent

SHOOT_LABELS = ("live_action", "stop_motion")
GEN_ZH = LangDict({"ai_video": "AI video", "cg_3d": "3D render", "anim_2d": "2D animation", "live_action": "live action", "stop_motion": "stop motion",
                  "film_footage": "film footage", "avatar": "digital avatar"},
                 en={"ai_video": "AI video", "cg_3d": "3D render", "anim_2d": "2D animation", "live_action": "live action",
                     "stop_motion": "stop motion", "film_footage": "film footage", "avatar": "digital avatar"})
CODE_LABELS = ("code_render", "screen_capture")
LOCAL_LABELS = ("still_motion", "static_hold")
SIZE_ORDER = {"远景": 0, "全景": 1, "中景": 2, "近景": 3, "特写": 4,  # zh / en shot-size words (aspects.framing.SIZES);
              "wide shot": 0, "full shot": 1, "medium shot": 2, "medium close-up": 3, "close-up": 4, "extreme close-up": 5}  # full names: no prefix clashes
PRODUCT_KINDS = ("product_photo", "logo")



# how a scene is entered, for the motion timeline headings
_TRANSITION_IN = {"dissolve": ("叠化", "dissolve"), "fade": ("淡入", "fade"), "wipe": ("划像", "wipe"), "slide": ("推移", "slide"),
                  "whip": ("甩镜", "whip pan"), "zoom": ("缩放", "zoom"), "spin": ("旋转", "spin"), "blur": ("模糊", "blur"),
                  "glitch": ("故障", "glitch"), "shake": ("抖动", "shake")}

def _norm(s: str) -> str:
    return s.replace("-", "").replace("_", "").replace(" ", "").lower()


# ---------------------------------------------------------------- scene similarity
def _hist(path: Path):
    im = read_image(path)
    if im is None:
        return None
    h = cv2.calcHist([cv2.cvtColor(im, cv2.COLOR_BGR2HSV)], [0, 1, 2], None, [18, 4, 4], [0, 180, 0, 256, 0, 256])
    cv2.normalize(h, h)
    return h


def scene_signatures(shots: list[dict], out: Path) -> dict[int, list]:
    sig = {}
    for r in shots:
        hs = [_hist(out / r["assets"][k]) for k in ("first_frame", "last_frame") if r.get("assets", {}).get(k)]
        sig[r["index"]] = [h for h in hs if h is not None]
    return sig


def scene_distance(a: list, b: list) -> float:
    """Smallest colour-distribution distance between any key frame of two shots (0 = same, 1 = unrelated)."""
    d = [cv2.compareHist(x, y, cv2.HISTCMP_BHATTACHARYYA) for x in a for y in b]
    return float(min(d)) if d else 1.0


HUES = ((10, "红", "red"), (22, "橙", "orange"), (35, "黄", "yellow"), (78, "绿", "green"),  # OpenCV hue (0-180) bands
        (100, "青", "cyan"), (130, "蓝", "blue"), (170, "紫", "purple"), (181, "红", "red"))


def lit_colours(paths: list[Path], top: int = 3, min_share: float = 0.15) -> list[str]:
    """Main colours of the lit part of a shot's key frames (what the glowing elements are coloured), most first."""
    votes: dict[tuple, float] = {}
    n = 0
    for p in paths:
        im = read_image(p)
        if im is None:
            continue
        hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV).reshape(-1, 3)
        lit = hsv[hsv[:, 2] > 60]
        if not len(lit):
            continue
        n += 1
        grey = lit[:, 1] < 60
        votes[("白", "white")] = votes.get(("白", "white"), 0.0) + float(grey.mean())
        hue = lit[~grey][:, 0]
        lo = 0
        for hi, zh, en in HUES:
            votes[(zh, en)] = votes.get((zh, en), 0.0) + float(((hue >= lo) & (hue < hi)).sum()) / len(lit)
            lo = hi
    ranked = sorted(votes.items(), key=lambda kv: -kv[1])
    return [T(*w) for w, v in ranked[:top] if n and v / n >= min_share]


def code_motion_md(scenes: list[dict]) -> list[str]:
    """Per-shot motion timeline of the code shots (measured): what appears where, when, how and in what colour."""
    from .motion import event_line, layer_line, static_line

    L = ["", T("Per-shot motion timeline (measured: positions in % of frame width / height, colours sampled once the element settles; "
               "read together with the key-frame strip)",
               "Per-shot motion timeline (measured: positions in % of frame width / height, colours sampled once the element settles; "
               "read together with the key-frame strip)"), ""]
    for sc in scenes:
        head = f"#{sc['shot']} {sc['start']:.1f}–{sc['end']:.1f}s"
        if sc.get("transition_in") == "flash":
            head += T(" (flash cut: the picture opens bright and settles in {s:.1f}s)", " (flash cut: the picture opens bright and settles in {s:.1f}s)",
                      s=sc.get("flash_s") or 0)
        elif sc.get("transition_in") in _TRANSITION_IN:
            head += T(" ({t} in)", " ({t} in)", t=T(*_TRANSITION_IN[sc["transition_in"]]))
        n_ev = len(sc.get("events") or [])
        L.append('<details class="ref"><summary>' + T("Motion {h} · {n} events", "Motion {h} · {n} events", h=head, n=n_ev) + "</summary>")
        L.append("")
        if sc.get("strip"):
            L += [f"![{head}]({sc['strip']})", ""]
        if sc.get("background"):
            L.append(T("- Ground {bg}; other main colours {c}", "- Ground {bg}; other main colours {c}", bg=sc["background"],
                       c=" ".join(c for c in sc.get("palette") or [] if c != sc["background"]) or "—")
                     + (T("; drawn layer {d}", "; drawn layer {d}", d=" ".join(sc["drawn"])) if sc.get("drawn") else ""))
        if sc.get("elements_sheet"):
            L += [T("Element crops (numbers match the motion list below; L = the continuously moving layer mid-shot and at the end, "
                    "S = elements that never move), full-size files in `shots/`:",
                    "Element crops (numbers match the motion list below; L = the continuously moving layer mid-shot and at the end, "
                    "S = elements that never move), full-size files in `shots/`:"),
                  "", f"![{head}]({sc['elements_sheet']})", ""]
        for k, e in enumerate(sc.get("static") or [], 1):
            L.append(f"- S{k}. " + T("never moves: ", "never moves: ") + static_line(e))
        if sc.get("layer"):
            L.append("- " + layer_line(sc["layer"]))
        for q in sc.get("sequences") or []:
            L.append("- " + T("In sequence: {n} same-size elements, {i:.2f}s apart, about {e:.2f}s each (items {k} below)",
                             "In sequence: {n} same-size elements, {i:.2f}s apart, about {e:.2f}s each (items {k} below)",
                             n=q["n"], i=q["interval"], e=q["each"], k=T("、", ", ").join(str(x + 1) for x in q["events"])))
        for i, ev in enumerate(sc.get("events") or [], 1):
            L.append(f"{i}. " + event_line(ev))
        if not (sc.get("events") or sc.get("layer") or sc.get("static")):
            L.append(T("- No element motion measured (still picture or only slight changes)", "- No element motion measured (still picture or only slight changes)"))
        L += ["", "</details>", ""]
    return L


def model_facts(model_id: str | None, source: bool = True) -> str:
    """What the plan was built on, in one line: per-call length, multi-shot, reference inputs, native sound, and where
    the facts come from and when they were checked (a model changes; the reader should see how fresh this is)."""
    m = Planner().models.get(model_id or "")
    if not m:
        return T("not in the capability map; planned on generic rules", "not in the capability map; planned on generic rules")
    lim, prim = m.get("limits") or {}, set(m.get("primitives") or [])
    d, refs = lim.get("duration_s") or {}, lim.get("refs") or {}
    rv = (lim.get("ref_video_s") or {}).get("max")
    bits = [T("≤{s:g} s per call", "≤{s:g} s per call", s=d["max"]) if d.get("max") else "",
            T("several shots per call", "several shots per call") if "video.multi_shot" in prim else T("one shot per call", "one shot per call"),
            (T("takes reference video", "takes reference video") + (T(" ({n} clips", " ({n} clips", n=refs["video"]) if refs.get("video") else "")
             + (T(", ≤{s:g} s in all", ", ≤{s:g} s in all", s=rv) if rv else "") + (T("）", ")") if refs.get("video") else ""))
            if "video.reference_video" in prim else T("no reference video", "no reference video"),
            T("≤{n} reference images", "≤{n} reference images", n=refs["image"]) if refs.get("image") else "",
            T("first / last frame", "first / last frame") if "video.i2v_first_last" in prim else "",
            T("native sound", "native sound") if (m.get("audio") or {}).get("native") else ""]
    v = m.get("verified") or {}
    src = T("your own entry", "your own entry") if m.get("local") else T("capability map", "capability map")
    if not source:
        return T("，", ", ").join(x for x in bits if x)
    return T("，", ", ").join(x for x in bits if x) + T(" ({src}, checked {d})", " ({src}, checked {d})", src=src, d=v.get("date") or "?")


# ---------------------------------------------------------------- model choice
def pick_model(planner: Planner, engine: str) -> tuple[dict | None, dict | None]:
    """-> (the user's engine as a capability entry, the model the generation units are planned for).
    Plan for the named model when the capability map has it as a video generator (shot by shot if it cannot do
    multi-shot); a name the map does not know falls back to the first live multi-shot model in R11."""
    live = {k: m for k, m in planner.models.items() if m.get("status") not in ("shutdown", "deprecated")}
    eng = next((m for m in live.values() if _norm(m["id"]) == _norm(engine)), None)
    if eng and eng.get("category") == "video" and {"video.t2v", "video.i2v_first_frame"} & set(eng.get("primitives", [])):
        return eng, eng
    best = None
    for mid in (planner.rules.get("R11-recurring-character") or {}).get("prefer", []):
        m = live.get(mid)
        if m and m.get("status") == "ga" and "video.multi_shot" in m.get("primitives", []):
            best = m
            break
    return eng, best or eng


PROMPTING_FIELDS = (("structure", "结构"), ("language", "语言"), ("length", "长度"), ("multi_shot", "多镜头和时间"),
                    ("references", "参考素材怎么指代"), ("dialogue", "台词和声音"), ("negatives", "不想要的内容"), ("camera", "运镜"),
                    ("frame_mode", "首帧 / 首尾帧模式下写什么"), ("frames", "帧图和参考图"), ("rewriter", "自动改写"))


def prompting_md(notes: dict, full: bool = False) -> list[str]:
    """One model's prompt-writing notes as bullet lines; full adds what is unverified and the sources."""
    L = [f"- **{zh}**：{notes[k]}" for k, zh in PROMPTING_FIELDS if notes.get(k)]
    for k, zh in (("pitfalls", "注意"),) + ((("unverified", "待核实"), ("sources", "来源")) if full else ()):
        if notes.get(k):
            L += [f"- **{zh}**："] + [f"  - {x}" for x in notes[k]]
    return L


def _limits(m: dict | None) -> dict:
    lim = (m or {}).get("limits") or {}
    d = lim.get("duration_s") or {}
    refs = lim.get("refs") or {}
    rv = (lim.get("ref_video_s") or {}).get("max")
    return {"max": float(d.get("max") or 10), "min": float(d.get("min") or 0), "refs": refs,
            "ref_total": float(rv) if rv else 15.0 * max(1, int(refs.get("video") or 1)),
            "multi_shot": "video.multi_shot" in (m or {}).get("primitives", []),
            "ref_video": "video.reference_video" in (m or {}).get("primitives", []),
            "multi_ref": "video.multi_reference" in (m or {}).get("primitives", []),
            "first_frame": "video.i2v_first_frame" in (m or {}).get("primitives", []),
            "exclusive": bool(lim.get("exclusive_inputs")),
            "first_last": "video.i2v_first_last" in (m or {}).get("primitives", []),
            "native_audio": bool(((m or {}).get("audio") or {}).get("native"))}


# ---------------------------------------------------------------- generation units
def reused_footage(gen: list[dict]) -> dict[int, int]:
    """Generated shots an image reader marked as the same clip as another generated shot (a trailer cut from the
    finished clip up front, a replay): {shot shown again: shot it is cut from}. Pixels alone cannot tell this from
    the same setup at another moment (eval daihuo: the trailer and the finished clip differ as much as two talking-head
    shots from one camera), so only the reader's mark counts."""
    ids = {r["index"] for r in gen}
    out: dict[int, int] = {}
    for r in gen:
        src = (r.get("review") or {}).get("same_clip_as") or (r.get("vlm") or {}).get("same_clip_as")
        if isinstance(src, int) and src in ids and src != r["index"] and src not in out:
            out[r["index"]] = src
    return out


def _light_word(r: dict, key: str) -> str | None:
    """One lighting reading in the current language: the stored words are in the language the video was broken down
    in, so an English prompt inside a Chinese report reads them again from the measurements."""
    from .aspects import lighting

    li = (r.get("aspects") or {}).get("lighting") or {}
    v = (li.get("result") or {}).get(key)
    if not v or lang() != "en" or not re.search(r"[㐀-鿿]", v):
        return v
    if key == "setup_name":
        row = next((s for s in lighting.SETUPS if s["key"] == (li.get("result") or {}).get("setup")), None)
        return (row or {}).get("name_en")
    return lighting.words(li.get("measured") or {}).get(key)


def _style_line(shots: list[dict], aspect_ratio: str) -> str:
    """One style sentence for every unit (most common lighting reading across the generated shots, by duration),
    so separately generated units still look like one video."""
    orient = {"9:16": T("Vertical 9:16", "Vertical 9:16"), "16:9": T("Horizontal 16:9", "Horizontal 16:9"), "1:1": T("Square 1:1", "Square 1:1"),
              "3:4": T("Vertical 3:4", "Vertical 3:4"), "4:3": T("Horizontal 4:3", "Horizontal 4:3")}.get(aspect_ratio, aspect_ratio)
    bits = [orient]
    picks = []
    for key in ("setup_name", "quality", "color_temp", "depth"):
        votes: dict[str, float] = {}
        for r in shots:
            v = _light_word(r, key)
            if v:
                votes[v] = votes.get(v, 0.0) + r["duration"]
        if votes:
            # the bracketed explanations are for people reading the report, not for the model
            v = re.sub(r"\s*[（(][^）)]*[）)]", "", max(votes.items(), key=lambda kv: kv[1])[0]).strip()
            if key == "color_temp" and re.fullmatch(r"[a-z]+", v):
                v += " tones"  # "cool" alone is vague in an English prompt
            words = set(re.findall(r"[a-z]+", v.lower()))
            if v and not any(v in p or (words and words <= set(re.findall(r"[a-z]+", p.lower()))) for p in picks):
                picks.append(v)
    if picks:
        bits.append(T("，", ", ").join(picks))
    return semi().join(bits)


# ---------------------------------------------------------------- shooting setups
def _setups(shots: list[dict], sig: dict, thr: float, b: dict, shoot_all: bool = False) -> list[dict]:
    from .aspects.base import PHOTOGRAPHIC
    from .entities import cast as _cast

    pool = PHOTOGRAPHIC if shoot_all else SHOOT_LABELS
    filmed = [r for r in shots if r["base"]["label"] in pool]
    scenes: list[list[dict]] = []
    named: list[dict] = []
    # an image reader who named the scenes knows where each shot was filmed better than colour histograms do
    # (a talking head and a desk shot of a phone in the same office have the same colours)
    cs = [sc for sc in _cast(b).get("scenes") or [] if sc.get("shots")]
    where = {i: k for k, sc in enumerate(cs) for i in sc["shots"]}
    if filmed and all(r["index"] in where for r in filmed):
        for k, sc in enumerate(cs):
            rs = [r for r in filmed if where[r["index"]] == k]
            if rs:
                scenes.append(rs)
                named.append(sc)
    else:
        for r in filmed:
            d = [(min(scene_distance(sig[r["index"]], sig[m["index"]]) for m in sc), i) for i, sc in enumerate(scenes)]
            best = min(d) if d else (1.0, -1)
            if best[0] <= thr:
                scenes[best[1]].append(r)
            else:
                scenes.append([r])
    out = []
    for si, sc in enumerate(scenes, 1):
        groups: dict[tuple, list[dict]] = {}
        for r in sc:
            a = r.get("aspects") or {}
            # Group on normalized values: free-text answers ("close shot (handheld product close-up)") would split one setup into many.
            raw = str(((a.get("framing") or {}).get("result") or {}).get("shot_size") or "")
            size = next((k for k in SIZE_ORDER if (canon(raw) or "").startswith(k)), raw or "—")
            cam = (a.get("camera") or {}).get("result") or {}
            support = SUPPORT_ZH.get(cam.get("support"), cam.get("support_zh") or "—")
            groups.setdefault((size, support), []).append(r)
        light = (((sc[0].get("aspects") or {}).get("lighting") or {}).get("result") or {})
        desc = shot_description(sc[0])
        if named:
            nm = named[si - 1]
            desc = T("，", ", ").join(str(x) for x in (nm.get("where"), nm.get("look")) if x) or desc
        setups = []
        for (size, support), rs in sorted(groups.items(), key=lambda kv: SIZE_ORDER.get(kv[0][0], 9)):
            setups.append({"shot_size": show(size), "support": support, "shots": [r["index"] for r in rs],
                           "screen_s": round(sum(r["duration"] for r in rs), 2),
                           "take_s": round(sum(r["duration"] for r in rs) + 2.0 * len(rs), 1),
                           "moves": sorted({show(((r.get("aspects") or {}).get("camera") or {}).get("result", {}).get("move")) or T("static", "static") for r in rs})})
        post = [dict(e, shot=r["index"]) for r in sc for e in (r.get("ai_edits") or [])]
        out.append({"id": f"S{si}", "kind": "shoot", "shots": [r["index"] for r in sc], "post": post,
                    "stop_motion": [r["index"] for r in sc if r["base"]["label"] == "stop_motion"],
                    "screen_s": round(sum(r["duration"] for r in sc), 2), "description": desc,
                    "lighting": _light_words(sc[0], light),
                    "setups": setups})
    return out


def _light_words(r: dict, light: dict) -> str:
    """Lighting in a few plain words: what the image reader called the setup, else the measured setup and colour."""
    seen = (((r.get("review") or r.get("vlm") or {}).get("aspects") or {}).get("lighting") or {}).get("lighting_setup")
    if seen:
        return str(seen)
    short = lambda x: re.split(r"[（(]", str(x))[0].strip() if x else ""  # noqa: E731  Keep the concise value before any explanatory gloss.
    return T("，", ", ").join(x for x in (light.get("setup_name"), short(light.get("key_direction")) and T("key light {d}", "key light {d}", d=short(light.get("key_direction"))),
                                         light.get("color_temp")) if x)


# ---------------------------------------------------------------- whole plan

def _talk_in(b: dict, units: list[dict]) -> bool:
    """Does any recognised spoken line fall inside a stretch that will be generated?"""
    lines = (b.get("speech") or {}).get("lines") or []
    spans = [(float(a), float(z)) for u in units for a, z in u.get("ranges") or []]
    return any(min(z, float(ln.get("end", 0))) - max(a, float(ln.get("start", 0))) > 0.3
               for ln in lines for a, z in spans)

def production_plan(b: dict, out: Path, engine: str = "minimax-h3") -> dict:
    """The remake part: generation units (for the model and intent in remake/intent.yaml), motion drive, shooting
    scenes, code builds, local rebuilds, film clips. `engine` is used when the intent names no model."""
    from . import generation as gen_mod

    shots = b["shots"]
    intent = gen_mod.load_intent(out)
    if (b.get("intent") or {}).get("mode") in ("ai", "shoot") and intent.get("mode") == "match":
        intent = gen_mod.clean_intent({**intent, **b["intent"]})
    elif not intent.get("model") and (b.get("intent") or {}).get("model"):
        intent["model"] = b["intent"]["model"]
    b["intent"] = intent
    shoot_mode = intent.get("mode") == "shoot" or intent.get("generate") == "none"
    gen_labels = () if shoot_mode else tuple(ALL_GEN_LABELS if (intent.get("mode") == "ai" or intent.get("generate") == "all") else GEN_LABELS)
    planner = Planner()
    seg = planner.routing.get("segmentation", {}).get("defaults", {})
    thr = float(seg.get("same_scene_distance", 0.5))
    sig = scene_signatures(shots, out)
    from .entities import cast as _cast

    # scenes an image reader named beat colour histograms (a close-up and a wide shot of one table differ in colour)
    named = {i: k for k, sc in enumerate(_cast(b).get("scenes") or []) for i in sc.get("shots") or []}

    def same_scene(a: dict, c: dict) -> bool:
        if a["index"] in named and c["index"] in named:
            return named[a["index"]] == named[c["index"]]
        return scene_distance(sig[a["index"]], sig[c["index"]]) <= thr

    same_prev = {r["index"]: same_scene(p, r) for p, r in zip(shots, shots[1:])}
    new_scene = {r["index"] for r in shots if not same_prev.get(r["index"], False)}
    eng, model = pick_model(planner, intent.get("model") or engine)
    gen = [r for r in shots if r["base"]["label"] in gen_labels]
    from .i18n import using

    style = {}  # the prompt drafts are in the model's prompt language, which may differ from the report's
    for lg in ("zh", "en"):
        with using(lg):
            style[lg] = _style_line(gen, b["source"].get("aspect_ratio", "")) if gen else ""
    reused = reused_footage(gen)
    from . import dance

    motion = dance.motion_indices(b)  # the moves are the point: driven from the source motion, not generated from frames
    hardcut_max = float((seg.get("multishot_hardcut_s") or {}).get("max", 10.0))
    g = gen_mod.plan_generation(b, model, intent, new_scene, style, set(reused) | motion,
                                notes=planner.prompting.get((model or {}).get("id")), hardcut_max_s=hardcut_max)
    units = g["units"]
    for again, src in sorted(reused.items()):
        u = next((u for u in units if src in u["shots"]), None)
        if u:
            u.setdefault("reused", []).append({"shot": again, "from": src})
    plan: dict = {"model": (model or {}).get("id"), "model_name": model_name((model or {}).get("name")), "strategy": g["strategy"],
                  "video_ref": g.get("video_ref", "none"), "spec": g["spec"], "rules": g["rules"], "units": units,
                  "image_tasks": g.get("image_tasks", []), "discontinuous_montage": bool(g.get("discontinuous_montage")),
                  "intent": intent}
    lim = g["spec"]
    gen_shots = sum(len(u["shots"]) for u in units)
    if units:
        calls = sum(u["calls"] for u in units)
        plan["calls"] = calls
        plan["gen_shots"] = gen_shots
        if model and (not eng or eng["id"] != model["id"]):
            plan["engine_note"] = T("The capability map has no {e}; this plan is for {m} (≤{mx:.0f}s per call), {c} call{cs} in total. Look the model up and add it first",
                                    "The capability map has no {e}; this plan is for {m} (≤{mx:.0f}s per call), {c} call{cs} in total. Look the model up and add it first",
                                    e=intent.get("model") or engine, m=model_name(model["name"]), mx=lim["max"], c=calls, cs=_s(calls))
        if model and planner.prompting.get(model["id"]):
            plan["prompting"] = planner.prompting[model["id"]]
        voice = ((b.get("audio") or {}).get("voice") or {}).get("present")
        vsrc = ((b.get("sound_sources") or {}).get("voice") or {}).get("source")
        if lim.get("no_audio_with_ref_video") and g["strategy"] in ("remix", "edit"):
            plan["audio_note"] = T("sending a reference video disables native audio on this model: prepare voice, sound effects and music separately and mix them in post",
                                   "sending a reference video disables native audio on this model: prepare voice, sound effects and music separately and mix them in post")
        elif lim["native_audio"]:
            plan["audio_note"] = T("the model can generate action sound effects and ambience along with the picture", "the model can generate action sound effects and ambience along with the picture") + \
                (semi() + (T("the original dialogue was generated with the picture: spoken lines are formatted into the prompt drafts", "the original dialogue was generated with the picture: spoken lines are formatted into the prompt drafts")
                           if vsrc == "ai_video_native" else
                           T("voice-over is better done as separate TTS and mixed in, so copy and timing stay editable", "voice-over is better done as separate TTS and mixed in, so copy and timing stay editable")
                           if vsrc == "tts" else
                           T("the generated stretches have spoken lines: write them into the prompt in the model's format so the model speaks them with "
                             "the picture, or record them separately and lip-sync afterwards; voice in the live-action stretches is recorded as before",
                             "the generated stretches have spoken lines: write them into the prompt in the model's format so the model speaks them with "
                             "the picture, or record them separately and lip-sync afterwards; voice in the live-action stretches is recorded as before")
                           if _talk_in(b, units) else
                           T("the voice was recorded by a person: record it separately and mix it in rather than having the video model speak, so copy and timing stay editable",
                             "the voice was recorded by a person: record it separately and mix it in rather than having the video model speak, so copy and timing stay editable"))
                 if voice else "")
        from .packaging import overlays_at

        on_gen = list(dict.fromkeys(k for u in units for a, z in u["ranges"] for k in overlays_at(b.get("packaging"), a, z)))
        if on_gen:  # generated picture stays clean; the packaging is laid on afterwards, so a new wording can move it
            plan["overlay_note"] = T("the {k} on the generated shots is post-production packaging: keep it out of the prompts (erased from source references) "
                                     "and lay it back on from the packaging timeline after generation",
                                     "the {k} on the generated shots is post-production packaging: keep it out of the prompts (erased from source references) "
                                     "and lay it back on from the packaging timeline after generation", k=join(on_gen))
    gen_s = sum(u["duration"] for u in units)
    prompts = gen_mod.load_prompts(out)
    plan["prompts"] = {k: v for k, v in prompts.items() if any(u["id"] == k for u in units)}
    plan["checks"] = gen_mod.checks(plan, intent, prompts, plan.get("prompting"), gen_s, root=out)
    plan["drive"] = [] if shoot_mode else dance.units(b)
    plan["shoot"] = _setups([r for r in shots if r["base"]["label"] not in gen_labels], sig, thr, b, shoot_all=shoot_mode)
    code, cur = [], []
    for r in shots + [None]:
        if r is not None and r["base"]["label"] in CODE_LABELS:
            cur.append(r)
            continue
        if cur:
            code.append({"id": T("Part {n}", "Part {n}", n=len(code) + 1), "kind": "code", "shots": [x["index"] for x in cur],
                         "start": cur[0]["start"], "end": cur[-1]["end"], "duration": round(cur[-1]["end"] - cur[0]["start"], 3),
                         "screen_capture": [x["index"] for x in cur if x["base"]["label"] == "screen_capture"],
                         "text_tracks": sum(len((x.get("text") or {}).get("tracks", [])) for x in cur),
                         "scenes": [{"shot": x["index"], "start": x["start"], "end": x["end"], **code_scene(x),
                                     "colours": lit_colours([out / x["assets"][k] for k in ("first_frame", "last_frame")
                                                             if (x.get("assets") or {}).get(k)])} for x in cur]})
            cur = []
    plan["code"] = code
    ps = out / "frames" / "scenes.json"
    # only shots still in the code build: a review that relabels a shot drops its scenes from the plan
    code_shots = {sh for c in code for sh in c["shots"]}
    if code_shots and ps.exists():
        try:
            plan["layer_scenes"] = [{k: sc.get(k) for k in ("id", "shot", "start", "end", "points", "frames", "motion", "enter")} | {"measure": {
                k: (sc.get("measure") or {}).get(k) for k in ("ground", "glow", "colours", "pieces", "box")}}
                for sc in json.loads(ps.read_text(encoding="utf-8")).get("scenes", []) if sc.get("shot") in code_shots]
        except (OSError, ValueError, TypeError):
            pass
    plan["local"] = [{"shot": r["index"], "label_zh": r["base"]["label_zh"], "duration": r["duration"]}
                     for r in shots if r["base"]["label"] in LOCAL_LABELS]
    plan["avatar"] = [r["index"] for r in shots if r["base"]["label"] == "avatar"]
    plan["footage"] = footage_runs(shots)
    plan["_labels"] = {r["index"]: r["base"]["label"] for r in shots}
    plan["summary"] = summary_line(plan, b)
    del plan["_labels"]
    return plan


def footage_runs(shots: list[dict]) -> list[dict]:
    """Film / TV clips in a row: the stretches to find in the source."""
    runs, cur = [], []
    for r in shots + [None]:
        if r is not None and r["base"]["label"] == "film_footage":
            cur.append(r)
            continue
        if cur:
            runs.append({"shots": [x["index"] for x in cur], "start": cur[0]["start"], "end": cur[-1]["end"],
                         "duration": round(cur[-1]["end"] - cur[0]["start"], 3)})
            cur = []
    return runs


def _s(n: int) -> str:
    """English plural suffix (unused in Chinese)."""
    return "" if n == 1 else "s"


def summary_line(plan: dict, b: dict) -> str:
    bits = []
    if plan["units"]:
        kinds: dict[str, int] = {}
        for u in plan["units"]:
            for i in u["shots"]:
                lab = plan["_labels"][i]
                kinds[lab] = kinds.get(lab, 0) + 1
        what = " + ".join(T("{v} {g} shot{s}", "{v} {g} shot{s}", g=GEN_ZH.get(k, k), v=v, s=_s(v)) for k, v in kinds.items())
        nu = len(plan["units"])
        again = sum(len(u.get("reused") or []) for u in plan["units"])
        bits.append(T("{what} → {u} generation unit{us}, {c} {m} call{cs}", "{what} → {u} generation unit{us}, {c} {m} call{cs}",
                      what=what, u=nu, us=_s(nu), c=plan["calls"], cs=_s(plan["calls"]), m=plan["model_name"])
                    + (T(" (plus {n} shot{s} reusing the same clip, just cut)", " (plus {n} shot{s} reusing the same clip, just cut)", n=again, s=_s(again)) if again else ""))
    if plan.get("drive"):
        from .dance import summary_bit

        bits.append(summary_bit(plan["drive"]))
    if plan["shoot"]:
        n_set = sum(len(s["setups"]) for s in plan["shoot"])
        n_shot = sum(len(s["shots"]) for s in plan["shoot"])
        n_stop = sum(len(s.get("stop_motion", [])) for s in plan["shoot"])
        what = T("live action", "live action") if not n_stop else (T("stop motion", "stop motion") if n_stop == n_shot else T("live action / stop motion", "live action / stop motion"))
        n_sc = len(plan["shoot"])
        bits.append(T("{what} {n} shot{s1} → {sc} scene{s2}, {st} camera setup{s3}", "{what} {n} shot{s1} → {sc} scene{s2}, {st} camera setup{s3}",
                      what=what, n=n_shot, s1=_s(n_shot), sc=n_sc, s2=_s(n_sc), st=n_set, s3=_s(n_set)))
        n_post = len({e["shot"] for s in plan["shoot"] for e in s.get("post", [])})
        if n_post:
            bits.append(T("{n} of them need{v} AI processing after the shoot ({k})", "{n} of them need{v} AI processing after the shoot ({k})",
                          n=n_post, v="s" if n_post == 1 else "", k=join(dict.fromkeys(e["kind_zh"] for s in plan["shoot"] for e in s["post"]))))
    if plan["code"]:
        n = sum(len(c["shots"]) for c in plan["code"])
        bits.append(T("code render / screen capture {n} shot{s} → 1 code project", "code render / screen capture {n} shot{s} → 1 code project", n=n, s=_s(n))
                    + (T(" ({n} parts)", " ({n} parts)", n=len(plan["code"])) if len(plan["code"]) > 1 else ""))
    if plan["local"]:
        n = len(plan["local"])
        bits.append(T("still-image move / static frame {n} shot{s} → rebuilt locally", "still-image move / static frame {n} shot{s} → rebuilt locally", n=n, s=_s(n)))
    if plan.get("footage"):
        n = sum(len(f["shots"]) for f in plan["footage"])
        bits.append(T("film / TV footage {n} shot{s} → cut from the source", "film / TV footage {n} shot{s} → cut from the source", n=n, s=_s(n)))
    if plan["avatar"]:
        n = len(plan["avatar"])
        bits.append(T("digital avatar {n} shot{s} → TTS + avatar driver", "digital avatar {n} shot{s} → TTS + avatar driver", n=n, s=_s(n)))
    return semi().join(bits)


def report_parts(plan: dict) -> dict[str, list[str]]:
    """The remake plan cut at its subsections, so a report can place each part under the step it belongs to:
    pre (AI notes and the input primer), units, shoot, code, local, footage. The summary line is left out."""
    heads = {T("### Generation units", "### Generation units"): "units", T("### Motion drive", "### Motion drive"): "drive", T("### Shooting scenes", "### Shooting scenes"): "shoot",
             T("### Code composition", "### Code composition"): "code", T("### Local rebuild", "### Local rebuild"): "local",
             T("### Film / TV source", "### Film / TV source"): "footage"}
    parts: dict[str, list[str]] = {}
    key = "pre"
    for line in report_md(plan)[4:]:  # "", "## Remake plan", "", "**summary**"
        if line in heads:
            key = heads[line]
            continue
        parts.setdefault(key, []).append(line)
    return {k: v for k, v in parts.items() if any(x.strip() for x in v)}


def scene_motion_words(sc: dict) -> str:
    """A scene's measured motion in words: how it enters, zoom, turn, pan and how much single points wander."""
    m = sc.get("motion") or {}
    w = [T("morphs in from the last scene", "morphs in from the last scene")] if sc.get("enter") == "morph" else []
    z, r, (px, py) = m.get("zoom", 0), m.get("rotate", 0), m.get("pan") or (0, 0)
    if abs(z) >= 0.01:
        w.append(T(f"{'zoom in' if z > 0 else 'zoom out'} {abs(z) * 100:.0f}%/s", f"{'zoom in' if z > 0 else 'zoom out'} {abs(z) * 100:.0f}%/s"))
    if abs(r) >= 0.5:
        w.append(T(f"turns {'clockwise' if r > 0 else 'anticlockwise'} {abs(r):.1f}°/s", f"turns {'clockwise' if r > 0 else 'anticlockwise'} {abs(r):.1f}°/s"))
    if max(abs(px), abs(py)) >= 0.005:
        w.append(T(f"pans ({px * 100:+.1f}%, {py * 100:+.1f}%)/s", f"pans ({px * 100:+.1f}%, {py * 100:+.1f}%)/s"))
    if m.get("drift", 0) >= 0.004:
        w.append(T("points wander", "points wander"))
    return T("、", ", ").join(w) or ("—" if not m else T("near still", "near still"))


def layer_scenes_md(scenes: list[dict]) -> list[str]:
    """Rendered shots split into scenes (the drawing rearranges without a cut), with the measured look and where to
    find the drawn layer of each."""
    if not scenes:
        return []
    L = ["", T("**Picture scenes** (a new scene whenever what is drawn moves or changes shape as a whole inside a shot. `frames/` holds first / "
               "middle / last full-size frames per scene, `scene_XX_layer.png` the drawn layer of the middle frame (background and text "
               "removed, alpha by how strongly it stands out), `frames/points/scene_XX.json` samples of that layer, one `x y r g b a` per row "
               "with x, y in 0–1. Place particles, trace lines or redraw shapes from these instead of guessing from a description. `track` in "
               "`frames/scenes.json` follows the layer's centre and spread over time)",
               "**Picture scenes** (a new scene whenever what is drawn moves or changes shape as a whole inside a shot. `frames/` holds first / "
               "middle / last full-size frames per scene, `scene_XX_layer.png` the drawn layer of the middle frame (background and text "
               "removed, alpha by how strongly it stands out), `frames/points/scene_XX.json` samples of that layer, one `x y r g b a` per row "
               "with x, y in 0–1. Place particles, trace lines or redraw shapes from these instead of guessing from a description. `track` in "
               "`frames/scenes.json` follows the layer's centre and spread over time)"), "",
         T("| Scene | Shot | Time | Ground | Background glow | Drawn colours | Pieces | Area (x0 y0 x1 y1) | Motion |",
           "| Scene | Shot | Time | Ground | Background glow | Drawn colours | Pieces | Area (x0 y0 x1 y1) | Motion |"),
         "|---|---|---|---|---|---|---|---|---|"]
    for sc in scenes:
        m = sc.get("measure") or {}
        gl = m.get("glow") or {}
        gw = (T("{c}, centre ({x:.2f}, {y:.2f}), radius {r:.2f}", "{c}, centre ({x:.2f}, {y:.2f}), radius {r:.2f}", c=gl["colour"],
                x=gl["centre"][0], y=gl["centre"][1], r=gl["radius"]) if gl else "—")
        cols = " ".join(c["hex"] for c in m.get("colours") or []) or "—"
        box = " ".join(f"{v:.2f}" for v in m.get("box") or []) or "—"
        L.append(f"| {sc['id']} | #{sc['shot']} | {sc['start']:.1f}–{sc['end']:.1f}s | {m.get('ground') or '—'} | {gw} | {cols} | "
                 f"{m.get('pieces') or '—'} | {box} | {scene_motion_words(sc)} |")
    return L


def report_md(plan: dict) -> list[str]:
    if not plan:
        return []
    L = ["", T("## Remake plan", "## Remake plan"), "", f"**{plan['summary']}**", ""]
    if plan.get("engine_note"):
        L += [f"- {plan['engine_note']}"]
    if plan["units"]:
        from .generation import report_md as gen_report

        L += ["", T("### Generation units", "### Generation units"), ""] + gen_report(plan, plan.get("prompts") or {})
        if plan.get("prompting") and lang() == "zh":
            L += ["", "<details><summary>" + f"Prompt format for {plan['model_name']}" + "</summary>", ""] + prompting_md(plan["prompting"]) + ["", "</details>"]
        elif plan.get("prompting") and (plan["prompting"].get("sources") or []):
            srcs = [f"- {u}" for u in plan["prompting"]["sources"]]
            L += ["", f"<details><summary>Prompt guides for {plan['model_name']}</summary>", ""] + srcs + ["", "</details>"]
    if plan.get("drive"):
        from .dance import report_md as _drive_md

        L += _drive_md(plan["drive"])
    if plan["shoot"]:
        L += ["", T("### Shooting scenes", "### Shooting scenes"), "",
              T("Shoot every shot of one scene before moving to the next; within a scene, shoot the wider sizes first and the close-ups last "
                "so the lighting is set only once. Leave about 1s of handle at both ends of every take.",
                "Shoot every shot of one scene before moving to the next; within a scene, shoot the wider sizes first and the close-ups last "
                "so the lighting is set only once. Leave about 1s of handle at both ends of every take."), ""]
        for s in plan["shoot"]:
            L.append(T("**{id}**: shots {sh} ({scr}s on screen)", "**{id}**: shots {sh} ({scr}s on screen)",
                       id=s["id"], sh=shot_ids(s["shots"]), scr=s["screen_s"])
                     + (semi() + s["description"] if s.get("description") else ""))
            if s.get("lighting"):
                L.append(T("- Lighting: {l}", "- Lighting: {l}", l=s["lighting"]))
            for st in s["setups"]:
                L.append(T("- Setup {size} · {sup} · {mv}: shots {sh}, {scr}s on screen, shoot about {take}s",
                           "- Setup {size} · {sup} · {mv}: shots {sh}, {scr}s on screen, shoot about {take}s",
                           size=st["shot_size"], sup=st["support"], mv="/".join(st["moves"]), sh=shot_ids(st["shots"]),
                           scr=st["screen_s"], take=st["take_s"]))
            if s.get("stop_motion"):
                L.append(T("- Stop motion ({sh}): camera locked off, about 12 frames per second shot one at a time; line up frames with a "
                           "stop-motion app's onion skin and keep the lighting fixed throughout (avoids flicker)",
                           "- Stop motion ({sh}): camera locked off, about 12 frames per second shot one at a time; line up frames with a "
                           "stop-motion app's onion skin and keep the lighting fixed throughout (avoids flicker)",
                           sh=shot_ids(s["stop_motion"])))
            for e in s.get("post", []):
                L.append(T("- After the shoot, #{s} needs AI processing: {k}", "- After the shoot, #{s} needs AI processing: {k}", s=e["shot"], k=e["kind_zh"])
                         + (T("（{e}）", " ({e})", e=e["evidence"]) if e.get("evidence") else "")
                         + (f" → {e['how']}" if e.get("how") else ""))
            L.append("")
    if plan["code"]:
        L += ["", T("### Code composition", "### Code composition"), "",
              T("Have a strong coding model (such as Claude Opus 5.5 or later, or the Gemini 4 series) rebuild it in code as one project, optionally on an HTML video framework such as HyperFrames or Remotion: cuts, transitions and each shot's key "
                "frames from \"Rhythm and key frames\", layout, colours and elements from the scenes below. Text and UI are 100% controllable, "
                "changing copy is a data change.",
                "Have a strong coding model (such as Claude Opus 5.5 or later, or the Gemini 4 series) rebuild it in code as one project, optionally on an HTML video framework such as HyperFrames or Remotion: cuts, transitions and each shot's key "
                "frames from \"Rhythm and key frames\", layout, colours and elements from the scenes below. Text and UI are 100% controllable, "
                "changing copy is a data change."), ""]
        for c in plan["code"]:
            L.append(T("- {id}: shots {sh} ({a:.1f}–{z:.1f}s)", "- {id}: shots {sh} ({a:.1f}–{z:.1f}s)",
                       id=c["id"], sh=shot_ids(c["shots"]), a=c["start"], z=c["end"])
                     + (semi() + T("{sh} use real screen recordings", "{sh} use real screen recordings", sh=shot_ids(c["screen_capture"]))
                        if c["screen_capture"] else ""))
        scenes = [sc for c in plan["code"] for sc in c.get("scenes", [])]
        if any(sc.get("strip") or sc.get("elements_sheet") for sc in scenes):
            L += ["", T("Remake assets (all in the report folder; hand them over together with the data below to whoever writes the code, or to an LLM):",
                        "Remake assets (all in the report folder; hand them over together with the data below to whoever writes the code, or to an LLM):"),
                  T("- `shots/shot_XXX_first.jpg` / `_last.jpg`: first / last frame of each shot at full size, for layout, type size and margins",
                    "- `shots/shot_XXX_first.jpg` / `_last.jpg`: first / last frame of each shot at full size, for layout, type size and margins"),
                  T("- `shots/shot_XXX_strip.jpg`: key frames about every 0.5 s, to follow the animation",
                    "- `shots/shot_XXX_strip.jpg`: key frames about every 0.5 s, to follow the animation"),
                  T("- `shots/shot_XXX_elements.jpg` and `_el_NN.jpg` / `_st_NN.jpg` / `_ly_NN.jpg`: full-size crop of every element once settled, "
                    "numbered as in the motion timeline; redraw shapes from them, cut out icons, logos and illustrations that cannot be redrawn",
                    "- `shots/shot_XXX_elements.jpg` and `_el_NN.jpg` / `_st_NN.jpg` / `_ly_NN.jpg`: full-size crop of every element once settled, "
                    "numbered as in the motion timeline; redraw shapes from them, cut out icons, logos and illustrations that cannot be redrawn"),
                  T("- `packaging/overlays.ass`, `packaging/timeline.json`: timing, position and colour of the text",
                    "- `packaging/overlays.ass`, `packaging/timeline.json`: timing, position and colour of the text")]
        if scenes:
            styles = CODE_STYLES()
            used = list(dict.fromkeys(sc.get("style", "shapes") for sc in scenes))
            L += ["", T("How to build the pictures (by the measured picture type):", "How to build the pictures (by the measured picture type):")]
            L += [f"- {styles[k][0]}{T('：', ': ')}{styles[k][1]}" for k in used]
            if "particles" in used:
                L += ["", T("Particle shots: what shape the particles form in each shot and how it moves decides whether the remake works; "
                            "chapter cards, labels and counters go in an HTML layer on top. Build shot by shot from the table below, not one shared background.",
                            "Particle shots: what shape the particles form in each shot and how it moves decides whether the remake works; "
                            "chapter cards, labels and counters go in an HTML layer on top. Build shot by shot from the table below, not one shared background.")]
            L += ["", T("| Shot | Time | Build | Picture | Camera | Colours | On-screen text |", "| Shot | Time | Build | Picture | Camera | Colours | On-screen text |"),
                  "|---|---|---|---|---|---|---|"]
            for sc in scenes:
                pic = sc["picture"].replace("|", "/").replace("\n", " ") or T("(to fill from the images: what the elements form and how they move)",
                                                                              "(to fill from the images: what the elements form and how they move)")
                cols = (T("ground {bg}", "ground {bg}", bg=sc["background"]) + " · " + " ".join(c for c in sc["palette"] if c != sc["background"])
                        + (T(" · drawn ", " · drawn ") + " ".join(sc["drawn"]) if sc.get("drawn") else "")
                        if sc.get("background") else T('、', ', ').join(sc['colours']) or '—')
                L.append(f"| #{sc['shot']} | {sc['start']:.1f}–{sc['end']:.1f}s | {styles[sc.get('style', 'shapes')][0]} | {pic} | {sc['move']} | "
                         f"{cols} | {' / '.join(w.replace('|', '/') for w in sc['on_screen_text']) or '—'} |")
            L += layer_scenes_md(plan.get("layer_scenes") or [])
            L += code_motion_md(scenes)
    if plan["local"]:
        L += ["", T("### Local rebuild", "### Local rebuild"), "", "- " + semi().join(f"#{x['shot']} {x['label_zh']} {x['duration']:.1f}s" for x in plan["local"])
              + T(": one image + the measured zoom / pan parameters, rendered straight from ffmpeg", ": one image + the measured zoom / pan parameters, rendered straight from ffmpeg")]
    if plan.get("footage"):
        L += ["", T("### Film / TV source", "### Film / TV source"), "",
              T("- These shots are cut from existing films or series: find the same clips in the source and cut them; rights belong to the studio and commercial use needs a licence. "
                "Without the source, shoot them yourself with the same shot size, camera setup and lighting, or approximate them with AI",
                "- These shots are cut from existing films or series: find the same clips in the source and cut them; rights belong to the studio and commercial use needs a licence. "
                "Without the source, shoot them yourself with the same shot size, camera setup and lighting, or approximate them with AI"), ""]
        for f in plan["footage"]:
            L.append(f"- {f['start']:.1f}–{f['end']:.1f}s " + T("{n} shot{s}", "{n} shot{s}", n=len(f["shots"]), s=_s(len(f["shots"]))))
    return L
