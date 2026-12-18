#!/usr/bin/env python3
"""【試作パッチ版】古文書文庫の件数メタデータを、公開レコード実体から生成する。

build_public.py によるスタブ化（未公開本文を公開JSONから外す）に対応:
transcriptionWithheld のレコードは missingTranscription に数えず、
ocrAnomalyIds はスタブの ocrAnomaly フラグからも拾う。
元ファイルとの差分は generate_meta.withheld.patch 参照。未適用・試作。

手入力の件数（data.json の publication 等、catalog/index.json の
documentCount 等）は陳腐化する。ここでは次の実体だけを数える。

  - public/komonjo/data.json          独自収録レコード（documents）
  - public/komonjo/catalog/*.json     みんなで翻刻由来カタログ（parts）
  - public/komonjo/search-index.json  独自公開翻刻の静的検索索引

区別するもの:
  - カタログ件数 != 本文が読める件数。カタログ行に本文は埋め込まれて
    おらず、本文は外部（honkoku-data raw txt）から頁単位で取得する。
    取得可否はこのスクリプトでは検証しない（textFetchVerified: null）。
  - 独自収録は publicReadable と翻刻状態（source / ai-draft 等）を分ける。
  - 重複（id / manifestUrl）と必須項目欠損を数え、あれば警告する。

レコード本体・出典・利用条件・原資料対応（sourceUrl / rightsUrl /
manifestUrl / projectId 等）は一切書き換えない。書き換えるのは
件数メタデータだけ。generatedAt はカタログ実体が変わったときだけ
--stamp で更新する（端末内索引のキャッシュキーに使われるため）。

使い方:
  python3 tools/komonjo/generate_meta.py            # 生成して書き込む
  python3 tools/komonjo/generate_meta.py --check    # 不一致なら exit 1
  python3 tools/komonjo/generate_meta.py --stamp    # updatedAt も更新
"""
import argparse
import collections
import datetime
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
KOMONJO = ROOT / "public" / "komonjo"
REQUIRED = ("id", "title", "manifestUrl", "projectId", "pageCount",
            "sourceInstitution")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


def compute():
    data = load(KOMONJO / "data.json")
    manifest = load(KOMONJO / "catalog" / "index.json")
    search = load(KOMONJO / "search-index.json")

    catalog, scanned_projects = [], []
    for part in manifest["parts"]:
        chunk = load(KOMONJO / "catalog" / part)
        catalog.extend(chunk.get("documents", []))
        scanned_projects.extend(chunk.get("projects", []))

    ids = [r.get("id") for r in catalog]
    manifests = [r.get("manifestUrl") for r in catalog]
    missing = [r.get("id") for r in catalog
               if any(not r.get(k) for k in REQUIRED)]
    local = data.get("documents", [])
    local_public = [d for d in local if d.get("publicReadable") is True]
    local_ids = {d.get("recordId") for d in local} | {d.get("id") for d in local}
    search_ids = [d.get("id") for d in search.get("documents", [])]

    counts = {
        # build_public.py が生成した counts の出所表示は上書きしない
        "generatedBy": (data.get("counts") or {}).get(
            "generatedBy", "tools/komonjo/generate_meta.py"),
        "catalog": {
            "records": len(catalog),
            "uniqueIds": len(set(ids)),
            "duplicateIds": len(ids) - len(set(ids)),
            "duplicateManifestUrls": len(manifests) - len(set(manifests)),
            "missingRequiredFields": len(missing),
            "totalPages": sum(int(r.get("pageCount") or 0) for r in catalog),
            "projectsScanned": len(set(scanned_projects)),
            "projectsWithDocuments": len({r.get("projectId") for r in catalog}),
            # 本文はカタログに無く、外部から頁単位で取得する。
            "textEmbedded": 0,
            "textExternalOnDemand": len(catalog),
            "textFetchVerified": None,
            # みんなで翻刻は市民翻刻。専門家校訂済みとは限らず、
            # 校訂済み件数は未検証（null）として公開総数と分ける。
            "transcriptionStatus": "crowdsourced",
            "expertReviewedVerified": None,
        },
        "local": {
            "records": len(local),
            "publicReadable": len(local_public),
            "publicWithTranscription": sum(
                1 for d in local_public if (d.get("transcription") or "").strip()),
            "unpublished": len(local) - len(local_public),
            "withheldFromPublicJson": sum(
                1 for d in local if d.get("transcriptionWithheld") is True),
            "missingTranscription": sum(
                1 for d in local
                if not (d.get("transcription") or "").strip()
                and d.get("transcriptionWithheld") is not True),
            "byTranscriptionStatus": dict(sorted(collections.Counter(
                d.get("transcriptionStatus", "") for d in local).items())),
            "byTranscriptionReview": dict(sorted(collections.Counter(
                d.get("transcriptionReview", "") for d in local).items())),
            "publicByTranscriptionStatus": dict(sorted(collections.Counter(
                d.get("transcriptionStatus", "") for d in local_public).items())),
            "publicUnreviewed": sum(
                1 for d in local_public
                if d.get("transcriptionStatus") == "ai-draft"
                or d.get("transcriptionReview") == "unreviewed"),
            "verifiedReviewed": sum(
                1 for d in local
                if d.get("transcriptionReview") in ("verified", "reviewed")
                or d.get("transcriptionStatus") == "verified"),
            "sourceTranscription": sum(
                1 for d in local
                if d.get("transcriptionStatus") in ("source", "source-normalized")),
            "machineDraftUnreviewed": sum(
                1 for d in local
                if d.get("transcriptionStatus") == "ai-draft"
                and d.get("transcriptionReview") == "unreviewed"),
            "ocrAnomalyIds": [
                d.get("id") for d in local
                if d.get("ocrAnomaly") is True
                or re.search(r"0{20,}|\ufffd|曜日-\d",
                             d.get("transcription") or "")],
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
        # 画面の「公開」と同じ定義: 独自公開 + カタログ（重複除外後）。
        "publicTotal": len(local_public) + len(set(ids) - local_ids),
        "collectedTotal": len(local) + len(catalog),
    }
    return data, manifest, counts


def apply(data, manifest, counts, stamp):
    cat, loc = counts["catalog"], counts["local"]
    data["counts"] = counts
    data["transcriptionBuild"] = {
        "embedded": loc["records"] - loc["missingTranscription"],
        "missing": loc["missingTranscription"],
        "total": loc["records"],
        "withheldFromPublicJson": loc["withheldFromPublicJson"],
        "note": ("固定収録レコードは0点。収録はみんなで翻刻カタログのみ"
                 "（counts.catalog を参照）。" if loc["records"] == 0 else
                 "独自収録のみ。公開は%d点、未公開（AI草稿等）は%d点。"
                 "未公開本文は公開JSONに含めない（目録スタブのみ）。"
                 % (loc["publicReadable"], loc["unpublished"])),
    }
    data["transcriptionCoverage"] = {
        "sourceOrVerified": loc["sourceTranscription"] + loc["verifiedReviewed"],
        "sourceTranscription": loc["sourceTranscription"],
        "verifiedReviewed": loc["verifiedReviewed"],
        "machineDraft": loc["byTranscriptionStatus"].get("ai-draft", 0),
        "publicUnreviewed": loc["publicUnreviewed"],
        "missing": loc["missingTranscription"],
        "total": loc["records"],
        "note": ("固定収録レコードは0点のため、翻刻は全て市民翻刻・未校訂"
                 "（counts.catalog を参照）。校訂済みは0点。"
                 if loc["records"] == 0 else
                 "独自収録のみ。みんなで翻刻由来は counts.catalog を参照。"
                 "source/source-normalized は人手校訂済みと同義ではない。"),
    }
    publication = data.get("publication", {})
    publication.update({
        "publicReadable": counts["publicTotal"],
        "backlog": loc["unpublished"],
        "total": counts["collectedTotal"],
    })
    data["publication"] = publication
    if isinstance(data.get("remoteSource"), dict):
        data["remoteSource"]["staticCatalogDocuments"] = cat["records"]
    search = data.get("fulltextSearch", {})
    if isinstance(search, dict):
        static_note = ("静的索引は空。" if loc["records"] == 0
                       else "独自収録本文は静的索引。")
        search["note"] = (
            "GitHub Actions不使用。通常コーパス%s件はみん翻検索の公開JSON APIを"
            "古文書文庫から直接検索し、この文庫に存在するentry IDだけ表示する。"
            + static_note
            + "API失敗時は端末内IndexedDB索引、さらに"
            "公開検索ページへフォールバック。") % format(cat["records"], ",")
        corpus = search.get("deviceCorpus", {})
        if isinstance(corpus, dict):
            corpus["documents"] = cat["records"]
            corpus["pages"] = cat["totalPages"]
            corpus["behavior"] = (
                "利用者が索引作成を開始したときだけ、通常コーパス%s件の公開txtを"
                "順次取得し、停止・再開可能。"
                + ("" if loc["records"] == 0 else
                   "独自収録の公開翻刻は静的索引で即時検索する。")
            ) % format(cat["records"], ",")
            search["deviceCorpus"] = corpus
        data["fulltextSearch"] = search
    if stamp:
        data["updatedAt"] = datetime.datetime.now(
            datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")

    manifest["documentCount"] = cat["records"]
    # 旧 projectCount は「走査したプロジェクト数」。意味を明示して残す。
    manifest["projectCount"] = cat["projectsScanned"]
    manifest["projectCountWithDocuments"] = cat["projectsWithDocuments"]
    manifest["totalPages"] = cat["totalPages"]
    manifest["duplicateIds"] = cat["duplicateIds"]
    manifest["missingRequiredFields"] = cat["missingRequiredFields"]
    return data, manifest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="書き込まず、現行メタデータとの不一致で exit 1")
    ap.add_argument("--stamp", action="store_true", help="data.json updatedAt を更新")
    args = ap.parse_args()

    data, manifest, counts = compute()
    before = (json.dumps(data, ensure_ascii=False, sort_keys=True),
              json.dumps(manifest, ensure_ascii=False, sort_keys=True))
    data, manifest = apply(data, manifest, counts, args.stamp)
    after = (json.dumps(data, ensure_ascii=False, sort_keys=True),
             json.dumps(manifest, ensure_ascii=False, sort_keys=True))

    print(json.dumps(counts, ensure_ascii=False, indent=2))
    problems = []
    if counts["catalog"]["duplicateIds"] or counts["catalog"]["missingRequiredFields"]:
        problems.append("カタログに重複または必須項目欠損がある")
    if not counts["searchIndex"]["matchesLocalPublic"]:
        problems.append("search-index が独自公開レコードと一致しない")
    if counts["local"]["publicUnreviewed"]:
        problems.append("未校訂AI草稿が公開レコードに含まれている")
    if counts["local"]["ocrAnomalyIds"]:
        problems.append("OCR異常の目印があるレコード: "
                        + ", ".join(counts["local"]["ocrAnomalyIds"]))
    if problems:
        print("WARNING: " + " / ".join(problems), file=sys.stderr)
    if args.check:
        if before != after:
            print("MISMATCH: 件数メタデータが実レコードと一致しない。"
                  "generate_meta.py を実行すること。", file=sys.stderr)
            return 1
        print("OK: 件数メタデータは実レコードと一致")
        return 0
    dump(KOMONJO / "data.json", data)
    dump(KOMONJO / "catalog" / "index.json", manifest)
    print("written: public/komonjo/data.json, public/komonjo/catalog/index.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
