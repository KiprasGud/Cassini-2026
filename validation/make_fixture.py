"""Write tests/fixtures/wp06/scenario.json: a small real-derived sample (40 masts, their feeder
segments' covariates, 30 villages with population and mast cover) for tests/test_calibrate.py.

    CASSINI_RAW=<main checkout>/data/raw python -m validation.make_fixture
"""
import json

import numpy as np

import config
from blackout import calibrate

OUT = config.ROOT / "tests" / "fixtures" / "wp06" / "scenario.json"


def main(n_masts=40, n_vill=30):
    import sys
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    s = calibrate.build_state()
    r = np.random.default_rng(config.SEED)
    mi = np.sort(r.choice(len(s["masts"]), n_masts, replace=False))
    segs = sorted({j for m in mi for j in s["feeders"][m]})
    remap = {j: k for k, j in enumerate(segs)}
    vi = np.where(s["covers"][:, mi].any(1))[0]
    vi = np.sort(r.choice(vi, min(n_vill, len(vi)), replace=False))
    seg = s["seg"].iloc[segs]
    d = {"note": "sample of the real Varena state (WP06 fixture); covariates as used by model.line_risk",
         "segments": {"vclass": seg["vclass"].tolist(), "length_m": seg.length.round(1).tolist(),
                      "forest": np.round(s["forest"][segs], 3).tolist(),
                      "gust": np.round(s["gust"][segs], 2).tolist(),
                      "soil": np.round(s["soil"][segs], 3).tolist(),
                      "elev": np.round(s["elev"][segs], 3).tolist(),
                      "onset": np.round(s["onset"][segs], 2).tolist()},
         "masts": {"mast_id": s["masts"]["mast_id"].iloc[mi].tolist(),
                   "battery_h": s["masts"]["battery_h"].iloc[mi].tolist(),
                   "feeders": [[remap[j] for j in s["feeders"][m]] for m in mi]},
         "villages": {"population": s["vill"]["population"].iloc[vi].astype(int).tolist(),
                      "covers": s["covers"][np.ix_(vi, mi)].astype(int).tolist()}}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(d), encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size / 1024:.0f} kB, {len(segs)} segments)")


if __name__ == "__main__":
    main()
