#!/usr/bin/env python3
"""公開JSONに未公開草稿本文が含まれていないことを独立に検査する。

build_public.py の生成ロジックを信頼せず、作業用原本と公開JSONを
突き合わせて次を証明する（exit 0 = 漏れなし）:

  1. 公開レコードの本文が原本と完全一致する（公開側を壊していない）。
  2. 未公開レコードの本文系フィールドが公開側で空／欠落している。
  3. 未公開本文から取った16文字断片（空白除去後）が、公開JSON全体・
     検索索引のどこにも現れない。公開本文・目録メタデータにも現れる
     断片は除外する（偶然の一致を漏れと誤判定しないため）。
  4. 検索索引のID集合が公開レコードと一致する。
  5. counts の主要値が原本＋カタログからの再計算と一致する。

現行（分離前）の data.json に対して実行すると 2・3 で FAIL する。
それがこの検査器の陰性対照になる（tests 参照）。
"""
import argparse
import json
import pathlib
import re
import sys

BODY_FIELDS = ("transcription", "kundoku", "modern", "text")
SHINGLE = 16


def load(path):
    return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))


def norm(s):
    return re.sub(r"\s+", "", s or "")


def shingles(s):
    t = norm(s)
    return {t[i:i + SHINGLE] for i in range(len(t) - SHINGLE + 1)}


def check(private, public, search=None, catalog_records=None):
    problems = []
    priv = {d["id"]: d for d in private.get("documents", [])}
    pub = {d["id"]: d for d in public.get("documents", [])}
    public_ids = {i for i, d in priv.items() if d.get("publicReadable") is True}
    private_ids = set(priv) - public_ids

    # 1. 公開本文の完全一致
    for i in sorted(public_ids):
        if i not in pub:
            problems.append("公開レコード %s が公開JSONに無い" % i)
        elif (pub[i].get("transcription") or "") != (priv[i].get("transcription") or ""):
            problems.append("公開レコード %s の本文が原本と一致しない" % i)

    # 2. 未公開本文フィールドが空
    for i in sorted(private_ids):
        if i in pub:
            for f in BODY_FIELDS:
                v = pub[i].get(f)
                if isinstance(v, str) and v.strip():
                    problems.append(
                        "未公開 %s の %s が公開JSONに残っている（%d字）"
                        % (i, f, len(v)))

    # 3. 断片漏れ検査
    allowed = set()
    for i in public_ids:
        allowed |= shingles(priv[i].get("transcription"))
    # 目録メタデータ（題名・要約等）は公開してよいので除外集合に入れる
    for d in public.get("documents", []):
        for k, v in d.items():
            if k not in BODY_FIELDS and isinstance(v, str):
                allowed |= shingles(v)
    haystack = norm(json.dumps(public, ensure_ascii=False))
    if search is not None:
        haystack += norm(json.dumps(search, ensure_ascii=False))
    leaked = {}
    for i in sorted(private_ids):
        body = "".join(priv[i].get(f) or "" for f in BODY_FIELDS)
        hits = [s for s in shingles(body) - allowed if s in haystack]
        if hits:
            leaked[i] = hits[:3]
    for i, hits in leaked.items():
        problems.append("未公開 %s の本文断片が公開JSONに漏れている: %s"
                        % (i, " / ".join(hits)))

    # 4. 検索索引
    if search is not None:
        sids = {d.get("id") for d in search.get("documents", [])}
        if sids != public_ids:
            problems.append("検索索引ID %s != 公開ID %s"
                            % (sorted(sids), sorted(public_ids)))

    # 5. counts 再計算（主要値）
    counts = public.get("counts") or {}
    loc = counts.get("local") or {}
    expect = {
        "records": len(priv),
        "publicReadable": len(public_ids),
        "unpublished": len(private_ids),
        "publicUnreviewed": sum(
            1 for i in public_ids
            if priv[i].get("transcriptionStatus") == "ai-draft"
            or priv[i].get("transcriptionReview") == "unreviewed"),
        "verifiedReviewed": sum(
            1 for d in priv.values()
            if d.get("transcriptionReview") in ("verified", "reviewed")
            or d.get("transcriptionStatus") == "verified"),
    }
    for k, v in expect.items():
        if loc.get(k) != v:
            problems.append("counts.local.%s = %r（再計算 %r）" % (k, loc.get(k), v))
    if catalog_records is not None:
        cat = (counts.get("catalog") or {}).get("records")
        if cat != catalog_records:
            problems.append("counts.catalog.records = %r（実数 %r）"
                            % (cat, catalog_records))
        if counts.get("publicTotal") != len(public_ids) + catalog_records \
                - (counts.get("overlapLocalCatalog") or 0):
            problems.append("counts.publicTotal が内訳と一致しない")
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--private", required=True)
    ap.add_argument("--public", required=True)
    ap.add_argument("--search-index")
    ap.add_argument("--catalog-dir")
    args = ap.parse_args()
    catalog_records = None
    if args.catalog_dir:
        cdir = pathlib.Path(args.catalog_dir)
        manifest = load(cdir / "index.json")
        catalog_records = sum(
            len(load(cdir / part).get("documents", []))
            for part in manifest["parts"])
    problems = check(load(args.private), load(args.public),
                     load(args.search_index) if args.search_index else None,
                     catalog_records)
    if problems:
        print("FAIL: 公開JSON検査で %d 件の問題" % len(problems))
        for p in problems:
            print(" -", p)
        return 1
    print("OK: 未公開草稿本文は公開JSON・検索索引に含まれていない")
    return 0


if __name__ == "__main__":
    sys.exit(main())
