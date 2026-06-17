#!/usr/bin/env python3
"""
MSC prototype simulator aligned with the CPN lifecycle.

This script implements a virtual-time prototype of the Mobile-Aware Sharded
Smart-Contract (MSC) lifecycle:
  submit -> edge packaging -> shard routing -> shard block generation
  -> proof/root validation -> main-chain commitment.

It is intended to generate reproducible prototype/scalability tables for the
paper. It does not replace the CPN state-space analysis; it provides a
CPN-aligned virtual deployment benchmark.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple
import argparse
import csv
import math
import statistics


@dataclass
class Params:
    n_txs: int = 10000
    offered_rate: float = 20.0       # tx/s submitted by mobile clients
    block_capacity: int = 100        # q, per-shard transactions per block
    qtum_block_interval: float = 32.0 # B_Q seconds
    edge_latency_units: int = 2       # EDGE_LAT from CPN
    block_time_units: int = 5         # BLOCK_TIME from CPN
    finality_units: int = 10          # FINALITY from CPN
    cost_block_batt: int = 2
    cost_block_cpu: int = 3
    cost_proof_batt: int = 1
    cost_proof_cpu: int = 2
    cost_root_batt: int = 1
    cost_root_cpu: int = 2
    cost_apply_cpu: int = 3
    cost_apply_cpu_edge: int = 1
    initial_battery: int = 100
    initial_cpu: int = 100
    initial_wallet: int = 100
    min_deposit: int = 15
    n_devices: int = 4

    @property
    def unit_seconds(self) -> float:
        return self.qtum_block_interval / self.block_time_units

    @property
    def edge_seconds(self) -> float:
        return self.edge_latency_units * self.unit_seconds

    @property
    def block_seconds(self) -> float:
        return self.block_time_units * self.unit_seconds

    @property
    def finality_seconds(self) -> float:
        return self.finality_units * self.unit_seconds


def percentile(values: List[float], pct: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = (len(s) - 1) * pct / 100.0
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return s[int(k)]
    return s[f] * (c - k) + s[c] * (k - f)


def simulate(shards: int, p: Params) -> Dict[str, float]:
    """Run a deterministic virtual-time MSC simulation for a shard count."""
    n = p.n_txs
    submit_times = [i / p.offered_rate for i in range(n)]
    edge_ready = [t + p.edge_seconds for t in submit_times]
    shard_of = [i % shards for i in range(n)]  # deterministic CID -> SID mapping

    commit_times = [0.0] * n
    mempool_events: List[Tuple[float, int]] = []

    # Fixed block-close schedule per shard. A block closes every B_Q seconds
    # after the edge-ready epoch and includes at most q ready transactions.
    for sid in range(shards):
        idx = [i for i in range(n) if shard_of[i] == sid]
        idx.sort(key=lambda i: edge_ready[i])
        ptr = 0
        queue: List[int] = []
        t_close = p.edge_seconds + p.block_seconds
        while ptr < len(idx) or queue:
            while ptr < len(idx) and edge_ready[idx[ptr]] <= t_close + 1e-9:
                tx = idx[ptr]
                queue.append(tx)
                mempool_events.append((edge_ready[tx], +1))
                ptr += 1
            batch = queue[: p.block_capacity]
            queue = queue[p.block_capacity :]
            if batch:
                commit_t = t_close + p.finality_seconds
                for tx in batch:
                    commit_times[tx] = commit_t
                    mempool_events.append((t_close, -1))
            if not queue and ptr < len(idx):
                # jump to the next block close time that can include the next tx
                next_ready = edge_ready[idx[ptr]]
                k = max(1, math.ceil((next_ready - p.edge_seconds) / p.block_seconds))
                t_close = p.edge_seconds + k * p.block_seconds
            else:
                t_close += p.block_seconds

    first_submit = min(submit_times)
    first_commit = min(commit_times)
    last_commit = max(commit_times)
    latencies = [c - s for c, s in zip(commit_times, submit_times)]

    # Average total mempool backlog over time, from first edge-ready token to last commit.
    mempool_events.sort(key=lambda x: x[0])
    if mempool_events:
        cur = 0
        last_t = mempool_events[0][0]
        area = 0.0
        for t, delta in mempool_events:
            area += cur * (t - last_t)
            cur += delta
            last_t = t
        area += cur * (last_commit - last_t)
        mean_backlog = area / (last_commit - mempool_events[0][0])
    else:
        mean_backlog = 0.0

    throughput = n / (last_commit - first_submit)
    sustained_throughput = n / (last_commit - first_commit) if last_commit > first_commit else throughput
    return {
        "shards": shards,
        "transactions": n,
        "throughput": throughput,
        "sustained_throughput": sustained_throughput,
        "mean_latency": statistics.mean(latencies),
        "p95_latency": percentile(latencies, 95),
        "mean_backlog": mean_backlog,
        "first_commit": first_commit,
        "last_commit": last_commit,
    }


def resource_bounds(p: Params) -> Dict[str, float]:
    anchor_battery = p.cost_block_batt + p.cost_proof_batt + p.cost_root_batt
    anchor_cpu = p.cost_block_cpu + p.cost_proof_cpu + p.cost_root_cpu
    n_batt = p.initial_battery // anchor_battery
    n_cpu = p.initial_cpu // anchor_cpu
    n_deposit = p.initial_wallet // p.min_deposit
    n_device = min(n_batt, n_cpu, n_deposit)
    n_total = p.n_devices * n_device
    apply_saving = (p.cost_apply_cpu - p.cost_apply_cpu_edge) / p.cost_apply_cpu * 100.0
    receipt_saving = ((p.cost_apply_cpu + p.cost_apply_cpu) - (p.cost_apply_cpu_edge + p.cost_apply_cpu)) / (p.cost_apply_cpu + p.cost_apply_cpu) * 100.0
    full_local = p.cost_block_cpu + p.cost_proof_cpu + p.cost_root_cpu + p.cost_apply_cpu + p.cost_apply_cpu
    full_edge = p.cost_block_cpu + p.cost_proof_cpu + p.cost_root_cpu + p.cost_apply_cpu_edge + p.cost_apply_cpu
    full_saving = (full_local - full_edge) / full_local * 100.0
    return {
        "anchor_battery_cost": anchor_battery,
        "anchor_cpu_cost": anchor_cpu,
        "battery_bound": n_batt,
        "cpu_bound": n_cpu,
        "deposit_bound": n_deposit,
        "per_device_bound": n_device,
        "total_bound": n_total,
        "apply_cpu_saving_pct": apply_saving,
        "receipt_cpu_saving_pct": receipt_saving,
        "full_path_cpu_saving_pct": full_saving,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="results.csv")
    parser.add_argument("--n", type=int, default=10000)
    parser.add_argument("--rate", type=float, default=20.0)
    parser.add_argument("--block-capacity", type=int, default=100)
    parser.add_argument("--qtum-block", type=float, default=32.0)
    args = parser.parse_args()

    p = Params(n_txs=args.n, offered_rate=args.rate, block_capacity=args.block_capacity, qtum_block_interval=args.qtum_block)
    rows = [simulate(s, p) for s in [1, 2, 4, 8]]
    baseline = rows[0]["throughput"]
    with open(args.out, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["setting", "shards", "throughput_tps", "speedup", "mean_latency_s", "p95_latency_s", "mean_backlog"])
        for r in rows:
            setting = "Qtum-style baseline" if r["shards"] == 1 else "MSC"
            writer.writerow([
                setting,
                r["shards"],
                f"{r['throughput']:.2f}",
                f"{r['throughput']/baseline:.2f}",
                f"{r['mean_latency']:.1f}",
                f"{r['p95_latency']:.1f}",
                f"{r['mean_backlog']:.1f}",
            ])
    print(f"Wrote {args.out}")
    for r in rows:
        print(r)
    print("Resource bounds:", resource_bounds(p))


if __name__ == "__main__":
    main()
