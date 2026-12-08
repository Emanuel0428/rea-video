#!/usr/bin/env python3
"""Validate the rea-video capability map and optionally generate the capability matrix.

Usage:
  python3 scripts/validate_capabilities.py            # Validate only
  python3 scripts/validate_capabilities.py --matrix   # Validate and write rea_video/capabilities/MATRIX.md

Checks:
  1. Each model entry conforms to rea_video/capabilities/schema.json
  2. Model IDs are globally unique and all primitive references exist
  3. Every primitive has at least one available (non-shutdown) model; missing analysis / rendering models produce warnings
  4. All signal / route / prefer / verify references in routing.yaml exist
  5. Every model in prefer supports at least one primitive in its route
  6. verified.date older than 90 days produces a warning for review
  7. Model IDs, fields, and sources in prompting.yaml (prompt-writing guidance for each model)
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import yaml
try:
    from jsonschema import Draft202012Validator as SchemaValidator
except ImportError:  # Older jsonschema
    from jsonschema import Draft7Validator as SchemaValidator

ROOT = Path(__file__).resolve().parent.parent
CAP = ROOT / "rea_video" / "capabilities"
STALE_DAYS = 90


def _normalize(x):
    """YAML parses dates such as 2026-10-29 as date objects; convert them back to strings."""
    if isinstance(x, (dt.date, dt.datetime)):
        return x.isoformat()
    if isinstance(x, dict):
        return {k: _normalize(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_normalize(v) for v in x]
    return x


def load_yaml(p: Path):
    with p.open(encoding="utf-8") as f:
        return _normalize(yaml.safe_load(f))


def main() -> int:
    errors: list[str] = []
    warnings: list[str] = []

    schema = json.loads((CAP / "schema.json").read_text(encoding="utf-8"))
    validator = SchemaValidator(schema)

    prim_doc = load_yaml(CAP / "primitives.yaml")
    metrics = set(prim_doc["metrics"].keys())
    primitives = {p["id"]: p for p in prim_doc["primitives"]}
    if len(primitives) != len(prim_doc["primitives"]):
        errors.append("Duplicate primitive IDs in primitives.yaml")
    for p in prim_doc["primitives"]:
        for m in p.get("metrics", []):
            if m not in metrics:
                errors.append(f"Primitive {p['id']} references undefined metric {m}")

    models: dict[str, dict] = {}
    model_file: dict[str, str] = {}
    for f in sorted((CAP / "models").glob("*.yaml")):
        doc = load_yaml(f) or {}
        for m in doc.get("models", []):
            mid = m.get("id", "<missing id>")
            for e in validator.iter_errors(m):
                loc = "/".join(str(x) for x in e.absolute_path)
                errors.append(f"{f.name}:{mid}: schema error {loc}: {e.message}")
            if mid in models:
                errors.append(f"Duplicate model ID: {mid} ({model_file[mid]} and {f.name})")
            models[mid] = m
            model_file[mid] = f.name
            for pid in m.get("primitives", []):
                if pid not in primitives:
                    errors.append(f"{f.name}:{mid}: unknown primitive {pid}")
            d = m.get("verified", {}).get("date")
            if d:
                age = (dt.date.today() - dt.date.fromisoformat(d)).days
                if age > STALE_DAYS:
                    warnings.append(f"{mid}: verification date {d} is more than {STALE_DAYS} days old; review recommended")

    live = {k: v for k, v in models.items() if v.get("status") != "shutdown"}
    by_prim: dict[str, list[str]] = {p: [] for p in primitives}
    for mid, m in live.items():
        for pid in m.get("primitives", []):
            if pid in by_prim:
                by_prim[pid].append(mid)
    for pid, ms in by_prim.items():
        if not ms:
            warnings.append(f"Primitive {pid} currently has no available model")

    routing = load_yaml(CAP / "routing.yaml")
    signals = set(routing.get("signals", {}).keys())
    for sname, s in routing.get("signals", {}).items():
        for pid in s.get("detected_by", []):
            if pid not in primitives:
                errors.append(f"signal {sname}: unknown primitive {pid}")

    def check_rule(r: dict, kind: str) -> None:
        rid = r.get("id", "<no id>")
        for s in (r.get("when") if isinstance(r.get("when"), list) else []):
            if s not in signals:
                errors.append(f"{kind} {rid}: unknown signal {s}")
        route = r.get("route", [])
        for pid in route:
            if pid not in primitives:
                errors.append(f"{kind} {rid}: unknown primitive {pid}")
        for mid in r.get("prefer", []):
            if mid not in models:
                errors.append(f"{kind} {rid}: unknown model {mid}")
                continue
            if models[mid].get("status") == "shutdown":
                errors.append(f"{kind} {rid}: references shut-down model {mid}")
            if not set(models[mid]["primitives"]) & set(route):
                errors.append(f"{kind} {rid}: model {mid} supports none of the primitives in route {route}")
        for met in r.get("verify", []):
            if met not in metrics:
                errors.append(f"{kind} {rid}: unknown metric {met}")
        for pid in route:
            if pid in by_prim and not by_prim[pid]:
                errors.append(f"{kind} {rid}: primitive {pid} has no available models")

    for key in ("rules", "audio_rules", "post_rules"):
        ids = [r.get("id") for r in routing.get(key, [])]
        if len(ids) != len(set(ids)):
            errors.append(f"Duplicate IDs in routing.{key}")
        for r in routing.get(key, []):
            check_rule(r, key)

    # ---------- Prompt-writing guidance ----------
    notes = load_yaml(CAP / "prompting.yaml") or {}
    text_keys = {"structure", "language", "length", "multi_shot", "references", "dialogue", "negatives", "camera", "frame_mode", "frames", "rewriter"}
    list_keys = {"pitfalls", "unverified", "sources"}
    if not all(isinstance(x, str) for x in notes.get("keyframes", [])):
        errors.append("prompting.yaml: every keyframes entry must be a string")
    for mid, n in (notes.get("models") or {}).items():
        if mid not in models:
            errors.append(f"prompting.yaml: unknown model {mid}")
        if n.get("basis") not in ("probe", "user", "vendor", "third-party", "knowledge"):
            errors.append(f"prompting.yaml:{mid}: basis is missing or invalid")
        if not n.get("sources") or not all(str(u).startswith("http") for u in n["sources"]):
            errors.append(f"prompting.yaml:{mid}: sources must contain at least one http(s) link")
        for k, x in n.items():
            if k == "basis":
                continue
            if k == "lint":  # machine-checked format rules for final prompts (rea_video/generation.py lint_prompt)
                ok = isinstance(x, dict) and set(x) <= {"language", "max_chars", "max_cjk", "require", "forbid"} and all(
                    isinstance(f, dict) and f.get("re") and f.get("why") and set(f) <= {"re", "why", "when", "level"}
                    and f.get("when") in (None, "refs") and f.get("level") in (None, "error", "warn") for f in x.get("forbid") or [])
                if not ok:
                    errors.append(f"prompting.yaml:{mid}: invalid lint format")
                continue
            if k == "draft":  # the layout of the tool's prompt draft for this model (rea_video/generation.py _draft)
                keys = {"lang", "head", "shot", "first_shot", "remix_shot", "join", "image_tag", "video_tag",
                        "negatives_line", "camera_brackets", "dialogue_fmt", "sfx_fmt", "tail"}
                ok = isinstance(x, dict) and set(x) <= keys and x.get("lang") in (None, "zh", "en")
                for f in ("shot", "first_shot", "remix_shot"):
                    for v in ((x or {}).get(f).values() if isinstance((x or {}).get(f), dict) else [(x or {}).get(f)]):
                        try:
                            v and v.format(i=1, I_WORD="ONE", text="", a="", z="", at="", s0=0, s1=1, d=1)
                        except (KeyError, IndexError, ValueError):
                            ok = False
                for f in ("dialogue_fmt", "sfx_fmt"):
                    for v in ((x or {}).get(f).values() if isinstance((x or {}).get(f), dict) else [(x or {}).get(f)]):
                        try:
                            v and v.format(speaker="S1", lang="English", text="", emotion="")
                        except (KeyError, IndexError, ValueError):
                            ok = False
                if not ok:
                    errors.append(f"prompting.yaml:{mid}: invalid draft format")
                continue
            if k in text_keys and not isinstance(x, str) or k in list_keys and not (isinstance(x, list) and all(isinstance(i, str) for i in x)):
                errors.append(f"prompting.yaml:{mid}: invalid type for field {k}")
            elif k not in text_keys | list_keys:
                errors.append(f"prompting.yaml:{mid}: unknown field {k}")
        if mid in models:
            m_aud = (models[mid].get("audio") or {}).get("native")
            dlg = str(n.get("dialogue") or "")
            if m_aud is True and ("没有音频" in dlg or "没有原生音频" in dlg):
                errors.append(f"{mid}: models declares audio.native=true, but prompting.yaml says there is no native audio")
            if m_aud is False and "video.native_audio" in (models[mid].get("primitives") or []):
                errors.append(f"{mid}: audio.native=false, but primitives includes video.native_audio")
    for mid, m in live.items():
        if m.get("category") == "video" and mid not in (notes.get("models") or {}):
            warnings.append(f"{mid}: no prompt-writing guidance yet (prompting.yaml)")

    # ---------- Output ----------
    print(f"{len(primitives)} primitives, {len(metrics)} metrics, {len(models)} models ({len(live)} available), "
          f"{len(routing.get('rules', []))} visual rules, {len(routing.get('audio_rules', []))} audio rules")
    for w in warnings:
        print(f"WARN  {w}")
    for e in errors:
        print(f"ERROR {e}")

    if "--matrix" in sys.argv and not errors:
        write_matrix(primitives, models, by_prim)
        print("Wrote rea_video/capabilities/MATRIX.md")

    if errors:
        print(f"\nValidation failed: {len(errors)} errors")
        return 1
    print("\nValidation passed")
    return 0


def write_matrix(primitives: dict, models: dict, by_prim: dict) -> None:
    conf = {"high": "●", "medium": "◐", "low": "○"}
    lines = [
        "# Capability Matrix (generated automatically; do not edit by hand)",
        "",
        "Generated from `rea_video/capabilities/` with `python3 scripts/validate_capabilities.py --matrix`.",
        "Confidence: ● high ◐ medium ○ low. Shut-down models are omitted.",
        "",
        "| Primitive | Name | Available models |",
        "|---|---|---|",
    ]
    for pid, p in primitives.items():
        ms = sorted(by_prim[pid])
        cell = ", ".join(f"{conf[models[m]['confidence']]} `{m}`" for m in ms) or "— (none)"
        lines.append(f"| `{pid}` | {p['name']} | {cell} |")
    lines += ["", "## Model Overview", "", "| Model | Vendor | Category | Status | Max duration (s) | Native audio | Commercial | Verification basis |", "|---|---|---|---|---|---|---|---|"]
    for mid, m in sorted(models.items(), key=lambda kv: (kv[1]["category"], kv[0])):
        dur = (m.get("limits", {}).get("duration_s") or {}).get("max", "")
        aud = {True: "Yes", False: "No"}.get((m.get("audio") or {}).get("native"), "")
        com = {True: "Yes", False: "No", "conditional": "Conditional"}[m["license"]["commercial"]]
        lines.append(f"| {m['name']} | {m['vendor']} | {m['category']} | {m['status']} | {dur} | {aud} | {com} | {m['verified']['basis']} {m['verified']['date']} |")
    (CAP / "MATRIX.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
