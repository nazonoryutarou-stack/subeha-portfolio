#!/usr/bin/env python3
"""みんなで翻刻データ（yuta1984/honkoku-data v3）インポータ v2。

チャッピー検収 dd3a660 対応版。前版（prototype/tools/import_honkoku.py）は
文字数・ハッシュだけを台帳に残し本文を永続保存しなかったため収集エンジン
として未完成だった。本版の要点:

  - 本文保存: 取得した原バイト列をページ単位で store に保存する。
      store/<revision>/<projectId>/<entryId>/NNN.txt   （原バイトそのまま）
    保存は「一時ファイル→fsync→rename→ディレクトリfsync」で原子的に行い、
    保存後に読み戻して原バイトSHA-256を照合してから台帳に ok を追記する。
    すなわち「台帳 ok」と「保存物が実在しハッシュ一致」が一体化する。
    途中で落ちた場合は次回実行で再取得され、冪等に収束する。
  - ハッシュ区別: rawSha256（原バイト列）と normalizedSha256（正規化
    テキスト norm-v1: 厳密UTF-8復号→先頭BOM除去→CRLF/CR→LF→NFC の
    UTF-8バイト列）を分けて記録する。文字数は正規化テキストの文字数。
  - 厳密UTF-8: errors="replace" は使わない。復号失敗は status=
    "decode-error" として理由・原バイトSHAを台帳に残し、原バイトは
    store/_quarantine/ に証拠として保存する（ok にはしない）。
  - 欠損再取得: 台帳上 ok/empty でも、保存物が無い・ハッシュ不一致なら
    再取得計画に入れる（refetchMissing / refetchCorrupt として数える）。
  - 完全SHA固定: revision は40桁16進の完全SHAのみ受理（短縮SHA・
    master 等の浮動参照は拒否）。ローカル --source-dir は
      (a) .git があれば HEAD が revision と完全一致し v3/ 配下が
          クリーンであること、
      (b) SOURCE-MANIFEST.json / PROVENANCE.json があれば revision
          一致＋取得ファイルのSHA-256がマニフェスト記載と一致すること、
    のいずれかで検証する。どちらも無ければ原則拒否し、
    --allow-unverified-source を明示した場合のみ未検証として記録して進む。
  - カタログ版記録: カタログ index.json の generatedAt・documentCount と、
    index＋全partのバイト列から計算する fingerprint SHA-256 を台帳・
    SQLite runs に記録する（カタログとソースの版ずれを後から追える）。
  - ページ監査: pageCount とファイル数の照合だけでなく、欠番
    （missingNumbers）・余剰（extraFiles: pageCount超え/非数値名/
    番号重複）・空頁（emptyPages: 空白のみ）を分けて報告する。
  - 選択キー: entryId 単独では選ばない。--entries projectId/entryId,...
    の組で選択する（現カタログでは entryId 重複0件を実測したが、
    パス・台帳キーの一部である projectId を常に明示する）。
  - SQLite索引: documents / pages / runs テーブル＋FTS5(trigram) で
    正規化本文を検索できる。索引は台帳＋store から再構築可能
    （rebuild-index）。実行開始時に台帳と索引のずれを自己修復する
    （台帳追記後・索引更新前に落ちた分の取り込み）。
  - IIIF: ページ番号とキャンバスの対応は未検証のまま保持する
    （canvasMapping: "unverified-page-order-assumed"、canvasId: null）。
  - 全件取り込みは固定リビジョンの配布データを --source-dir で読む。
    --http は小規模サンプル専用（上限・間隔・完全SHA必須）。

利用条件: honkoku-data は CC BY-SA 4.0。出典表示と継承（ShareAlike）が
要る。store ルートに ATTRIBUTION.md を生成する。翻刻は市民参加型で
専門家チェックを経ていないため校訂済みとして扱わない。

サブコマンド:
  import         取り込み（既定。--source-dir か --http）
  search         SQLite FTS5 で正規化本文を検索
  verify         台帳最新行 × store実物 × SQLite索引 の三者照合
  rebuild-index  台帳＋store から SQLite索引を再構築
  stats          台帳・索引の集計
"""
import argparse
import datetime
import hashlib
import json
import os
import pathlib
import re
import sqlite3
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.request

REPO = "yuta1984/honkoku-data"
LICENSE = "CC BY-SA 4.0"
LEDGER_VERSION = 2
NORMALIZATION = "norm-v1: utf8-strict, strip-bom, crlf-cr->lf, nfc"
FULL_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
PAGE_FILE_RE = re.compile(r"^(\d+)\.txt$")


def now_jst():
    return datetime.datetime.now(
        datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def validate_revision(revision):
    if not FULL_SHA_RE.match(revision or ""):
        raise SystemExit(
            "revision %r は拒否。40桁の完全コミットSHAで固定すること"
            "（短縮SHA・master等の浮動参照は不可）。" % revision)
    return revision


def validate_id(kind, value):
    if not SAFE_ID_RE.match(value or "") or ".." in value:
        raise SystemExit("%s %r は不正（パスに使えない文字）" % (kind, value))
    return value


def page_name(index):
    return "%03d.txt" % (index + 1)


def rel_path(doc, index):
    return "v3/%s/%s/%s" % (doc["projectId"], doc["id"], page_name(index))


def normalize(raw: bytes):
    """厳密UTF-8で復号し norm-v1 正規化。失敗時は UnicodeDecodeError。"""
    text = raw.decode("utf-8")  # errors 指定なし = 厳密
    had_bom = text.startswith("\ufeff")
    if had_bom:
        text = text[1:]
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = unicodedata.normalize("NFC", text)
    return text, had_bom


# ---------------------------------------------------------------- transports
class LocalTransport:
    name = "local-dir"

    def __init__(self, root, revision, allow_unverified=False):
        self.root = pathlib.Path(root)
        self.revision = revision
        self.file_hashes = {}          # rel -> expected sha256（マニフェスト）
        self.verification = self._verify_source(allow_unverified)

    def _verify_source(self, allow_unverified):
        git_dir = self.root / ".git"
        if git_dir.exists():
            head = subprocess.run(
                ["git", "-C", str(self.root), "rev-parse", "HEAD"],
                capture_output=True, text=True)
            head_sha = head.stdout.strip()
            if head.returncode != 0 or head_sha != self.revision:
                raise SystemExit(
                    "source-dir の HEAD %r が指定 revision %s と一致しない"
                    % (head_sha, self.revision))
            dirty = subprocess.run(
                ["git", "-C", str(self.root), "status", "--porcelain",
                 "--", "v3"], capture_output=True, text=True)
            if dirty.stdout.strip():
                raise SystemExit(
                    "source-dir の v3/ 配下に未コミット変更があるため拒否:\n"
                    + dirty.stdout[:2000])
            return {"mode": "git-head", "verified": True,
                    "detail": "HEAD==revision, v3/ clean"}
        for name in ("SOURCE-MANIFEST.json", "PROVENANCE.json"):
            mf = self.root / name
            if mf.exists():
                return self._verify_manifest(mf, name)
        if not allow_unverified:
            raise SystemExit(
                "source-dir %s の revision 一致を検証できない"
                "（.git も SOURCE-MANIFEST.json / PROVENANCE.json も無い）。"
                "固定リビジョンの配布物を使うか、未検証を承知で"
                " --allow-unverified-source を明示すること。" % self.root)
        return {"mode": "unverified", "verified": False,
                "detail": "--allow-unverified-source 明示"}

    def _verify_manifest(self, mf, name):
        data = json.loads(mf.read_text(encoding="utf-8"))
        entries = data if isinstance(data, list) else data.get("files", [])
        if isinstance(data, dict):
            rev = data.get("revision") or data.get("pinnedSha")
            if rev != self.revision:
                raise SystemExit(
                    "%s の revision %r が指定 %s と一致しない"
                    % (name, rev, self.revision))
            if data.get("repo") not in (None, REPO):
                raise SystemExit("%s の repo %r が %s でない"
                                 % (name, data.get("repo"), REPO))
        for e in entries:
            if isinstance(e, dict) and e.get("path") and e.get("sha256"):
                pinned = e.get("pinnedSha")
                if pinned and pinned != self.revision:
                    raise SystemExit(
                        "%s: %s の pinnedSha %r が指定 revision と不一致"
                        % (name, e["path"], pinned))
                self.file_hashes[e["path"]] = e["sha256"]
        return {"mode": "manifest-files", "verified": True,
                "detail": "%s: %d files with sha256" % (name, len(self.file_hashes))}

    def fetch(self, rel):
        """(raw_bytes, error) を返す。本文は bytes のまま扱う。"""
        p = self.root / rel
        if not p.is_file():
            return None, "missing: %s" % rel
        raw = p.read_bytes()
        expected = self.file_hashes.get(rel)
        if expected and sha256_hex(raw) != expected:
            return None, ("manifest-hash-mismatch: %s "
                          "(expected %s, got %s)"
                          % (rel, expected, sha256_hex(raw)))
        return raw, None

    def list_pages(self, doc):
        d = self.root / "v3" / doc["projectId"] / doc["id"]
        if not d.is_dir():
            return None
        return sorted(p.name for p in d.iterdir() if p.is_file())


class HttpTransport:
    name = "http-raw-pinned"

    def __init__(self, revision, sleep=1.0):
        self.revision = revision
        self.sleep = sleep
        self.requests = 0
        self.verification = {"mode": "http-pinned-revision", "verified": True,
                             "detail": "raw URLに完全SHAを含む"}

    def url(self, rel):
        return ("https://raw.githubusercontent.com/%s/%s/%s"
                % (REPO, self.revision, rel))

    def fetch(self, rel):
        if self.requests:
            time.sleep(self.sleep)
        self.requests += 1
        req = urllib.request.Request(
            self.url(rel),
            headers={"User-Agent": "subeha-komonjo-importer/0.2"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read(), None
        except urllib.error.HTTPError as e:
            return None, "http-%d: %s" % (e.code, rel)
        except Exception as e:
            return None, "error: %s: %s" % (type(e).__name__, e)

    def list_pages(self, doc):
        return None  # HTTPではディレクトリ列挙しない（リクエスト節約）


# ---------------------------------------------------------------- catalog
def load_catalog(catalog_dir):
    """(docs, catalog_info) 。catalog_info に版と fingerprint を含む。"""
    cdir = pathlib.Path(catalog_dir)
    index_bytes = (cdir / "index.json").read_bytes()
    manifest = json.loads(index_bytes.decode("utf-8"))
    h = hashlib.sha256()
    h.update(index_bytes)
    docs = []
    for part in manifest["parts"]:
        b = (cdir / part).read_bytes()
        h.update(b"\0" + part.encode("utf-8") + b"\0" + b)
        docs.extend(json.loads(b.decode("utf-8")).get("documents", []))
    info = {"version": manifest.get("version"),
            "generatedAt": manifest.get("generatedAt"),
            "source": manifest.get("source"),
            "sourceBranch": manifest.get("sourceBranch"),
            "documentCount": manifest.get("documentCount"),
            "recordsLoaded": len(docs),
            "fingerprintSha256": h.hexdigest()}
    return docs, info


def select_docs(docs, entries=None, limit=None):
    """entries は [(projectId, entryId), ...]。entryId単独選択はしない。"""
    if entries:
        by_pair = {(d["projectId"], d["id"]): d for d in docs}
        missing = ["%s/%s" % p for p in entries if p not in by_pair]
        if missing:
            raise SystemExit("カタログに無い projectId/entryId: %s"
                             % ", ".join(missing))
        seen, out = set(), []
        for p in entries:
            if p not in seen:
                seen.add(p)
                out.append(by_pair[p])
        return out
    return docs[:limit] if limit else docs


def parse_entries(spec):
    pairs = []
    for item in spec.split(","):
        item = item.strip()
        if not item:
            continue
        if "/" not in item:
            raise SystemExit(
                "--entries は projectId/entryId の組で指定すること: %r"
                "（entryId単独選択は不可）" % item)
        project, entry = item.split("/", 1)
        pairs.append((validate_id("projectId", project),
                      validate_id("entryId", entry)))
    return pairs


# ---------------------------------------------------------------- store
def store_rel(revision, project_id, entry_id, index):
    return "%s/%s/%s/%s" % (revision, project_id, entry_id, page_name(index))


def atomic_write(path: pathlib.Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp-%d" % os.getpid())
    with tmp.open("wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)
    dir_fd = os.open(str(path.parent), os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def check_stored(store_dir, rec):
    """台帳レコードの保存物が実在し原バイトSHA一致するか。
    戻り値: 'present' | 'missing' | 'corrupt' | 'no-record'"""
    stored = (rec.get("result") or {}).get("stored")
    if not stored or not stored.get("path"):
        return "no-record"
    p = pathlib.Path(store_dir) / stored["path"]
    if not p.is_file():
        return "missing"
    if sha256_hex(p.read_bytes()) != rec["result"].get("rawSha256"):
        return "corrupt"
    return "present"


# ---------------------------------------------------------------- ledger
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


def latest_by_key(records):
    out = {}
    for rec in records:
        out[ledger_key(rec)] = rec  # 追記専用台帳、最新行が勝つ
    return out


# ---------------------------------------------------------------- sqlite
SCHEMA = """
CREATE TABLE IF NOT EXISTS runs(
  run_id INTEGER PRIMARY KEY, started_at TEXT, repo TEXT, revision TEXT,
  license TEXT, transport TEXT, source_verification TEXT,
  catalog_generated_at TEXT, catalog_fingerprint TEXT, summary TEXT);
CREATE TABLE IF NOT EXISTS documents(
  repo TEXT, revision TEXT, project_id TEXT, entry_id TEXT,
  title TEXT, manifest_url TEXT, source_institution TEXT,
  page_count_catalog INTEGER, catalog_generated_at TEXT,
  catalog_fingerprint TEXT,
  PRIMARY KEY(repo, revision, project_id, entry_id));
CREATE TABLE IF NOT EXISTS pages(
  repo TEXT, revision TEXT, project_id TEXT, entry_id TEXT,
  page_index INTEGER, file_name TEXT, status TEXT,
  raw_bytes INTEGER, raw_sha256 TEXT,
  normalized_chars INTEGER, normalized_bytes INTEGER,
  normalized_sha256 TEXT, normalization TEXT, had_bom INTEGER,
  stored_path TEXT, error TEXT, fetched_at TEXT, transport TEXT,
  canvas_mapping TEXT,
  PRIMARY KEY(repo, revision, project_id, entry_id, page_index));
CREATE VIRTUAL TABLE IF NOT EXISTS pages_fts USING fts5(
  project_id, entry_id, page_index, title, body, tokenize='trigram');
"""


def open_db(db_path):
    p = pathlib.Path(db_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(p))
    con.executescript(SCHEMA)
    return con


def upsert_page(con, rec, normalized_text):
    s, d, pg, r = rec["source"], rec["document"], rec["page"], rec["result"]
    con.execute(
        "INSERT INTO documents VALUES (?,?,?,?,?,?,?,?,?,?) "
        "ON CONFLICT(repo,revision,project_id,entry_id) DO UPDATE SET "
        "title=excluded.title, manifest_url=excluded.manifest_url, "
        "source_institution=excluded.source_institution, "
        "page_count_catalog=excluded.page_count_catalog, "
        "catalog_generated_at=excluded.catalog_generated_at, "
        "catalog_fingerprint=excluded.catalog_fingerprint",
        (s["repo"], s["revision"], d["projectId"], d["entryId"], d.get("title"),
         d.get("manifestUrl"), d.get("sourceInstitution"),
         d.get("pageCountCatalog"),
         (s.get("catalog") or {}).get("generatedAt"),
         (s.get("catalog") or {}).get("fingerprintSha256")))
    stored_path = (r.get("stored") or {}).get("path")
    con.execute(
        "INSERT INTO pages VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
        "ON CONFLICT(repo,revision,project_id,entry_id,page_index) DO UPDATE SET "
        "file_name=excluded.file_name, status=excluded.status, "
        "raw_bytes=excluded.raw_bytes, raw_sha256=excluded.raw_sha256, "
        "normalized_chars=excluded.normalized_chars, "
        "normalized_bytes=excluded.normalized_bytes, "
        "normalized_sha256=excluded.normalized_sha256, "
        "normalization=excluded.normalization, had_bom=excluded.had_bom, "
        "stored_path=excluded.stored_path, error=excluded.error, "
        "fetched_at=excluded.fetched_at, transport=excluded.transport, "
        "canvas_mapping=excluded.canvas_mapping",
        (s["repo"], s["revision"], d["projectId"], d["entryId"], pg["index"],
         pg["fileName"], r["status"], r.get("rawBytes"), r.get("rawSha256"),
         r.get("chars"), r.get("normalizedBytes"), r.get("normalizedSha256"),
         r.get("normalization"), 1 if r.get("hadBom") else 0,
         stored_path, r.get("error"), r.get("fetchedAt"), r.get("transport"),
         pg.get("canvasMapping")))
    con.execute(
        "DELETE FROM pages_fts WHERE project_id=? AND entry_id=? "
        "AND page_index=?", (d["projectId"], d["entryId"], pg["index"]))
    if normalized_text is not None and r["status"] in ("ok", "empty"):
        con.execute("INSERT INTO pages_fts VALUES (?,?,?,?,?)",
                    (d["projectId"], d["entryId"], pg["index"],
                     d.get("title") or "", normalized_text))


def reconcile_index(con, ledger_path, store_dir):
    """台帳最新行のうち索引に無い/古いものを store から取り込む。
    台帳追記後・索引更新前に落ちた場合の自己修復。戻り値: 修復件数。"""
    repaired = 0
    for rec in latest_by_key(load_ledger(ledger_path)).values():
        s, d, pg, r = rec["source"], rec["document"], rec["page"], rec["result"]
        row = con.execute(
            "SELECT status, raw_sha256, stored_path FROM pages WHERE repo=? "
            "AND revision=? AND project_id=? AND entry_id=? AND page_index=?",
            (s["repo"], s["revision"], d["projectId"], d["entryId"],
             pg["index"])).fetchone()
        want_path = (r.get("stored") or {}).get("path")
        if row and row[0] == r["status"] and row[1] == r.get("rawSha256") \
                and row[2] == want_path:
            continue
        text = None
        if r["status"] in ("ok", "empty") and want_path:
            p = pathlib.Path(store_dir) / want_path
            if p.is_file():
                try:
                    text, _ = normalize(p.read_bytes())
                except UnicodeDecodeError:
                    text = None
        upsert_page(con, rec, text)
        repaired += 1
    con.commit()
    return repaired


def rebuild_index(ledger_path, store_dir, db_path):
    p = pathlib.Path(db_path)
    if p.exists():
        p.unlink()
    con = open_db(db_path)
    n = reconcile_index(con, ledger_path, store_dir)
    con.close()
    return {"rebuiltPages": n, "db": str(db_path)}


def search(db_path, query, limit=20):
    con = sqlite3.connect(str(db_path))
    con.row_factory = sqlite3.Row
    rows = con.execute(
        "SELECT project_id, entry_id, page_index, title, "
        "snippet(pages_fts, 4, '[', ']', '…', 40) AS snippet "
        "FROM pages_fts WHERE pages_fts MATCH ? ORDER BY rank LIMIT ?",
        (query, limit)).fetchall()
    con.close()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------- audit
def audit_pages(doc, transport):
    """欠番・余剰・空頁を分ける（ローカル列挙可能な場合のみ）。
    空頁判定は列挙できた実ファイルのみ読む。"""
    listed = transport.list_pages(doc)
    if listed is None:
        return None
    page_count = int(doc.get("pageCount") or 0)
    expected = {page_name(i): i + 1 for i in range(page_count)}
    numbers, extra, seen_numbers = {}, [], {}
    for name in listed:
        m = PAGE_FILE_RE.match(name)
        if not m:
            extra.append({"file": name, "reason": "non-numeric-name"})
            continue
        num = int(m.group(1))
        if num in seen_numbers:
            extra.append({"file": name,
                          "reason": "duplicate-number:%d" % num})
            continue
        seen_numbers[num] = name
        if name not in expected:
            reason = ("beyond-pageCount" if num > page_count
                      else "non-canonical-name")
            extra.append({"file": name, "reason": reason})
            continue
        numbers[num] = name
    missing_numbers = [n for n in range(1, page_count + 1) if n not in numbers]
    empty_pages = []
    if isinstance(transport, LocalTransport):
        for num, name in sorted(numbers.items()):
            raw = (transport.root / "v3" / doc["projectId"] / doc["id"]
                   / name).read_bytes()
            try:
                text, _ = normalize(raw)
                if not text.strip():
                    empty_pages.append(num)
            except UnicodeDecodeError:
                pass  # 復号失敗は取り込み側で decode-error として記録
    return {"projectId": doc["projectId"], "entryId": doc["id"],
            "catalogPageCount": page_count, "filesFound": len(listed),
            "missingNumbers": missing_numbers, "extraFiles": extra,
            "emptyPages": empty_pages}


# ---------------------------------------------------------------- import
def write_attribution(store_dir, revision, catalog_info):
    p = pathlib.Path(store_dir) / "ATTRIBUTION.md"
    if p.exists():
        return
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        "# 出典・ライセンス\n\n"
        "この store の本文は %s（みんなで翻刻データ v3、"
        "固定リビジョン %s）から取得したもので、%s で提供される。\n"
        "再配布・公開時は出典表示と継承（ShareAlike）が必要。\n"
        "翻刻は市民参加型で専門家チェックを経ていない。校訂済みではない。\n"
        "カタログ生成: %s / fingerprint: %s\n"
        % (REPO, revision, LICENSE,
           (catalog_info or {}).get("generatedAt"),
           (catalog_info or {}).get("fingerprintSha256")),
        encoding="utf-8")


def run(docs, transport, revision, ledger_path, store_dir, db_path,
        catalog_info=None, max_pages_per_doc=None, retry_failed=False,
        max_requests=20):
    validate_revision(revision)
    store_dir = pathlib.Path(store_dir)
    existing = latest_by_key(load_ledger(ledger_path))
    con = open_db(db_path)
    repaired = reconcile_index(con, ledger_path, store_dir)

    plan, skipped, refetch = [], 0, {"missing": 0, "corrupt": 0, "no-record": 0}
    for doc in docs:
        validate_id("projectId", doc["projectId"])
        validate_id("entryId", doc["id"])
        n = int(doc.get("pageCount") or 0)
        if max_pages_per_doc:
            n = min(n, max_pages_per_doc)
        for i in range(n):
            key = (REPO, revision, doc["projectId"], doc["id"], i)
            prev = existing.get(key)
            if prev and prev["result"]["status"] in ("ok", "empty"):
                state = check_stored(store_dir, prev)
                if state == "present":
                    skipped += 1
                    continue
                refetch[state] += 1       # 台帳okでも保存物欠損/破損→再取得
                plan.append((doc, i))
                continue
            if prev and not retry_failed:
                skipped += 1
                continue
            plan.append((doc, i))

    if isinstance(transport, HttpTransport) and len(plan) > max_requests:
        con.close()
        raise SystemExit(
            "計画 %d リクエストが上限 %d を超えるため開始しない。"
            "全件は --source-dir（固定リビジョンの配布データ）を使うこと。"
            % (len(plan), max_requests))

    summary = {"planned": len(plan), "skippedExisting": skipped,
               "refetch": refetch, "indexRepaired": repaired,
               "ok": 0, "empty": 0, "missing": 0, "decode-error": 0,
               "error": 0, "chars": 0, "rawBytes": 0, "failures": [],
               "pageAudit": [a for a in (audit_pages(d, transport)
                                         for d in docs) if a is not None],
               "sourceVerification": transport.verification}
    write_attribution(store_dir, revision, catalog_info)

    out = pathlib.Path(ledger_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("a", encoding="utf-8") as fh:
        for doc, i in plan:
            rel = rel_path(doc, i)
            raw, err = transport.fetch(rel)
            normalized_text = None
            if err:
                status = "missing" if err.startswith(("missing", "http-404")) \
                    else "error"
                result = {"status": status, "chars": 0, "rawBytes": 0,
                          "rawSha256": None, "normalizedBytes": None,
                          "normalizedSha256": None,
                          "normalization": NORMALIZATION, "hadBom": None,
                          "stored": None, "error": err}
            else:
                raw_sha = sha256_hex(raw)
                try:
                    normalized_text, had_bom = normalize(raw)
                except UnicodeDecodeError as e:
                    # 原バイトは証拠として隔離保存、okにはしない
                    q_rel = "_quarantine/%s" % store_rel(
                        revision, doc["projectId"], doc["id"], i)
                    atomic_write(store_dir / q_rel, raw)
                    status = "decode-error"
                    result = {"status": status, "chars": 0,
                              "rawBytes": len(raw), "rawSha256": raw_sha,
                              "normalizedBytes": None,
                              "normalizedSha256": None,
                              "normalization": NORMALIZATION, "hadBom": None,
                              "stored": {"path": q_rel, "quarantine": True},
                              "error": "utf8-decode-error: %s" % e}
                    normalized_text = None
                else:
                    s_rel = store_rel(revision, doc["projectId"],
                                      doc["id"], i)
                    atomic_write(store_dir / s_rel, raw)
                    # 保存成功と台帳okの一体化: 読み戻して照合してから記録
                    if sha256_hex((store_dir / s_rel).read_bytes()) != raw_sha:
                        raise SystemExit(
                            "保存後照合に失敗（台帳には書かない）: %s" % s_rel)
                    norm_bytes = normalized_text.encode("utf-8")
                    status = "ok" if normalized_text.strip() else "empty"
                    result = {"status": status,
                              "chars": len(normalized_text),
                              "rawBytes": len(raw), "rawSha256": raw_sha,
                              "normalizedBytes": len(norm_bytes),
                              "normalizedSha256": sha256_hex(norm_bytes),
                              "normalization": NORMALIZATION,
                              "hadBom": had_bom,
                              "stored": {"path": s_rel, "quarantine": False},
                              "error": None}
            result.update({"fetchedAt": now_jst(),
                           "transport": transport.name})
            rec = {
                "ledgerVersion": LEDGER_VERSION,
                "source": {"repo": REPO, "revision": revision,
                           "license": LICENSE, "path": rel,
                           "verification": transport.verification,
                           "catalog": catalog_info},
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
                         "canvasMapping": "unverified-page-order-assumed",
                         "pageRole": "unknown"},
                "result": result,
                "review": {"transcriptionStatus": "crowdsourced",
                           "expertReviewed": None,
                           "note": "出典README: 専門家チェックを経ていない"},
            }
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fh.flush()
            os.fsync(fh.fileno())          # 台帳確定後に索引を更新する
            upsert_page(con, rec, normalized_text)
            con.commit()
            summary[status] += 1
            summary["chars"] += result["chars"]
            summary["rawBytes"] += result["rawBytes"]
            if status not in ("ok", "empty"):
                summary["failures"].append(
                    {"projectId": doc["projectId"], "entryId": doc["id"],
                     "page": i + 1, "status": status,
                     "error": result["error"]})
    con.execute(
        "INSERT INTO runs(started_at, repo, revision, license, transport,"
        " source_verification, catalog_generated_at, catalog_fingerprint,"
        " summary) VALUES (?,?,?,?,?,?,?,?,?)",
        (now_jst(), REPO, revision, LICENSE, transport.name,
         json.dumps(transport.verification, ensure_ascii=False),
         (catalog_info or {}).get("generatedAt"),
         (catalog_info or {}).get("fingerprintSha256"),
         json.dumps({k: summary[k] for k in
                     ("planned", "skippedExisting", "ok", "empty", "missing",
                      "decode-error", "error", "chars")},
                    ensure_ascii=False)))
    con.commit()
    con.close()
    return summary


def verify(ledger_path, store_dir, db_path):
    """台帳最新行 × store実物 × SQLite索引 の三者照合。"""
    latest = latest_by_key(load_ledger(ledger_path))
    problems, counts = [], {}
    con = sqlite3.connect(str(db_path)) if pathlib.Path(db_path).exists() \
        else None
    for key, rec in sorted(latest.items()):
        status = rec["result"]["status"]
        counts[status] = counts.get(status, 0) + 1
        label = "%s/%s p%d" % (key[2], key[3], key[4] + 1)
        if status in ("ok", "empty"):
            state = check_stored(store_dir, rec)
            if state != "present":
                problems.append("%s: 台帳%sだが保存物%s" % (label, status, state))
            else:
                raw = (pathlib.Path(store_dir)
                       / rec["result"]["stored"]["path"]).read_bytes()
                try:
                    text, _ = normalize(raw)
                except UnicodeDecodeError:
                    problems.append("%s: 保存物が厳密UTF-8で読めない" % label)
                else:
                    if sha256_hex(text.encode("utf-8")) != \
                            rec["result"]["normalizedSha256"]:
                        problems.append("%s: 正規化SHA不一致" % label)
        if con is not None:
            row = con.execute(
                "SELECT status, raw_sha256 FROM pages WHERE repo=? AND "
                "revision=? AND project_id=? AND entry_id=? AND page_index=?",
                key).fetchone()
            if not row:
                problems.append("%s: SQLite索引に無い" % label)
            elif row[0] != status or row[1] != rec["result"].get("rawSha256"):
                problems.append("%s: SQLite索引が台帳と不一致" % label)
    if con is not None:
        con.close()
    return {"ledgerLatestPages": len(latest), "byStatus": counts,
            "problems": problems, "ok": not problems}


def stats(ledger_path, store_dir, db_path):
    latest = latest_by_key(load_ledger(ledger_path))
    by_status, docs = {}, set()
    stored_ok = 0
    for rec in latest.values():
        by_status[rec["result"]["status"]] = \
            by_status.get(rec["result"]["status"], 0) + 1
        docs.add((rec["document"]["projectId"], rec["document"]["entryId"]))
        if rec["result"]["status"] in ("ok", "empty") and \
                check_stored(store_dir, rec) == "present":
            stored_ok += 1
    out = {"documentsTouched": len(docs), "pagesLatest": len(latest),
           "byStatus": by_status, "storedPresentOkEmpty": stored_ok,
           "charsOkEmpty": sum(r["result"]["chars"] for r in latest.values()
                               if r["result"]["status"] in ("ok", "empty"))}
    if pathlib.Path(db_path).exists():
        con = sqlite3.connect(str(db_path))
        out["sqlitePages"] = con.execute(
            "SELECT COUNT(*) FROM pages").fetchone()[0]
        out["sqliteFtsPages"] = con.execute(
            "SELECT COUNT(*) FROM pages_fts").fetchone()[0]
        out["sqliteRuns"] = con.execute(
            "SELECT COUNT(*) FROM runs").fetchone()[0]
        con.close()
    return out


# ---------------------------------------------------------------- CLI
def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd")

    imp = sub.add_parser("import")
    imp.add_argument("--catalog-dir", required=True)
    imp.add_argument("--revision", required=True,
                     help="40桁完全コミットSHA（短縮・浮動参照は拒否）")
    imp.add_argument("--source-dir")
    imp.add_argument("--http", action="store_true")
    imp.add_argument("--allow-unverified-source", action="store_true")
    imp.add_argument("--entries",
                     help="projectId/entryId のカンマ区切り。省略時は--limit件")
    imp.add_argument("--limit", type=int, default=5)
    imp.add_argument("--max-pages-per-doc", type=int)
    imp.add_argument("--max-requests", type=int, default=20)
    imp.add_argument("--sleep", type=float, default=1.0)
    imp.add_argument("--ledger", required=True)
    imp.add_argument("--store", required=True, help="本文storeルート")
    imp.add_argument("--db", required=True, help="SQLite索引パス")
    imp.add_argument("--retry-failed", action="store_true")

    for name in ("verify", "stats", "rebuild-index"):
        p = sub.add_parser(name)
        p.add_argument("--ledger", required=True)
        p.add_argument("--store", required=True)
        p.add_argument("--db", required=True)

    srch = sub.add_parser("search")
    srch.add_argument("--db", required=True)
    srch.add_argument("--query", required=True,
                      help="FTS5 trigram（3文字以上推奨）")
    srch.add_argument("--limit", type=int, default=20)

    args = ap.parse_args(argv)
    if args.cmd in (None, "import") and not hasattr(args, "catalog_dir"):
        ap.print_help()
        return 2
    if args.cmd == "import":
        validate_revision(args.revision)
        if bool(args.source_dir) == bool(args.http):
            raise SystemExit("--source-dir か --http のどちらか一方を指定")
        transport = LocalTransport(args.source_dir, args.revision,
                                   args.allow_unverified_source) \
            if args.source_dir else HttpTransport(args.revision,
                                                  sleep=args.sleep)
        docs, catalog_info = load_catalog(args.catalog_dir)
        docs = select_docs(docs,
                           parse_entries(args.entries) if args.entries
                           else None,
                           None if args.entries else args.limit)
        summary = run(docs, transport, args.revision, args.ledger,
                      args.store, args.db, catalog_info,
                      args.max_pages_per_doc, args.retry_failed,
                      args.max_requests)
        summary["documents"] = len(docs)
        summary["revision"] = args.revision
        summary["license"] = LICENSE
        summary["catalog"] = catalog_info
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "verify":
        out = verify(args.ledger, args.store, args.db)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0 if out["ok"] else 1
    if args.cmd == "stats":
        print(json.dumps(stats(args.ledger, args.store, args.db),
                         ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "rebuild-index":
        print(json.dumps(rebuild_index(args.ledger, args.store, args.db),
                         ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "search":
        print(json.dumps(search(args.db, args.query, args.limit),
                         ensure_ascii=False, indent=2))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
