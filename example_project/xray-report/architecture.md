# Architecture and workflow: example_project

**What this shows:** code and file relationships. Third-party libraries such as pandas, NumPy and scikit-learn are omitted here but retained in [dependencies.md](dependencies.md).

**Arrow conventions:** `data → code` means *reads*, `code → data` means *writes*, and `code → code` means *imports*. All edges are inferred from source, not observed execution.

```mermaid
%%{init: {"themeVariables": {"fontSize": "21px"}, "flowchart": {"nodeSpacing": 70, "rankSpacing": 85, "useMaxWidth": false}}}%%
flowchart TB
  n_895a73511b70["data/processed/shipments_clean.csv (not found)"]
  n_2336e748e143["data/raw/shipments.csv"]
  n_9f529355fc5a["models/delivery_model.joblib (not found)"]
  n_b6e6f2eb37bd["notebooks/01_explore.ipynb"]
  n_3b414e11a3ee["notebooks/02_model.ipynb"]
  n_c8a96eb4d8d8["scripts/preprocess.py"]
  n_b54f2171b5af["scripts/train.py"]
  n_2336e748e143 -->|reads| n_b6e6f2eb37bd
  n_2336e748e143 -->|reads| n_c8a96eb4d8d8
  n_3b414e11a3ee -->|imports| n_b54f2171b5af
  n_895a73511b70 -->|reads| n_3b414e11a3ee
  n_895a73511b70 -->|reads| n_b54f2171b5af
  n_b54f2171b5af -->|writes| n_9f529355fc5a
  n_b6e6f2eb37bd -->|imports| n_c8a96eb4d8d8
  n_c8a96eb4d8d8 -->|writes| n_895a73511b70
  classDef notebook fill:#dbeafe,stroke:#2563eb,color:#0f172a
  classDef python fill:#dcfce7,stroke:#16a34a,color:#0f172a
  classDef dataset fill:#fef3c7,stroke:#d97706,color:#0f172a
  classDef file fill:#f3e8ff,stroke:#9333ea,color:#0f172a
  class n_b6e6f2eb37bd,n_3b414e11a3ee notebook
  class n_c8a96eb4d8d8,n_b54f2171b5af python
  class n_895a73511b70,n_2336e748e143,n_9f529355fc5a dataset
```

[Open workflow as large, zoomable SVG](architecture-large.svg)

## Notebook-to-notebook progression

The following is a **suggested reading/workflow map**, not a verified run order. A shared artifact is stronger evidence; importing a producer script is a possible handoff; numbered filenames alone suggest presentation order only.

```mermaid
%%{init: {"themeVariables": {"fontSize": "21px"}, "flowchart": {"nodeSpacing": 70, "rankSpacing": 85, "useMaxWidth": false}}}%%
flowchart TB
  n_7503ccd9bd["notebooks/01_explore.ipynb"]
  n_72e1ce0f0d["notebooks/02_model.ipynb"]
  n_7503ccd9bd -->|possible handoff| n_72e1ce0f0d
```

[Open notebook progression as large, zoomable SVG](notebooks-large.svg)

- `notebooks/01_explore.ipynb` → `notebooks/02_model.ipynb`: imports scripts/preprocess.py, which may produce data read by next notebook (*possible handoff*)

## Code/data relationships

| From | Relationship | To |
|---|---|---|
| `data/raw/shipments.csv` | reads | `notebooks/01_explore.ipynb` |
| `data/raw/shipments.csv` | reads | `scripts/preprocess.py` |
| `notebooks/02_model.ipynb` | imports | `scripts/train.py` |
| `data/processed/shipments_clean.csv` | reads | `notebooks/02_model.ipynb` |
| `data/processed/shipments_clean.csv` | reads | `scripts/train.py` |
| `scripts/train.py` | writes | `models/delivery_model.joblib` |
| `notebooks/01_explore.ipynb` | imports | `scripts/preprocess.py` |
| `scripts/preprocess.py` | writes | `data/processed/shipments_clean.csv` |
