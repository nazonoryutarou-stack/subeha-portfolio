#!/usr/bin/env python3
"""集計分離: 件数を水増ししないための内訳を出す。

分けるもの:
  - 公開カタログ数（目録に載っている数）
  - 本文取得成功数（実際に本文を取得・確認した数。台帳が根拠）
  - 本文未取得／未検証数（失敗と未検証を混同しない）
  - 校訂済み数（verified/reviewed のみ。source・市民翻刻は含めない）
  - 全文検索可能数（静的索引で確認済み／外部API依存で未検証を分ける）
未検証は null / 「未検証」と明記し、0 と書かない。
"""
import argparse
import collections
import json
import pathlib
import sys


def load(p):
    return json.loads(pathlib.Path(p).read_text(encoding="utf-8"))


def ledger_stats(path):
    docs = collections.defaultdict(list)
    if path and pathlib.Path(path).exists():
        for line in pathlib.Path(path).read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                docs[r["document"]["entryId"]].append(r)
    fully, partial, failed = [], [], []
    pages_ok = pages_total = chars = 0
    for entry_id, recs in docs.items():
        # 同一頁の再試行は最新行だけ数える
        latest = {}
        for r in recs:
            latest[r["page"]["index"]] = r
        recs = list(latest.values())
        catalog_pages = recs[0]["document"]["pageCountCatalog"]
        ok = [r for r in recs if r["result"]["status"] == "ok"]
        pages_ok += len(ok)
        pages_total += len(recs)
        chars += sum(r["result"]["chars"] for r in ok)
        if catalog_pages and len(ok) >= catalog_pages:
            fully.append(entry_id)
        elif ok:
            partial.append(entry_id)
        else:
            failed.append(entry_id)
    return {"documentsAttempted": len(docs), "documentsFullyFetched": len(fully),
            "documentsPartial": len(partial), "documentsFailed": len(failed),
            "pagesOk": pages_ok, "pagesAttempted": pages_total,
            "charsFetched": chars,
            "fullyFetchedIds": sorted(fully), "partialIds": sorted(partial)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--public", required=True, help="公開data.json（生成後）")
    ap.add_argument("--search-index")
    ap.add_argument("--ledger")
    ap.add_argument("--out-md")
    ap.add_argument("--out-json")
    args = ap.parse_args()

    data = load(args.public)
    counts = data["counts"]
    cat, loc = counts["catalog"], counts["local"]
    led = ledger_stats(args.ledger)
    search_records = None
    if args.search_index:
        search_records = len(load(args.search_index).get("documents", []))

    stats = {
        "publicCatalog": {
            "catalogRecords": cat["records"],
            "catalogPages": cat["totalPages"],
            "localPublic": loc["publicReadable"],
            "publicTotal": counts["publicTotal"],
            "note": "公開総数 = 独自公開 + カタログ。カタログ件数は"
                    "本文が読める件数と同義ではない",
        },
        "bodyFetched": {
            "localPublicEmbeddedVerified": loc["publicWithTranscription"],
            "catalogSampleFullyFetched": led["documentsFullyFetched"],
            "catalogSamplePartial": led["documentsPartial"],
            "catalogSamplePagesOk": led["pagesOk"],
            "catalogSampleChars": led["charsFetched"],
            "catalogAllVerified": None,
            "note": "カタログ全件の本文取得は未検証（null）。"
                    "サンプルは収集台帳が根拠",
        },
        "bodyNotFetchedOrUnverified": {
            "catalogUnverifiedDocuments":
                cat["records"] - led["documentsFullyFetched"]
                - led["documentsPartial"] - led["documentsFailed"],
            "catalogFailedDocuments": led["documentsFailed"],
            "localUnpublishedDrafts": loc["unpublished"],
            "catalogOnlyOrUntranscribedInCurrentCatalog": 0,
            "note": "現カタログは全文翻刻済み（progress=size）選定のため"
                    "目録のみ・未翻刻は含まれていない。全古文書を入れる"
                    "長期目標では catalog-only / untranscribed 区分で"
                    "別表示し、本文収録数に数えない",
        },
        "reviewed": {
            "verifiedReviewedKnown": loc["verifiedReviewed"],
            "localSourceTranscription": loc["sourceTranscription"],
            "catalogExpertReviewed": None,
            "note": "source/source-normalized は人手校訂済みと同義ではない。"
                    "みんなで翻刻は出典README明記で専門家チェック未経由のため"
                    "校訂済みに数えない（件数は未検証=null）",
        },
        "fulltextSearchable": {
            "staticIndexVerified": search_records,
            "remoteApiTarget": cat["records"],
            "remoteApiVerified": None,
            "deviceIndex": "利用者が端末内索引を作成した場合のみ",
            "note": "みん翻検索API経由の検索可否は実検索で未検証（null）",
        },
        "ledger": led,
    }
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    if args.out_json:
        pathlib.Path(args.out_json).write_text(
            json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.out_md:
        b, n, r, f = (stats["bodyFetched"], stats["bodyNotFetchedOrUnverified"],
                      stats["reviewed"], stats["fulltextSearchable"])
        md = f"""# 古文書文庫 集計分離（生成: tools/stats.py）

| 区分 | 件数 | 根拠・注意 |
|---|---|---|
| 公開カタログ（みんなで翻刻由来） | {cat['records']:,}件 / {cat['totalPages']:,}頁 | カタログ実レコード。本文が読める件数と同義ではない |
| 独自公開 | {loc['publicReadable']}件 | source 1 + source-normalized 1 |
| 公開総数 | {counts['publicTotal']:,}件 | 上記合計。「実本文閲覧確認件数」ではない |
| 本文取得成功（独自・埋込確認済） | {b['localPublicEmbeddedVerified']}件 | check_public.py で原本一致を検査 |
| 本文取得成功（カタログ・サンプル全頁） | {b['catalogSampleFullyFetched']}件（{b['catalogSamplePagesOk']}頁 / {b['catalogSampleChars']:,}字） | 収集台帳。部分取得 {b['catalogSamplePartial']}件は別 |
| 本文取得（カタログ全件） | 未検証 | 全件HTTP取得はしていない。固定リビジョン配布データでの検証が次工程 |
| 本文未検証（カタログ） | {n['catalogUnverifiedDocuments']:,}件 | 失敗 {n['catalogFailedDocuments']}件とは区別 |
| 目録のみ・未翻刻（現カタログ内） | 0件 | 全文翻刻済み選定のため。長期目標では別区分で表示し水増ししない |
| 未公開AI草稿 | {loc['unpublished']}件 | 公開JSONには本文を入れない（スタブのみ） |
| 校訂済み（verified/reviewed） | {r['verifiedReviewedKnown']}件 | source/source-normalized {r['localSourceTranscription']}件は校訂済みに含めない |
| カタログ専門家校訂 | 未検証（出典明記: 専門家チェック未経由） | 校訂済みに数えない |
| 全文検索可能（静的索引・確認済） | {f['staticIndexVerified']}件 | 独自公開のみ |
| 全文検索可能（みん翻検索API） | 対象 {f['remoteApiTarget']:,}件 / 実検索は未検証 | API依存。端末内索引は利用者作成時のみ |
"""
        pathlib.Path(args.out_md).write_text(md, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
