"""Image / video readers: Gemini through its own API (gemini.py), or a multimodal model's OpenAI-compatible endpoint.

Config:
  REA_VLM_READER = agy | claude  (an agent CLI on this machine reads every picture itself; used before anything below)
  GEMINI_API_KEY (or GOOGLE_API_KEY), model REA_GEMINI_MODEL
  REA_VLM_BASE_URL / REA_VLM_API_KEY / REA_VLM_MODEL   (a model's own endpoint; used when set)
REA_VLM_MODEL may be a comma-separated fallback list.
REA_VLM_MEDIA = both | video | frames  (default both: a short clip as data:video/mp4 plus keyframes)
REA_VLM_VIDEO_PART = image_url | video_url  (how a clip is attached; unset: image_url, switching to video_url by
                     itself when the endpoint refuses the first form, as DashScope does)
REA_VLM_REASONING_EFFORT = low | medium | high  (passed through when set; thinking models answer these prompts
                     several times faster and cheaper on low)
REA_VLM_MAX_TOKENS = how far max_tokens may be raised when an answer is cut off (default 16000; Gemini too):
                     thinking models spend part of the budget reasoning, so a reply can stop mid-JSON; it is asked
                     again with double the budget, up to this ceiling
With REA_VLM_MEDIA=frames the whole-video pass sends one frame sheet per shot instead of a clip; with "both" it falls
back to the sheets when the clip is not read (pipeline.ask_whole).
"""
from __future__ import annotations

import base64
import copy
import hashlib
import http.client
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from . import __version__
from .classify import LABELS
from .util import LOG


@dataclass
class VLMConfig:
    base_url: str
    api_key: str
    models: list[str]
    timeout: float = 180.0
    media: str = "both"
    video_part: str = ""  # "" = find out: image_url first, video_url if that is refused
    reasoning_effort: str = ""
    max_tokens_ceiling: int = 16000  # REA_VLM_MAX_TOKENS: how far a cut-off answer's budget may be raised

    @classmethod
    def from_env(cls) -> "VLMConfig | None":
        """The REA_VLM_* endpoint, or None. A malformed value raises ValueError naming the variable: a typo must fail
        fast here, not silently run the VLM with no media (bad REA_VLM_MEDIA) or crash mid-run (bad timeout)."""
        base, key = os.getenv("REA_VLM_BASE_URL", "").rstrip("/"), os.getenv("REA_VLM_API_KEY", "")
        models = [m.strip() for m in os.getenv("REA_VLM_MODEL", "").split(",") if m.strip()]
        if not (base and key and models):
            return None
        return cls(base_url=base, api_key=key, models=models, timeout=_timeout_from_env(), media=_media_from_env(),
                   video_part=_video_part_from_env(), reasoning_effort=_effort_from_env(),
                   max_tokens_ceiling=max_tokens_ceiling())

    def describe(self) -> str:
        host = re.sub(r"^https?://", "", self.base_url).split("/")[0].rsplit("@", 1)[-1]  # Strip user:pass@
        return f"{','.join(self.models)} @ {host}"


def _timeout_from_env() -> float:
    var = "REA_VLM_TIMEOUT"
    raw = os.getenv(var, "180")
    try:
        timeout = float(raw)
    except (TypeError, ValueError):
        raise ValueError(f"{var} must be seconds (a number), got {raw!r}") from None
    if not timeout > 0:
        raise ValueError(f"{var} must be more than 0 seconds, got {raw!r}")
    return timeout


def _media_from_env() -> str:
    media = os.getenv("REA_VLM_MEDIA", "both")
    if media not in ("both", "video", "frames"):
        raise ValueError(f"REA_VLM_MEDIA must be both, video or frames, got {media!r}")
    return media


def _video_part_from_env() -> str:
    part = os.getenv("REA_VLM_VIDEO_PART", "").strip().lower()
    if part and part not in ("image_url", "video_url"):
        raise ValueError(f"REA_VLM_VIDEO_PART must be image_url or video_url, got {part!r}")
    return part


def max_tokens_ceiling() -> int:
    """REA_VLM_MAX_TOKENS: how far an answer cut off at max_tokens may have its budget raised (both readers)."""
    var = "REA_VLM_MAX_TOKENS"
    raw = os.getenv(var, "16000")
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ValueError(f"{var} must be a whole number of tokens, got {raw!r}") from None
    if value < 1000:
        raise ValueError(f"{var} must be at least 1000, got {raw!r}")
    return value


class TruncatedAnswer(ValueError):
    """The reply stopped at max_tokens (finish_reason "length") before a complete answer."""


def _effort_from_env() -> str:
    effort = os.getenv("REA_VLM_REASONING_EFFORT", "").strip().lower()
    if effort and effort not in ("low", "medium", "high"):
        raise ValueError(f"REA_VLM_REASONING_EFFORT must be low, medium or high, got {effort!r}")
    return effort


SETUP_HINT = ("建议配置 VLM：设置 GEMINI_API_KEY 直接用 Gemini；用其他多模态模型（GPT-4o、豆包、Qwen-VL 等）时，"
              "设置 REA_VLM_BASE_URL、REA_VLM_API_KEY、REA_VLM_MODEL。配好后加 --vlm 重跑")
SETUP_HINT_EN = ("configure a VLM: set GEMINI_API_KEY to use Gemini directly; for another multimodal model (GPT-4o, Doubao, Qwen-VL...), "
                 "set REA_VLM_BASE_URL, REA_VLM_API_KEY and REA_VLM_MODEL. Then rerun with --vlm")


def vlm_note(info: dict, review: dict | None = None) -> str:
    """One line for reports / summaries: did the VLM (or an agent's review) actually contribute, and what to do if not."""
    from .i18n import T, semi

    base = _vlm_note(info)
    if review and review.get("shots"):
        seen = T("{by} reviewed {n}/{of} shots by eye; merged into the verdict", "{by} reviewed {n}/{of} shots by eye; merged into the verdict",
                 by=review.get("by", "agent"), n=review["shots"], of=review.get("of", "?"))
        return seen if (info.get("status") or "off") == "off" else f"{base.split(semi())[0]}{semi()}{seen}"
    return base


def _vlm_note(info: dict) -> str:
    from .i18n import T

    status = info.get("status") or ("ok" if info.get("used") else "off")
    asked, total = info.get("asked_shots", 0), info.get("total_shots", 0)
    # more shots than the call cap: the rest never went to the VLM, which "active" alone would hide
    capped = T("; only {a}/{n} shots were sent, the rest rely on deterministic forensics (raise --max-vlm-shots)",
               "; only {a}/{n} shots were sent, the rest rely on deterministic forensics (raise --max-vlm-shots)", a=asked, n=total) if 0 < asked < total else ""
    if status == "ok":
        return T("VLM active ({m})", "VLM active ({m})", m=info.get("model", "")) + capped
    if status == "partial":
        return T("VLM partly active ({m}: {ok}/{asked} shots answered, whole-video pass {w}); failed shots rely on deterministic forensics only",
                 "VLM partly active ({m}: {ok}/{asked} shots answered, whole-video pass {w}); failed shots rely on deterministic forensics only",
                 m=info.get("model", ""), ok=info.get("ok_shots", 0), asked=info.get("asked_shots", 0),
                 w=(T("succeeded", "succeeded") if info.get("whole_ok") else T("failed", "failed"))) + capped
    limited = T("live action / AI / 3D are told apart from pixel statistics only, so confidence is limited", "live action / AI / 3D are told apart from pixel statistics only, so confidence is limited")
    if status == "failed":
        err = (info.get("errors") or [""])[0]
        return T("VLM requested but every call failed ({m}: {e}), so this run is the same as no VLM; {l}. Retry later or switch models",
                 "VLM requested but every call failed ({m}: {e}), so this run is the same as no VLM; {l}. Retry later or switch models",
                 m=info.get("model", ""), e=err[:80], l=limited)
    if status == "not_configured":
        return T("VLM requested but no configuration found, so this run had no VLM; {l}. {h}", "VLM requested but no configuration found, so this run had no VLM; {l}. {h}", l=limited, h=T(SETUP_HINT, SETUP_HINT_EN))
    return T("No VLM; {l}. An agent that can see images: run rea-video review, look at each shot and merge with apply-review; otherwise {h}",
             "No VLM; {l}. An agent that can see images: run rea-video review, look at each shot and merge with apply-review; otherwise {h}", l=limited, h=T(SETUP_HINT, SETUP_HINT_EN))


def _data_uri(path: Path, mime: str) -> str:
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


def parse_json(text: str) -> dict:
    """The answer object in a model's reply: the last complete top-level one, after any reasoning or example.
    A reply cut off inside an object is an error, so the call is retried instead of keeping a fragment of it."""
    text = re.sub(r"<think>[\s\S]*?</think>", "", text or "", flags=re.I).strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    dec = json.JSONDecoder()
    found = None
    pos = text.find("{")
    while pos != -1:
        try:
            found, end = dec.raw_decode(text, pos)
            pos = text.find("{", end)
        except ValueError:
            if re.match(r"\{\s*\"", text[pos:]):
                raise ValueError("incomplete JSON object in VLM response") from None
            pos = text.find("{", pos + 1)  # a stray brace in the prose
    if found is None:
        raise ValueError("no JSON object in VLM response")
    return found


class VLMClient:
    # after this many requests in a row fail on every model, stop calling the service for this run
    MAX_DEAD_REQUESTS = 2
    REQUEST_ERRORS = (400, 413, 415, 422)  # the endpoint rejects this request's content, not the service being down

    def __init__(self, cfg: VLMConfig, cache_dir: Path | None = None):
        self.cfg = cfg
        self.media = cfg.media
        self.cache_dir = cache_dir
        self.dead_requests = 0
        self.dead_reason = ""  # what the last of those requests failed with: a skipped call reports it
        self.models = list(cfg.models)  # reordered: the last model that answered goes first
        self.video_part = cfg.video_part if cfg.video_part in ("image_url", "video_url") else "image_url"
        self._part_settled = cfg.video_part in ("image_url", "video_url")  # set by the user, or learned from an answer / a second refusal
        self._lock = threading.Lock()
        host = re.sub(r"^https?://", "", cfg.base_url).split("/")[0].rsplit("@", 1)[-1].split(":")[0]
        if cfg.base_url.lower().startswith("http://") and host not in ("localhost", "127.0.0.1", "::1", "[::1]"):
            LOG.warning("REA_VLM_BASE_URL is not HTTPS; the API key will be sent in plaintext to %s", host)
        if cache_dir:
            cache_dir.mkdir(parents=True, exist_ok=True)

    @property
    def gave_up(self) -> bool:
        return self.dead_requests >= self.MAX_DEAD_REQUESTS

    def describe(self) -> str:
        return self.cfg.describe()

    def _post(self, model: str, content: list[dict], max_tokens: int) -> tuple[str, str]:
        """The answer text and its finish_reason ("length" = cut off at max_tokens)."""
        body = json.dumps({"model": model, "messages": [{"role": "user", "content": content}],
                           "max_tokens": max_tokens, "temperature": 0.2,
                           **({"reasoning_effort": self.cfg.reasoning_effort} if self.cfg.reasoning_effort else {})}).encode()
        # urllib's default "Python-urllib/x.y" gets a 403 from some gateways, which looks like a bad key
        req = urllib.request.Request(self.cfg.base_url + "/chat/completions", data=body, method="POST",
                                     headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.cfg.api_key}",
                                              "User-Agent": f"rea-video/{__version__}"})
        with urllib.request.urlopen(req, timeout=self.cfg.timeout) as resp:
            data = json.loads(resp.read().decode())
        try:
            choice = data["choices"][0]
            content = choice["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:  # e.g. "choices": [] after a safety block -> try the next model
            raise ValueError(f"no answer in VLM response: {str(data)[:160]}") from exc
        finish = str(choice.get("finish_reason") or "") if isinstance(choice, dict) else ""
        if isinstance(content, list):  # some gateways return content parts
            content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
        if not isinstance(content, str) or not content.strip():
            # a thinking model can spend the whole budget reasoning and return no answer at all
            raise TruncatedAnswer("empty VLM answer (cut off at max_tokens)") if finish == "length" else ValueError("empty VLM answer")
        return content, finish

    def _answer(self, model: str, content: list[dict], max_tokens: int) -> dict:
        """Ask and parse. An answer cut off at max_tokens (finish_reason "length") is asked again once with a bigger
        budget, up to REA_VLM_MAX_TOKENS: thinking models spend part of the budget reasoning, so a call sized for the
        answer alone can stop mid-JSON. A truncated reply whose JSON still parsed is kept."""
        budget = max_tokens
        ceiling = max(max_tokens, self.cfg.max_tokens_ceiling)
        while True:
            finish = ""
            try:
                text, finish = self._post(model, content, budget)
                out = parse_json(text)
            except ValueError as exc:
                cut = isinstance(exc, TruncatedAnswer) or finish == "length"
                if not cut:
                    raise
                if budget >= ceiling:
                    raise TruncatedAnswer(f"{exc} (cut off at max_tokens={budget}; raise REA_VLM_MAX_TOKENS)") from None
                LOG.warning("VLM %s answer cut off at max_tokens=%d; asking again with %d", model, budget, min(ceiling, budget * 2))
                budget = min(ceiling, budget * 2)
                continue
            if finish == "length":
                LOG.info("VLM %s hit max_tokens=%d but its JSON was complete", model, budget)
            return out

    def ask_json(self, prompt: str, media: list[tuple[Path, str]], max_tokens: int = 4096) -> dict:
        # Use the configured order, not self.models: successful fallbacks reorder
        # the latter during a run. Never include the API key in the cache identity.
        request = {"prompt": prompt, "base_url": self.cfg.base_url.rstrip("/"),
                   "models": self.cfg.models, "max_tokens": max_tokens,
                   **({"reasoning_effort": self.cfg.reasoning_effort} if self.cfg.reasoning_effort else {})}
        h = hashlib.sha1(json.dumps(request, sort_keys=True, ensure_ascii=False).encode())
        for p, mime in media:
            h.update(mime.encode())
            h.update(hashlib.sha1(p.read_bytes()).digest())
        key = h.hexdigest()
        cached = self.cache_dir / f"{key}.json" if self.cache_dir else None
        if cached and cached.is_file():
            try:
                got = json.loads(cached.read_text(encoding="utf-8"))
                if isinstance(got, dict):
                    return got
            except (OSError, ValueError):
                pass  # a half-written file from an interrupted run: ask again
        if self.gave_up:
            # the reason goes first: callers keep the head of the message, and "skipped" alone hides a bad key or a 500
            raise RuntimeError(f"{self.dead_reason} (VLM skipped: earlier requests failed on every model)")
        has_video = any(mime.startswith("video/") for _, mime in media)
        part = self.video_part
        swapped = False

        def build(video_part: str) -> list[dict]:
            parts = [{"type": video_part, video_part: {"url": _data_uri(p, mime)}} if mime.startswith("video/")
                     else {"type": "image_url", "image_url": {"url": _data_uri(p, mime)}} for p, mime in media]
            return parts + [{"type": "text", "text": prompt}]

        content = build(part)
        last: Exception | None = None
        refused = False
        with self._lock:
            models_snapshot = list(self.models)
        for model in models_snapshot:
            for attempt in range(2):
                try:
                    t = time.time()
                    out = self._answer(model, content, max_tokens)
                    out["_model"] = model
                    out["_seconds"] = round(time.time() - t, 1)
                    if cached:
                        tmp = cached.with_name(f"{cached.name}.{os.getpid()}.{threading.get_ident()}.part")
                        tmp.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
                        tmp.replace(cached)
                    with self._lock:  # shots run in a thread pool
                        self.dead_requests = 0
                        if has_video:
                            self.video_part, self._part_settled = part, True
                        if model in self.models and self.models[0] != model:
                            self.models.remove(model)
                            self.models.insert(0, model)
                    return out
                except urllib.error.HTTPError as exc:
                    try:
                        why = exc.read()[:300].decode(errors="ignore").strip()
                    except Exception:
                        why = ""
                    last = RuntimeError(f"HTTP {exc.code} {exc.reason}: {why}" if why else f"HTTP {exc.code} {exc.reason}")
                    LOG.warning("VLM %s attempt %d failed: %s", model, attempt + 1, str(last)[:200])
                    if exc.code in self.REQUEST_ERRORS:
                        if has_video and not self._part_settled and not swapped:
                            # some endpoints take a clip only as a video_url part: try that form once
                            part, swapped = "video_url", True
                            content = build(part)
                            continue
                        if swapped:  # refused both ways: this endpoint does not take clips, stop trying the other form
                            with self._lock:
                                self._part_settled = True
                        # this request is what the endpoint refuses (too large, video not accepted): the same
                        # bytes will not pass a second time, and other shots are not affected
                        refused = True
                        break
                    if exc.code == 429:
                        try:
                            wait = float(exc.headers.get("Retry-After") or 5)
                        except (TypeError, ValueError):
                            wait = 5.0
                        time.sleep(min(max(wait, 1.0), 30.0))
                    elif 400 <= exc.code < 500 and exc.code != 408:
                        break  # bad key, unknown model: retrying this model changes nothing, the next one may answer
                    else:
                        time.sleep(1.5)
                except (OSError, http.client.HTTPException, ValueError, KeyError) as exc:
                    last = exc
                    LOG.warning("VLM %s attempt %d failed: %s", model, attempt + 1, str(exc)[:200])
                    if isinstance(exc, TruncatedAnswer):
                        break  # already asked again up to the ceiling: the same call would be cut off again
                    time.sleep(1.5)
        if not refused and not isinstance(last, (ValueError, KeyError)):  # transport/server errors, not a bad answer
            with self._lock:
                self.dead_reason = str(last)
                self.dead_requests += 1
        raise RuntimeError(f"all VLM models failed: {last}")


SHOT_PROMPT = """You are an expert in reverse-engineering video production. Determine how the underlying image in this shot was created and describe how to reproduce it.
Use only visible evidence. When uncertain, provide an honest probability distribution.

Underlying image categories (keys for label_probs; probabilities sum to 1):
- live_action: footage shot with a real camera/phone (real people and settings, natural light and physics, sensor noise, handheld shake, focus breathing, natural motion blur)
- ai_video: AI-generated video (text-to-video/image-to-video/reference-to-video). Common artifacts: distorted objects/fingers, flickering or boiling textures, implausible physics, garbled text, malformed background people, unnaturally perfect lighting/skin, slow floating motion, frozen ending frames
- avatar: talking digital avatar (portrait driven by audio, lip-sync, slight head movement, almost no body movement)
- cg_3d: conventional 3D render (Blender/C4D/UE), clean geometry, regular materials, consistent lighting, precise motion without deformation
- code_render: code/template-rendered imagery (motion graphics, typography, UI, charts, slide-style cards, gradients/frosted glass/neon glow, fractal or shader-generated color fields, particle/point-cloud/wireframe visualizations on dark backgrounds; parameter-generated graphics from tools such as Remotion/HTML/Canvas, Three.js, Manim, or AE Plexus/Trapcode)
- screen_capture: screen recording or webpage/app capture (real interface elements, cursor, scrolling)
- still_motion: a static image with pan/zoom (Ken Burns); no independent motion inside the image
- static_hold: a held still image or card with no motion
- anim_2d: 2D animation (hand-drawn frame-by-frame, Live2D, AE/Spine character animation, flat illustration style); stable lines and flat colors, rigged or frame-by-frame movement, sometimes changing every other frame
- stop_motion: stop-motion animation with physical materials such as clay, felt, paper puppets, or Lego; real texture and lighting, stepped movement, slight frame-to-frame flicker, fingerprints and material detail
- film_footage: footage from an existing film/TV production (movies, series, web dramas, vertical short dramas; common in commentary, montages, and highlight compilations): recognizable actors/shows, professional multi-camera lighting, extras and built sets, opening/end credits, station/platform watermark, widescreen image within letterboxing

For live-action or photorealistic imagery, also assess how it was shot and lit (the aspects fields). Mark these fields as not applicable for purely graphical, text, or interface imagery.

Identify any introduced real materials: live-action clips, real photos, product photos, brand logos, webpage/app screenshots, or screen recordings. List each in embedded_assets. Distinguish references from actual inserted pixels: products, logos, and people inside an AI-generated, 3D, or live-action image are references for reproduction (list them; the system classifies them as reference material); only screen recordings, screenshots, photos, or clips composited into a layout are real inserted pixels.

Distinguish: cartoon/3D-style AI video (deformation, flicker, imprecision) from true 3D rendering (stable, precise geometry); photorealistic AI video from live action (inspect hands, text, background detail, physics); AI animation from true 2D animation (wandering lines/deformation vs. stable, frame-precise lines); simulated stop-motion from real stop motion (materials drift between frames vs. the same physical object under unchanged lighting); existing film/TV footage (live_action is reserved for video made by its own creator/client) from AI dramas (overly perfect, uniform faces, faulty hands/text, few extras/backgrounds, object deformation). Disclaimers such as "cinematic look" or "for dramatic effect" in AI-drama commentary are not evidence of real film footage by themselves.
Educational images of organs, people, Earth, molecules, etc. made of glowing particles on a dark background are code-rendered particle systems, not solid 3D models, AI video, or live action: highlights consist of thousands of dots/lines without continuous light-and-dark surfaces, often with HUD-style chapter cards and callout lines.
Code-drawn imagery has no material texture: broad smooth gradients, flat color, glow, frosted-glass cards, and CSS 3D flip cards are code-rendered, not 3D renders (3D renders have fabric/wood/metal materials, shadows, and interactions between objects and light). Fractal zooms and shader-generated fields such as plasma are not live action or AI video.

If live-action or stop-motion footage has been modified by AI, list each edit in ai_edits: face swap, lip sync/dialogue change, full-shot restyling, outfit change, background replacement/green screen, object addition/removal/replacement, or face/body beautification. Cite visible artifacts (face edges, mismatched lips/jaw, hair/background boundary, inconsistent lighting). Otherwise use [].

<<PERFORMANCE>>

Deterministic analysis provides these reference signals (they may be wrong; visual evidence takes priority):
{hints}

Return JSON only, with no other text:
{{
  "label_probs": {{"live_action": 0, "ai_video": 0, "avatar": 0, "cg_3d": 0, "code_render": 0, "screen_capture": 0, "still_motion": 0, "static_hold": 0, "anim_2d": 0, "stop_motion": 0, "film_footage": 0}},
  "image_source": "ai_image|photo|graphic|screenshot|unknown",
  "evidence": ["specific visible evidence, with location/time where possible"],
  "generator_guess": "likely generation model or tool (e.g. Seedance/Kling/Veo/Hailuo/Blender/Remotion/CapCut template), or unknown",
  "description": "shot content: subject, action, setting, shot size, camera movement, lighting; for code-rendered imagery identify graphic elements (particles/gradients/charts/cards/text/vector shapes), their arrangement, color, movement (entrance, flow, deformation, camera push/orbit), and the position of text/numbers",
  "shot_size": "特写|近景|中景|全景|远景",
  "camera_move": "固定|推|拉|摇|移|跟|环绕|手持 (use measured camera_traj and net_zoom_pct in hints only as clues: subject movement toward/away from camera, handheld shake, or a missed cut may cause false positives; defer to the image if they disagree)",
  "style": "four dimensions of look/texture: (1) rendering medium (clearly distinguish unoutlined 3D CG ray-traced hard-surface/subsurface rendering, real-camera optics, 2.5D painterly illustration, 2D line art/flat color; never generalize unoutlined 3D CG as anime), (2) fine material texture (skin pores, fabric weave, brushed/worn metal, water/foliage particles), (3) lighting contrast (high-contrast dark backlight, soft diffuse light, hard rim light), (4) lens characteristics (out-of-focus foreground occlusion, wide-aperture bokeh, highlight bloom)",
  "overlay_text": ["text added in post (subtitles/titles), excluding text on physical objects in the scene"],
  "aspects": <<SHOT_ASPECTS>>,
  "material_origin": "real|ai_generated|rendered|mixed (mainly real material / AI-generated / creator-rendered / mixed)",
  "embedded_assets": [{{"kind": "real_footage|photo|screenshot|screen_recording|product_photo|logo|ai_image", "description": "what it is and where it appears", "is_real_material": true}}],
  "ai_edits": [{{"kind": "face_swap|lip_sync|restyle|outfit_swap|bg_replace|object_edit|beautify", "evidence": "visible artifact"}}],
  "performance": {{"who": "", "emotion": "", "intensity": "low|mid|high", "face": "", "body": "", "arc": [], "voice": "", "key": false, "move": "", "movers": 0, "full_body": null, "backdrop": "", "en": ""}},
  "replication": {{
    "image_prompt": "Image prompt in the report language to reproduce the first frame: specify shot size, camera tilt/angle, subject position/orientation, and four dimensions (rendering medium, fine material texture, lighting contrast, foreground blur/bokeh/bloom; explicitly state that unoutlined 3D CG has no black outline). Be specific and executable; describe a natural first-frame expression when people appear.",
    "video_prompt": "Video prompt in the report language to reproduce this shot: use measured motion signals (camera_traj and motion_regime) only as clues; trust frames when they disagree. Specify action, secondary environmental physics, end state, and camera movement direction/extent. For motion_regime=anchored_pose, keep the subject's core pose/orientation anchored and describe motion from parallax, wind in hair/clothes, water, particles/light, and subtle expression; include realistic secondary motion but do not invent large unobserved body movements. For motion_regime=articulated_action, describe the actual body-motion trajectory and final composition between first/last frames. Describe restrained, visible facial-muscle changes; use positive descriptions, not negative prompts.",
    "video_prompt_en": "same video prompt in English (use measured camera_traj and motion_regime as hints; frames win when they disagree; preserve secondary physics and 3D parallax without inventing unmeasured limb/torso actions)",
    "motion_prompt": "Motion-only prompt in the report language for image-to-video (first-frame/first-and-last-frame mode): describe only actual subject motion, environmental physics (wind/fluid/particles/light), end state, and camera movement direction/extent. Do not repeat static appearance, clothing, or set already visible in the first frame.",
    "motion_prompt_en": "same motion-only prompt in English (verified action progression, secondary physics, end state, and camera trajectory only; do not repeat static appearance/setting)"
  }}
}}"""

# appended to SHOT_PROMPT when one clip covers several jump-cut pieces of the same take
# which clip the shot pass gets: with its sound when someone speaks in it, so the delivery is heard, not read off lips
SOUND_NOTE = "\nThis segment includes original audio: describe performance.voice based on what you hear (tone, pace, volume, pauses, and whether the voice rises or falls at the end); do not infer it from lip movements alone.\n"
SILENT_NOTE = "\nNo speech was detected in this segment, and the clip has no audio: leave performance.voice blank.\n"

TAKE_NOTE = """
This clip consists of {n} jump-cut segments from the same camera and source take; later segments start {cuts} seconds after the clip begins.
Provide the production method, shooting setup, and source-material assessment (label_probs, aspects, embedded_assets, etc.) once for the full take.
Also add a segments array with one entry per segment, in order:
"segments": [{{"description": "subject, action, and end state for this segment", "replication": {{"video_prompt": "video prompt in the report language", "video_prompt_en": "same in English", "motion_prompt": "motion-only prompt in the report language for first-frame mode", "motion_prompt_en": "motion-only in English"}}}}]
"""


def take_results(raw: dict, n: int) -> list[dict]:
    """Split one answer about a jump-cut take into per-piece answers: the shared verdict, with each piece's own
    description and video prompt when the model gave one per piece."""
    segs = raw.pop("segments", None)
    segs = segs if isinstance(segs, list) and len(segs) == n else [None] * n
    out = []
    for seg in segs:
        r = copy.deepcopy(raw)
        if isinstance(seg, dict):
            if isinstance(seg.get("description"), str) and seg["description"].strip():
                r["description"] = seg["description"]
            rep = seg.get("replication")
            if isinstance(rep, dict):
                r["replication"] = {**(r.get("replication") or {}), **{k: v for k, v in rep.items() if isinstance(v, str) and v.strip()}}
        out.append(r)
    return out


WHOLE_PROMPT = """You are an expert in short-form video analysis. Watch and **listen carefully** to the entire video; analyze its structure, copy, sound, and overall production.
Describe audio in enough detail to reproduce it: whether narration is human or TTS, voice quality, and source. If an on-screen person speaks with matching lip movements and natural room/ambient sound, mark it as synchronized on-camera audio (on_camera). If no speaker is visible, or visible lips are not moving/do not match, mark it as voice-over (voice_over). Use both if both occur, or none if no one speaks. For each line, mark on_screen if the person speaking is visibly talking.
Describe background music style, mood, rhythm, and whether it is AI-generated or a known song. Consider video format when estimating source: an AI music video using one song whose lyrics describe the visuals is likely to use an AI-generated song; ordinary background music is more likely from a stock library. Name the song if recognized. Set lyrics_match_content when lyrics describe the specific content, characters, or products in the video.
Record each sound effect's timestamp, type, and corresponding visual event.
Analyze the entire editing package: list each non-subtitle styled-text element, title, chapter card, or label (including labels that follow objects), with timing, style, and animation. List every post-production meme, GIF, emoji, sticker, picture-in-picture window, arrow, or circle annotation with its in/out times and position (exclude content that is part of the original image).
Track identities consistently across shots: assign each main character (person, animal, cartoon, avatar, or featured product) an ID and describe its appearance well enough to redraw it. Do the same for locations (same location from different angles is one scene). List props, products, and logos separately.
Describe the narrative arc: each segment needs a one-sentence beat and a role describing its function in the story:
<<NARRATIVE_ROLES>>
Detected shot start times (seconds; in order, shot #1, #2, ...): {shots}

Return JSON only:
{{
  "summary": "one-sentence summary",
  "format": "口播|剧情|商品展示|知识讲解|MV|混剪|影视解说|其他",
  "hook": "how the opening 3 seconds grab attention",
  "highlights": ["2–4 effective techniques that could make the video popular or sell a product; state the technique, timestamp, and why it works; avoid vague claims"],
  "segments": [{{"start": 0.0, "end": 3.0, "role": "<<NARRATIVE_ENUM>>", "beat": "one-sentence point that could transfer to another topic", "copy": "spoken/caption text in this segment", "audio": "voice/music/sound effect"}}],
  "narration": {{"type": "tts|human|none|mixed", "source": "on_camera|voice_over|both|none", "voice": "gender/age quality/timbre", "style": "pace, emotion, verbal habits", "language": "zh|en|...",
                 "lines": [{{"start": 0.0, "end": 2.0, "speaker": "character ID or narrator", "on_screen": true, "text": "exact complete dialogue/narration, line by line; do not use ellipses",
                            "delivery": "tone, pace, volume, pauses (quiet/smiling/fast/sighing); leave blank if same as previous line"}}]}},
  "music": {{"present": true, "segments": [{{"start": 0.0, "end": 10.0}}], "style": "style", "genre": "genre", "mood": "mood",
            "instruments": ["main instruments"], "bpm_estimate": 0, "has_vocals": false,
            "source_guess": "ai_generated|stock_library|popular_song|original|unknown", "song_guess": "song title if recognized; otherwise blank",
            "lyrics_excerpt": "quote a few lines if vocals are present", "lyrics_match_content": false,
            "ending": "natural_end|fade_out|hard_cut", "beat_synced_cuts": false}},
  "sfx": [{{"t": 0.0, "type": "whoosh|pop|ding|click|typing|impact|laugh|applause|notification|cash|other", "description": "sound heard", "sync_with": "cut|text_pop|action|transition|none"}}],
  "ambience": "ambient sound (street/interior/none)",
  "mix": "relative levels of voice/music/SFX and whether music ducks under speech",
  "subtitles": {{"present": true, "style": "font/outline/color/position/word-by-word highlighting, etc."}},
  "text_effects": [{{"t": 0.0, "text": "text in a styled-text/title/label element", "kind": "花字|标题|章节牌|标签|弹幕", "style": "font, color, outline, background panel, size", "animation": "弹出/缩放/抖动/打字机/逐字高亮/滑入/无"}}],
  "stickers": [{{"t0": 0.0, "t1": 1.0, "what": "meme/GIF/emoji/static sticker/picture-in-picture/arrow/circle annotation", "where": "image location", "description": "what is depicted", "animated": true}}],
  "style": "overall visual style and grading: art direction, texture, palette, and possible reference style",
  "characters": [{{"id": "A", "name": "character/product/host/narrator name", "kind": "person|animal|cartoon|avatar|product|other", "look": "body type, hair/fur, clothing, accessories, distinguishing features", "role": "function in video", "voice": "voice quality if speaking; otherwise blank", "shots": [1, 2]}}],
  "scenes": [{{"id": "S1", "where": "location/setting", "when": "白天|夜晚|室内|不明", "look": "set, palette, lighting", "shots": [1, 2]}}],
  "props": [{{"name": "prop/product/logo/file", "note": "where it appears and its function", "shots": [1]}}],
  "aspects": <<VIDEO_ASPECTS>>,
  "overall_production": "main production method (live action/AI-generated/code-rendered/mixed) and evidence",
  "warnings": []
}}"""


from .aspects import prompt_block as _aspect_block  # noqa: E402
from .narrative import ROLE_GUIDE as _ROLE_GUIDE, ROLES as _ROLES  # noqa: E402

WHOLE_PROMPT = WHOLE_PROMPT.replace("<<NARRATIVE_ROLES>>", _ROLE_GUIDE).replace("<<NARRATIVE_ENUM>>", "|".join(_ROLES))

from .performance import GUIDE as _PERF_GUIDE  # noqa: E402

SHOT_PROMPT = SHOT_PROMPT.replace("<<SHOT_ASPECTS>>", _aspect_block(video=False)).replace("<<PERFORMANCE>>", _PERF_GUIDE.replace("{", "{{").replace("}", "}}"))
WHOLE_PROMPT = WHOLE_PROMPT.replace("<<VIDEO_ASPECTS>>", _aspect_block(video=True))

# An image-only reader (REA_VLM_MEDIA=frames, or "both" after the clip failed) gets one frame sheet per shot in the
# whole-video pass, evenly sampled above this many, and is told so: sent a clip, it refuses it or answers "no video".
WHOLE_MAX_SHEETS = 24
WHOLE_FRAMES_NOTE = ("\n\nNo video or audio is attached: the attachment is a chronological contact sheet ({n} images, {total} shots): {list}. "
                     "Analyze the visuals, copy, and structure from these images. Since you cannot hear audio, omit narration, music, sfx, ambience, and mix (these are provided by local audio analysis); also leave audio blank in segments.")
# Fields of the whole-video answer that only a model that heard the soundtrack can fill. An answer from frame sheets
# drops them, so a guess from the pictures does not override the measured audio (audio.py, sound_source.py).
WHOLE_SOUND_KEYS = ("narration", "music", "sfx", "ambience", "mix")


def shot_hints(features: dict, facts: dict, det_top: str, det_prob: float) -> str:
    keys = ["noise_sigma", "temporal_noise", "flat_ratio", "palette95", "dup_ratio", "camera", "camera_traj",
            "net_zoom_pct", "parallax_score", "kenburns_score", "local_motion_ratio", "pose_change", "motion_regime"]
    parts = [f"{k}={features.get(k):.3g}" if isinstance(features.get(k), float) else f"{k}={features.get(k)}"
             for k in keys if features.get(k) is not None or k in ("noise_sigma", "camera", "dup_ratio")]
    parts.append(f"temporal_family={facts.get('temporal_family')}, pulldown={facts.get('pulldown')}, graphic_score={facts.get('graphic_score')}, fine_dark={facts.get('fine_dark')}, vector_fill={facts.get('vector_fill')}")
    parts.append(f"确定性初判={det_top} ({det_prob:.0%})")
    return "; ".join(parts)


def _sec(v) -> float | None:
    """0.5 / "0.5" / "00:03" / "1:02.5" -> seconds; anything else -> None."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if v == v else None
    if isinstance(v, str):
        try:
            parts = [float(x) for x in v.strip().rstrip("s").split(":")]
        except ValueError:
            return None
        if 1 <= len(parts) <= 3:
            return sum(x * 60 ** i for i, x in enumerate(reversed(parts)))
    return None


_TIME_KEYS = ("t", "t0", "t1", "start", "end")


def _items(v) -> list[dict]:
    """A list of dicts with clean time fields (bad times dropped, not crashing consumers)."""
    out = []
    for e in v if isinstance(v, list) else []:
        if not isinstance(e, dict):
            continue
        e = dict(e)
        for k in _TIME_KEYS:
            if k in e:
                sec = _sec(e[k])
                if sec is None:
                    del e[k]
                else:
                    e[k] = sec
        out.append(e)
    return out


def normalize_whole(raw) -> dict | None:
    """Coerce the whole-video answer to the shape WHOLE_PROMPT asks for, so one malformed field (a model answering
    "narration": "none", or "t": "00:03") cannot crash finalize -- and keep crashing, since the answer is cached."""
    if not isinstance(raw, dict):
        return None
    w = dict(raw)
    for k in ("narration", "music", "subtitles", "aspects"):
        if k in w and not isinstance(w[k], dict):
            del w[k]
    for k in ("segments", "sfx", "text_effects", "stickers", "characters", "scenes", "props"):
        if k in w:
            w[k] = _items(w[k])
    for k, sub in (("narration", "lines"), ("music", "segments")):
        if k in w and sub in w[k]:
            w[k] = dict(w[k], **{sub: _items(w[k][sub])})
    for k in ("summary", "format", "hook", "ambience", "mix", "style", "overall_production"):
        if k in w and w[k] is not None and not isinstance(w[k], str):
            w[k] = str(w[k])
    if "highlights" in w:
        h = w["highlights"] if isinstance(w["highlights"], list) else [w["highlights"]]
        w["highlights"] = [str(x) for x in h if isinstance(x, (str, int, float)) and str(x).strip()][:5]
    if "warnings" in w and not isinstance(w["warnings"], list):
        w["warnings"] = [str(w["warnings"])] if w["warnings"] else []
    return w


def normalize_shot_result(raw: dict) -> dict:
    probs = raw.get("label_probs")
    probs = probs if isinstance(probs, dict) else {}
    ev = raw.get("evidence")
    if isinstance(ev, str):  # a bare string would otherwise be listed one character per line
        raw["evidence"] = [ev] if ev.strip() else []
    elif not isinstance(ev, list):
        raw["evidence"] = []
    clean = {}
    for k in LABELS:
        try:
            clean[k] = max(0.0, float(probs.get(k, 0.0)))
        except (TypeError, ValueError):
            clean[k] = 0.0
    total = sum(clean.values()) or 1.0
    raw["label_probs"] = {k: v / total for k, v in clean.items()}
    # the answer is cached, so a wrong type here would break the report on every later run, not only this one
    for k in _SHOT_TEXT:
        if k in raw and not isinstance(raw[k], str):
            raw[k] = _text(raw[k])
    for k in ("embedded_assets", "ai_edits", "segments"):
        if k in raw:
            raw[k] = [e for e in raw[k] if isinstance(e, dict)] if isinstance(raw[k], list) else []
    if "overlay_text" in raw:
        v = raw["overlay_text"]
        raw["overlay_text"] = [_text(e) for e in (v if isinstance(v, list) else [v]) if e not in (None, "", [], {})]
    for k in ("aspects", "replication"):
        if k in raw and not isinstance(raw[k], dict):
            del raw[k]
    if "performance" in raw:
        from .performance import clean as _perf

        raw["performance"] = _perf(raw["performance"])
    if "replication" in raw:
        raw["replication"] = {k: v if isinstance(v, str) else _text(v) for k, v in raw["replication"].items()}
    return raw


_SHOT_TEXT = ("description", "style", "generator_guess", "image_source", "shot_size", "camera_move", "material_origin")


def _text(v) -> str:
    """A model's stray list / number / null where a sentence was asked for, as one string."""
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        return "；".join(_text(e) for e in v if e not in (None, ""))
    if isinstance(v, dict):
        return json.dumps(v, ensure_ascii=False)
    return str(v)


def prompt_lang_note() -> str:
    """Appended to prompts: free-text answers follow the report language (enum values stay as given)."""
    from .i18n import lang

    if lang() == "en":
        return ("\n\nWrite every free-text value (evidence, description, style, summary, copy, prompts, aspects answers) in English. "
                "Keep enum values exactly as listed. `image_prompt` and `video_prompt` in English; `video_prompt_en` may repeat it.")
    return ("\n\nWrite every free-text value in Chinese, except verbatim dialogue/on-screen text and proper names. "
            "Keep enum values exactly as listed.")


def _video_reader(cache_dir: Path | None):
    """The reader REA_VLM_VIDEO_READER names, or None when unset."""
    from . import gemini

    name = os.getenv("REA_VLM_VIDEO_READER", "").strip().lower()
    if not name:
        return None
    if name == "agy":
        from .agy import AgyClient

        return AgyClient(cache_dir)
    if name == "claude":
        # Claude reads a clip as frames in time order (claude_reader.py).
        from .claude_reader import ClaudeClient

        return ClaudeClient(cache_dir)
    if name == "gemini":
        if not gemini.configured():
            raise ValueError("REA_VLM_VIDEO_READER=gemini needs GEMINI_API_KEY (or GOOGLE_API_KEY)")
        return gemini.GeminiClient()
    raise ValueError(f"REA_VLM_VIDEO_READER must be agy, claude or gemini, got {name!r}")


def make_video_reader(cache_dir: Path | None = None):
    """A reader that really watches a clip (REA_VLM_VIDEO_READER=agy|gemini), or None.

    A gateway can take a clip without error and still hand its model a still; this one is asked what only
    moving pictures show (the camera's path, see camera.py)."""
    return _video_reader(cache_dir)


def make_client(cache_dir: Path | None = None):
    """The configured image / video reader: an agent CLI named by REA_VLM_READER (agy or claude: it opens the files
    itself, no model endpoint), else the REA_VLM_* endpoint when set, else Gemini's own API, else None."""
    from . import gemini

    reader = os.getenv("REA_VLM_READER", "").strip().lower()
    if reader == "agy":
        from .agy import AgyClient

        return AgyClient(cache_dir)
    if reader == "claude":
        from .claude_reader import ClaudeClient

        return ClaudeClient(cache_dir)
    if reader:
        raise ValueError(f"REA_VLM_READER must be agy or claude, got {reader!r}")
    cfg = VLMConfig.from_env()
    if cfg is not None:
        return VLMClient(cfg, cache_dir)
    return gemini.GeminiClient() if gemini.configured() else None
