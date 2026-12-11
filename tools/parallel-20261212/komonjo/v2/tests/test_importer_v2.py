#!/usr/bin/env python3
"""オフラインテスト v2（ネットワーク不要）。
python3 -m unittest discover tests
台帳と本文保存の冪等性を同時試験する（チャッピー検収 dd3a660 対応）。
"""
import hashlib
import json
import pathlib
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import import_honkoku as ih  # noqa: E402

ORIG_CATALOG = (pathlib.Path.home() / "workspace/kowloon-collab/site-fix/orig"
                / "public/komonjo/catalog")
FIXTURE = (pathlib.Path.home()
           / "workspace/komonjo-fix/prototype/fixtures/honkoku-sample")
REVISION = "61d67b505e316230319512a9281cb2e36625a129"
SAMPLE_ENTRIES = [("21dzk", "006BC09DAAB50D4C91ED5D7339C7DF2A"),
                  ("chinjuh", "a9bad7ba2aee0881ddea5fc7e1d70f0a"),
                  ("code4libjp", "3C1CCE60D696D93E3AC748AD95A1E045"),
                  ("21dzk", "1371FE0BD6E55E0EBCC13ABB600D2D77"),
                  ("21dzk", "9B85F7CE766218FB577C43AB80F25627")]


def make_catalog(tmp, docs):
    cdir = pathlib.Path(tmp) / "catalog"
    cdir.mkdir(parents=True, exist_ok=True)
    (cdir / "index.json").write_text(json.dumps({
        "version": 1, "generatedAt": "2026-01-01T00:00:00+09:00",
        "source": "yuta1984/honkoku-data v3", "sourceBranch": "master",
        "documentCount": len(docs), "parts": ["remote-01.json"]}),
        encoding="utf-8")
    (cdir / "remote-01.json").write_text(
        json.dumps({"documents": docs}, ensure_ascii=False), encoding="utf-8")
    return cdir


def doc(project, entry, pages, title="題"):
    return {"id": entry, "projectId": project, "title": title,
            "manifestUrl": "https://example.invalid/manifest.json",
            "sourceInstitution": "原所蔵機関", "pageCount": pages}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = pathlib.Path(self.tmp.name)
        self.ledger = str(t / "ledger.jsonl")
        self.store = str(t / "store")
        self.db = str(t / "index.sqlite3")

    def tearDown(self):
        self.tmp.cleanup()

    def ledger_lines(self):
        p = pathlib.Path(self.ledger)
        return p.read_text(encoding="utf-8").splitlines() if p.exists() else []


@unittest.skipUnless(ORIG_CATALOG.exists() and FIXTURE.exists(),
                     "実データが無い環境ではスキップ")
class TestSampleReal(Base):
    def setUp(self):
        super().setUp()
        docs, self.catalog_info = ih.load_catalog(ORIG_CATALOG)
        self.docs = ih.select_docs(docs, SAMPLE_ENTRIES)
        self.transport = ih.LocalTransport(FIXTURE, REVISION)

    def run_sample(self):
        return ih.run(self.docs, self.transport, REVISION, self.ledger,
                      self.store, self.db, self.catalog_info,
                      max_pages_per_doc=3)

    def test_body_stored_ledger_ok_search_verify(self):
        s = self.run_sample()
        self.assertEqual((s["ok"], s["missing"]), (7, 2))
        self.assertEqual(s["sourceVerification"]["mode"], "manifest-files")
        # 本文がページ単位で保存され、原バイトが出典と一致する
        for rec in ih.load_ledger(self.ledger):
            if rec["result"]["status"] != "ok":
                continue
            stored = pathlib.Path(self.store) / rec["result"]["stored"]["path"]
            self.assertTrue(stored.is_file(), stored)
            raw = stored.read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(),
                             rec["result"]["rawSha256"])
            src = FIXTURE / rec["source"]["path"]
            self.assertEqual(raw, src.read_bytes())
            self.assertEqual(rec["source"]["catalog"]["generatedAt"],
                             "2026-09-30T15:51:00+09:00")
            self.assertEqual(len(rec["source"]["catalog"]
                                 ["fingerprintSha256"]), 64)
            self.assertEqual(rec["page"]["canvasMapping"],
                             "unverified-page-order-assumed")
            self.assertIsNone(rec["page"]["canvasId"])
        self.assertTrue((pathlib.Path(self.store)
                         / "ATTRIBUTION.md").exists())
        # SQLite FTS5 検索（正規化本文）
        hits = ih.search(self.db, "中道事")
        self.assertTrue(any(h["entry_id"].startswith("006BC09D")
                            for h in hits), hits)
        # 三者照合
        v = ih.verify(self.ledger, self.store, self.db)
        self.assertTrue(v["ok"], v)
        self.assertEqual(v["byStatus"], {"ok": 7, "missing": 2})

    def test_idempotency_ledger_and_store(self):
        self.run_sample()
        lines1 = self.ledger_lines()
        con = sqlite3.connect(self.db)
        rows1 = con.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
        con.close()
        s2 = self.run_sample()
        self.assertEqual(s2["planned"], 0)
        self.assertEqual(s2["skippedExisting"], 9)
        self.assertEqual(self.ledger_lines(), lines1)  # 台帳に重複なし
        con = sqlite3.connect(self.db)
        self.assertEqual(con.execute(
            "SELECT COUNT(*) FROM pages").fetchone()[0], rows1)
        con.close()

    def test_missing_and_corrupt_stored_refetched(self):
        self.run_sample()
        target = (pathlib.Path(self.store) / REVISION / "21dzk"
                  / "1371FE0BD6E55E0EBCC13ABB600D2D77" / "002.txt")
        original = target.read_bytes()
        target.unlink()                       # 台帳okだが保存物欠損
        s = self.run_sample()
        self.assertEqual(s["refetch"]["missing"], 1)
        self.assertEqual(s["ok"], 1)
        self.assertEqual(target.read_bytes(), original)
        target.write_bytes(b"corrupted")      # 保存物破損
        s = self.run_sample()
        self.assertEqual(s["refetch"]["corrupt"], 1)
        self.assertEqual(target.read_bytes(), original)
        self.assertTrue(ih.verify(self.ledger, self.store, self.db)["ok"])

    def test_audit_missing_numbers(self):
        s = self.run_sample()
        audit = {a["entryId"]: a for a in s["pageAudit"]}
        big = audit["9B85F7CE766218FB577C43AB80F25627"]
        self.assertEqual(big["catalogPageCount"], 125)
        self.assertEqual(big["filesFound"], 1)
        self.assertEqual(big["missingNumbers"], list(range(2, 126)))
        self.assertEqual(big["extraFiles"], [])
        self.assertEqual(big["emptyPages"], [])


class TestSynthetic(Base):
    def make_source(self, files):
        """files: {rel: bytes} の source-dir（未検証明示で使う）。"""
        src = pathlib.Path(self.tmp.name) / "src"
        for rel, data in files.items():
            p = src / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        return src

    def transport(self, src):
        return ih.LocalTransport(src, REVISION, allow_unverified=True)

    def test_strict_utf8_decode_error_and_retry(self):
        src = self.make_source({"v3/p1/E1/001.txt": b"\xff\xfe invalid"})
        docs = [doc("p1", "E1", 1)]
        s = ih.run(docs, self.transport(src), REVISION, self.ledger,
                   self.store, self.db)
        self.assertEqual(s["decode-error"], 1)
        self.assertEqual(s["ok"], 0)
        rec = ih.load_ledger(self.ledger)[0]
        self.assertIn("utf8-decode-error", rec["result"]["error"])
        self.assertIsNotNone(rec["result"]["rawSha256"])
        self.assertTrue(rec["result"]["stored"]["quarantine"])
        self.assertTrue((pathlib.Path(self.store)
                         / rec["result"]["stored"]["path"]).is_file())
        # 出典側が直ったら --retry-failed 相当で ok になる
        (src / "v3/p1/E1/001.txt").write_bytes("直った本文です".encode())
        s2 = ih.run(docs, self.transport(src), REVISION, self.ledger,
                    self.store, self.db, retry_failed=True)
        self.assertEqual(s2["ok"], 1)
        self.assertTrue(ih.verify(self.ledger, self.store, self.db)["ok"])

    def test_raw_vs_normalized_sha_and_empty(self):
        raw = b"\xef\xbb\xbf" + "か\u3099\r\n次の行\r".encode("utf-8")
        src = self.make_source({"v3/p1/E1/001.txt": raw,
                                "v3/p1/E1/002.txt": b"  \n\t\n"})
        docs = [doc("p1", "E1", 2)]
        s = ih.run(docs, self.transport(src), REVISION, self.ledger,
                   self.store, self.db)
        self.assertEqual((s["ok"], s["empty"]), (1, 1))
        recs = ih.load_ledger(self.ledger)
        r0 = recs[0]["result"]
        self.assertEqual(r0["rawSha256"], hashlib.sha256(raw).hexdigest())
        self.assertNotEqual(r0["rawSha256"], r0["normalizedSha256"])
        self.assertTrue(r0["hadBom"])
        stored = pathlib.Path(self.store) / r0["stored"]["path"]
        self.assertEqual(stored.read_bytes(), raw)  # 原バイト保存
        text, _ = ih.normalize(raw)
        self.assertEqual(text, "が\n次の行\n")       # BOM/CRLF/NFC
        self.assertEqual(r0["chars"], len(text))
        # empty も保存され、再実行でスキップ、削除で再取得
        s2 = ih.run(docs, self.transport(src), REVISION, self.ledger,
                    self.store, self.db)
        self.assertEqual(s2["planned"], 0)
        (pathlib.Path(self.store)
         / recs[1]["result"]["stored"]["path"]).unlink()
        s3 = ih.run(docs, self.transport(src), REVISION, self.ledger,
                    self.store, self.db)
        self.assertEqual(s3["refetch"]["missing"], 1)
        self.assertEqual(s3["empty"], 1)

    def test_audit_classification(self):
        src = self.make_source({
            "v3/p1/E1/001.txt": "本文".encode(),
            "v3/p1/E1/003.txt": b"\n",
            "v3/p1/E1/005.txt": "余剰".encode(),
            "v3/p1/E1/1.txt": "番号重複".encode(),
            "v3/p1/E1/notes.txt": b"x"})
        audit = ih.audit_pages(doc("p1", "E1", 4), self.transport(src))
        self.assertEqual(audit["missingNumbers"], [2, 4])
        self.assertEqual(audit["emptyPages"], [3])
        reasons = {e["file"]: e["reason"] for e in audit["extraFiles"]}
        self.assertEqual(reasons["005.txt"], "beyond-pageCount")
        self.assertEqual(reasons["1.txt"], "duplicate-number:1")
        self.assertEqual(reasons["notes.txt"], "non-numeric-name")

    def test_revision_and_source_verification(self):
        for bad in ("61d67b5", "master", "main", "", REVISION.upper()):
            with self.assertRaises(SystemExit, msg=bad):
                ih.validate_revision(bad)
        src = self.make_source({"v3/p1/E1/001.txt": "本文".encode()})
        with self.assertRaises(SystemExit):   # 検証手段なし→拒否
            ih.LocalTransport(src, REVISION)
        # マニフェスト revision 不一致→拒否
        (src / "SOURCE-MANIFEST.json").write_text(json.dumps(
            {"repo": ih.REPO, "revision": "0" * 40, "files": []}))
        with self.assertRaises(SystemExit):
            ih.LocalTransport(src, REVISION)
        # マニフェスト一致だがファイルハッシュ不一致→取得エラー
        (src / "SOURCE-MANIFEST.json").write_text(json.dumps(
            {"repo": ih.REPO, "revision": REVISION, "files": [
                {"path": "v3/p1/E1/001.txt", "sha256": "0" * 64}]}))
        tr = ih.LocalTransport(src, REVISION)
        s = ih.run([doc("p1", "E1", 1)], tr, REVISION, self.ledger,
                   self.store, self.db)
        self.assertEqual(s["error"], 1)
        self.assertIn("manifest-hash-mismatch", s["failures"][0]["error"])

    @unittest.skipUnless(subprocess.run(["git", "--version"],
                                        capture_output=True).returncode == 0,
                         "git が無い")
    def test_git_source_verification(self):
        src = self.make_source({"v3/p1/E1/001.txt": "本文".encode()})
        env = ["git", "-C", str(src), "-c", "user.email=t@example.invalid",
               "-c", "user.name=t"]
        subprocess.run(["git", "-C", str(src), "init", "-q"], check=True)
        subprocess.run(env + ["add", "."], check=True)
        subprocess.run(env + ["commit", "-qm", "x"], check=True)
        head = subprocess.run(["git", "-C", str(src), "rev-parse", "HEAD"],
                              capture_output=True, text=True).stdout.strip()
        tr = ih.LocalTransport(src, head)     # HEAD完全一致で通る
        self.assertEqual(tr.verification["mode"], "git-head")
        with self.assertRaises(SystemExit):   # 別SHAは拒否
            ih.LocalTransport(src, REVISION)
        (src / "v3/p1/E1/001.txt").write_bytes("改変".encode())
        with self.assertRaises(SystemExit):   # v3配下dirtyは拒否
            ih.LocalTransport(src, head)

    def test_pair_selection(self):
        docs = [doc("p1", "SAME", 1), doc("p2", "SAME", 1)]
        cdir = make_catalog(self.tmp.name, docs)
        loaded, _ = ih.load_catalog(cdir)
        picked = ih.select_docs(loaded, [("p2", "SAME")])
        self.assertEqual([d["projectId"] for d in picked], ["p2"])
        with self.assertRaises(SystemExit):
            ih.parse_entries("SAME")          # entryId単独は不可
        with self.assertRaises(SystemExit):
            ih.select_docs(loaded, [("p9", "SAME")])
        self.assertEqual(ih.parse_entries("p1/SAME,p2/SAME"),
                         [("p1", "SAME"), ("p2", "SAME")])

    def test_index_repair_and_rebuild(self):
        src = self.make_source({"v3/p1/E1/001.txt": "検索できる本文".encode()})
        docs = [doc("p1", "E1", 1)]
        ih.run(docs, self.transport(src), REVISION, self.ledger,
               self.store, self.db)
        # 索引だけ壊す（台帳追記後・索引更新前に落ちた状態の模擬）
        con = sqlite3.connect(self.db)
        con.execute("DELETE FROM pages")
        con.execute("DELETE FROM pages_fts")
        con.commit()
        con.close()
        self.assertEqual(ih.search(self.db, "検索できる"), [])
        s = ih.run(docs, self.transport(src), REVISION, self.ledger,
                   self.store, self.db)
        self.assertEqual(s["planned"], 0)     # 再取得はしない
        self.assertGreaterEqual(s["indexRepaired"], 1)
        self.assertEqual(len(ih.search(self.db, "検索できる")), 1)
        # 索引全消し→台帳+storeから再構築
        out = ih.rebuild_index(self.ledger, self.store, self.db)
        self.assertEqual(out["rebuiltPages"], 1)
        self.assertTrue(ih.verify(self.ledger, self.store, self.db)["ok"])
        st = ih.stats(self.ledger, self.store, self.db)
        self.assertEqual(st["storedPresentOkEmpty"], 1)
        self.assertEqual(st["sqliteFtsPages"], 1)

    def test_http_guard(self):
        http = ih.HttpTransport(REVISION, sleep=0)
        self.assertIn(REVISION, http.url("v3/p1/E1/001.txt"))
        with self.assertRaises(SystemExit):
            ih.run([doc("p1", "E1", 30)], http, REVISION, self.ledger,
                   self.store, self.db, max_requests=20)
        self.assertEqual(http.requests, 0)


if __name__ == "__main__":
    unittest.main()
