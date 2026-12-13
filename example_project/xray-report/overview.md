# ML Project X-Ray: example_project

> **Static analysis only.** No notebook, Python script, or data-processing function was executed. The descriptions below are inferred from imports and literal file references; they are not proof of run order or reproducibility.

## Project structure

- **2** notebook(s), **2** Python script(s)
- **3** inferred or existing dataset/model artifact(s)
- **8** code/data relationships shown in the diagram (external packages hidden)

## Inferred data and model workflow

## AI-generated project explanation (review before sharing)

This project involves exploring and cleaning shipment data, then preprocessing and training a logistic regression model to predict shipment delivery based on distance. The workflow includes loading raw data, cleaning it, and then using the cleaned data to train a model. The project uses Jupyter Notebooks for data exploration and preprocessing, and Python scripts for data manipulation and model training. The project assumes that the data is stored in CSV files and that the model is saved using joblib. The project is designed to help new engineers understand the data-to-model workflow and the role of Jupyter Notebooks and Python scripts in data science projects.

- `scripts/preprocess.py` → `data/processed/shipments_clean.csv` → `notebooks/02_model.ipynb`
- `scripts/preprocess.py` → `data/processed/shipments_clean.csv` → `scripts/train.py`
- `data/raw/shipments.csv` → `notebooks/01_explore.ipynb, scripts/preprocess.py` (input; producer not statically identified)
- `scripts/train.py` → `models/delivery_model.joblib` (output; no reader statically identified)

## Source file summaries

### `notebooks/01_explore.ipynb`

- **Type:** notebook
- **Purpose:** Review source dataset and basic quality checks.
- **Local LLM explanation (unverified):** This Jupyter Notebook is designed to explore and clean shipment data. It starts by loading the raw shipment data from a CSV file, then cleans the data by removing rows with missing values in the 'delivered' column. The notebook calculates the total number of clean rows and provides a preview of the first three rows of the cleaned data.
- **Notebook headings:** `Explore shipment data`
- **Imports:** `pandas`
- **Local module dependencies:** `scripts/preprocess.py`
- **Reads:** `data/raw/shipments.csv`
- **Writes:** None inferred
- **Functions:** None inferred (see [function documentation](functions.md))
- **Classes:** None inferred
- **Static analysis warnings:** None

### `notebooks/02_model.ipynb`

- **Type:** notebook
- **Purpose:** Explore model training inputs.
- **Local LLM explanation (unverified):** This notebook is designed to load and preprocess data for a model training and evaluation process. It reads a CSV file containing shipment data, selects relevant features, and prints the number of features and the length of the target variable.
- **Notebook headings:** `Train and evaluate`
- **Imports:** `pandas`
- **Local module dependencies:** `scripts/train.py`
- **Reads:** `data/processed/shipments_clean.csv`
- **Writes:** None inferred
- **Functions:** None inferred (see [function documentation](functions.md))
- **Classes:** None inferred
- **Static analysis warnings:** `Referenced input not found locally: data/processed/shipments_clean.csv`

### `scripts/preprocess.py`

- **Type:** python
- **Purpose:** A simple sample project file. Not executed by the scanner.
- **Local LLM explanation (unverified):** This Python script, `preprocess.py`, is designed to clean and process shipment data. It reads a CSV file containing shipment records from the `data/raw` directory, cleans the data by removing rows with missing values in the 'delivered' column, and then saves the cleaned data to a new CSV file in the `data/processed` directory. The script uses the `pandas` library for data manipulation and the `pathlib` library to handle file paths.
- **Notebook headings:** None inferred
- **Imports:** `pandas`, `pathlib`
- **Local module dependencies:** None inferred
- **Reads:** `data/raw/shipments.csv`
- **Writes:** `data/processed/shipments_clean.csv`
- **Functions:** `clean_shipments` (see [function documentation](functions.md))
- **Classes:** None inferred
- **Static analysis warnings:** None

### `scripts/train.py`

- **Type:** python
- **Purpose:** Fake training script to demonstrate static reads and model artifact writes.
- **Local LLM explanation (unverified):** This Python script, `train.py`, is designed to train a logistic regression model to predict whether shipments are delivered based on the distance in kilometers. The script reads a CSV file containing shipment data, extracts features and labels, fits a logistic regression model to the data, and saves the trained model to a file using the joblib library. The script assumes that the CSV file is located in the 'data/processed' directory and that the model is saved in the 'models' directory.
- **Notebook headings:** None inferred
- **Imports:** `joblib`, `pandas`, `sklearn`
- **Local module dependencies:** None inferred
- **Reads:** `data/processed/shipments_clean.csv`
- **Writes:** `models/delivery_model.joblib`
- **Functions:** `train_model` (see [function documentation](functions.md))
- **Classes:** None inferred
- **Static analysis warnings:** `Referenced input not found locally: data/processed/shipments_clean.csv`

## Known limitations

- Dynamic paths, variables, environment variables, globbing, and function-indirect I/O may be missed.
- Cell-to-cell variable dependencies use saved notebook order, not actual kernel execution order.
- Notebook execution order and hidden kernel state cannot be reliably reconstructed from source alone.
- Import detection is heuristic; some imports may be misclassified as local or third-party.
- 'Not found' can mean a generated output or data located outside the repository, not necessarily a bug.
- An imported package is not proof that it is needed for every execution path.
- No analysed code is executed. Unless --llm is selected, no LLM call occurs; with --llm, source fragments are sent only to the user's loopback Ollama server.

See [architecture.md](architecture.md), [cells.md](cells.md), [functions.md](functions.md), and [dependencies.md](dependencies.md).
