#!/usr/bin/env python3
"""検索テスト（2026-12-12追加）。合成データのみ・オフライン。

FTS5 trigram は3文字未満を索引できないため、2文字語「地震」が
実在しても0件になる欠陥を sample2 実データで再現し、短語LIKE
フォールバック＋リテラル句＋空白ANDを実装した。その回帰テスト。
"""
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import import_honkoku as ih  # noqa: E402

REVISION = "61d67b505e316230319512a9281cb2e36625a129"


def doc(project, entry, pages, title="題"):
    return {"id": entry, "projectId": project, "title": title,
            "manifestUrl": "https://example.invalid/manifest.json",
            "sourceInstitution": "原所蔵機関", "pageCount": pages}


class TestSearch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = pathlib.Path(self.tmp.name)
        src = t / "src"
        files = {
            "v3/p1/E1/001.txt": "信濃国大地震山川崩激之図、年貢の記録".encode(),
            "v3/p1/E2/001.txt": "地震のみの頁。100%確か_a".encode(),
            "v3/p2/E3/001.txt": "関係ない本文です".encode(),
        }
        for rel, data in files.items():
            p = src / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        docs = [doc("p1", "E1", 1, title="（伊達家系図）"),
                doc("p1", "E2", 1), doc("p2", "E3", 1)]
        ih.run(docs, ih.LocalTransport(src, REVISION,
                                       allow_unverified=True),
               REVISION, str(t / "ledger.jsonl"), str(t / "store"),
               str(t / "index.sqlite3"))
        self.db = str(t / "index.sqlite3")

    def tearDown(self):
        self.tmp.cleanup()

    def ids(self, q):
        return sorted((h["project_id"], h["entry_id"])
                      for h in ih.search(self.db, q))

    def test_two_char_term_found(self):
        # trigram下限の回帰: 2文字語が本文にあればヒットする
        self.assertEqual(self.ids("地震"), [("p1", "E1"), ("p1", "E2")])
        self.assertEqual(self.ids("年貢"), [("p1", "E1")])

    def test_long_phrase_and_title(self):
        self.assertEqual(self.ids("大地震"), [("p1", "E1")])
        hits = ih.search(self.db, "（伊達")   # 題名のみ一致
        self.assertEqual([(h["project_id"], h["entry_id"]) for h in hits],
                         [("p1", "E1")])
        self.assertIn("[（伊達]", hits[0]["snippet"])

    def test_space_and_mixed_lengths(self):
        self.assertEqual(self.ids("大地震 年貢"), [("p1", "E1")])
        self.assertEqual(self.ids("地震 年貢"), [("p1", "E1")])
        self.assertEqual(self.ids("地震 関係ない"), [])

    def test_query_syntax_not_interpreted(self):
        self.assertEqual(self.ids('地震" OR "関係ない'), [])
        self.assertEqual(self.ids("地震 OR 関係ない"), [])
        # LIKEワイルドカード無効: リテラル一致する頁だけ（全件にはならない）
        self.assertEqual(self.ids("%"), [("p1", "E2")])
        self.assertEqual(self.ids("_"), [("p1", "E2")])
        self.assertEqual(self.ids(""), [])
        self.assertEqual(self.ids("存在しない語句"), [])


if __name__ == "__main__":
    unittest.main()
