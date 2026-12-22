"""Download UNSW-NB15 and export a chronological CSV slice with official column names.

The dataset (academic-research licence) is fetched from its Hugging Face mirror
(Mouwiya/UNSW-NB15) because the official UNSW share links are no longer served.
Column names are taken from the official NUSW-NB15_features.csv description.

Run:
    python src/prepare_unsw.py --rows 20000 --out data/unsw/unsw_nb15_slice_20k.csv
Requires network access and the `datasets` package (data preparation only).
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

def official_names(path: str) -> list[str]:
    """Read the official feature names (col 'Name') from the description file."""
    desc = pd.read_csv(path, skipinitialspace=True, encoding="latin-1")
    return [str(n).strip() for n in desc["Name"].tolist()]


def normalize(name: str) -> str:
    return name.replace(" ", "").replace("_", "").lower()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", required=True, help="official NUSW-NB15_features.csv description file")
    ap.add_argument("--rows", type=int, default=20000, help="number of flows to export")
    ap.add_argument("--out", required=True, help="output CSV path")
    args = ap.parse_args()

    from datasets import load_dataset  # imported here: heavy, preparation only

    ds = load_dataset("Mouwiya/UNSW-NB15")
    frames = [ds[split].to_pandas() for split in ds.keys()]
    df = pd.concat(frames, ignore_index=True)

    names = official_names(args.features)
    # Rename to the official names from the description file
    mapping = {}
    for col in df.columns:
        for name in names:
            if normalize(name) == normalize(col):
                mapping[col] = name
                break
    df = df.rename(columns=mapping)

    if "Stime" in df.columns:
        df = df.sort_values(by=["Stime"], kind="stable")
    else:
        raise SystemExit("Stime column missing: cannot sort chronologically")

    keep = [n for n in names if n in df.columns]
    slice_df = df[keep].head(args.rows).copy()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    slice_df.to_csv(out, index=False)

    print(f"exported: {out} ({out.stat().st_size} bytes)")
    print(f"rows: {len(slice_df)}  columns: {len(keep)}")
    print("columns: " + ", ".join(keep))
    if "Label" in slice_df.columns:
        print("Label counts: " + str(slice_df["Label"].value_counts().to_dict()))
    if "attack_cat" in slice_df.columns:
        print("attack_cat counts: " + str(slice_df["attack_cat"].value_counts().to_dict()))
    print(f"Stime range: {slice_df['Stime'].min()} .. {slice_df['Stime'].max()}")


if __name__ == "__main__":
    main()
