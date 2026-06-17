#!/usr/bin/env bash
set -euo pipefail
python3 msc_prototype.py --n 10000 --rate 20 --block-capacity 100 --qtum-block 32 --out results_table13.csv
