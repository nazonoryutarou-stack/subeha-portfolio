"""Synthetic tests for clock_sync.py.

All inputs are hand-made synthetic stamps. These tests verify the math and
the classification/aggregation rules only; they say nothing about real
device, real model, or real broadcast latency.
"""
import unittest

from clock_sync import (
    CROSS_CLOCK, SAME_CLOCK, AnchorSample, StageValue, aggregate,
    browser_mono_to_server_mono, classify_stage, detect_wall_step,
    estimate_offset,
)


def sample(browser_offset_wall=0.0, server_minus_browser_mono=5000.0,
           one_way_ms=10.0, server_hold_ms=2.0, t0_mono=1000.0,
           wall_base=1_700_000_000_000.0):
    """Build a consistent anchor: browser mono starts at t0_mono, server
    mono = browser mono + server_minus_browser_mono, symmetric one-way
    delay, server holds the request for server_hold_ms."""
    t0m = t0_mono
    t1m = t0m + one_way_ms + server_minus_browser_mono
    t2m = t1m + server_hold_ms
    t3m = t0m + 2 * one_way_ms + server_hold_ms
    # Wall clocks: same rate; server wall ahead by browser_offset_wall
    # (i.e. server_wall - browser_wall = browser_offset_wall).
    t0w = wall_base
    t1w = t0w + one_way_ms + browser_offset_wall
    t2w = t1w + server_hold_ms
    t3w = t0w + 2 * one_way_ms + server_hold_ms
    return AnchorSample(t0w, t0m, t1w, t1m, t2w, t2m, t3w, t3m)


class TestEstimateOffset(unittest.TestCase):
    def test_mono_offset_exact_symmetric(self):
        est = estimate_offset([sample(server_minus_browser_mono=5000.0,
                                      one_way_ms=10.0)], pair="mono")
        self.assertEqual(est.offset_ms, 5000.0)
        self.assertEqual(est.rtt_ms, 20.0)
        self.assertEqual(est.uncertainty_ms, 11.0)  # rtt/2 + 1ms granularity

    def test_wall_offset(self):
        est = estimate_offset([sample(browser_offset_wall=35.0)], pair="wall")
        self.assertEqual(est.offset_ms, 35.0)
        self.assertEqual(est.uncertainty_ms, 11.0)  # rtt/2 + 1ms granularity

    def test_min_rtt_sample_wins(self):
        noisy = sample(one_way_ms=80.0)     # rtt 160
        clean = sample(one_way_ms=5.0)      # rtt 10
        est = estimate_offset([noisy, clean], pair="mono")
        self.assertEqual(est.rtt_ms, 10.0)
        self.assertEqual(est.uncertainty_ms, 6.0)
        self.assertEqual(est.n_samples, 2)

    def test_asymmetric_delay_within_uncertainty(self):
        # Forward 30 ms, back 10 ms: true mono offset 5000.
        s = AnchorSample(
            t0_browser_wall=0, t0_browser_mono=1000,
            t1_server_wall=0, t1_server_mono=1000 + 30 + 5000,
            t2_server_wall=0, t2_server_mono=1000 + 30 + 5000 + 2,
            t3_browser_wall=0, t3_browser_mono=1000 + 30 + 2 + 10)
        est = estimate_offset([s], pair="mono")
        self.assertLessEqual(abs(est.offset_ms - 5000.0), est.uncertainty_ms)
        self.assertEqual(est.uncertainty_ms, 21.0)

    def test_inconsistent_sample_rejected(self):
        bad = AnchorSample(0, 1000, 0, 900, 0, 2000, 0, 1010)  # rtt < 0
        self.assertIsNone(estimate_offset([bad], pair="mono"))
        self.assertIsNone(estimate_offset([], pair="mono"))

    def test_drift_reported(self):
        early = sample(server_minus_browser_mono=5000.0, t0_mono=0.0)
        late = sample(server_minus_browser_mono=5020.0, t0_mono=100_000.0)
        est = estimate_offset([early, late], pair="mono")
        self.assertAlmostEqual(est.drift_ms_per_s, 0.2, places=3)

    def test_conversion_carries_uncertainty(self):
        est = estimate_offset([sample(one_way_ms=10.0)], pair="mono")
        converted, u = browser_mono_to_server_mono(2000.0, est)
        self.assertEqual(converted, 7000.0)
        self.assertEqual(u, 11.0)


class TestClassify(unittest.TestCase):
    def test_same_clock_negative_is_anomaly(self):
        v = StageValue("asr", -1.0, SAME_CLOCK)
        self.assertEqual(classify_stage(v), "anomaly-negative")

    def test_same_clock_zero_and_positive_ok(self):
        self.assertEqual(classify_stage(StageValue("asr", 0.0, SAME_CLOCK)), "ok")
        self.assertEqual(classify_stage(StageValue("asr", 500.0, SAME_CLOCK)), "ok")

    def test_cross_clock_negative_within_uncertainty(self):
        v = StageValue("poll", -8.0, CROSS_CLOCK, uncertainty_ms=10.0)
        self.assertEqual(classify_stage(v), "within-sync-error")

    def test_cross_clock_negative_beyond_uncertainty(self):
        v = StageValue("poll", -250.0, CROSS_CLOCK, uncertainty_ms=10.0)
        self.assertEqual(classify_stage(v), "anomaly-negative")

    def test_cross_clock_without_anchor_unquantified(self):
        v = StageValue("poll", -8.0, CROSS_CLOCK, uncertainty_ms=None)
        self.assertEqual(classify_stage(v), "unquantified-cross-clock")
        v2 = StageValue("poll", 300.0, CROSS_CLOCK, uncertainty_ms=None)
        self.assertEqual(classify_stage(v2), "unquantified-cross-clock")

    def test_missing(self):
        self.assertEqual(classify_stage(StageValue("poll", None, SAME_CLOCK)),
                         "missing")


class TestWallStep(unittest.TestCase):
    def test_no_step(self):
        self.assertIsNone(detect_wall_step(1000, 500, 3000, 2500))

    def test_step_detected(self):
        # Wall jumped +5 s while mono advanced 2 s.
        self.assertEqual(detect_wall_step(1000, 500, 8000, 2500), 5000.0)

    def test_rounding_noise_ignored(self):
        self.assertIsNone(detect_wall_step(1000, 500.4, 3001, 2500.6))


class TestAggregate(unittest.TestCase):
    def test_buckets_kept_separate_and_anomalies_counted(self):
        stages = [
            StageValue("total", 2000.0, CROSS_CLOCK, 10.0, "s:seg-1"),
            StageValue("total", 2200.0, CROSS_CLOCK, 12.0, "s:seg-2"),
            StageValue("total", -5.0, CROSS_CLOCK, 10.0, "s:seg-3"),   # sync err
            StageValue("total", -900.0, CROSS_CLOCK, 10.0, "s:seg-4"),  # anomaly
            StageValue("asr", 500.0, SAME_CLOCK, None, "s:seg-1"),
            StageValue("asr", -3.0, SAME_CLOCK, None, "s:seg-2"),       # anomaly
            StageValue("asr", None, SAME_CLOCK, None, "s:seg-3"),
        ]
        out = aggregate(stages)
        total_cross = out["total"][CROSS_CLOCK]
        self.assertEqual(total_cross["n_ok"], 2)
        self.assertEqual(total_cross["median_ms"], 2100.0)
        self.assertEqual(total_cross["n_within_sync_error"], 1)
        self.assertEqual(total_cross["n_anomaly_negative"], 1)
        self.assertEqual(total_cross["uncertainty_ms_max"], 12.0)
        # Same-clock bucket for "total" stays empty: never mixed.
        self.assertEqual(out["total"][SAME_CLOCK]["n_ok"], 0)
        asr_same = out["asr"][SAME_CLOCK]
        self.assertEqual(asr_same["n_ok"], 1)
        self.assertEqual(asr_same["n_anomaly_negative"], 1)
        self.assertEqual(asr_same["n_missing"], 1)
        self.assertEqual(len(out["asr"]["anomalies"]), 1)
        self.assertEqual(out["asr"]["anomalies"][0]["event_id"], "s:seg-2")

    def test_p90_nearest_rank(self):
        stages = [StageValue("x", float(i * 100), SAME_CLOCK)
                  for i in range(1, 11)]  # 100..1000
        out = aggregate(stages)["x"][SAME_CLOCK]
        self.assertEqual(out["p90_ms"], 900.0)
        self.assertEqual(out["max_ms"], 1000.0)


if __name__ == "__main__":
    unittest.main()
