"""A simple sample project file. Not executed by the scanner."""
from pathlib import Path
import pandas as pd


def clean_shipments():
    raw = pd.read_csv("data/raw/shipments.csv")
    filtered = raw.dropna(subset=["delivered"])
    Path("data/processed").mkdir(parents=True, exist_ok=True)
    filtered.to_csv("data/processed/shipments_clean.csv", index=False)
    return filtered
