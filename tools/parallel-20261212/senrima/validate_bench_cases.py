#!/usr/bin/env python3
"""Validate bench_cases.json against the Chappy review (dd3a660) rules.

Rules enforced (see ../CASES_FOR_REVIEW.md and ../HOLDOUT_PROTOCOL.md):
- 48 cases = 8 categories x 6, 24 dev + 24 holdout, unique ids.
- Korean candidates are self-authored and unverified: ko_verified is
  always False and broadcast_quote is always False. A provisional
  language review never flips ko_verified to True.
- Dev cases carry a ko_candidate; holdout cases must not (the Korean
  original is fixed later by a separate evaluator, after model freeze).
- G category: audio_condition and ja_reference are separate fields;
  ja_reference holds the expected meaning, never the condition text.
  G holdout ja_reference stays null until the evaluator fixes it.
- Meaning-unit scoring: every case except G holdout has meaning_units
  with valid kinds; A/B/F dev cases include their fatal kind
  (numeric / proper_noun / negation respectively).
- The specific dd3a660 corrections (C1/C2/C3/F1/F2/G1) are present.
"""
import json
import pathlib
import sys

UNIT_KINDS = {"numeric", "negation", "proper_noun", "predicate", "modality"}
FATAL_KIND_BY_CATEGORY = {"A": "numeric", "B": "proper_noun", "F": "negation"}

EXPECTED_JA = {
    "C1": "次は子供たちのためのアニメ作品です。",
    "C2": "ご覧のとおり、会議場は大勢の人でいっぱいです。",
    "C3": "皆さん、こんにちは。今日のニュースをお伝えします。",
    "F1": "この計画はまだ完成していません。",
    "G1": "次の演目は歌と踊りです。",
}
EXPECTED_KO = {"F2": "비가 내리지 않겠습니다."}


def validate(data):
    errors = []
    cases = data.get("cases", [])
    if len(cases) != 48:
        errors.append(f"expected 48 cases, got {len(cases)}")
    ids = [c.get("id") for c in cases]
    if len(set(ids)) != len(ids):
        errors.append("duplicate case ids")
    dev = [c for c in cases if c.get("split") == "dev"]
    hold = [c for c in cases if c.get("split") == "holdout"]
    if len(dev) != 24 or len(hold) != 24:
        errors.append(f"expected 24 dev / 24 holdout, got {len(dev)}/{len(hold)}")

    for c in cases:
        cid = c.get("id", "?")
        if c.get("ko_verified") is not False:
            errors.append(f"{cid}: ko_verified must stay False (provisional review only)")
        if c.get("broadcast_quote") is not False:
            errors.append(f"{cid}: broadcast_quote must be False (self-authored)")
        if c["split"] == "dev":
            if not c.get("ko_candidate"):
                errors.append(f"{cid}: dev case needs ko_candidate")
            if c.get("ko_source") != "self_authored_candidate":
                errors.append(f"{cid}: dev ko_source must be self_authored_candidate")
            if not c.get("ja_reference"):
                errors.append(f"{cid}: dev case needs ja_reference (expected meaning)")
        else:
            if c.get("ko_candidate") is not None:
                errors.append(f"{cid}: holdout ko_candidate must be null until fixed by evaluator")

        if c["category"] == "G":
            if not c.get("audio_condition"):
                errors.append(f"{cid}: G case needs audio_condition")
            ja = c.get("ja_reference")
            if ja is not None and ja == c.get("audio_condition"):
                errors.append(f"{cid}: ja_reference must not reuse the audio condition text")
            if ja is not None and ja.startswith("（"):
                errors.append(f"{cid}: ja_reference looks like a condition description")
            if c["split"] == "holdout" and ja is not None:
                errors.append(f"{cid}: G holdout ja_reference stays null until evaluator fixes it")
        elif c.get("audio_condition") is not None:
            errors.append(f"{cid}: audio_condition is G-category only")

        units = c.get("meaning_units", [])
        if not (c["category"] == "G" and c["split"] == "holdout") and not units:
            errors.append(f"{cid}: meaning_units required for meaning-unit scoring")
        for u in units:
            if u.get("kind") not in UNIT_KINDS or not u.get("text"):
                errors.append(f"{cid}: invalid meaning unit {u!r}")
        fatal = FATAL_KIND_BY_CATEGORY.get(c["category"])
        if fatal and c["split"] == "dev" and fatal not in {u["kind"] for u in units}:
            errors.append(f"{cid}: dev case needs a {fatal} meaning unit")

    by_id = {c["id"]: c for c in cases}
    for cid, ja in EXPECTED_JA.items():
        if by_id.get(cid, {}).get("ja_reference") != ja:
            errors.append(f"{cid}: ja_reference must be {ja!r} (dd3a660 correction)")
    for cid, ko in EXPECTED_KO.items():
        if by_id.get(cid, {}).get("ko_candidate") != ko:
            errors.append(f"{cid}: ko_candidate must be {ko!r} (dd3a660 correction)")

    review = data.get("language_review", {})
    if review.get("ko_verified") is not False or review.get("status") != "provisional":
        errors.append("language_review must stay provisional with ko_verified=False")
    return errors


def main(argv=None):
    path = pathlib.Path(argv[1]) if argv and len(argv) > 1 else \
        pathlib.Path(__file__).with_name("bench_cases.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    errors = validate(data)
    if errors:
        print(f"INVALID {path}:")
        for e in errors:
            print(" -", e)
        return 1
    print(f"OK {path}: 48 cases, ko_verified all False, "
          "G audio_condition/ja_reference separated, meaning units present")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
