#!/usr/bin/env python3
"""みんなで翻刻データ（yuta1984/honkoku-data v3）インポータ試作。

設計原則:
  - 既存配布データ優先: 全件取り込みはリポジトリの固定リビジョンを
    1回取得（git clone / archive）して --source-dir から読む。
    75,519頁を1頁ずつHTTP取得しない。
  - --http は小規模サンプル検証専用。固定リビジョン必須
    （master 等の浮動参照は --allow-floating なしでは拒否）、
    --max-requests の上限（既定20）を超えたら開始前に停止、
    リクエスト間に --sleep 秒（既定1.0）空ける。
  - 収集台帳（JSONL、追記専用）に1頁1行で記録する。
    キーは (repo, revision, projectId, entryId, page)。
    再実行時は成功済みキーをスキップし重複を作らない（冪等）。
    失敗は理由付きで残し、--retry-failed で再試行できる。
  - 本文そのものは台帳に入れない（文字数・SHA-256 のみ）。
    本文の保管先・公開可否は別工程（build_public.py）の判断。
  - ページ番号とIIIFキャンバスの対応は未検証として明記する
    （canvasMapping: "unverified-page-order-assumed"）。
    原資料対応は manifestUrl / sourceInstitution をカタログから引き継ぐ。

利用条件: honkoku-data は CC BY-SA 4.0（README、固定リビジョンで確認）。
出典表示と継承（ShareAlike）が要る。翻刻は市民参加型で専門家
チェックを経ていない（README明記）ため、校訂済みとして扱わない。
"""
import argparse
import datetime
import hashlib
import json
import pathlib
import sys
import time
import urllib.error
import urllib.request

REPO = "yuta1984/honkoku-data"
LICENSE = "CC BY-SA 4.0"
FLOATING = {"master", "main", "HEAD", ""}


def now_jst():
    return datetime.datetime.now(
        datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")


def page_name(index):
    return "%03d.txt" % (index + 1)


def rel_path(doc, index):
    return "v3/%s/%s/%s" % (doc["projectId"], doc["id"], page_name(index))


class LocalTransport:
    name = "local-dir"

    def __init__(self, root):
        self.root = pathlib.Path(root)

    def fetch(self, rel):
        p = self.root / rel
        if not p.exists():
            return None, "missing: %s" % rel
        return p.read_text(encoding="utf-8", errors="replace"), None

    def list_pages(self, doc):
        d = self.root / "v3" / doc["projectId"] / doc["id"]
        if not d.is_dir():
            return None
        return sorted(p.name for p in d.glob("*.txt"))


class HttpTransport:
    name = "http-raw-pinned"

    def __init__(self, revision, sleep=1.0):
        self.revision = revision
        self.sleep = sleep
        self.requests = 0

    def url(self, rel):
        return ("https://raw.githubusercontent.com/%s/%s/%s"
                % (REPO, self.revision, rel))

    def fetch(self, rel):
        if self.requests:
            time.sleep(self.sleep)
        self.requests += 1
        req = urllib.request.Request(
            self.url(rel),
            headers={"User-Agent": "subeha-komonjo-importer-prototype/0.1"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", errors="replace"), None
        except urllib.error.HTTPError as e:
            return None, "http-%d: %s" % (e.code, rel)
        except Exception as e:  # 接続失敗等は理由を残して続行
            return None, "error: %s: %s" % (type(e).__name__, e)

    def list_pages(self, doc):
        return None  # HTTPではディレクトリ列挙しない（リクエスト節約）


def ledger_key(rec):
    s, d, p = rec["source"], rec["document"], rec["page"]
    return (s["repo"], s["revision"], d["projectId"], d["entryId"], p["index"])


def load_ledger(path):
    records = []
    p = pathlib.Path(path)
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                records.append(json.loads(line))
    return records


def import_docs(docs, transport, revision, ledger_path,
                max_pages_per_doc=None, retry_failed=False):
    existing = {}
    for rec in load_ledger(ledger_path):
        existing[ledger_key(rec)] = rec  # 最新行が勝つ

    # 開始前に総リクエスト数を見積もり、上限超過なら何もしない
    plan = []
    for doc in docs:
        n = int(doc.get("pageCount") or 0)
        if max_pages_per_doc:
            n = min(n, max_pages_per_doc)
        for i in range(n):
            key = (REPO, revision, doc["projectId"], doc["id"], i)
            prev = existing.get(key)
            if prev and prev["result"]["status"] == "ok":
                continue
            if prev and not retry_failed:
                continue
            plan.append((doc, i))
    return plan, existing


def run(docs, transport, revision, ledger_path, max_pages_per_doc=None,
        retry_failed=False, max_requests=20):
    plan, existing = import_docs(docs, transport, revision, ledger_path,
                                 max_pages_per_doc, retry_failed)
    if isinstance(transport, HttpTransport) and len(plan) > max_requests:
        raise SystemExit(
            "計画 %d リクエストが上限 %d を超えるため開始しない。"
            "全件は --source-dir（固定リビジョンの配布データ）を使うこと。"
            % (len(plan), max_requests))
    summary = {"planned": len(plan), "skippedExisting": 0, "ok": 0,
               "empty": 0, "missing": 0, "error": 0, "chars": 0,
               "failures": [], "pageCountMismatch": []}
    total_pages = sum(min(int(d.get("pageCount") or 0),
                          max_pages_per_doc or 10 ** 9) for d in docs)
    summary["skippedExisting"] = total_pages - len(plan)

    # ローカル配布データでは実ファイル数とカタログ pageCount を照合する
    for doc in docs:
        listed = transport.list_pages(doc)
        if listed is not None and len(listed) != int(doc.get("pageCount") or 0):
            summary["pageCountMismatch"].append({
                "entryId": doc["id"], "projectId": doc["projectId"],
                "catalogPageCount": doc.get("pageCount"),
                "filesFound": len(listed), "files": listed})

    out = pathlib.Path(ledger_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("a", encoding="utf-8") as fh:
        for doc, i in plan:
            rel = rel_path(doc, i)
            text, err = transport.fetch(rel)
            if err:
                status = "missing" if err.startswith(("missing", "http-404")) \
                    else "error"
                result = {"status": status, "chars": 0, "bytes": 0,
                          "sha256": None, "error": err}
            elif not text.strip():
                status = "empty"
                result = {"status": status, "chars": len(text),
                          "bytes": len(text.encode("utf-8")),
                          "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                          "error": None}
            else:
                status = "ok"
                result = {"status": status, "chars": len(text),
                          "bytes": len(text.encode("utf-8")),
                          "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                          "error": None}
            result.update({"fetchedAt": now_jst(), "transport": transport.name})
            rec = {
                "ledgerVersion": 1,
                "source": {"repo": REPO, "revision": revision,
                           "license": LICENSE, "path": rel},
                "document": {
                    "entryId": doc["id"], "projectId": doc["projectId"],
                    "title": doc.get("title"),
                    "manifestUrl": doc.get("manifestUrl"),
                    "sourceInstitution": doc.get("sourceInstitution"),
                    "pageCountCatalog": doc.get("pageCount"),
                    "collectionStatus": "catalogued-fulltext-claimed",
                },
                "page": {"index": i, "fileName": page_name(i),
                         "canvasId": None,
                         "canvasMapping": "unverified-page-order-assumed"},
                "result": result,
                "review": {"transcriptionStatus": "crowdsourced",
                           "expertReviewed": None,
                           "note": "出典README: 専門家チェックを経ていない"},
            }
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            summary[status] += 1
            summary["chars"] += result["chars"]
            if status != "ok":
                summary["failures"].append(
                    {"entryId": doc["id"], "page": i + 1,
                     "status": status, "error": err})
    return summary


def load_catalog_docs(catalog_dir, entry_ids=None, limit=None):
    cdir = pathlib.Path(catalog_dir)
    manifest = json.loads((cdir / "index.json").read_text(encoding="utf-8"))
    docs = []
    for part in manifest["parts"]:
        docs.extend(json.loads((cdir / part).read_text(encoding="utf-8"))
                    .get("documents", []))
    if entry_ids:
        by_id = {d["id"]: d for d in docs}
        missing = [i for i in entry_ids if i not in by_id]
        if missing:
            raise SystemExit("カタログに無い entryId: %s" % ", ".join(missing))
        docs = [by_id[i] for i in entry_ids]
    if limit:
        docs = docs[:limit]
    return docs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--catalog-dir", required=True)
    ap.add_argument("--revision", required=True,
                    help="固定リビジョン（コミットSHA）。浮動参照は原則拒否")
    ap.add_argument("--allow-floating", action="store_true")
    ap.add_argument("--source-dir", help="固定リビジョンの配布データ置き場")
    ap.add_argument("--http", action="store_true",
                    help="raw取得（小規模サンプル専用）")
    ap.add_argument("--entry-ids", help="カンマ区切り。省略時は --limit 件")
    ap.add_argument("--limit", type=int, default=5)
    ap.add_argument("--max-pages-per-doc", type=int)
    ap.add_argument("--max-requests", type=int, default=20)
    ap.add_argument("--sleep", type=float, default=1.0)
    ap.add_argument("--ledger", required=True)
    ap.add_argument("--retry-failed", action="store_true")
    args = ap.parse_args()

    if args.revision in FLOATING and not args.allow_floating:
        raise SystemExit("浮動参照 %r は拒否。コミットSHAで固定すること。"
                         % args.revision)
    if bool(args.source_dir) == bool(args.http):
        raise SystemExit("--source-dir か --http のどちらか一方を指定")
    transport = LocalTransport(args.source_dir) if args.source_dir \
        else HttpTransport(args.revision, sleep=args.sleep)
    docs = load_catalog_docs(
        args.catalog_dir,
        args.entry_ids.split(",") if args.entry_ids else None,
        None if args.entry_ids else args.limit)
    summary = run(docs, transport, args.revision, args.ledger,
                  args.max_pages_per_doc, args.retry_failed, args.max_requests)
    summary["documents"] = len(docs)
    summary["revision"] = args.revision
    summary["license"] = LICENSE
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
