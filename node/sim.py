"""Village resilience node storm simulator (WP08, Contract C08).

    python -m node.sim --nodes 5
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import config
from node.schema import DEFAULT_NODES_PATH, RNG_OFFSET, NodeStore


def select_top_villages(
    n: int = 5,
    geojson_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Return the top-N highest-priority villages from web/data/villages.geojson (or bbox fallback)."""
    if n <= 0:
        return []
    path = Path(geojson_path) if geojson_path is not None else config.WEB_DATA / "villages.geojson"
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            features = data.get("features", [])
            ranked: list[dict[str, Any]] = []
            for feat in features:
                props = feat.get("properties") or {}
                geom = feat.get("geometry") or {}
                coords = geom.get("coordinates") or []
                if len(coords) < 2:
                    continue
                ranked.append(
                    {
                        "village_id": str(props.get("village_id") or f"V{len(ranked):03d}"),
                        "name": str(props.get("name") or "(unnamed)"),
                        "lon": float(coords[0]),
                        "lat": float(coords[1]),
                        "population": int(props.get("population") or 0),
                        "priority": float(props.get("priority") or 0.0),
                    }
                )
            if ranked:
                ranked.sort(key=lambda v: (-v["priority"], -v["population"], v["village_id"]))
                return ranked[:n]
        except (OSError, json.JSONDecodeError, ValueError, TypeError):
            pass

    w, s, e, north = config.BBOX
    fallback: list[dict[str, Any]] = []
    for i in range(n):
        frac = (i + 1) / (n + 1)
        fallback.append(
            {
                "village_id": f"FALLBACK-{i + 1:03d}",
                "name": f"Fallback Village {i + 1}",
                "lon": round(w + (e - w) * frac, 5),
                "lat": round(s + (north - s) * frac, 5),
                "population": 100,
                "priority": float(n - i),
            }
        )
    return fallback


def _storm_start_dt() -> datetime:
    dt = datetime.fromisoformat(config.STORM_START_UTC)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def simulate_storm(
    villages: list[dict[str, Any]],
    hours: float = 6.0,
    step_h: float = 1.0,
    mains_off_h: float = 1.0,
    battery_h: float | None = None,
    seed: int | None = None,
) -> list[list[dict[str, Any]]]:
    """Generate time-stepped C08 storm batches: mains off at mains_off_h, linear battery drain."""
    if step_h <= 0:
        raise ValueError("step_h must be positive")
    if hours < 0:
        raise ValueError("hours must be non-negative")

    rng = random.Random((config.SEED if seed is None else seed) + RNG_OFFSET)
    lo_h, hi_h = config.BATTERY_H
    autonomies = [
        float(battery_h) if battery_h is not None else round(rng.uniform(lo_h, hi_h), 2)
        for _ in villages
    ]

    start_dt = _storm_start_dt()
    steps: list[list[dict[str, Any]]] = []
    t = 0.0
    while t <= hours + 1e-9:
        ts_utc = (start_dt + timedelta(hours=t)).strftime("%Y-%m-%dT%H:%M:%SZ")
        batch: list[dict[str, Any]] = []
        for idx, (village, cap_h) in enumerate(zip(villages, autonomies), start=1):
            mains = t < mains_off_h - 1e-9
            if mains:
                batt_pct = 100.0
            else:
                elapsed = max(0.0, t - mains_off_h)
                batt_pct = round(max(0.0, 100.0 * (1.0 - elapsed / max(cap_h, 0.1))), 1)
            batch.append(
                {
                    "node_id": f"N{idx:03d}",
                    "village_id": village["village_id"],
                    "village_name": village["name"],
                    "lon": round(float(village["lon"]), 5),
                    "lat": round(float(village["lat"]), 5),
                    "mains": mains,
                    "battery_pct": batt_pct,
                    "ts_utc": ts_utc,
                    "osnma": "UNKNOWN",
                    "simulated": True,
                    "source": "simulator",
                }
            )
        steps.append(batch)
        t += step_h
    return steps


def post_message(url: str, msg: dict[str, Any], timeout: float = 5.0) -> dict[str, Any]:
    """POST one C08 JSON telemetry message to a node server endpoint."""
    payload = {k: v for k, v in msg.items() if k != "simulated" or v is not False}
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    keys = json.loads(os.environ.get("NODE_KEYS_JSON", "{}"))
    token = keys.get(msg.get("node_id"), os.environ.get("NODE_TOKEN", ""))
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} from {url}: {detail}") from exc


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Simulate village resilience nodes during a storm")
    parser.add_argument("--nodes", type=int, default=5, help="Number of top-priority villages (default: 5)")
    parser.add_argument("--hours", type=float, default=6.0, help="Simulation duration in hours (default: 6.0)")
    parser.add_argument("--step", type=float, default=1.0, help="Step size in hours (default: 1.0)")
    parser.add_argument("--mains-off-h", type=float, default=1.0, help="Hour mains fails (default: 1.0)")
    parser.add_argument("--battery-h", type=float, default=None, help="Override battery autonomy in hours")
    parser.add_argument("--url", default=None, help="Optional server URL (e.g. http://127.0.0.1:8080/node)")
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_NODES_PATH,
        help=f"Output JSON path when --url is not used (default: {DEFAULT_NODES_PATH})",
    )
    parser.add_argument("--delay", type=float, default=0.0, help="Seconds to wait between steps (default: 0.0)")
    args = parser.parse_args(argv)

    villages = select_top_villages(args.nodes)
    batches = simulate_storm(
        villages,
        hours=args.hours,
        step_h=args.step,
        mains_off_h=args.mains_off_h,
        battery_h=args.battery_h,
    )

    print(f"Simulating {len(villages)} resilience nodes (SIMULATED, mains off at T+{args.mains_off_h:g} h):")
    for idx, v in enumerate(villages, start=1):
        print(f"  N{idx:03d} -> {v['village_id']} {v['name']} (priority={v['priority']}, pop={v['population']})")

    store = None if args.url else NodeStore(args.out)
    if store is not None:
        store.clear()

    for step_idx, batch in enumerate(batches):
        for msg in batch:
            if args.url:
                post_message(args.url, msg)
            else:
                assert store is not None
                store.upsert(msg)
        if args.delay > 0 and step_idx < len(batches) - 1:
            time.sleep(args.delay)

    final_batch = batches[-1] if batches else []
    target_desc = args.url if args.url else str(args.out)
    print(f"Played {len(batches)} time step(s) -> {target_desc}. Final state:")
    for msg in final_batch:
        mains_label = "MAINS_ON" if msg["mains"] else "ON_BATTERY"
        print(
            f"  {msg['node_id']} ({msg['village_name']}): {mains_label}, "
            f"battery={msg['battery_pct']}%, ts={msg['ts_utc']}, simulated={msg['simulated']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
