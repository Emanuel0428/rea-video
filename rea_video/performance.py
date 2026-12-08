"""How the people in a shot act: the main emotion, how strong it is, what the face and body do, how the voice sounds,
and how it changes inside the shot.

A remake that keeps the picture and the words but not the acting comes out flat. Video models handle emotion words
poorly: "sad" or "very angry" tends to give a mask face, a forced smile or glowing eyes. What works is the visible
part: eyes, brows, mouth, head and hands, at a modest strength, written as a change over time. So the emotion
word is kept for the reader, and the prompt gets the visible cues.

Nothing here is measured. It comes from a reader looking at the frames: the agent's review (`review_answers.json`,
per shot `performance`) or the per-shot VLM pass. The agent's answer wins where both exist.
"""
from __future__ import annotations

from .i18n import LangDict, T, semi

INTENSITY = ("low", "mid", "high")
INTENSITY_ZH = LangDict({"low": "light", "mid": "medium", "high": "strong"}, en={"low": "light", "mid": "medium", "high": "strong"})
_INTENSITY_ALIASES = {"轻": "low", "弱": "low", "小": "low", "1": "low", "2": "low", "中": "mid", "适中": "mid", "medium": "mid", "3": "mid",
                      "强": "high", "大": "high", "strong": "high", "4": "high", "5": "high"}

# labels whose picture can hold a performance; screens, code graphics and stills cannot
ACTING_LABELS = ("live_action", "ai_video", "avatar", "cg_3d", "anim_2d", "stop_motion", "film_footage")

# shared by the VLM prompt and the review instructions so both readers answer the same question
GUIDE = """Fill in performance when a person, animal, cartoon character, or digital avatar is performing on screen (their face or body shows an evolving emotion or expression). Otherwise write null. Use null for an empty scene, product close-up, hands only, distant shots where the face cannot be seen, or static posing where wind or camera movement creates atmosphere but the face does not change. Do not assign low intensity to a static gaze, as that can suppress physical motion:
- who: performer (use the ID or name from the character table)
- emotion: one primary emotion (calm / happy / expectant / curious / surprised / hurt / angry / nervous / pleased / resigned ...); use only one per shot
- intensity: low|mid|high, based on the visible degree of expression; most talking-head and product-presentation shots are low or mid
- face: visible facial actions, not emotion words: eyes (widening, squinting, looking at camera, averting gaze, blinking), brows (raised, furrowed, drawn together), mouth (corners raised or lowered, pursed, open), cheeks and chin
- body: head, shoulders, hands, posture, breathing (nodding, tilting head, shrugging, covering mouth, leaning forward, taking a deep breath)
- arc: if emotion changes during the shot, list changes by timestamp, where t is seconds relative to the shot start: [{"t": 0.0, "state": "visible expression and action at this moment"}]; otherwise use []
- voice: if an on-screen character speaks, laughs, or sighs in this shot, describe the audible tone, pace, volume, and pauses ("speaking quietly, slowly, with a smile at the end"). If audio is unavailable, describe only what lip movement reveals (laughing, shouting); do not guess tone or pace. Leave blank for voice-over or no speech.
- key: true when the performance is a focal point of the shot (reaction, emotional outburst, expression during a twist) and must be preserved in a remake
- move: fill only when large full-body action is itself a focal point (dance / fight / sport); a remake will use the original as motion-driving footage. Leave blank for gestures and product demonstrations in sales/talking/explainer shots, trying on clothes and turning, costume changes, walking, picking things up, singing or speaking with only small body movements (nodding, waving, swaying); these can be recreated with lip sync or a digital avatar
- movers: when move is non-empty, the number of people performing that action simultaneously (integer)
- full_body: when move is non-empty, whether the performer is visible head-to-toe (true / false); false if hands or feet often leave the frame
- backdrop: when move is non-empty, the background behind the performer: clean (solid color, simple interior, clean wall or sky) or busy (street, crowd, clutter, other moving people)
- en: combine face, body, and arc into one English sentence describing only visible actions, not emotions ("eyes slightly red, corners of the mouth pressed down; at 1.5s she looks up"), for English prompts; leave blank if the fields above are already in English"""


def intensity_code(v) -> str:
    s = str(v or "").strip().lower()
    if s in INTENSITY:
        return s
    return _INTENSITY_ALIASES.get(s, "")


def _txt(v, n: int = 160) -> str:
    return " ".join(str(v or "").split())[:n] if isinstance(v, (str, int, float)) else ""


MOVES = ("dance", "fight", "sport")
_MOVE_ALIASES = {"舞蹈": "dance", "跳舞": "dance", "舞": "dance", "打斗": "fight", "武打": "fight", "格斗": "fight", "功夫": "fight",
                 "健身": "sport", "运动": "sport", "体育": "sport"}


def _move(v: dict) -> dict:
    """move / movers / full_body / backdrop: only kept when the motion itself is the point of the shot."""
    m = str(v.get("move") or "").strip().lower()
    m = m if m in MOVES else _MOVE_ALIASES.get(m, "")
    if not m:
        return {}
    out: dict = {"move": m}
    try:
        n = int(v.get("movers") or 0)
        if n > 0:
            out["movers"] = min(n, 50)
    except (TypeError, ValueError):
        pass
    fb = v.get("full_body")
    if isinstance(fb, bool) or str(fb).lower() in ("true", "false"):
        out["full_body"] = fb is True or str(fb).lower() == "true"
    bd = str(v.get("backdrop") or "").strip().lower()
    bd = {"干净": "clean", "简单": "clean", "杂乱": "busy", "复杂": "busy"}.get(bd, bd)
    if bd in ("clean", "busy"):
        out["backdrop"] = bd
    return out


def clean(v) -> dict | None:
    """One answer to stored form; None when it says nothing about acting."""
    if not isinstance(v, dict):
        return None
    arc = []
    for a in v.get("arc") or [] if isinstance(v.get("arc"), list) else []:
        if isinstance(a, dict) and _txt(a.get("state")):
            try:
                t = round(max(0.0, float(a.get("t", 0) or 0)), 2)
            except (TypeError, ValueError):
                t = 0.0
            arc.append({"t": t, "state": _txt(a.get("state"), 80)})
    out = {"who": _txt(v.get("who"), 30), "emotion": _txt(v.get("emotion"), 20), "intensity": intensity_code(v.get("intensity")),
           "face": _txt(v.get("face")), "body": _txt(v.get("body")), "arc": sorted(arc, key=lambda a: a["t"])[:6],
           "voice": _txt(v.get("voice"), 100), "key": v.get("key") is True or str(v.get("key")).lower() == "true",
           **_move(v),
           "en": _txt(v.get("en"), 240) if _txt(v.get("en"), 240).isascii() else ""}
    if not any(out.get(k) for k in ("emotion", "face", "body", "arc", "voice", "move")):
        return None
    return out


def of(rec: dict) -> dict | None:
    """The shot's performance: the agent's review wins over the VLM (it is the later, checked pass)."""
    for src in ("review", "vlm"):
        got = clean((rec.get(src) or {}).get("performance"))
        if got:
            return got
    return None


def _strength() -> dict[str, str]:
    # "open it to about a third": full-strength words give mask faces and forced smiles
    return {"low": T("very subtle, barely visible", "very subtle, barely visible"),
            "mid": T("moderate, not exaggerated", "moderate, not exaggerated"),
            "high": T("openly expressed, features stay natural", "openly expressed, features stay natural")}


STRENGTH_EN = {"low": "very subtle, barely visible", "mid": "moderate, not exaggerated", "high": "openly expressed, features stay natural"}


def prompt_line_en(p: dict | None) -> str:
    """The acting for the English prompt: the reader's English sentence, or the fields themselves when they are
    already English. Chinese cues are never mixed into an English prompt."""
    if not p:
        return ""
    body = p.get("en") or ""
    if not body:
        bits = [x for x in (p.get("face"), p.get("body")) if x]
        bits += [f"at the start {a['state']}" if a["t"] < 0.05 else f"at {a['t']:.1f}s {a['state']}" for a in p.get("arc") or []]
        body = "; ".join(bits)
        if not body.isascii():
            return ""
    if not body:
        return ""
    return "Acting" + (f" ({STRENGTH_EN[p['intensity']]})" if p.get("intensity") else "") + ": " + body


def prompt_line(p: dict | None) -> str:
    """The acting as prompt words: visible cues, strength and the change over time; no bare emotion word."""
    if not p:
        return ""
    bits = [x for x in (p.get("face"), p.get("body")) if x]
    if p.get("arc"):
        bits.append(T("，", ", ").join(T("at the start {s}", "at the start {s}", s=a["state"]) if a["t"] < 0.05 else
                                         T("at {t:.1f}s {s}", "at {t:.1f}s {s}", t=a["t"], s=a["state"]) for a in p["arc"]))
    if not bits:
        return ""
    head = T("Acting", "Acting") + (T("（{s}）", " ({s})", s=_strength()[p["intensity"]]) if p.get("intensity") else "")
    return head + T("：", ": ") + T("；", "; ").join(bits)


def image_line(p: dict | None) -> str:
    """The expression for a first-frame image: the face at the start of the shot."""
    if not p:
        return ""
    face = p["arc"][0]["state"] if p.get("arc") and p["arc"][0]["t"] < 0.3 else p.get("face")
    return T("Expression: {f}", "Expression: {f}", f=face) if face else ""


FILMED = ("live_action", "stop_motion", "film_footage")  # acted in front of a camera: the cues direct the actor
ROUTE_ZH = LangDict({"drive": "source clip drives the motion", "voice": "voice first, then drive", "transfer": "first frame + performance transfer", "first_frame": "expression in the first frame", "shoot": "actor plays it"},
                    en={"drive": "source clip drives the motion", "voice": "voice first, then drive", "transfer": "first frame + performance transfer",
                        "first_frame": "expression in the first frame", "shoot": "actor plays it"})


def route_kind(p: dict | None, label: str = "") -> str:
    """How this acting is best reproduced: by a real actor, from the voice, from the first frame, or by transferring
    a real performance when the emotion itself is the point."""
    if not p:
        return ""
    if label in FILMED:
        return "shoot"
    if p.get("voice"):
        return "voice"
    if p.get("key") and p.get("intensity") == "high":
        return "transfer"
    return "first_frame"


def route_text(kind: str) -> str:
    return {
        "drive": T("The motion is the point of the shot and words cannot carry it: drive it from this stretch of the source (the drive clip with "
                   "captions removed + a character image), steps under “Motion drive”; the expression goes in the character image and the prompt",
                   "The motion is the point of the shot and words cannot carry it: drive it from this stretch of the source (the drive clip with "
                   "captions removed + a character image), steps under “Motion drive”; the expression goes in the character image and the prompt"),
        "voice": T("Speaking: make the voice with its delivery first (TTS with tone tags only where the emotion turns, or a real recording), "
                   "then drive mouth and face from that audio (Kling Avatar, OmniHuman); with a video model that makes sound itself, "
                   "put the line and its delivery in the prompt together",
                   "Speaking: make the voice with its delivery first (TTS with tone tags only where the emotion turns, or a real recording), "
                   "then drive mouth and face from that audio (Kling Avatar, OmniHuman); with a video model that makes sound itself, "
                   "put the line and its delivery in the prompt together"),
        "transfer": T("The emotion is the point of the shot: get the expression right in the first frame; if that is not enough, act it once "
                      "on camera and transfer the performance to the character (Runway Act-Two, Kling Motion Control, Wan Animate)",
                      "The emotion is the point of the shot: get the expression right in the first frame; if that is not enough, act it once "
                      "on camera and transfer the performance to the character (Runway Act-Two, Kling Motion Control, Wan Animate)"),
        "first_frame": T("Get the expression right in the first frame; the prompt only describes the motion and the change", "Get the expression right in the first frame; the prompt only describes the motion and the change"),
        "shoot": T("Filmed: hand the face, movement and delivery to the actor as direction, and rehearse the pauses and tone against the original once",
                   "Filmed: hand the face, movement and delivery to the actor as direction, and rehearse the pauses and tone against the original once"),
    }.get(kind, "")


def summary(p: dict) -> str:
    """One short reader line: "happy (low) · eyes squinting, corners of mouth raised"."""
    head = p.get("emotion") or ""
    if p.get("intensity"):
        head += T("（{i}）", " ({i})", i=INTENSITY_ZH[p["intensity"]])
    return " · ".join(x for x in (head, p.get("face") or p.get("body")) if x)


def delivery_at(b: dict, start, end) -> str:
    """The voice of the shot under a line, for the script's delivery column when no reader gave one per line."""
    if not isinstance(start, (int, float)) or not isinstance(end, (int, float)):
        return ""
    mid = (start + end) / 2
    for r in b.get("shots", []):
        if r["start"] <= mid < r["end"]:
            return (of(r) or {}).get("voice") or ""
    return ""


def table(b: dict) -> tuple[list[list], list[str]]:
    """Report rows (shot, who, emotion, face, movement, delivery, how) and the routes used, in first-seen order."""
    rows, kinds = [], []
    for r in b.get("shots", []):
        p = of(r)
        if not p:
            continue
        emo = (p.get("emotion") or "—") + (T("（{i}）", " ({i})", i=INTENSITY_ZH[p["intensity"]]) if p.get("intensity") else "")
        if p.get("key"):
            emo += T(" ★key", " ★key")
        moves = semi().join(x for x in [p.get("body") or ""] + [f"{a['t']:.1f}s {a['state']}" for a in p.get("arc") or []] if x)
        from .dance import move_of

        kind = "drive" if move_of(r) else route_kind(p, (r.get("base") or {}).get("label", ""))
        if kind not in kinds:
            kinds.append(kind)
        rows.append([f"#{r['index']}", p.get("who") or "—", emo, p.get("face") or "—", moves or "—", p.get("voice") or "—", ROUTE_ZH[kind]])
    return rows, kinds
