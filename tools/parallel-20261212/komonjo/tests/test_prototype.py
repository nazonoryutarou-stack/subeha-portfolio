#!/usr/bin/env python3
"""オフラインテスト（ネットワーク不要）。python3 -m unittest discover tests"""
import copy
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_public  # noqa: E402
import check_public  # noqa: E402
import import_honkoku  # noqa: E402

ORIG_CATALOG = (pathlib.Path.home() / "workspace/kowloon-collab/site-fix/orig"
                / "public/komonjo/catalog")
PRIVATE = ROOT / "work/documents.private.json"
CURRENT_PUBLIC = (pathlib.Path.home()
                  / "workspace/komonjo-fix/push-stage/public/komonjo/data.json")
SAMPLE_IDS = ["006BC09DAAB50D4C91ED5D7339C7DF2A",
              "a9bad7ba2aee0881ddea5fc7e1d70f0a",
              "3C1CCE60D696D93E3AC748AD95A1E045",
              "1371FE0BD6E55E0EBCC13ABB600D2D77",
              "9B85F7CE766218FB577C43AB80F25627"]
REVISION = "61d67b505e316230319512a9281cb2e36625a129"


def load(p):
    return json.loads(pathlib.Path(p).read_text(encoding="utf-8"))


@unittest.skipUnless(ORIG_CATALOG.exists() and PRIVATE.exists(),
                     "実データが無い環境ではスキップ")
class TestSeparation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.private = load(PRIVATE)
        cls.public, cls.search, cls.counts = build_public.build(
            cls.private, ORIG_CATALOG)

    def test_counts(self):
        c = self.counts
        self.assertEqual(c["catalog"]["records"], 3657)
        self.assertEqual(c["catalog"]["totalPages"], 75519)
        self.assertEqual(c["local"]["records"], 7)
        self.assertEqual(c["local"]["publicReadable"], 2)
        self.assertEqual(c["local"]["unpublished"], 5)
        self.assertEqual(c["local"]["withheldFromPublicJson"], 5)
        self.assertEqual(c["local"]["verifiedReviewed"], 0)
        self.assertEqual(c["publicTotal"], 3659)
        self.assertIsNone(c["catalog"]["textFetchVerified"])

    def test_no_leak(self):
        problems = check_public.check(self.private, self.public, self.search,
                                      catalog_records=3657)
        self.assertEqual(problems, [])

    def test_checker_fails_on_current_public(self):
        """陰性対照: 分離前の現行data.jsonでは必ずFAILする。"""
        problems = check_public.check(self.private, load(CURRENT_PUBLIC),
                                      load(ROOT / "work/search-index.current.json"),
                                      catalog_records=3657)
        self.assertTrue(any("漏れている" in p for p in problems), problems)
        self.assertTrue(any("残っている" in p for p in problems), problems)

    def test_stub_shape_ui_contract(self):
        docs = self.public["documents"]
        self.assertEqual(len(docs), 7)  # UIの収集済・未公開件数が壊れない
        stubs = [d for d in docs if d["publicReadable"] is not True]
        self.assertEqual(len(stubs), 5)
        for s in stubs:
            self.assertEqual(s["transcription"], "")
            self.assertTrue(s["transcriptionWithheld"])
            self.assertGreater(s["transcriptionCharCount"], 0)
        self.assertEqual(
            sorted(d["id"] for d in stubs if d["ocrAnomaly"]),
            ["irie-1862", "sho-zan-1854"])

    def test_future_body_field_does_not_leak(self):
        """許可リスト方式: 未知の本文系フィールドを足しても出ない。"""
        priv = copy.deepcopy(self.private)
        for d in priv["documents"]:
            if not d["publicReadable"]:
                d["secretDraftField"] = "秘密の草稿本文" * 10
        public, _, _ = build_public.build(priv, ORIG_CATALOG)
        self.assertNotIn("秘密の草稿本文",
                         json.dumps(public, ensure_ascii=False))

    def test_drop_unpublished(self):
        public, _, _ = build_public.build(self.private, ORIG_CATALOG,
                                          drop_unpublished=True)
        self.assertEqual(len(public["documents"]), 2)


@unittest.skipUnless(ORIG_CATALOG.exists(), "カタログが無い環境ではスキップ")
class TestImporter(unittest.TestCase):
    def setUp(self):
        self.docs = import_honkoku.load_catalog_docs(ORIG_CATALOG, SAMPLE_IDS)
        self.transport = import_honkoku.LocalTransport(
            ROOT / "fixtures/honkoku-sample")
        self.tmp = tempfile.TemporaryDirectory()
        self.ledger = str(pathlib.Path(self.tmp.name) / "ledger.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def test_sample_import_and_idempotency(self):
        s1 = import_honkoku.run(self.docs, self.transport, REVISION,
                                self.ledger, max_pages_per_doc=3)
        # 1頁×3 + 3頁×1 + 125頁資料は上限3頁で3頁試行（うち2頁は
        # フィクスチャに無いので missing として理由付きで残る）
        self.assertEqual(s1["ok"], 7)
        self.assertEqual(s1["missing"], 2)
        self.assertEqual(s1["chars"], 2193 + 1696 + 283 + 2646 + 2421 + 1541 + 1288)
        lines1 = pathlib.Path(self.ledger).read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines1), 9)
        rec = json.loads(lines1[0])
        self.assertEqual(rec["source"]["revision"], REVISION)
        self.assertEqual(rec["source"]["license"], "CC BY-SA 4.0")
        self.assertEqual(rec["page"]["canvasMapping"],
                         "unverified-page-order-assumed")
        self.assertIsNone(rec["review"]["expertReviewed"])
        # 再実行: 重複を作らない
        s2 = import_honkoku.run(self.docs, self.transport, REVISION,
                                self.ledger, max_pages_per_doc=3)
        self.assertEqual(s2["planned"], 0)
        self.assertEqual(s2["skippedExisting"], 9)
        lines2 = pathlib.Path(self.ledger).read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines1, lines2)

    def test_page_count_mismatch_detected(self):
        # 125頁資料はフィクスチャに1頁しか無い → 不一致として検出
        s = import_honkoku.run(self.docs, self.transport, REVISION,
                               self.ledger, max_pages_per_doc=1)
        mismatch = {m["entryId"]: m for m in s["pageCountMismatch"]}
        self.assertIn("9B85F7CE766218FB577C43AB80F25627", mismatch)
        self.assertEqual(
            mismatch["9B85F7CE766218FB577C43AB80F25627"]["catalogPageCount"], 125)

    def test_http_guard(self):
        http = import_honkoku.HttpTransport(REVISION, sleep=0)
        self.assertIn(REVISION, http.url("v3/21dzk/X/001.txt"))
        with self.assertRaises(SystemExit):
            import_honkoku.run(self.docs, http, REVISION, self.ledger,
                               max_requests=2)  # 計画が上限超え → 開始しない
        self.assertEqual(http.requests, 0)


if __name__ == "__main__":
    unittest.main()
