"""Load and replay UNSW-NB15 flows from a CSV whose columns use the official names.

Official column names come from NUSW-NB15_features.csv (UNSW Canberra description).
Run as a CLI to inspect the first flows of a file:
    python src/unsw_replay.py --csv data/unsw/unsw_nb15_slice_20k.csv --limit 5
"""
from __future__ import annotations

import argparse

import pandas as pd

# Minimum columns required by the agents (official names, see NUSW-NB15_features.csv)
REQUIRED = [
    "srcip", "sport", "dstip", "dsport", "proto", "state", "service",
    "dur", "sbytes", "dbytes", "Spkts", "Dpkts", "sttl", "dttl",
    "ct_state_ttl", "ct_src_dport_ltm", "ct_dst_ltm", "ct_src_ltm",
    "Stime",
]

NUMERIC = [
    "sport", "dsport", "dur", "sbytes", "dbytes", "Spkts", "Dpkts", "sttl", "dttl",
    "sloss", "dloss", "Sload", "Dload", "swin", "dwin", "smeansz", "dmeansz",
    "trans_depth", "res_bdy_len", "Sjit", "Djit", "Stime", "Ltime", "Sintpkt",
    "Dintpkt", "tcprtt", "synack", "ackdat", "is_sm_ips_ports", "ct_state_ttl",
    "ct_flw_http_mthd", "is_ftp_login", "ct_ftp_cmd", "ct_srv_src", "ct_srv_dst",
    "ct_dst_ltm", "ct_src_ltm", "ct_src_dport_ltm", "ct_dst_sport_ltm",
    "ct_dst_src_ltm", "Label",
]


def load_flows(path: str, limit: int | None = None, offset: int = 0) -> pd.DataFrame:
    """Load a UNSW-NB15 CSV, sort chronologically (Stime) and coerce numeric columns."""
    df = pd.read_csv(path)
    # The official description file spells one column "ct_src_ ltm" (with a space):
    # keep the CSV official, normalize the name in memory for code use.
    df = df.rename(columns={c: c.replace(" ", "") for c in df.columns if " " in c})
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise SystemExit(f"missing official columns in {path}: {missing}")
    df = df.sort_values(["Stime"], kind="stable").reset_index(drop=True)
    if offset:
        df = df.iloc[offset:].reset_index(drop=True)
    if limit is not None:
        df = df.head(limit).copy()
    for col in NUMERIC:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    for col in ("srcip", "dstip", "proto", "service", "state"):
        df[col] = df[col].astype(str)
    return df


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--limit", type=int, default=5)
    args = ap.parse_args()
    df = load_flows(args.csv, args.limit)
    print(f"rows shown: {len(df)}")
    for _, row in df.iterrows():
        print(
            f"[{int(row['Stime'])}] {row['srcip']}:{row['sport']} -> {row['dstip']}:{row['dsport']} "
            f"{row['proto']}/{row['service']} state={row['state']} dur={row['dur']:.4f} "
            f"pkts={int(row['Spkts'])}/{int(row['Dpkts'])} bytes={int(row['sbytes'])}/{int(row['dbytes'])}"
        )


if __name__ == "__main__":
    main()
