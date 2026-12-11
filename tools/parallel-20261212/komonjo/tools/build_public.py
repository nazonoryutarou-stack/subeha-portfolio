#!/usr/bin/env python3
"""作業用草稿（非公開）と公開JSONを分離する生成スクリプト（試作）。

問題: public/komonjo/data.json に publicReadable:false のAI草稿本文が
そのまま入っており、UIで隠してもJSONを直接読めば本文が読める。
UI非表示はアクセス制御ではない。

方式:
  - 入力: 作業用原本 documents.private.json（全レコード・全本文）。
    これは公開ツリー（public/）にも公開リポジトリにも置かない。
    公開リポジトリにコミットすれば raw 経由で読めるため、
    保管先はローカル／非公開リポジトリとする（本人判断事項）。
  - 出力: 公開用 data.json。公開レコードはそのまま、未公開レコードは
    目録メタデータのみのスタブ（本文フィールドは空）に置換する。
    スタブを残すのは現行UIが documents 件数と未公開件数を
    data.documents から数えているため（index.html renderStats）。
    スタブ自体も出したくない場合は --drop-unpublished。
  - 件数メタデータは作業用原本＋カタログ実体から生成する。
    既存 tools/komonjo/generate_meta.py との関係:
    generate_meta.py は公開data.jsonだけから数えるため、スタブ化後は
    missingTranscription / ocrAnomalyIds が実態とずれる。
    そのためスタブに transcriptionWithheld / ocrAnomaly フラグを持たせ、
    generate_meta.py 側に withheld 対応の最小パッチを当てる前提で
    両者の counts が一致するようにしてある（prototype/tools/
    generate_meta_patched.py で一致を実証。パッチ自体は未適用）。
  - 検索索引は公開レコードのみから再生成する（未公開本文を入れない）。

使い方:
  python3 build_public.py --private work/documents.private.json \
      --catalog-dir <orig>/public/komonjo/catalog \
      --out-dir public-out
  python3 build_public.py ... --check   # 書き込まず生成結果と現行出力を比較
"""
import argparse
import collections
import copy
import json
import pathlib
import re
import sys

# 未公開スタブに残してよい目録メタデータ（許可リスト方式）。
# ここに無いフィールドは公開JSONへ出さない（将来フィールドが増えても漏れない）。
STUB_FIELDS = (
    "id", "title", "reading", "year", "dateDisplay", "period", "type",
    "author", "summary", "recordId", "collection", "sourceUrl",
    "sourceInstitution", "archive", "rightsUrl", "sourceViewerUrl",
    "status", "transcriptionStatus", "transcriptionMethod",
    "transcriptionSource", "transcriptionReview", "transcriptionNote",
    "publicReadable", "dateCertainty",
)
# 本文系フィールド。スタブでは空文字にする（UIが参照しても壊れない形）。
BODY_FIELDS = ("transcription", "kundoku", "modern", "text", "segments")
OCR_ANOMALY_RE = re.compile(r"0{20,}|\ufffd|曜日-\d")
REQUIRED_CATALOG = ("id", "title", "manifestUrl", "projectId",
                    "pageCount", "sourceInstitution")


def load(path):
    return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))


def is_public(doc):
    return doc.get("publicReadable") is True


def stub(doc):
    out = {k: copy.deepcopy(doc[k]) for k in STUB_FIELDS if k in doc}
    for k in BODY_FIELDS:
        if k in doc:
            out[k] = "" if isinstance(doc[k], str) else []
    out["transcriptionWithheld"] = True
    # 本文長とOCR異常フラグだけは件数生成・台帳用に残す（本文自体は出さない）。
    out["transcriptionCharCount"] = len(doc.get("transcription") or "")
    out["ocrAnomaly"] = bool(OCR_ANOMALY_RE.search(doc.get("transcription") or ""))
    return out


def load_catalog(catalog_dir):
    catalog_dir = pathlib.Path(catalog_dir)
    manifest = load(catalog_dir / "index.json")
    catalog, scanned = [], []
    for part in manifest["parts"]:
        chunk = load(catalog_dir / part)
        catalog.extend(chunk.get("documents", []))
        scanned.extend(chunk.get("projects", []))
    return manifest, catalog, scanned


def compute_counts(private_docs, catalog, scanned, search_docs):
    ids = [r.get("id") for r in catalog]
    local_public = [d for d in private_docs if is_public(d)]
    local_ids = {d.get("recordId") for d in private_docs} | \
                {d.get("id") for d in private_docs}
    search_ids = [d.get("id") for d in search_docs]
    return {
        "generatedBy": "tools/komonjo/build_public.py",
        "catalog": {
            "records": len(catalog),
            "uniqueIds": len(set(ids)),
            "duplicateIds": len(ids) - len(set(ids)),
            "duplicateManifestUrls": len(catalog) - len(
                {r.get("manifestUrl") for r in catalog}),
            "missingRequiredFields": sum(
                1 for r in catalog if any(not r.get(k) for k in REQUIRED_CATALOG)),
            "totalPages": sum(int(r.get("pageCount") or 0) for r in catalog),
            "projectsScanned": len(set(scanned)),
            "projectsWithDocuments": len({r.get("projectId") for r in catalog}),
            "textEmbedded": 0,
            "textExternalOnDemand": len(catalog),
            # 全件の本文取得は未検証。サンプル検証は収集台帳側で数える。
            "textFetchVerified": None,
            "transcriptionStatus": "crowdsourced",
            # 出典README明記: 専門家チェックを経ていない。校訂済みに数えない。
            "expertReviewedVerified": None,
        },
        "local": {
            "records": len(private_docs),
            "publicReadable": len(local_public),
            "publicWithTranscription": sum(
                1 for d in local_public if (d.get("transcription") or "").strip()),
            "unpublished": len(private_docs) - len(local_public),
            "withheldFromPublicJson": sum(
                1 for d in private_docs if not is_public(d)),
            "missingTranscription": sum(
                1 for d in private_docs
                if not (d.get("transcription") or "").strip()),
            "byTranscriptionStatus": dict(sorted(collections.Counter(
                d.get("transcriptionStatus", "") for d in private_docs).items())),
            "byTranscriptionReview": dict(sorted(collections.Counter(
                d.get("transcriptionReview", "") for d in private_docs).items())),
            "publicByTranscriptionStatus": dict(sorted(collections.Counter(
                d.get("transcriptionStatus", "") for d in local_public).items())),
            "publicUnreviewed": sum(
                1 for d in local_public
                if d.get("transcriptionStatus") == "ai-draft"
                or d.get("transcriptionReview") == "unreviewed"),
            "verifiedReviewed": sum(
                1 for d in private_docs
                if d.get("transcriptionReview") in ("verified", "reviewed")
                or d.get("transcriptionStatus") == "verified"),
            "sourceTranscription": sum(
                1 for d in private_docs
                if d.get("transcriptionStatus") in ("source", "source-normalized")),
            "machineDraftUnreviewed": sum(
                1 for d in private_docs
                if d.get("transcriptionStatus") == "ai-draft"
                and d.get("transcriptionReview") == "unreviewed"),
            "ocrAnomalyIds": [
                d.get("id") for d in private_docs
                if OCR_ANOMALY_RE.search(d.get("transcription") or "")],
        },
        "publicBreakdown": {
            "localPublic": len(local_public),
            "catalogCrowdsourced": len(set(ids) - local_ids),
            "catalogTextFetchVerified": None,
            "verifiedReviewedKnown": sum(
                1 for d in local_public
                if d.get("transcriptionReview") in ("verified", "reviewed")
                or d.get("transcriptionStatus") == "verified"),
        },
        "searchIndex": {
            "records": len(search_ids),
            "matchesLocalPublic": sorted(search_ids) ==
                sorted(d.get("id") for d in local_public),
        },
        "overlapLocalCatalog": len(local_ids & set(ids)),
        "publicTotal": len(local_public) + len(set(ids) - local_ids),
        "collectedTotal": len(private_docs) + len(catalog),
    }


def build_search_index(private_docs):
    docs = []
    for d in private_docs:
        if not is_public(d):
            continue
        docs.append({
            "id": d.get("id"), "recordId": d.get("recordId"),
            "honkokuEntryId": d.get("honkokuEntryId", ""),
            "title": d.get("title"), "reading": d.get("reading"),
            "author": d.get("author"), "period": d.get("period"),
            "dateDisplay": d.get("dateDisplay"), "type": d.get("type"),
            "collection": d.get("collection"),
            "sourceInstitution": d.get("sourceInstitution"),
            "tags": d.get("tags", []),
            "text": d.get("transcription") or "",
        })
    return {"version": 1, "scope": "local-public-only",
            "description": "独自公開翻刻のみ。未公開草稿は含まない。",
            "documents": docs}


def build(private, catalog_dir, drop_unpublished=False):
    manifest, catalog, scanned = load_catalog(catalog_dir)
    private_docs = private.get("documents", [])
    search = build_search_index(private_docs)
    counts = compute_counts(private_docs, catalog, scanned, search["documents"])

    public = copy.deepcopy(private)
    public["documents"] = [
        copy.deepcopy(d) if is_public(d) else stub(d)
        for d in private_docs
        if is_public(d) or not drop_unpublished
    ]
    cat, loc = counts["catalog"], counts["local"]
    public["counts"] = counts
    public["transcriptionBuild"] = {
        "embedded": loc["records"] - loc["missingTranscription"],
        "missing": loc["missingTranscription"],
        "total": loc["records"],
        "withheldFromPublicJson": loc["withheldFromPublicJson"],
        "note": "独自収録のみ。公開は%d点、未公開（AI草稿等）は%d点。"
                "未公開本文は公開JSONに含めない（目録スタブのみ）。"
                % (loc["publicReadable"], loc["unpublished"]),
    }
    public["transcriptionCoverage"] = {
        "sourceOrVerified": loc["sourceTranscription"] + loc["verifiedReviewed"],
        "sourceTranscription": loc["sourceTranscription"],
        "verifiedReviewed": loc["verifiedReviewed"],
        "machineDraft": loc["byTranscriptionStatus"].get("ai-draft", 0),
        "publicUnreviewed": loc["publicUnreviewed"],
        "missing": loc["missingTranscription"],
        "total": loc["records"],
        "note": "独自収録のみ。みんなで翻刻由来は counts.catalog を参照。"
                "source/source-normalized は人手校訂済みと同義ではない。",
    }
    publication = public.get("publication", {})
    publication.update({"publicReadable": counts["publicTotal"],
                        "backlog": loc["unpublished"],
                        "total": counts["collectedTotal"]})
    public["publication"] = publication
    if isinstance(public.get("policy"), dict):
        public["policy"]["text"] = (
            "公開対象の本文だけを public/komonjo/data.json に静的保存する。"
            "未公開草稿の本文は公開JSONに含めない。AI草稿は未校訂として明示し、"
            "校訂までは公開しない。")
    return public, search, counts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--private", required=True)
    ap.add_argument("--catalog-dir", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--drop-unpublished", action="store_true",
                    help="未公開スタブも出さない（UIの件数表示は要調整）")
    ap.add_argument("--check", action="store_true",
                    help="書き込まず、生成結果と既存出力の一致を検査")
    args = ap.parse_args()

    private = load(args.private)
    public, search, counts = build(private, args.catalog_dir,
                                   args.drop_unpublished)
    out = pathlib.Path(args.out_dir)
    print(json.dumps(counts, ensure_ascii=False, indent=2))
    if args.check:
        ok = True
        for name, obj in (("data.json", public), ("search-index.json", search)):
            p = out / name
            if not p.exists() or load(p) != obj:
                print("MISMATCH: %s" % p, file=sys.stderr)
                ok = False
        print("OK: 生成結果と既存出力が一致" if ok else "NG", file=sys.stderr)
        return 0 if ok else 1
    out.mkdir(parents=True, exist_ok=True)
    for name, obj in (("data.json", public), ("search-index.json", search)):
        (out / name).write_text(
            json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("written:", out / name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
