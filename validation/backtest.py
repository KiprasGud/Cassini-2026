"""Compare explicit, sourced village mobile-outage observations with model predictions.

The observation CSV is intentionally not populated with inferred negatives. Each row
requires village_id, observed_silence (0/1), evidence_type=mobile_silence, source_url;
an optional numeric observed_rank enables rank correlation when available.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from urllib.parse import urlparse

import numpy as np
from scipy.stats import spearmanr

import config


def evaluate(observations, predictions, threshold=0.5):
    if not 0 <= threshold <= 1:
        raise ValueError("threshold must be between 0 and 1")
    seen, pairs, ranks = set(), [], []
    for row in observations:
        village = row.get("village_id", "").strip()
        if not village or village in seen:
            raise ValueError("each observation requires a unique village_id")
        seen.add(village)
        url = urlparse(row.get("source_url", "").strip())
        if url.scheme not in ("http", "https") or not url.netloc:
            raise ValueError(f"{village}: a source URL is required")
        if row.get("evidence_type", "").strip() != "mobile_silence":
            raise ValueError(f"{village}: power outages alone do not establish mobile silence")
        label = row.get("observed_silence", "").strip()
        if label not in ("0", "1"):
            raise ValueError(f"{village}: observed_silence must be 0 or 1, not an unreported absence")
        if village not in predictions:
            raise ValueError(f"{village}: no matching model village")
        p = float(predictions[village])
        if not np.isfinite(p) or not 0 <= p <= 1:
            raise ValueError(f"{village}: invalid predicted probability")
        pairs.append((p >= threshold, label == "1"))
        if row.get("observed_rank", "").strip():
            rank = float(row["observed_rank"])
            if not np.isfinite(rank):
                raise ValueError(f"{village}: invalid observed rank")
            ranks.append((p, rank))
    if not pairs:
        raise ValueError("no observations supplied")
    tp = sum(pred and obs for pred, obs in pairs)
    fp = sum(pred and not obs for pred, obs in pairs)
    fn = sum(not pred and obs for pred, obs in pairs)
    tn = sum(not pred and not obs for pred, obs in pairs)
    correlation = None
    if len(ranks) >= 2:
        p, rank = np.asarray(ranks).T
        if np.ptp(p) > 0 and np.ptp(rank) > 0:
            # Lower observed rank means greater severity.
            correlation = float(spearmanr(p, -rank).statistic)
    return {"n": len(pairs), "threshold": threshold, "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "rank_correlation": correlation, "ranked_n": len(ranks)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observations", type=Path, default=config.ROOT / "validation" / "observed_mobile_outages.csv")
    parser.add_argument("--villages", type=Path, default=config.WEB_DATA / "villages.geojson")
    parser.add_argument("--threshold", type=float, default=0.5)
    args = parser.parse_args(argv)
    if not args.observations.exists():
        print(f"No sourced village mobile-outage observations: {args.observations}. No metrics calculated.")
        return 2
    try:
        with args.observations.open(encoding="utf-8-sig", newline="") as f:
            observations = list(csv.DictReader(f))
        data = json.loads(args.villages.read_text(encoding="utf-8"))
        predictions = {f["properties"]["village_id"]: f["properties"]["p_silent_24h"] for f in data["features"]}
        print(json.dumps(evaluate(observations, predictions, args.threshold), indent=2))
    except (OSError, KeyError, ValueError, TypeError) as exc:
        parser.exit(2, f"Backtest unavailable: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
