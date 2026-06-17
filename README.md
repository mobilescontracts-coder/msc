# MSC Virtual Prototype

This package contains a deterministic virtual-time prototype aligned with the CPN lifecycle for Mobile-Aware Sharded Smart Contracts (MSC).

## What it simulates
- mobile request submission
- edge packaging delay
- deterministic CID-to-SID shard routing
- shard-local block generation
- proof/root validation delay through finality
- committed throughput, latency, P95 latency, and mean shard-mempool backlog

## Default experiment
- transactions: 10,000
- offered load: 20 tx/s
- block capacity per shard: 100 transactions
- Qtum-style block interval: 32 s
- CPN timing: EDGE_LAT=2, BLOCK_TIME=5, FINALITY=10
- CPN calibration: 1 CPN time unit = 32/5 = 6.4 s
- shard counts: 1, 2, 4, 8

## Local run
```bash
python3 msc_prototype.py --n 10000 --rate 20 --block-capacity 100 --qtum-block 32 --out results_table13.csv
```

## EC2-style deployment steps
1. Launch a Linux VM with at least 2 vCPU and 4 GB RAM.
2. Install Python 3.10+.
3. Upload this folder to the VM.
4. Run:
```bash
chmod +x run_experiment.sh
./run_experiment.sh
```
5. Download `results_table13.csv` and insert the values into the paper.

## Notes
The current script is a virtual-time prototype, not a live blockchain client. It produces reproducible lifecycle-level measurements controlled by shard count and CPN timing parameters. For production benchmarking, replace the virtual-time stage functions with real networked shard workers and retain the same CSV schema.
