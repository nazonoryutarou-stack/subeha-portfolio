import copy
import json
import pathlib
import unittest

from validate_bench_cases import validate

DATA = json.loads(
    (pathlib.Path(__file__).with_name("bench_cases.json")).read_text(encoding="utf-8"))


def case(data, cid):
    return next(c for c in data["cases"] if c["id"] == cid)


class TestBenchCases(unittest.TestCase):
    def test_current_file_is_valid(self):
        self.assertEqual(validate(DATA), [])

    def test_ko_never_verified_or_broadcast(self):
        for c in DATA["cases"]:
            self.assertIs(c["ko_verified"], False, c["id"])
            self.assertIs(c["broadcast_quote"], False, c["id"])

    def test_dd3a660_corrections(self):
        self.assertIn("アニメ作品", case(DATA, "C1")["ja_reference"])
        self.assertIn("会議場は大勢の人でいっぱい", case(DATA, "C2")["ja_reference"])
        self.assertIn("こんにちは", case(DATA, "C3")["ja_reference"])
        self.assertIn("こんばんは", case(DATA, "C3")["ja_acceptable_variants"][0])
        self.assertIn("まだ完成していません", case(DATA, "F1")["ja_reference"])
        self.assertEqual(case(DATA, "F2")["ko_candidate"], "비가 내리지 않겠습니다.")
        self.assertEqual(case(DATA, "G1")["ja_reference"], "次の演目は歌と踊りです。")

    def test_g_condition_separated_from_reference(self):
        for cid in ("G1", "G2", "G3"):
            c = case(DATA, cid)
            self.assertTrue(c["audio_condition"])
            self.assertNotEqual(c["ja_reference"], c["audio_condition"])
        for cid in ("G4", "G5", "G6"):
            c = case(DATA, cid)
            self.assertTrue(c["audio_condition"])
            self.assertIsNone(c["ja_reference"])
            self.assertIsNone(c["ko_candidate"])

    def test_holdout_korean_not_created(self):
        for c in DATA["cases"]:
            if c["split"] == "holdout":
                self.assertIsNone(c["ko_candidate"], c["id"])

    def test_tampering_is_rejected(self):
        bad = copy.deepcopy(DATA)
        case(bad, "A1")["ko_verified"] = True
        self.assertTrue(any("ko_verified" in e for e in validate(bad)))

        bad = copy.deepcopy(DATA)
        case(bad, "A4")["ko_candidate"] = "미리 만든 문장."
        self.assertTrue(any("holdout" in e for e in validate(bad)))

        bad = copy.deepcopy(DATA)
        g2 = case(bad, "G2")
        g2["ja_reference"] = g2["audio_condition"]
        self.assertTrue(any("audio condition" in e for e in validate(bad)))

        bad = copy.deepcopy(DATA)
        case(bad, "F2")["meaning_units"] = [
            u for u in case(bad, "F2")["meaning_units"] if u["kind"] != "negation"]
        self.assertTrue(any("negation" in e for e in validate(bad)))


if __name__ == "__main__":
    unittest.main()
