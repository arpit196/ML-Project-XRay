# Function and notebook guide: example_project

> Static source documentation only. A missing docstring is replaced by an explicitly labeled name/call-based description, not a claim about runtime behaviour.

## Project at a glance

- 2 notebook(s), 2 Python script(s).
- **Notebooks:** `notebooks/01_explore.ipynb` — Review source dataset and basic quality checks.; `notebooks/02_model.ipynb` — Explore model training inputs.
- **Cross-file workflow:** `scripts/preprocess.py` → `data/processed/shipments_clean.csv` → `notebooks/02_model.ipynb`; `scripts/preprocess.py` → `data/processed/shipments_clean.csv` → `scripts/train.py`; `data/raw/shipments.csv` → `notebooks/01_explore.ipynb, scripts/preprocess.py` (input; producer not statically identified); `scripts/train.py` → `models/delivery_model.joblib` (output; no reader statically identified)

## `notebooks/01_explore.ipynb`

**Overall purpose:** Review source dataset and basic quality checks.

**Local LLM explanation (unverified):** This Jupyter Notebook is designed to explore and clean shipment data. It starts by loading the raw shipment data from a CSV file, then cleans the data by removing rows with missing values in the 'delivered' column. The notebook calculates the total number of clean rows and provides a preview of the first three rows of the cleaned data.

**Notebook sections:** `Explore shipment data`
**Code blocks detected:** 3
See the [cell-by-cell analysis](cells.md).

**Data inputs:** `data/raw/shipments.csv`
**Outputs:** None inferred

No function definitions detected in statically parseable code.

## `notebooks/02_model.ipynb`

**Overall purpose:** Explore model training inputs.

**Local LLM explanation (unverified):** This notebook is designed to load and preprocess data for a model training and evaluation process. It reads a CSV file containing shipment data, selects relevant features, and prints the number of features and the length of the target variable.

**Notebook sections:** `Train and evaluate`
**Code blocks detected:** 3
See the [cell-by-cell analysis](cells.md).

**Data inputs:** `data/processed/shipments_clean.csv`
**Outputs:** None inferred

No function definitions detected in statically parseable code.

## `scripts/preprocess.py`

**Overall purpose:** A simple sample project file. Not executed by the scanner.

**Local LLM explanation (unverified):** This Python script, `preprocess.py`, is designed to clean and process shipment data. It reads a CSV file containing shipment records from the `data/raw` directory, cleans the data by removing rows with missing values in the 'delivered' column, and then saves the cleaned data to a new CSV file in the `data/processed` directory. The script uses the `pandas` library for data manipulation and the `pathlib` library to handle file paths.

**Data inputs:** `data/raw/shipments.csv`
**Outputs:** `data/processed/shipments_clean.csv`

### `clean_shipments` (line 6)

```python
def clean_shipments()
```

Likely purpose: clean shipments (inferred from name; not independently verified). Observable operations: loads input data, cleans or filters records, saves output files. Key calls: Path(), filtered.to_csv(), mkdir(), pd.read_csv(), raw.dropna().

- **Reads:** `data/raw/shipments.csv`
- **Writes:** `data/processed/shipments_clean.csv`
- **Calls:** `Path`, `filtered.to_csv`, `mkdir`, `pd.read_csv`, `raw.dropna`

## `scripts/train.py`

**Overall purpose:** Fake training script to demonstrate static reads and model artifact writes.

**Local LLM explanation (unverified):** This Python script, `train.py`, is designed to train a logistic regression model to predict whether shipments are delivered based on the distance in kilometers. The script reads a CSV file containing shipment data, extracts features and labels, fits a logistic regression model to the data, and saves the trained model to a file using the joblib library. The script assumes that the CSV file is located in the 'data/processed' directory and that the model is saved in the 'models' directory.

**Data inputs:** `data/processed/shipments_clean.csv`
**Outputs:** `models/delivery_model.joblib`

### `train_model` (line 7)

```python
def train_model()
```

Likely purpose: train model (inferred from name; not independently verified). Observable operations: loads input data, fits a model or transformer, saves output files. Key calls: LogisticRegression(), fit(), joblib.dump(), pd.read_csv().

**Local LLM explanation (unverified):** This function trains a logistic regression model to predict whether shipments are delivered based on the distance in kilometers. It reads a CSV file containing shipment data, extracts features and labels, fits a logistic regression model to the data, and saves the trained model to a file using joblib. The function assumes that the CSV file is located in the 'data/processed' directory and that the model is saved in the 'models' directory.}

- **Reads:** `data/processed/shipments_clean.csv`
- **Writes:** `models/delivery_model.joblib`
- **Calls:** `LogisticRegression`, `fit`, `joblib.dump`, `pd.read_csv`

## Important limitations

- Static function explanations come from docstrings or heuristics based on names and calls. Optional LLM explanations may also be mistaken, so verify them against source.
- Function and notebook I/O is limited to statically detectable, literal paths.
- Notebook function locations now refer to original 1-based notebook cell indices; cell dependency edges are inferred from saved source order only.
- Dynamic imports, execution order, hidden kernel state and actual reproducibility are not verified.
