"""Fake training script to demonstrate static reads and model artifact writes."""
import pandas as pd
import joblib
from sklearn.linear_model import LogisticRegression


def train_model():
    train = pd.read_csv("data/processed/shipments_clean.csv")
    X = train[["distance_km"]]
    y = train["delivered"]
    model = LogisticRegression().fit(X, y)
    joblib.dump(model, "models/delivery_model.joblib")
