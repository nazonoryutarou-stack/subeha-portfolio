"""Clock-sync error measurement + same-clock / cross-clock latency aggregation.

Standalone prototype for the Senrima (Chollima) benchmark instrumentation.
It does NOT import or modify the project repository; it defines the math and
the aggregation rules so they can be reviewed and later ported into the
repo's bench analysis. All numbers produced from synthetic inputs are
synthetic; nothing here is a real-device or real-broadcast measurement.

Problem being solved
--------------------
Stage latencies come in two kinds:
  * same-clock: both stamps from one monotonic clock (e.g. Python
    time.monotonic on the server, or performance.now in the browser).
    The difference is exact up to stamp granularity; a negative value is
    impossible for a correctly paired chain and indicates a bug.
  * cross-clock: stamps from different clocks. Currently these fall back to
    wall-clock difference (wall-cross-clock). That difference carries a
    synchronization error: wall-clock offset between the two stamp sources,
    wall steps/slews during the interval, millisecond rounding, and any
    delay between the event and its stamp. Reporting it as a bare number
    overstates its precision, and a small negative value may be pure sync
    error rather than a real anomaly.

Method: round-trip anchors (NTP-style, 4 stamps)
------------------------------------------------
Periodically (session start, then e.g. every 30 s, burst of >=5) the
browser and server exchange an anchor:
    t0: browser sends      (browser wall + browser mono)
    t1: server receives    (server wall + server mono)
    t2: server replies     (server wall + server mono)
    t3: browser receives   (browser wall + browser mono)
From these, for either clock pair (wall-wall or mono-mono):
    rtt         = (t3 - t0) - (t2 - t1)
    offset      = ((t1 - t0) + (t2 - t3)) / 2     # server clock - browser clock
    uncertainty = rtt / 2                          # |true offset - offset| <= this
The mono-mono offset is the preferred mapping: it lets browser mono stamps
be converted into the server mono domain, immune to wall steps. The
wall-wall offset quantifies the error of the existing wall-cross-clock
fallback. A one-way anchor (current clock_anchor) can only bound the offset
from one side, because the one-way delay is unknown; the round trip is what
makes the error measurable.

Aggregation rules
-----------------
  * Same-clock and cross-clock stages are aggregated in separate buckets;
    they are never averaged together.
  * Cross-clock values are reported with an interval [ms - u, ms + u]
    where u is the anchor uncertainty in force at that time.
  * Negative detection:
      - same-clock ms < 0            -> anomaly (pairing/order bug)
      - cross-clock ms < -u          -> anomaly (beyond sync error)
      - cross-clock -u <= ms < 0     -> within sync error; keep raw value,
                                        flag it, exclude from medians
      - cross-clock with no anchor   -> unquantified; flag, do not judge
  * Anomalies are counted and listed, never silently dropped or clamped.
  * Wall-step detection: within one clock domain, if the wall delta and
    the mono delta between two stamps disagree by more than a threshold,
    the wall clock stepped/slewed in between and wall-based diffs spanning
    that interval are suspect.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass, field


# ---------------------------------------------------------------- anchors

@dataclass
class AnchorSample:
    """One round-trip anchor exchange. All values in ms."""
    t0_browser_wall: float
    t0_browser_mono: float
    t1_server_wall: float
    t1_server_mono: float
    t2_server_wall: float
    t2_server_mono: float
    t3_browser_wall: float
    t3_browser_mono: float


@dataclass
class OffsetEstimate:
    offset_ms: float        # server clock - browser clock
    uncertainty_ms: float   # bound: |true offset - offset_ms| <= this
    rtt_ms: float
    n_samples: int
    drift_ms_per_s: float | None = None  # offset change rate, if estimable


def _offset_from(t0: float, t1: float, t2: float, t3: float):
    """(offset, rtt) or None if the stamps are inconsistent."""
    rtt = (t3 - t0) - (t2 - t1)
    if rtt < 0:
        return None  # stamps out of order / clock stepped mid-exchange
    offset = ((t1 - t0) + (t2 - t3)) / 2.0
    return offset, rtt


def estimate_offset(samples: list[AnchorSample], pair: str = "mono",
                    granularity_ms: float = 1.0) -> OffsetEstimate | None:
    """Estimate server-minus-browser offset for pair='mono' or 'wall'.

    Picks the minimum-RTT sample (least queuing delay -> tightest bound).
    Uncertainty = rtt/2 + granularity_ms; the granularity term covers
    stamp rounding (two integer-ms wall stamps contribute up to 1 ms).
    Drift is estimated from first vs last valid sample when the span is
    long enough; it is reported, not silently applied.
    """
    if pair not in ("mono", "wall"):
        raise ValueError("pair must be 'mono' or 'wall'")
    points = []  # (browser_mid_time_ms, offset_ms, rtt_ms)
    for s in samples:
        if pair == "mono":
            got = _offset_from(s.t0_browser_mono, s.t1_server_mono,
                               s.t2_server_mono, s.t3_browser_mono)
            mid = (s.t0_browser_mono + s.t3_browser_mono) / 2.0
        else:
            got = _offset_from(s.t0_browser_wall, s.t1_server_wall,
                               s.t2_server_wall, s.t3_browser_wall)
            mid = (s.t0_browser_wall + s.t3_browser_wall) / 2.0
        if got is not None:
            offset, rtt = got
            points.append((mid, offset, rtt))
    if not points:
        return None
    best = min(points, key=lambda p: p[2])
    drift = None
    if len(points) >= 2:
        points.sort()
        span_s = (points[-1][0] - points[0][0]) / 1000.0
        if span_s >= 10.0:
            drift = (points[-1][1] - points[0][1]) / span_s
    return OffsetEstimate(
        offset_ms=round(best[1], 3),
        uncertainty_ms=round(best[2] / 2.0 + granularity_ms, 3),
        rtt_ms=round(best[2], 3),
        n_samples=len(points),
        drift_ms_per_s=None if drift is None else round(drift, 6),
    )


def browser_mono_to_server_mono(browser_mono_ms: float, est: OffsetEstimate) -> tuple[float, float]:
    """Convert a browser mono stamp into the server mono domain.

    Returns (converted_ms, uncertainty_ms). The uncertainty must travel
    with the value into any stage difference computed from it.
    """
    return browser_mono_ms + est.offset_ms, est.uncertainty_ms


# ------------------------------------------------------- stage classification

SAME_CLOCK = "same-clock"
CROSS_CLOCK = "cross-clock"


@dataclass
class StageValue:
    name: str
    ms: float | None
    kind: str                      # SAME_CLOCK or CROSS_CLOCK
    uncertainty_ms: float | None = None  # required for cross-clock judging
    event_id: str = ""


def classify_stage(v: StageValue) -> str:
    """Return one of: ok / missing / anomaly-negative /
    within-sync-error / unquantified-cross-clock."""
    if v.ms is None:
        return "missing"
    if v.kind == SAME_CLOCK:
        # Monotonic clocks do not run backwards; any negative is a bug
        # (mismatched event pairing, duplicated event, wrong clock_id).
        return "anomaly-negative" if v.ms < 0 else "ok"
    # cross-clock
    if v.uncertainty_ms is None:
        return "unquantified-cross-clock"
    if v.ms < -v.uncertainty_ms:
        return "anomaly-negative"
    if v.ms < 0:
        return "within-sync-error"
    return "ok"


def detect_wall_step(wall_a: float, mono_a: float,
                     wall_b: float, mono_b: float,
                     threshold_ms: float = 50.0) -> float | None:
    """Within one clock domain, wall delta should equal mono delta.

    Returns the discrepancy (wall_delta - mono_delta) if it exceeds the
    threshold (wall clock stepped/slewed between the stamps), else None.
    Default 50 ms: far above ms-rounding noise, far below real NTP steps.
    """
    discrepancy = (wall_b - wall_a) - (mono_b - mono_a)
    return round(discrepancy, 3) if abs(discrepancy) > threshold_ms else None


# ------------------------------------------------------------- aggregation

@dataclass
class Bucket:
    values: list[float] = field(default_factory=list)      # judged-ok values
    anomalies: list[StageValue] = field(default_factory=list)
    within_sync_error: list[StageValue] = field(default_factory=list)
    unquantified: list[StageValue] = field(default_factory=list)
    missing: int = 0

    def summary(self) -> dict:
        out = {
            "n_ok": len(self.values),
            "n_anomaly_negative": len(self.anomalies),
            "n_within_sync_error": len(self.within_sync_error),
            "n_unquantified": len(self.unquantified),
            "n_missing": self.missing,
            "median_ms": None, "p90_ms": None, "max_ms": None,
        }
        if self.values:
            s = sorted(self.values)
            out["median_ms"] = round(statistics.median(s), 3)
            # nearest-rank p90
            idx = max(0, -(-len(s) * 90 // 100) - 1)
            out["p90_ms"] = round(s[idx], 3)
            out["max_ms"] = round(s[-1], 3)
        return out


def aggregate(stages: list[StageValue]) -> dict:
    """Aggregate stage values, keeping same-clock and cross-clock apart.

    Returns {stage_name: {"same-clock": summary, "cross-clock": summary,
    "anomalies": [...]}}. Cross-clock summaries carry the uncertainty of
    the values that went into them (max, i.e. the loosest bound in force).
    """
    buckets: dict[str, dict[str, Bucket]] = {}
    uncertainties: dict[str, list[float]] = {}
    for v in stages:
        per_kind = buckets.setdefault(v.name, {SAME_CLOCK: Bucket(),
                                               CROSS_CLOCK: Bucket()})
        bucket = per_kind[v.kind]
        verdict = classify_stage(v)
        if verdict == "ok":
            bucket.values.append(v.ms)
            if v.kind == CROSS_CLOCK and v.uncertainty_ms is not None:
                uncertainties.setdefault(v.name, []).append(v.uncertainty_ms)
        elif verdict == "missing":
            bucket.missing += 1
        elif verdict == "anomaly-negative":
            bucket.anomalies.append(v)
        elif verdict == "within-sync-error":
            bucket.within_sync_error.append(v)
        else:
            bucket.unquantified.append(v)

    result = {}
    for name, per_kind in buckets.items():
        cross = per_kind[CROSS_CLOCK].summary()
        u = uncertainties.get(name)
        cross["uncertainty_ms_max"] = round(max(u), 3) if u else None
        anomalies = [
            {"event_id": a.event_id, "ms": a.ms, "kind": a.kind,
             "uncertainty_ms": a.uncertainty_ms}
            for kind in (SAME_CLOCK, CROSS_CLOCK)
            for a in per_kind[kind].anomalies
        ]
        result[name] = {
            SAME_CLOCK: per_kind[SAME_CLOCK].summary(),
            CROSS_CLOCK: cross,
            "anomalies": anomalies,
        }
    return result
