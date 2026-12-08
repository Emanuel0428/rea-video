"""rea-video command line."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

from .util import ASR_LANGS, LOG, OCR_LANGS, load_env_files, read_json, setup_logging, read_image, write_json
from .i18n import LANGS, T, U, set_lang, set_ui_lang
from .classify import LABELS
from .vlm import vlm_note



def _env(args) -> None:
    from .memory import pref

    # Do not read the current directory's .env: when run in someone else's repository, it could change the VLM URL or CAPSULE_CINEMA_PYTHON.
    files = [Path(__file__).resolve().parent.parent / ".env"]
    explicit = getattr(args, "env_file", None)
    env_file = explicit or pref("env_file")
    if env_file:
        if not Path(env_file).expanduser().is_file():
            # silently skipping it made people think the VLM was configured
            msg = U("env file not found: {p}", "env file not found: {p}", p=env_file)
            if explicit:
                raise SystemExit(f"rea-video: {msg}")
            LOG.warning("%s%s", msg, U(" (from prefs env_file)", " (from prefs env_file)"))
        files.insert(0, Path(env_file).expanduser())
    loaded = load_env_files(files)
    if loaded:
        LOG.debug("env loaded from %s", loaded)


def _ocr_lang(args) -> None:
    """--ocr-lang (or prefs ocr_lang) -> $REA_OCR_LANG, which overlay.get_ocr reads."""
    from .memory import pref

    lang = getattr(args, "ocr_lang", None) or pref("ocr_lang")
    if lang:
        if lang not in OCR_LANGS:
            raise SystemExit(U(f"error: unsupported OCR language {lang} (choose from: {', '.join(OCR_LANGS)})", f"error: unsupported OCR language {lang} (choose from: {', '.join(OCR_LANGS)})"))
        os.environ["REA_OCR_LANG"] = lang


def _asr_lang(args) -> None:
    """--asr-lang (or prefs asr_lang) -> $REA_ASR_LANG, which speech.transcribe reads."""
    from .memory import pref

    lang = getattr(args, "asr_lang", None) or pref("asr_lang")
    if lang:
        if lang not in ASR_LANGS:
            raise SystemExit(U(f"error: unsupported speech language {lang} (choose from: {', '.join(ASR_LANGS)})", f"error: unsupported speech language {lang} (choose from: {', '.join(ASR_LANGS)})"))
        os.environ["REA_ASR_LANG"] = lang


def _check_vlm_config() -> None:
    """Fail fast on a misconfigured VLM: a typo in REA_VLM_MEDIA must not silently run text-only."""
    from .vlm import VLMConfig

    try:
        VLMConfig.from_env()
    except ValueError as exc:
        raise SystemExit(f"rea-video: {exc}")


def _vlm_client(out: Path):
    from .vlm import make_client

    client = make_client(out / "vlm_cache")
    if client is None:
        raise SystemExit(U("rea-video: --vlm needs GEMINI_API_KEY, or REA_VLM_BASE_URL / REA_VLM_API_KEY / REA_VLM_MODEL",
                           "rea-video: --vlm needs GEMINI_API_KEY, or REA_VLM_BASE_URL / REA_VLM_API_KEY / REA_VLM_MODEL"))
    return client


def cmd_decompose(args) -> int:
    from .pipeline import decompose

    _ocr_lang(args)
    _asr_lang(args)

    out = Path(args.out) if args.out else Path("out") / Path(args.video).stem
    from .memory import pref

    meta = None
    if args.meta:
        s_meta = args.meta.strip()
        try:
            meta = json.loads(s_meta) if s_meta.startswith("{") else read_json(Path(s_meta))
        except (ValueError, OSError) as exc:
            raise SystemExit(U(f"rea-video: invalid --meta: {exc}", f"rea-video: invalid --meta: {exc}"))
    use_vlm = args.vlm or (pref("vlm") == "on" and not args.no_vlm)
    if use_vlm:
        _check_vlm_config()
    stems = not args.no_stems and pref("stems", "on") == "on"
    lang = args.lang or pref("lang", "zh")
    if lang not in LANGS:
        raise SystemExit(U(f"error: unsupported report language {lang} (choose from: {', '.join(LANGS)})", f"error: unsupported report language {lang} (choose from: {', '.join(LANGS)})"))
    b = decompose(args.video, out, use_vlm=use_vlm, whole_vlm=not args.no_whole, ocr=not args.no_ocr,
                  workers=args.workers, engine=args.engine or pref("engine"), platform_meta=meta, stems=stems,
                  packaging=not args.no_packaging, lang=lang, asr=not args.no_asr, max_shots_vlm=max(1, args.max_vlm_shots),
                  speakers=not args.no_speakers, survey=not args.no_survey, moments=not args.no_moments)
    res = {"out": str(out), "verdict": b["summary"]["verdict"], "shots": b["summary"]["shots"],
           "confidence": b["summary"]["confidence"], "vlm": b["summary"]["vlm"], "report": str(out / "report.html")}
    unseen = [s["id"] for s in b["shots"] if (s.get("base") or {}).get("uncertain") and not (s.get("vlm") or s.get("review"))]
    if unseen:
        res["next"] = U(f"{len(unseen)} shots have not been through an image model yet and stay unconfirmed: an agent that can see images runs rea-video review {out}, "
                        "looks at the frames and runs apply-review before answering whether it is AI; an agent that cannot should configure a VLM and rerun with --vlm",
                        f"{len(unseen)} shots have not been through an image model yet and stay unconfirmed: an agent that can see images runs rea-video review {out}, "
                        "looks at the frames and runs apply-review before answering whether it is AI; an agent that cannot should configure a VLM and rerun with --vlm")
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def cmd_survey(args) -> int:
    from .media import video_info
    from .memory import pref
    from .shots import build_track, detect_shots
    from .survey import run, vlm_asker

    out = Path(args.out) if args.out else Path("out") / Path(args.video).stem
    info = video_info(args.video)
    track = build_track(str(args.video), info)
    asker = None
    if args.vlm or (pref("vlm") == "on" and not args.no_vlm):
        _check_vlm_config()
        from .vlm import prompt_lang_note

        asker = vlm_asker(_vlm_client(out), prompt_lang_note())
    res = run(Path(args.video).expanduser().resolve(), out.expanduser().resolve(), track, detect_shots(track), info,
              asker=asker, workers=args.workers, detail=not args.no_detail)
    if res["status"] == "waiting":
        res["next"] = U("look at the images, answer the questions in tasks into the waiting files (independent: can run in parallel), then run the same command again",
                        "look at the images, answer the questions in tasks into the waiting files (independent: can run in parallel), then run the same command again")
    else:
        res["next"] = U("run rea-video decompose (same -o): shots follow these cuts, key frames and rhythm go into the report",
                        "run rea-video decompose (same -o): shots follow these cuts, key frames and rhythm go into the report")
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


def cmd_moments(args) -> int:
    """Special moments, coarse to fine: the stretches from the words and an overview, then the key frames of each."""
    import shutil

    from . import moments as mo
    from .memory import pref
    from .pipeline import finalize

    out = Path(args.out_dir)
    b = read_json(out / "breakdown.json")
    set_lang(b.get("lang", "zh"))
    if args.redo and (out / "moments").is_dir():
        shutil.rmtree(out / "moments")
        b.get("moments", {}).pop("items", None)
        if "moments" in b:
            b["moments"]["status"] = "pending"
    m = b.setdefault("moments", {})
    track = None
    if ("hints" not in m or "measured" not in m) and Path(b["source"]["path"]).is_file():
        from .media import video_info
        from .shots import build_track

        track = build_track(b["source"]["path"], video_info(b["source"]["path"]))
    if "hints" not in m:
        voc = out / "stems" / "vocals.wav"
        m.update(genre=mo.genre(b), status="pending",
                 hints=mo.hints((b.get("speech") or {}).get("lines") or [], voc if voc.is_file() else None, track, b["source"]["duration"]))
    if "measured" not in m and track is not None:  # a breakdown from before the frame measurements
        fps = float(b["source"].get("fps") or track.fps or 30.0)
        skips = [(int(round(s["transition"]["start"] * fps)), int(round(s["transition"]["end"] * fps)))
                 for s in (b.get("shots") or [])[1:] if s.get("transition")]
        m["measured"] = mo.measured(track, [s["start_frame"] for s in (b.get("shots") or [])[1:]], skip=skips)
    asker = None
    if args.vlm or (pref("vlm") == "on" and not args.no_vlm):
        _check_vlm_config()
        from .vlm import prompt_lang_note

        asker = mo.vlm_asker(_vlm_client(out), prompt_lang_note())
    res = mo.run(b, out, asker=asker)
    if res["status"] == "waiting":
        res["next"] = T("look at the images, answer as the task says into the waiting file (set filled to true), then run the same command again",
                        "look at the images, answer as the task says into the waiting file (set filled to true), then run the same command again")
        write_json(out / "breakdown.json", b, compact=True)
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return 0
    finalize(b, out)
    from .moments import summary_line

    print(summary_line(b) or T("No special moments found", "No special moments found"))
    for it in b["moments"].get("items") or []:
        f = it.get("files") or {}
        print(f"  {it['id']}: " + " ".join(f[k] for k in ("strip", "slow", "reveal", "clip") if f.get(k)))
    print(T("The report's “Special moments” section and video/moments.md are updated", "The report's “Special moments” section and video/moments.md are updated"))
    return 0


def cmd_review(args) -> int:
    """Write review_tasks.json + review_answers.json so a multimodal agent can act as the VLM."""
    from .review import build_tasks

    out = Path(args.out_dir)
    b = read_json(out / "breakdown.json")
    set_lang(b.get("lang", "zh"))
    tasks, answers = build_tasks(b, str(out))
    from .util import dumps_rows

    (out / "review_tasks.json").write_text(dumps_rows(tasks), encoding="utf-8")
    ans_path = out / "review_answers.json"
    if args.force or not ans_path.is_file():
        ans_path.write_text(dumps_rows(answers), encoding="utf-8")
    high = [s for s in tasks["shots"] if s["priority"] == "high"]
    print(U(f"{len(tasks['shots'])} shots to review by eye, {len(high)} first: ", f"{len(tasks['shots'])} shots to review by eye, {len(high)} first: ") + ", ".join(f"{s['id']}({'; '.join(s['why'])})" for s in high))
    print(U("Instructions and image paths: ", "Instructions and image paths: ") + str(out / 'review_tasks.json'))
    print(U("Write answers to: ", "Write answers to: ") + str(ans_path))
    print(U(f"Then run: rea-video apply-review {out} --by <your name>", f"Then run: rea-video apply-review {out} --by <your name>"))
    return 0


def cmd_apply_review(args) -> int:
    from .pipeline import finalize
    from .review import apply_answers

    out = Path(args.out_dir)
    b = read_json(out / "breakdown.json")
    if args.lang:
        b["lang"] = args.lang
    set_lang(b.get("lang", "zh"))
    answers = read_json(Path(args.answers) if args.answers else out / "review_answers.json")
    from .memory import pref

    log = apply_answers(b, answers, by=args.by or pref("reviewer"))
    b = finalize(b, out)
    for p in log["problems"]:
        print(U(f"skipped {p}", f"skipped {p}"))
    if log.get("unanswered"):
        print(U(f"skipped {len(log['unanswered'])} unanswered shots", f"skipped {len(log['unanswered'])} unanswered shots"))
    changed = [(r["id"], log["before"][r["id"]], r["base"]["label"]) for r in b["shots"]
               if r["id"] in log["before"] and log["before"][r["id"]] != r["base"]["label"]]
    print(U(f"merged {len(log['applied'])}/{len(b['shots'])} shots, {len(changed)} changed", f"merged {len(log['applied'])}/{len(b['shots'])} shots, {len(changed)} changed") +
          (U("：", ": ") + ", ".join(f"{i} {a}→{c}" for i, a, c in changed) if changed else ""))
    print(U("Verdict: ", "Verdict: ") + b['summary']['verdict'])
    print(f"VLM: {b['summary']['vlm']}")
    if log.get("packaging"):
        print(U("Merged packaging review: ", "Merged packaging review: ") + ", ".join(f"{k} {n}" for k, n in log["packaging"].items()))
    if not log["applied"] and not log.get("packaging") and not log["problems"]:
        print(U("no shots to merge in the answers file (fill review_answers.json following review_tasks.json first)", "no shots to merge in the answers file (fill review_answers.json following review_tasks.json first)"))
    return 0 if log["applied"] or log.get("packaging") else 1


def cmd_stems(args) -> int:
    from .stems import extract_stems

    out = Path(args.out) if args.out else Path("out") / Path(args.video).stem
    print(json.dumps(extract_stems(args.video, out), ensure_ascii=False, indent=2))
    return 0


def cmd_probe(args) -> int:
    from .media import require_tools, video_info
    from .probe import provenance

    require_tools(("ffprobe",))
    info = video_info(args.video)
    p = provenance(info)
    p.pop("tags", None) if not args.tags else None
    print(json.dumps({"width": info.width, "height": info.height, "fps": info.fps, "duration": info.duration,
                      "vcodec": info.vcodec, "aspect_ratio": info.aspect_ratio, "provenance": p}, ensure_ascii=False, indent=2))
    return 0


def cmd_eval(args) -> int:
    from .evaluate import evaluate

    _ocr_lang(args)

    if args.vlm:
        _check_vlm_config()
    res = evaluate(Path(args.labels), Path(args.out), use_vlm=args.vlm, ocr=not args.no_ocr, reuse=not args.fresh,
                   only=set(args.only.split(",")) if args.only else None, stems=args.stems)
    print(json.dumps(res["summary"], ensure_ascii=False, indent=2))
    gone = res["summary"].get("missing")
    if gone:
        print("rea-video: " + U("scored {n} of {m} videos, files missing for: {ids}", "scored {n} of {m} videos, files missing for: {ids}",
                                  n=res["summary"]["videos"], m=res["summary"]["videos_listed"], ids=", ".join(gone)), file=sys.stderr)
    return 0


def cmd_videomd(args) -> int:
    from .videomd import write

    root = Path(args.out_dir)
    if args.check:
        from .videomd import check

        errs = check(root)
        print("\n".join(errs) if errs else T("conforms to the VIDEO.md spec", "conforms to the VIDEO.md spec"))
        return 1 if errs else 0
    b = read_json(root / "breakdown.json")
    set_lang(b.get("lang", "zh"))
    print(write(b, root))
    return 0


def cmd_clean_paths(args) -> int:
    from .clean_paths import clean_paths

    rows = clean_paths(Path(args.dir), apply=args.apply)
    changed = [r for r in rows if r["cleaned"]]
    kept = [r for r in rows if r["kept"]]
    for r in changed:
        print(f"{'cleaned' if args.apply else 'would clean'} {r['package']}: {', '.join(r['cleaned'])}")
    for r in kept:
        print(f"still has local paths {r['package']}: {', '.join(r['kept'])}")
    for r in rows:
        if r["error"]:
            print(f"failed {r['package']}: {r['error']}", file=sys.stderr)
    print(T("{n} packages, {c} {v}, {k} still hold local paths a later step needs (leave those files out when sharing)",
            "{n} packages, {c} {v}, {k} still hold local paths a later step needs (leave those files out when sharing)",
            n=len(rows), c=len(changed), v=T("cleaned", "cleaned") if args.apply else T("to clean (add --apply)", "to clean (add --apply)"), k=len(kept)))
    return 1 if any(r["error"] for r in rows) else 0


def cmd_pdf(args) -> int:
    from .pdf import write_pdf

    try:
        print(write_pdf(Path(args.out_dir)))
    except RuntimeError as e:
        print(f"rea-video: {e}", file=sys.stderr)
        return 1
    return 0


def cmd_capsule(args) -> int:
    from .integrations.capsule_cinema import export_capsule_analysis

    b = read_json(Path(args.breakdown))
    out = export_capsule_analysis(b, Path(args.out) if args.out else Path(args.breakdown).with_name("capsule_analysis.json"))
    print(out)
    return 0


def _capsule_root(args, check: bool = True) -> Path:
    from .memory import capsule_root

    root = capsule_root(args.capsule_root)
    if check and not root.is_dir():
        raise SystemExit(U(f"capsule-cinema repo not found: {root}. Pass --capsule-root, or set it once with: rea-video prefs capsule_root <path>",
                           f"capsule-cinema repo not found: {root}. Pass --capsule-root, or set it once with: rea-video prefs capsule_root <path>"))
    return root


def cmd_remake_plan(args) -> int:
    from .integrations.capsule_cinema import build_remake_jobs

    bdir = Path(args.breakdown).parent
    root = _capsule_root(args)
    try:  # the jobs are the remake plan's units as they stand: change the model or the swaps with `rea-video plan`
        jobs = build_remake_jobs(read_json(Path(args.breakdown)), bdir, capsule_root=root)
    except ValueError as exc:
        print(f"rea-video: {exc}", file=sys.stderr)
        return 2
    print(jobs)
    return 0


def _capsule_python(explicit: str | None, capsule_root: Path) -> str:
    """Interpreter for capsule-cinema: --python > $CAPSULE_CINEMA_PYTHON > <capsule-root>/.venv/bin/python > current interpreter."""
    if explicit or os.getenv("CAPSULE_CINEMA_PYTHON"):
        return explicit or os.environ["CAPSULE_CINEMA_PYTHON"]
    venv = capsule_root.expanduser() / ".venv/bin/python"
    return str(venv) if venv.is_file() else sys.executable


def _run_integration(script: str, python: str, argv: list[str]) -> int:
    import subprocess

    path = Path(__file__).resolve().parent / "integrations" / script
    return subprocess.call([python, str(path), *argv])


def _capsule_command(args, argv: list[str]) -> int:
    """Generation, assembly and checks belong to Capsule Cinema: run its command in its own environment."""
    import subprocess

    from .memory import capsule_root

    # capsule-root trusts only CLI arguments and user preferences; jobs.json may be supplied by others and must not choose the interpreter or imported code.
    root = capsule_root(getattr(args, "capsule_root", None))
    script = root / "scripts" / "remake_reference.py"
    if not script.is_file():
        raise SystemExit(U("Capsule Cinema does the generation, assembly and checks, but it was not found at {r}. Install "
                           "https://github.com/JuneYaooo/capsule-cinema , then pass --capsule-root or run: rea-video prefs capsule_root <path>",
                           "Capsule Cinema does the generation, assembly and checks, but it was not found at {r}. Install "
                           "https://github.com/JuneYaooo/capsule-cinema , then pass --capsule-root or run: rea-video prefs capsule_root <path>", r=root))
    return subprocess.call([_capsule_python(getattr(args, "python", None), root), str(script), *argv], cwd=root)


def cmd_remake_run(args) -> int:
    jobs = Path(args.jobs).expanduser().resolve()
    try:
        eng = str((json.loads(jobs.read_text(encoding="utf-8")) or {}).get("engine") or "")
    except (OSError, ValueError):
        eng = ""
    if eng in ("gemini-omni-flash", "veo-3.1"):
        root = _capsule_root(args)
        argv = ["--jobs", str(jobs), "--capsule-root", str(root)]
        argv += (["--only", args.only] if args.only else []) + (["--dry-run"] if args.dry_run else [])
        return _run_integration("run_remake.py", _capsule_python(args.python, root), argv)
    return _capsule_command(args, ["run", str(jobs)] + (["--only", args.only] if args.only else []) + (["--dry-run"] if args.dry_run else []))


def cmd_capsule_draft(args) -> int:
    root = _capsule_root(args)
    argv = ["--breakdown", str(Path(args.breakdown).expanduser().resolve()), "--capsule-root", str(root)]
    argv += ["--capsule-name", args.capsule_name] if args.capsule_name else []
    argv += ["--capsule-display-name", args.capsule_display_name] if args.capsule_display_name else []
    argv += ["--write-capsule"] if args.write_capsule else []
    argv += ["--overwrite-capsule"] if args.overwrite_capsule else []
    argv += ["--keep-source-text"] if args.keep_source_text else []
    return _run_integration("to_capsule.py", _capsule_python(args.python, root), argv)


def cmd_assemble(args) -> int:
    bpath = Path(args.breakdown).expanduser().resolve()
    pkg = bpath.parent
    rpath = Path(args.results).expanduser().resolve()
    retime = getattr(args, "retime", "smooth") or "smooth"
    if retime == "smooth":
        from .memory import capsule_root
        from .remake import assemble as local_assemble

        out_dir = Path(args.out).expanduser().resolve() if args.out else rpath.parent
        mine = out_dir / "mine.json"
        extra = read_json(mine).get("results", {}) if mine.is_file() else {}
        code_v = pkg / "code" / "remake.mp4"
        log_txt = local_assemble(bpath, rpath, out_dir=out_dir, overlays=bool(args.overlays),
                                 code_video=code_v if code_v.is_file() else None, extra=extra, retime="smooth")
        print(log_txt)
        log = json.loads(log_txt)
        root = capsule_root(getattr(args, "capsule_root", None))
        if (root / "scripts" / "remake_reference.py").is_file() and Path(log["remake"]).is_file():
            return _capsule_command(args, ["compare", str(pkg), str(log["remake"]), "--remake-video", str(log["remake"]),
                                           "-o", str(Path(log["remake"]).parent / "qa")])
        return 0
    argv = ["assemble", str(pkg), "--results", str(rpath)]
    argv += ["-o", str(Path(args.out).expanduser().resolve())] if args.out else []
    return _capsule_command(args, argv + ([] if args.overlays else ["--no-overlays"]))


def cmd_tiles(args) -> int:
    """Time-labelled frame grid for close inspection of a passage."""
    import cv2
    import numpy as np

    from .media import extract_frame, video_info
    from .visual import shot_sheet

    # bad numbers used to die deep inside numpy / PIL with a traceback, or silently print an empty result
    if args.every <= 0:
        raise SystemExit(U("rea-video: --every must be greater than 0 (seconds between frames)", "rea-video: --every must be greater than 0 (seconds between frames)"))
    if Path(args.video).is_dir() and (Path(args.video) / "breakdown.json").is_file():
        pkg_dir = Path(args.video)
        sp = Path(read_json(pkg_dir / "breakdown.json")["source"]["path"])
        args.video = str(pkg_dir / sp if not sp.is_absolute() and (pkg_dir / sp).is_file() else sp)  # a package: its source video
    if args.start < 0:
        raise SystemExit(U("rea-video: --start cannot be negative", "rea-video: --start cannot be negative"))
    if args.cols < 1:
        raise SystemExit(U("rea-video: --cols must be at least 1", "rea-video: --cols must be at least 1"))
    if args.max < 1:
        raise SystemExit(U("rea-video: --max must be at least 1", "rea-video: --max must be at least 1"))
    if args.cell < 1:
        raise SystemExit(U("rea-video: --cell must be at least 1", "rea-video: --cell must be at least 1"))
    info = video_info(args.video)
    end = args.end if args.end is not None else info.duration
    if args.start >= end:
        raise SystemExit(U(f"rea-video: --end must be after --start (video is {info.duration:.2f} s)", f"rea-video: --end must be after --start (video is {info.duration:.2f} s)"))
    times = list(np.arange(args.start, end, args.every))[: args.max]
    import tempfile

    focus_box = None
    if getattr(args, "focus", None):
        try:
            vals = [float(v) for v in str(args.focus).replace("，", ",").split(",")]
        except ValueError:
            vals = []
        if len(vals) != 4 or not (0.0 <= vals[0] < vals[2] <= 1.0 and 0.0 <= vals[1] < vals[3] <= 1.0):
            raise SystemExit(U("rea-video: --focus must be x0,y0,x1,y1 in 0..1 with x0<x1 and y0<y1",
                               "rea-video: --focus must be x0,y0,x1,y1 in 0..1 with x0<x1 and y0<y1"))
        focus_box = vals
    frames, kept_times = [], []
    with tempfile.TemporaryDirectory() as tmpd:
        for i, t in enumerate(times):
            if focus_box:  # a region of the frame, enlarged to the cell width (x0,y0,x1,y1 in 0-1)
                x0, y0, x1, y1 = focus_box
                p = extract_frame(args.video, float(t), Path(tmpd) / f"tile_{i:03d}.jpg")
                img = read_image(p)
                if img is not None:
                    h, w = img.shape[:2]
                    img = img[int(y0 * h):max(int(y0 * h) + 2, int(y1 * h)), int(x0 * w):max(int(x0 * w) + 2, int(x1 * w))]
                    img = cv2.resize(img, (args.cell, max(2, int(args.cell * img.shape[0] / max(1, img.shape[1])))), interpolation=cv2.INTER_CUBIC)
            else:
                p = extract_frame(args.video, float(t), Path(tmpd) / f"tile_{i:03d}.jpg", width=args.cell)
                img = read_image(p)
            if img is not None:
                if getattr(args, "grid", False):  # tenths of the whole frame, for placing a point (x, y in 0-1, top left 0,0)
                    h, w = img.shape[:2]
                    for k in range(1, 10):
                        x, y = int(w * k / 10), int(h * k / 10)
                        cv2.line(img, (x, 0), (x, h), (0, 255, 255), 1)
                        cv2.line(img, (0, y), (w, y), (0, 255, 255), 1)
                        cv2.putText(img, f".{k}", (x + 2, 12), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0, 255, 255), 1)
                        cv2.putText(img, f".{k}", (2, y - 2), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0, 255, 255), 1)
                frames.append(img)
                kept_times.append(float(t))
    rows = [frames[i:i + args.cols] for i in range(0, len(frames), args.cols)]
    paths = []
    for r, row in enumerate(rows):
        out = Path(args.out) if len(rows) == 1 else Path(args.out).with_name(f"{Path(args.out).stem}_{r + 1}{Path(args.out).suffix}")
        shot_sheet(row, kept_times[r * args.cols:(r + 1) * args.cols], out, n=len(row), cell_w=args.cell)
        paths.append(str(out))
    print(json.dumps({"tiles": paths, "times": [round(float(t), 3) for t in kept_times]}, ensure_ascii=False))
    return 0


def cmd_frames(args) -> int:
    from .layers import scene_frames

    if args.every <= 0:
        raise SystemExit(U("rea-video: --every must be greater than 0", "rea-video: --every must be greater than 0"))
    out = Path(args.out_dir)
    if not (out / "breakdown.json").is_file():
        raise SystemExit(U(f"rea-video: no breakdown.json in {out}, run decompose first", f"rea-video: no breakdown.json in {out}, run decompose first"))
    res = scene_frames(out, every=args.every, n_points=args.points, all_shots=args.all)
    if not res["scenes"]:
        print(T("no code-rendered shots (add --all to cover every shot)", "no code-rendered shots (add --all to cover every shot)"))
        return 0
    print(json.dumps({"scenes": len(res["scenes"]), "file": str(out / "frames" / "scenes.json"),
                      "cuts": [s["start"] for s in res["scenes"]]}, ensure_ascii=False))
    return 0


def cmd_compare(args) -> int:
    for p in (args.ref, args.remake):
        if not Path(p).is_file():
            raise SystemExit(U(f"rea-video: not found: {p}", f"rea-video: not found: {p}"))
    from .layers import compare

    if args.every <= 0:
        raise SystemExit(U("rea-video: --every must be greater than 0", "rea-video: --every must be greater than 0"))
    res = compare(args.ref, args.remake, every=args.every, out=Path(args.out) if args.out else None,
                  scenes=Path(args.scenes) if args.scenes else None, worst=args.worst)
    brief = {k: res[k] for k in ("score", "place", "shape", "offset", "advice", "worst") if k in res}
    if res.get("scenes"):
        brief["lowest_scenes"] = res["scenes"][:5]
    if res.get("sheet"):
        brief["sheet"] = res["sheet"]
    print(json.dumps(brief, ensure_ascii=False, indent=1))
    return 0


def cmd_remake(args) -> int:
    """The plan is rea-video's; Capsule Cinema takes it from there (stills, clips in, assembly, status, check)."""
    out = Path(args.out_dir).expanduser().resolve()
    if not (out / "breakdown.json").is_file():
        raise SystemExit(U(f"rea-video: no breakdown.json in {out}, run decompose first", f"rea-video: no breakdown.json in {out}, run decompose first"))
    if args.code:
        from .code_remake import code_remake

        b = read_json(out / "breakdown.json")
        if any(sh["base"]["label"] == "code_render" for sh in b["shots"]) and not (out / "code" / "remake.mp4").is_file():
            try:
                code_remake(out)
            except (ValueError, OSError, RuntimeError) as exc:
                print(f"rea-video: code-remake: {exc}", file=sys.stderr)
    args.breakdown = str(out / "breakdown.json")
    args.capsule_root = getattr(args, "capsule_root", None)
    root = _capsule_root(args)
    args.capsule_root = str(root)
    rc = cmd_remake_plan(args)
    if rc:
        return rc
    return _capsule_command(args, ["assemble", str(out)] + (["--no-overlays"] if args.no_overlays else []))


def cmd_code_remake(args) -> int:
    from .code_remake import code_remake

    out = Path(args.out_dir)
    if not (out / "breakdown.json").is_file():
        raise SystemExit(U(f"rea-video: no breakdown.json in {out}, run decompose first", f"rea-video: no breakdown.json in {out}, run decompose first"))
    try:
        res = code_remake(out, reset=args.reset, render=not args.no_render, score=not args.no_compare)
    except ValueError as e:
        raise SystemExit(f"rea-video: {e}")
    res.pop("matched", None)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


def cmd_drive(args) -> int:
    from .drive import drive, join

    out = Path(args.out_dir)
    if not (out / "breakdown.json").is_file():
        raise SystemExit(U(f"rea-video: no breakdown.json in {out}, run decompose first", f"rea-video: no breakdown.json in {out}, run decompose first"))
    try:
        if args.join is not None:
            res = join(out, Path(args.join) if args.join else None)
        else:
            shots = None
            if args.shots:
                shots = []
                for part in args.shots.split(","):
                    a, _, z = part.strip().partition("-")
                    shots += list(range(int(a), int(z or a) + 1))
            res = drive(out, shots=shots, depth=args.depth, clean=not args.no_clean, prefer=args.prefer, max_s=args.max)
            res = {k: v for k, v in res.items() if k != "segments"} | {"segments": [
                {k: s[k] for k in ("id", "start", "end", "duration", "cut_in", "cuts_inside")} for s in res["segments"]],
                "readme": str(out / "drive" / "README.md")}
    except (ValueError, FileNotFoundError) as e:
        raise SystemExit(f"rea-video: {e}")
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


def cmd_summary(args) -> int:
    """Compact, agent-friendly view of a breakdown (instead of reading the whole JSON)."""
    from .i18n import T, join

    b = read_json(Path(args.breakdown))
    set_lang(b.get("lang", "zh"))
    s = b["summary"]
    lines = [f"{b['source']['filename']} | {b['source']['duration']}s {b['source']['width']}x{b['source']['height']} {b['source']['fps']}fps",
             f"{T('Verdict', 'Verdict')}: {s['verdict']}", f"{T('Confidence', 'Confidence')}: {s['confidence']}", f"VLM: {s.get('vlm') or vlm_note(b['analysis']['vlm'])}", ""]
    from . import narrative

    steps = narrative.beats(b)
    if steps:
        lines[-1:-1] = [T("Narrative", "Narrative") + ": " + " → ".join(
            f"#{s['shots'][0]}" + (f"-{s['shots'][-1]}" if len(s['shots']) > 1 else "") + f" {s['role_zh'] or (s['points'] or ['?'])[0][:16]}" for s in steps)]
    vc = b.get("video_context") or {}
    if vc.get("transcoded"):
        lines.append(T("Platform transcode: {p} (noise evidence unusable; native 30fps without duplicate frames: {n})", "Platform transcode: {p} (noise evidence unusable; native 30fps without duplicate frames: {n})",
                       p=join(vc.get("platform", [])), n=vc.get("native30")))
    prov = b.get("provenance", {})
    if prov.get("aigc") or prov.get("hints"):
        lines.append(f"{T('Metadata', 'Metadata')}: aigc={prov.get('aigc')} hints={prov.get('hints')}")
    from .aspects import shot_text
    from .memory import hint_for, patterns

    pats = patterns()
    low_n = sum(r["base"]["confidence"] < 0.6 for r in b["shots"])
    mark_low = low_n <= len(b["shots"]) / 2  # when most shots are low, one line says so instead of a tag on every row
    if not mark_low:
        sure = [str(r["index"]) for r in b["shots"] if r["base"]["confidence"] >= 0.6]
        lines.append(T("Low confidence: {n}/{m} shots below 0.6, review them all", "Low confidence: {n}/{m} shots below 0.6, review them all", n=low_n, m=len(b["shots"]))
                     + (T(" (all but #{s})", " (all but #{s})", s=",".join(sure)) if sure else ""))
    notes: list[str] = []  # the same "unconfirmed" sentence repeats across shots: number it and print it once below the table

    def note_ref(text: str) -> str:
        if text not in notes:
            notes.append(text)
        return T("open question {i}", "open question {i}", i="①②③④⑤⑥⑦⑧⑨⑩"[notes.index(text)] if notes.index(text) < 10 else f"({notes.index(text) + 1})")

    for r in b["shots"]:
        base = r["base"]
        alt = next((kv for kv in sorted(base["probs"].items(), key=lambda kv: -kv[1]) if kv[0] != base["label"]), ("-", 0.0))
        det = r["deterministic"]["probs"]
        past = None if base["decided_by"] == "user" or r.get("review") else hint_for(max(det, key=det.get), pats)  # looked at: settled
        mat = (r.get("material") or {}).get("origin_zh", "")
        second = T("(user correction)", "(user correction)") if base["decided_by"] == "user" else T("(runner-up {l} {p:.2f})", "(runner-up {l} {p:.2f})", l=alt[0], p=alt[1])
        lines.append(f"#{r['index']:>2} {r['start']:7.2f}-{r['end']:7.2f} {base['label']:<14} {base['confidence']:.2f} {second} "
                     f"| {T('material', 'material')}:{mat} | {T('overlays', 'overlays')}:{','.join(sorted({l['kind'] for l in r.get('layers', [])})) or '-'} | {r['features'].get('camera')}"
                     + (T("  ← low confidence, review it", "  ← low confidence, review it") if mark_low and base["confidence"] < 0.6 else "")
                     + (f"  ← {note_ref(base['uncertain'])}" if base.get("uncertain") else "")
                     + (T("  ← disputed: {d}", "  ← disputed: {d}", d=base["disputed"]) if base.get("disputed") else "")
                     + (T("  ← material origin corrected by the user", "  ← material origin corrected by the user") if (r.get("material") or {}).get("user_corrected") else "")
                     + (f"  ← {past}" if past else "")
                     + (f" | {shot_text(r, brief=True)}" if r["base"]["label"] in ("live_action", "avatar") and shot_text(r, brief=True) else "")
                     + (T(" | {n} motion events, element crops {f}", " | {n} motion events, element crops {f}", n=len(r["motion"].get("events", [])),
                          f=r["motion"]["elements_sheet"]) if r["base"]["label"] in ("code_render", "screen_capture")
                        and (r.get("motion") or {}).get("elements_sheet") else ""))
    if notes:
        lines += [f"{note_ref(n)}: {n}" for n in notes]
    if s.get("aspects"):
        lines += [""] + s["aspects"]
    from .entities import cast

    c = cast(b)
    if c["characters"] or c["scenes"]:
        lines.append("")
        for ch in c["characters"]:
            lines.append(f"{T('Character', 'Character')} {ch['id']} {ch['name']} | {ch['look']} | {T('shots', 'shots')} {','.join(str(i) for i in ch['shots']) or '-'}")
        for sc in c["scenes"]:
            lines.append(f"{T('Scene', 'Scene')} {sc['id']} {sc['where']} {sc['when']} | {sc['look']} | {T('shots', 'shots')} {','.join(str(i) for i in sc['shots']) or '-'}")
    a = b.get("audio", {})
    if a.get("has_audio"):
        mu = a.get("music", {})
        lines += ["", f"{T('Voice', 'Voice')}: {a.get('voice', {}).get('present')} ({a.get('voice', {}).get('ratio')}) | {T('Music', 'Music')}: {mu.get('present')} "
                      f"{(T('no beat', 'no beat') if mu.get('no_beat') else (str(mu['tempo_bpm']) + 'BPM' if mu.get('tempo_bpm') is not None else ''))} {(mu.get('key') or {}).get('tonic', '')}{(mu.get('key') or {}).get('mode', '')} | "
                      f"{T('SFX', 'SFX')}: {_sfx_count(b)} | {T('beat-synced', 'beat-synced')}: {a.get('beat_synced_edit')}"]
        if (b.get("sound_sources") or {}).get("summary_zh"):
            lines.append(f"{T('Sound sources', 'Sound sources')}: " + b["sound_sources"]["summary_zh"])
        if (b.get("stems") or {}).get("ok"):
            lines.append(T("Stems: stems/original.wav (original) stems/vocals.wav (voice) stems/music.wav (music)",
                           "Stems: stems/original.wav (original) stems/vocals.wav (voice) stems/music.wav (music)"))
    pk = b.get("packaging")
    if pk:
        tag = T("Packaging", "Packaging")
        lines += [""] + [f"{tag}: {x}" for x in (pk.get("summary_zh") or [T("no overlaid text or stickers detected", "no overlaid text or stickers detected")])]
        low = [st for st in pk.get("stickers", []) if not st.get("in_picture") and st.get("confidence") in ("low", "vlm")]
        if low:
            lines.append(f"{tag}: " + T("stickers to confirm by eye ", "stickers to confirm by eye ") + join(f"{st['id']} {st['t0']:.1f}-{st['t1']:.1f}s" for st in low)
                         + T(" (crops under packaging/)", " (crops under packaging/)"))
        if pk.get("files"):
            lines.append(f"{T('Packaging files', 'Packaging files')}: " + " ".join(pk["files"].values()))
    from .moments import summary_line

    ml = summary_line(b)
    if ml:
        lines += ["", ml, T("(key frames and clips under moments/, see video/moments.md)", "(key frames and clips under moments/, see video/moments.md)")]
    elif (b.get("moments") or {}).get("status") == "pending" and b["moments"].get("genre") in ("magic", "drama"):
        lines += ["", T("Special moments: not looked for yet (`rea-video moments <dir>`)", "Special moments: not looked for yet (`rea-video moments <dir>`)")
                  + (T("; a magic video: worth doing", "; a magic video: worth doing") if b["moments"].get("genre") == "magic" else "")]
    print("\n".join(lines))
    return 0


def _sfx_count(b: dict) -> str:
    sfx = (b.get("audio_plan") or {}).get("sfx_merged", [])
    maybe = sum(1 for e in sfx if e.get("confidence") == "low")
    sure = len(sfx) - maybe
    return f"{sure}" + (T(" + {m} possible (unconfirmed)", " + {m} possible (unconfirmed)", m=maybe) if maybe else "")


def cmd_correct(args) -> int:
    """The user says a shot is wrong: fix this breakdown and remember the correction."""
    from .memory import correct
    from .pipeline import finalize

    out = Path(args.out_dir)
    b = read_json(out / "breakdown.json")
    set_lang(b.get("lang", "zh"))
    real = None if args.real is None else args.real == "yes"
    try:
        logged = correct(b, label=args.label, real=real, shots=args.shots, start=args.start, end=args.end, note=args.note or "")
    except ValueError as e:
        print(U(f"error: {e}", f"error: {e}"), file=sys.stderr)
        return 2
    b = finalize(b, out)
    changed = [f"{c['shot']} {c['before']}→{c['label']}" for c in logged if c.get("label") and c["before"] != c["label"]]
    print(U(f"corrected {len(logged)} shots", f"corrected {len(logged)} shots") + ((U("：", ": ") + ", ".join(changed)) if changed else "") + U(" and saved to memory", " and saved to memory"))
    print(U("Verdict: ", "Verdict: ") + b['summary']['verdict'])
    return 0


def cmd_plan(args) -> int:
    """The remake part of the report, from the remake intent (remake/intent.yaml: model, generate all or only the AI
    shots, what is swapped for what). The breakdown itself is not touched."""
    from .generation import load_intent, save_intent
    from .integrations.capsule_cinema import ref_clips
    from .pipeline import finalize
    from .plan import CAP, Planner, user_capabilities
    from .production import _norm, pick_model

    out = Path(args.out_dir)
    intent = load_intent(out)
    if args.model:
        intent["model"] = args.model
    if getattr(args, "mode", None):
        intent["mode"] = args.mode
        intent["generate"] = "all" if args.mode == "ai" else ("none" if args.mode == "shoot" else "ai")
    elif args.generate:
        intent["generate"] = args.generate
        intent["mode"] = "ai" if args.generate == "all" else "match"
    if getattr(args, "strategy", None):
        if args.strategy == "auto":
            intent.pop("strategy", None)
        else:
            intent["strategy"] = args.strategy
    if getattr(args, "video_ref", None):
        if args.video_ref == "auto":
            intent.pop("video_ref", None)
        else:
            intent["video_ref"] = args.video_ref
    if getattr(args, "image_ref", None):
        if args.image_ref == "auto":
            intent.pop("image_ref", None)
        else:
            intent["image_ref"] = args.image_ref
    if getattr(args, "max_images", None) is not None:
        if args.max_images <= 0:
            intent.pop("max_images", None)
        else:
            intent["max_images"] = int(args.max_images)
    if getattr(args, "max_ref_video_s", None) is not None:
        if args.max_ref_video_s <= 0:
            intent.pop("max_ref_video_s", None)
        else:
            intent["max_ref_video_s"] = float(args.max_ref_video_s)
    if not intent.get("model"):
        from .generation import DEFAULT_MODEL
        from .memory import pref

        intent["model"] = pref("engine") or DEFAULT_MODEL
    pl = Planner()
    live = {k: x for k, x in pl.models.items() if x.get("status") not in ("shutdown", "deprecated")}
    m = next((x for x in live.values() if _norm(x["id"]) == _norm(intent["model"]) or _norm(x.get("name", "")) == _norm(intent["model"])), None)
    if m and not (m.get("category") == "video" and {"video.t2v", "video.i2v_first_frame"} & set(m.get("primitives", []))):
        print(U(f"rea-video: {m['id']} is not a video generation model (needs text-to-video or first-frame image-to-video). Available models: rea-video models",
                f"rea-video: {m['id']} is not a video generation model (needs text-to-video or first-frame image-to-video). Available models: rea-video models"), file=sys.stderr)
        return 2
    if not m:
        target = user_capabilities() / 'models' / (re.sub(r'[^a-z0-9.-]+', '-', intent['model'].lower()) + '.yaml')
        print(U(f"rea-video: {intent['model']} is not in the capability map. Check its official docs (clip length, reference videos / images and how many, "
                f"multi-shot, first and last frame, native audio, prompt style), add it to {target} in the format of {CAP / 'models' / 'video.yaml'}, "
                "and run again. Known models: rea-video models",
                f"rea-video: {intent['model']} is not in the capability map. Check its official docs (clip length, reference videos / images and how many, "
                f"multi-shot, first and last frame, native audio, prompt style), add it to {target} in the format of {CAP / 'models' / 'video.yaml'}, "
                "and run again. Known models: rea-video models"), file=sys.stderr)
        return 2
    intent["model"] = m["id"]
    save_intent(out, intent)
    b = read_json(out / "breakdown.json")
    set_lang(b.get("lang", "zh"))
    b = finalize(b, out, engine=m["id"])
    plan = b.get("production_plan") or {}
    if getattr(args, "rewrite_prompts", False) and plan.get("units"):
        from .generation import rewrite_prompts

        _check_vlm_config()
        rewritten = rewrite_prompts(plan, out, client=_vlm_client(out))
        b = finalize(b, out, engine=m["id"])
        plan = b.get("production_plan") or {}
        print(T("Rewrote {n} unit prompt(s) for {m} → {f}", "Rewrote {n} unit prompt(s) for {m} → {f}",
                m=m["id"], n=len(rewritten), f=out / "remake" / "prompts.json"))
    from .integrations.capsule_cinema import image_ref_frames

    n = sum(len(ref_clips(b, out, u)) for u in plan.get("units") or []) + len(image_ref_frames(b, out, plan))
    v = m.get("verified") or {}
    print(T("Remake plan redone for {m} (part two of the report): {p}", "Remake plan redone for {m} (part two of the report): {p}",
            m=m["id"], p=b["summary"].get("production", "")))
    if n:
        print(T("{n} source references (subtitles erased): {d}", "{n} source references (subtitles erased): {d}", n=n, d=out / "remake" / "refs"))
    print(T("Model facts: {src}, checked {d}", "Model facts: {src}, checked {d}", src=T("local addition", "local addition") if m.get("local") else T("capability map", "capability map"), d=v.get("date") or "?"))
    from .generation import check_lines

    cs = plan.get("checks") or []
    if cs:
        print(T("Plan checks:", "Plan checks:"))
        print("\n".join(check_lines(cs)))
    return 1 if any(c["level"] == "error" for c in cs) else 0


def cmd_models(args) -> int:
    """List the generation models the capability map knows, or print how to write prompts for one of them."""
    from .plan import Planner
    from .production import _norm, prompting_md

    pl = Planner()
    live = {k: m for k, m in pl.models.items() if m.get("status") not in ("shutdown", "deprecated")}
    if not args.model:
        for cat, title in (("video", U("Video", "Video")), ("image", U("Image (first / key frames)", "Image (first / key frames)")), ("character", U("Character driving", "Character driving"))):
            print(f"{title}:")
            for mid, m in live.items():
                if m["category"] == cat:
                    lim = (m.get("limits") or {}).get("duration_s") or {}
                    extra = [f"≤{lim['max']:g}s" if lim.get("max") else "", U("multi-shot", "multi-shot") if "video.multi_shot" in m["primitives"] else "",
                             U("prompt guide", "prompt guide") if mid in pl.prompting else ""]
                    print(f"  {mid:22s} {m['name']}" + ("  · " + " · ".join(x for x in extra if x) if any(extra) else ""))
        print(U("\nPrompt guide for a model: rea-video models <id>; general key-frame guide: rea-video models keyframes", "\nPrompt guide for a model: rea-video models <id>; general key-frame guide: rea-video models keyframes"))
        return 0
    if args.model == "keyframes":
        print(U("General key-frame guide:\n", "General key-frame guide:\n") + "\n".join(f"- {x}" for x in pl.keyframe_notes))
        return 0
    m = next((x for x in live.values() if _norm(x["id"]) == _norm(args.model)), None)
    if not m:
        print(U(f"rea-video: {args.model} is not in the capability map; rea-video models lists all", f"rea-video: {args.model} is not in the capability map; rea-video models lists all"), file=sys.stderr)
        return 2
    lim = m.get("limits") or {}
    d = lim.get("duration_s") or {}
    facts = [U(f"{d.get('min', 0):g}–{d['max']:g}s per clip", f"{d.get('min', 0):g}–{d['max']:g}s per clip") if d.get("max") else "", U("multi-shot", "multi-shot") if "video.multi_shot" in m["primitives"] else "",
             U("first frame", "first frame") if "video.i2v_first_frame" in m["primitives"] else "", U("first + last frame", "first + last frame") if "video.i2v_first_last" in m["primitives"] else "",
             U("multi-reference", "multi-reference") if "video.multi_reference" in m["primitives"] else "", U("reference video", "reference video") if "video.reference_video" in m["primitives"] else "",
             U("native audio", "native audio") if (m.get("audio") or {}).get("native") else ""]
    print(f"{m['id']} · {m['name']}" + (" · " + " · ".join(x for x in facts if x) if any(facts) else ""))
    notes = pl.prompting.get(m["id"])
    if not notes:
        print(U("No prompt guide recorded for this model yet; follow the general rules.", "No prompt guide recorded for this model yet; follow the general rules."))
        return 0
    print("\n".join(prompting_md(notes, full=True)))
    if m["category"] == "video":
        print(U("\nGeneral key-frame guide: rea-video models keyframes", "\nGeneral key-frame guide: rea-video models keyframes"))
    return 0


def cmd_prefs(args) -> int:
    from .i18n import ui_lang
    from .memory import PREF_KEYS, PREF_KEYS_EN, add_note, load_prefs, remove_note, set_pref

    if args.key and args.value is None and "=" in args.key:  # also accept `prefs key=value`
        args.key, args.value = args.key.split("=", 1)
    if args.key and args.key not in PREF_KEYS:
        print(U(f"error: unknown preference {args.key} (choose from: {', '.join(PREF_KEYS)}; usage: rea-video prefs <key> <value>)",
                f"error: unknown preference {args.key} (choose from: {', '.join(PREF_KEYS)}; usage: rea-video prefs <key> <value>)"), file=sys.stderr)
        return 2
    try:
        if args.note:
            add_note(args.note)
        elif args.remove_note:
            remove_note(args.remove_note)
        elif args.key and args.unset:
            set_pref(args.key, None)
        elif args.key and args.value is not None:
            set_pref(args.key, args.value)
        elif args.key:
            print(load_prefs().get(args.key, ""))
            return 0
    except ValueError as e:
        print(U(f"error: {e}", f"error: {e}"), file=sys.stderr)
        return 2
    prefs = load_prefs()
    set_ui_lang(prefs.get("lang") if args.key == "lang" else ui_lang())  # `prefs lang en` answers in English right away
    for k, desc in (PREF_KEYS_EN if ui_lang() == "en" else PREF_KEYS).items():
        print(f"{k:<9} = {prefs.get(k, U('(not set)', '(not set)'))}    # {desc}")
    for i, n in enumerate(prefs.get("notes", []), 1):
        print(U(f"Note {i}: {n}", f"Note {i}: {n}"))
    return 0


def cmd_memory(args) -> int:
    from .memory import export_labels, summary_lines

    if args.export_labels:
        n = export_labels(Path(args.export_labels))
        print(U(f"exported corrections for {n} videos to {args.export_labels} (fill in path, then score with rea-video eval)", f"exported corrections for {n} videos to {args.export_labels} (fill in path, then score with rea-video eval)"))
        return 0
    print("\n".join(summary_lines()))
    return 0


def _cli_lang(argv: list[str] | None) -> str | None:
    """CLI language: an explicit --lang, then $REA_VIDEO_LANG, then prefs lang."""
    from .memory import pref

    argv = sys.argv[1:] if argv is None else argv
    for i, a in enumerate(argv):
        if a == "--lang" and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith("--lang="):
            return a.split("=", 1)[1]
    return os.environ.get("REA_VIDEO_LANG") or pref("lang")


def main(argv: list[str] | None = None) -> int:
    # Consoles and pipes on non-Chinese Windows systems (e.g. cp874 / cp1252) cannot write Chinese; always use UTF-8 output.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and (stream.encoding or "").lower().replace("-", "") != "utf8":
            stream.reconfigure(encoding="utf-8", errors="replace")
    set_ui_lang(_cli_lang(argv))
    ap = argparse.ArgumentParser(prog="rea-video", description="Reverse-engineer a video: classify each shot as live action, AI-generated, code-rendered, or mixed, and create a remake plan")
    ap.add_argument("-v", "--verbose", action="store_true", help="Show debug logs and full exception tracebacks")
    ap.add_argument("--env-file", help="Additional .env file (e.g. capsule-cinema/.env) for VLM configuration")
    ap.add_argument("--lang", dest="root_lang", choices=LANGS, default=argparse.SUPPRESS,
                    help="Language for CLI help and prompts: zh (default) / en; also sets the report language for decompose and apply-review")
    sub = ap.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("decompose", help="Analyze a video")
    d.add_argument("video")
    d.add_argument("-o", "--out")
    d.add_argument("--vlm", action="store_true", help="Use a multimodal large language model (VLM) to inspect and classify each shot; recommended, but analysis also works without it, with less reliable live-action/AI/3D distinctions")
    d.add_argument("--no-vlm", action="store_true", help="Disable VLM for this run (overrides vlm=on in prefs)")
    d.add_argument("--no-whole", action="store_true", help="Skip VLM analysis of the overall structure and copy")
    d.add_argument("--no-ocr", action="store_true", help="Skip OCR (subtitle and on-screen text timelines will also be skipped; only sticker detection remains)")
    d.add_argument("--ocr-lang", choices=OCR_LANGS, help="Language of subtitles and on-screen text: zh (Chinese and English, default), en (English only), ja (Japanese), ko (Korean). Models for the latter three download automatically on first use; can also be set with prefs ocr_lang")
    d.add_argument("--no-packaging", action="store_true", help="Skip the editing and packaging layer (full-video subtitle timeline, on-screen text, stickers/GIFs, and sound-effect timing); saves about 30–50 seconds per minute")
    d.add_argument("--lang", choices=LANGS, help="Language for the report, conclusions, and VLM descriptions: zh (default) / en; choose based on the user's prompt, or set a default with prefs lang")
    d.add_argument("--workers", type=int, default=3)
    d.add_argument("--max-vlm-shots", type=int, default=60, help="Maximum number of VLM calls (default: 60; if there are more shots, prioritize the least certain ones and use deterministic evidence for the rest)")
    d.add_argument("--engine", help="Video model to use for planning the remake (an ID listed by rea-video models; defaults to engine in prefs, or minimax-h3)")
    d.add_argument("--meta", help='Platform metadata as JSON, e.g. {"aigc": true, "music": {"title": "xx", "author": "yy", "is_original": false, "popular": true}}')
    d.add_argument("--no-asr", action="store_true", help="Skip local speech recognition (requires rea-video[asr]: transcribes dialogue and timestamps from isolated vocals; downloads an approximately 160 MB model on first use)")
    d.add_argument("--asr-lang", choices=ASR_LANGS, help="Dialogue language: auto (default; SenseVoice detects Chinese, English, Japanese, Korean, and Cantonese) or bn (use the Bengali recognition model, downloaded automatically on first use, about 90 MB); can also be set with prefs asr_lang")
    d.add_argument("--no-speakers", action="store_true", help="Skip speaker diarization (requires rea-video[asr]: identifies who speaks and when in isolated vocals; with multiple speakers, writes one stem per speaker, e.g. stems/voice_S1.wav; downloads an approximately 35 MB model on first use)")
    d.add_argument("--no-survey", action="store_true", help="Skip the overview and close-up survey even when VLM is enabled (use only cut points from the shot detector)")
    d.add_argument("--no-stems", action="store_true", help="Skip vocal/music separation (by default writes stems/original.wav, vocals.wav, and music.wav)")
    d.add_argument("--no-moments", action="store_true", help="Skip searching for special moments (magic reveals, reversals, climaxes, and continuity errors); enabled by default with VLM and adds about 3–5 calls")
    d.set_defaults(func=cmd_decompose)

    st = sub.add_parser("stems", help="Separate audio into original, vocal, and music tracks")
    st.add_argument("video")
    st.add_argument("-o", "--out")
    st.set_defaults(func=cmd_stems)

    p = sub.add_parser("probe", help="Inspect container metadata and source clues only")
    p.add_argument("video")
    p.add_argument("--tags", action="store_true")
    p.set_defaults(func=cmd_probe)

    e = sub.add_parser("eval", help="Evaluate analysis accuracy on a labeled dataset")
    e.add_argument("labels", help="labels.yaml")
    e.add_argument("-o", "--out", default="out/eval")
    e.add_argument("--vlm", action="store_true")
    e.add_argument("--no-ocr", action="store_true")
    e.add_argument("--ocr-lang", choices=OCR_LANGS, help="Same as decompose --ocr-lang")
    e.add_argument("--fresh", action="store_true", help="Do not reuse existing analysis results")
    e.add_argument("--only", default="", help="Reanalyze only these IDs (comma-separated); reuse cached results for the rest and reclassify them")
    e.add_argument("--stems", action="store_true", help="Separate vocals for samples with audio ground truth, then retest singing/speech on the isolated vocals")
    e.set_defaults(func=cmd_eval)

    c = sub.add_parser("capsule", help="Export video analysis JSON for capsule-cinema (for generating a capsule draft)")
    c.add_argument("breakdown")
    c.add_argument("-o", "--out")
    c.set_defaults(func=cmd_capsule)

    r = sub.add_parser("remake-plan", help="Write the generation units from a remake plan as capsule-cinema tasks (choose the model and replacements with rea-video plan)")
    r.add_argument("breakdown")
    r.add_argument("--capsule-root", help="capsule-cinema repository; defaults to $CAPSULE_CINEMA_ROOT, prefs capsule_root, then ~/code/github/capsule-cinema")
    r.set_defaults(func=cmd_remake_plan)

    rr = sub.add_parser("remake-run", help="Have Capsule Cinema execute tasks generated by remake-plan (this incurs charges; try --dry-run first)")
    rr.add_argument("jobs", help="jobs.json generated by remake-plan")
    rr.add_argument("--capsule-root", help="Must match the value used for remake-plan; defaults to the same as remake-plan")
    rr.add_argument("--dry-run", action="store_true", help="List tasks and parameters only; do not call the model")
    rr.add_argument("--only", default="", help="Run only these shots (comma-separated)")
    rr.add_argument("--python", help="Python interpreter for capsule-cinema; defaults to $CAPSULE_CINEMA_PYTHON or <capsule-root>/.venv/bin/python")
    rr.set_defaults(func=cmd_remake_run)

    cd = sub.add_parser("capsule-draft", help="Generate a capsule-cinema capsule draft from analysis results")
    cd.add_argument("breakdown")
    cd.add_argument("--capsule-root", help="capsule-cinema repository; defaults to $CAPSULE_CINEMA_ROOT, prefs capsule_root, then ~/code/github/capsule-cinema")
    cd.add_argument("--capsule-name", default="")
    cd.add_argument("--capsule-display-name", default="")
    cd.add_argument("--write-capsule", action="store_true", help="Write to capsule-cinema's capsules/ directory")
    cd.add_argument("--overwrite-capsule", action="store_true")
    cd.add_argument("--python", help="Python interpreter for capsule-cinema; defaults to the same value as remake-run")
    cd.add_argument("--keep-source-text", action="store_true", help="Keep the source video's dialogue, on-screen text, and shot descriptions (only for videos you have the right to use)")
    cd.set_defaults(func=cmd_capsule_draft)

    a = sub.add_parser("assemble", help="Have Capsule Cinema reassemble the remake on the original timeline and output a comparison video")
    a.add_argument("breakdown")
    a.add_argument("results", help="results.json from remake-run (or a user-created file in the same format)")
    a.add_argument("-o", "--out")
    a.add_argument("--capsule-root", help="capsule-cinema repository; defaults to $CAPSULE_CINEMA_ROOT, prefs capsule_root, then ~/code/github/capsule-cinema")
    a.add_argument("--overlays", action="store_true",
                   help="Overlay detected subtitles, on-screen text, and titles on replaced shots in their original styles (retained for shots from the source); stickers are listed only, so you must find the assets yourself")
    a.add_argument("--retime", choices=["smooth", "warp"], default="smooth",
                   help="How to match generated clips to source-shot duration: smooth applies uniform speed changes and frame blending (default); warp aligns action peaks with the source")
    a.set_defaults(func=cmd_assemble)

    t = sub.add_parser("tiles", help="Create a contact sheet from sampled frames to inspect a segment closely (for agent review)")
    t.add_argument("video")
    t.add_argument("--start", type=float, default=0.0)
    t.add_argument("--end", type=float)
    t.add_argument("--every", type=float, default=0.5)
    t.add_argument("--cols", type=int, default=6)
    t.add_argument("--cell", type=int, default=320)
    t.add_argument("--max", type=int, default=48)
    t.add_argument("--focus", help="Crop and enlarge part of the frame to --cell width: x0,y0,x1,y1 (0–1, coordinates across the full frame); with --grid, grid coordinates are relative to this crop")
    t.add_argument("--grid", action="store_true", help="Draw a grid with lines every 0.1 (full-frame coordinates, origin at top left 0,0) for locating positions")
    t.add_argument("-o", "--out", default="out/tiles.jpg")
    t.set_defaults(func=cmd_tiles)

    fr = sub.add_parser("frames", help="Split code-rendered shots by scene and extract full-resolution frames, the overlaid layer (matte and sample points), base color, background light, and foreground color (runs automatically during decompose)")
    fr.add_argument("out_dir", help="Output directory from decompose")
    fr.add_argument("--every", type=float, default=0.25, help="Sampling interval in seconds (default: 0.25)")
    fr.add_argument("--points", type=int, default=4000, help="Number of sample points per scene (default: 4000)")
    fr.add_argument("--all", action="store_true", help="Process all shots, not just code-rendered shots")
    fr.set_defaults(func=cmd_frames)

    cp = sub.add_parser("compare", help="Compare the overlaid layer in the remake and source frame by frame (position, shape overlap, and amount); list the worst moments and create a comparison image")
    cp.add_argument("ref", help="Source video")
    cp.add_argument("remake", help="Remade video")
    cp.add_argument("--every", type=float, default=0.5, help="Sampling interval in seconds (default: 0.5)")
    cp.add_argument("--scenes", help="frames/scenes.json: aggregate scores by scene")
    cp.add_argument("--worst", type=int, default=8, help="Number of worst moments to include in the comparison image (default: 8)")
    cp.add_argument("-o", "--out", help="Output directory for compare.json and compare_worst.jpg")
    cp.set_defaults(func=cmd_compare)

    rm = sub.add_parser("remake", help="Have Capsule Cinema create a remake: reconstruct stills with motion (code-rendered shots use source placeholders by default; add --code for a quick draft), insert generated or user-provided shots, and use source placeholders for the rest; outputs the video, comparison video, and per-shot progress (remake/status.md)")
    rm.add_argument("out_dir", help="Output directory from decompose")
    rm.add_argument("--code", action="store_true", help="Use code-remake to create a quick draft for code-rendered shots (particle and data-visualization scenes can closely match the source; for illustrated animation, consider having a coding-capable model recreate it in code, e.g. with HyperFrames or Remotion)")
    rm.add_argument("--no-overlays", action="store_true", help="Do not restore subtitles or on-screen text on replaced shots")
    rm.add_argument("--capsule-root", help="capsule-cinema repository; defaults to $CAPSULE_CINEMA_ROOT, prefs capsule_root, then ~/code/github/capsule-cinema")
    rm.set_defaults(func=cmd_remake)

    cr = sub.add_parser("code-remake", help="First-pass remake of code-rendered shots: write an editable project (code/spec.json + render.py) with per-scene sample points, mattes, motion, and background light; align it to the source, render, and score it")
    cr.add_argument("out_dir", help="Output directory from decompose")
    cr.add_argument("--reset", action="store_true", help="Regenerate spec.json (by default, keep edits)")
    cr.add_argument("--no-render", action="store_true", help="Write the project only; do not render")
    cr.add_argument("--no-compare", action="store_true", help="Do not score after rendering")
    cr.set_defaults(func=cmd_code_remake)

    dv = sub.add_parser("drive", help="Create driving videos for dance/action shots: remove subtitles and stickers, then split at pauses in the action (drive/seg_XX.mp4) for motion-transfer or reference-video models; --join puts generated segments back on the original timeline")
    dv.add_argument("out_dir", help="Output directory from decompose")
    dv.add_argument("--shots", help="Process only these shots, e.g. 3-7,9 (by default, use motion-driven units from the remake plan)")
    dv.add_argument("--depth", action="store_true", help="Also generate a depth video (requires transformers + torch; see the Video Depth Anything command in README if unavailable)")
    dv.add_argument("--no-clean", action="store_true", help="Do not remove subtitles and stickers")
    dv.add_argument("--prefer", type=float, help="Ideal duration per segment in seconds (default: 10)")
    dv.add_argument("--max", type=float, help="Maximum duration per segment in seconds (default: 15; Kling supports up to 30)")
    dv.add_argument("--join", nargs="?", const="", default=None, metavar="RESULTS", help="Reassemble generated segments (default: drive/results.json) and write to remake/mine.json")
    dv.set_defaults(func=cmd_drive)

    sm = sub.add_parser("summary", help="Print a concise analysis summary (low-confidence shots are marked)")
    sm.add_argument("breakdown")
    sm.set_defaults(func=cmd_summary)

    rl = sub.add_parser("videomd", help="Regenerate a model-readable video package (VIDEO.md + video/) from breakdown.json; generated automatically by decompose and apply-review")
    rl.add_argument("out_dir")
    rl.add_argument("--check", action="store_true", help="Only check whether the directory follows the VIDEO.md specification (https://github.com/videomd/videomd); do not rewrite it")
    rl.set_defaults(func=cmd_videomd)

    cl = sub.add_parser("clean-paths", help="Remove local file paths from old analysis packages for easier sharing; reports changes by default and edits only with --apply")
    cl.add_argument("dir", help="Analysis package directory, or its parent containing multiple packages")
    cl.add_argument("--apply", action="store_true", help="Actually rewrite files")
    cl.set_defaults(func=cmd_clean_paths)

    pd = sub.add_parser("pdf", help="Print report.html to report.pdf using local Chrome, Chromium, or Edge (expand all collapsed content)")
    pd.add_argument("out_dir")
    pd.set_defaults(func=cmd_pdf)

    sv = sub.add_parser("survey", help="Review the whole video, then inspect details to identify cuts, transitions, and keyframes for each shot (JEV-format Q&A); decompose uses the results to split shots")
    sv.add_argument("video")
    sv.add_argument("-o", "--out")
    sv.add_argument("--vlm", action="store_true", help="Use the configured VLM to answer each round automatically (tasks within a round run concurrently)")
    sv.add_argument("--no-vlm", action="store_true", help="Do not use VLM for this run (overrides vlm=on in prefs); output tasks for a vision-capable agent to answer")
    sv.add_argument("--no-detail", action="store_true", help="Identify cuts only; do not select keyframes for each shot")
    sv.add_argument("--workers", type=int, default=4, help="Number of concurrent VLM calls")
    sv.set_defaults(func=cmd_survey)

    mm = sub.add_parser("moments", help="Find special moments (magic reveals, reversals, climaxes, continuity errors): read the dialogue and overview to identify segments, inspect each for keyframes, and export clips and keyframes")
    mm.add_argument("out_dir", help="Output directory from decompose")
    mm.add_argument("--vlm", action="store_true", help="Use the configured VLM to answer automatically (about 3–5 calls)")
    mm.add_argument("--no-vlm", action="store_true", help="Do not use VLM for this run (overrides vlm=on in prefs); output tasks for a vision-capable agent to answer")
    mm.add_argument("--redo", action="store_true", help="Discard previous answers and search again")
    mm.set_defaults(func=cmd_moments)

    rv = sub.add_parser("review", help="Use a vision-capable agent as the VLM: generate per-shot image-review tasks and an answer template")
    rv.add_argument("out_dir", help="Output directory from decompose")
    rv.add_argument("--force", action="store_true", help="Overwrite existing review_answers.json")
    rv.set_defaults(func=cmd_review)

    ar = sub.add_parser("apply-review", help="Merge the agent's visual review answers into the conclusions and rewrite breakdown.json and the report")
    ar.add_argument("out_dir")
    ar.add_argument("answers", nargs="?", help="Answer file (default: <out_dir>/review_answers.json)")
    ar.add_argument("--by", help="Reviewer name (included in the report)")
    ar.add_argument("--lang", choices=LANGS, help="Change the report language at this step: regenerate conclusions, evidence, and report text; keep existing VLM descriptions and prompts in their original language")
    ar.set_defaults(func=cmd_apply_review)

    co = sub.add_parser("correct", help="Correct an analysis based on user feedback and save the correction to memory (similar shots will be flagged for review in the future)")
    co.add_argument("out_dir", help="Output directory from decompose")
    co.add_argument("--shots", help="Comma-separated shot numbers (e.g. 3,5 or shot_003); use all for the full video, or specify a time range with --start/--end")
    co.add_argument("--start", type=float)
    co.add_argument("--end", type=float)
    co.add_argument("--label", help="Correct underlying category: " + ", ".join(LABELS))
    co.add_argument("--real", choices=["yes", "no"], help="Whether the user's real-world materials were used")
    co.add_argument("--note", help='User feedback or reason, e.g. "This is stop-motion, not AI"')
    co.set_defaults(func=cmd_correct)

    pl_ = sub.add_parser("plan", help="Create a remake plan for the video model the user intends to use (part two of the report); analysis results remain unchanged")
    pl_.add_argument("out_dir", help="Analysis directory")
    pl_.add_argument("--model", help="Model ID or name to write to remake/intent.yaml (see rea-video models; look up and add unknown models to ~/.rea-video/capabilities/models/ first)")
    pl_.add_argument("--mode", choices=["match", "ai", "shoot"], help="Remake mode: match reproduces the source approach (default); ai uses AI generation for the entire video; shoot plans a full live-action shoot")
    pl_.add_argument("--strategy", choices=["auto", "edit", "remix", "keyframes", "frames", "text"], help="AI video generation mode: auto selects based on model capabilities (default); edit makes incremental edits while preserving source motion; remix uses multimodal video references; keyframes uses multiple keyframe images; frames generates video from first/last-frame images; text uses text-to-video only")
    pl_.add_argument("--video-ref", choices=["auto", "none", "source", "depth", "edge"], help="Source-video reference type: auto selects automatically (default); none sends no source video; source references the source video directly; depth references a grayscale depth video; edge references a structural edge video")
    pl_.add_argument("--image-ref", choices=["auto", "none", "source", "depth", "edge"], help="Pre-generation image reference type: auto selects automatically (default); none uses text-to-image only; source references the source video's first frame; depth references a depth map; edge references an edge map")
    pl_.add_argument("--max-images", type=int, help="Override the per-request reference-image limit for the execution provider (e.g. pass 14 if an aggregator supports 14 images; pass 0 to restore the capability-map default)")
    pl_.add_argument("--max-ref-video-s", type=float, help="Override the per-request total reference-video duration limit for the execution provider (e.g. pass 15 if an aggregator supports 15 seconds; pass 0 to restore the default)")
    pl_.add_argument("--generate", choices=["ai", "all"], help="ai: generate only shots made with AI in the source and provide a filming plan for live-action shots; all: generate the entire video with a model (replace people and objects throughout)")
    pl_.add_argument("--rewrite-prompts", action="store_true", help="Use the configured LLM (GEMINI_API_KEY or REA_VLM_*) to rewrite each prompt based on the selected model's prompt guide, validate them, and write to remake/prompts.json")
    pl_.set_defaults(func=cmd_plan)

    mo = sub.add_parser("models", help="List generative models in the capability map; provide a model ID to show its prompting guide and keyframe requirements")
    mo.add_argument("model", nargs="?", help="Model ID (e.g. seedance-2.5 or kling-3.0); keyframes shows general keyframe guidance")
    mo.set_defaults(func=cmd_models)

    pf = sub.add_parser("prefs", help="View or set user preferences (default engine, whether to enable VLM, VLM configuration file, reviewer, and free-text notes)")
    pf.add_argument("key", nargs="?")
    pf.add_argument("value", nargs="?")
    pf.add_argument("--unset", action="store_true")
    pf.add_argument("--note", help='Add a preference note for the agent, e.g. "Keep the report brief"')
    pf.add_argument("--remove-note", type=int, metavar="N")
    pf.set_defaults(func=cmd_prefs)

    me = sub.add_parser("memory", help="View remembered preferences and common correction types; export them as evaluation samples")
    me.add_argument("--export-labels", metavar="YAML")
    me.set_defaults(func=cmd_memory)

    for sp in sub.choices.values():  # also accept `rea-video decompose x.mp4 --env-file ...` and `<cmd> --lang en`
        sp.add_argument("--env-file", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
        if not any("--lang" in a.option_strings for a in sp._actions):
            sp.add_argument("--lang", choices=LANGS, default=argparse.SUPPRESS, help=argparse.SUPPRESS)

    from .cli_en import localize

    localize(ap, ", ".join(LABELS))
    args = ap.parse_args(argv)
    if getattr(args, "lang", None) is None and getattr(args, "root_lang", None):
        args.lang = args.root_lang  # `rea-video --lang en decompose ...`: the subcommand's own default would drop it
    setup_logging(args.verbose)
    _env(args)
    from .media import MediaError

    try:
        return args.func(args)
    except MediaError as exc:  # missing ffmpeg / unreadable video: one line, not a traceback
        hint = ""
        if "not found on PATH" in str(exc):
            hint = U("\ninstall ffmpeg: macOS `brew install ffmpeg`, Ubuntu/Debian `sudo apt install ffmpeg`, Windows `winget install Gyan.FFmpeg`",
                     "\ninstall ffmpeg: macOS `brew install ffmpeg`, Ubuntu/Debian `sudo apt install ffmpeg`, Windows `winget install Gyan.FFmpeg`")
        print(f"rea-video: {exc}{hint}", file=sys.stderr)
        if args.verbose:
            raise
        return 2
    except FileNotFoundError as exc:  # wrong path to a video / breakdown.json / answers file
        if args.verbose:
            raise
        print("rea-video: " + U(f"file not found: {exc.filename}", f"file not found: {exc.filename}"), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
