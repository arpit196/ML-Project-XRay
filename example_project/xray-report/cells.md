# Notebook cells and inferred dataflow: example_project

> **Static saved-order analysis, not runtime evidence.** Links indicate where a later cell uses a variable defined in an earlier cell in the notebook file. Re-executing cells out of order, conditional branches and dynamic variables can invalidate these links. Local LLM prose is unverified.

## `notebooks/01_explore.ipynb`

**Notebook-level LLM explanation:** This Jupyter Notebook is designed to explore and clean shipment data. It starts by loading the raw shipment data from a CSV file, then cleans the data by removing rows with missing values in the 'delivered' column. The notebook calculates the total number of clean rows and provides a preview of the first three rows of the cleaned data.

```mermaid
%%{init: {"themeVariables": {"fontSize": "21px"}, "flowchart": {"nodeSpacing": 70, "rankSpacing": 85}}}%%
flowchart TB
  c2["Cell 2: Explore shipment data"]
  c3["Cell 3: Explore shipment data"]
  c4["Cell 4: Explore shipment data"]
  c2 -->|raw| c3
  c3 -->|clean, total_rows| c4
```

- Cell 2: Loads data/raw/shipments.csv (score 1/10; no model call)
- Cell 3: Cleans or filters data (score 0/10; no model call)
- Cell 4: Defines preview (score 0/10; no model call)
## `notebooks/02_model.ipynb`

**Notebook-level LLM explanation:** This notebook is designed to load and preprocess data for a model training and evaluation process. It reads a CSV file containing shipment data, selects relevant features, and prints the number of features and the length of the target variable.

```mermaid
%%{init: {"themeVariables": {"fontSize": "21px"}, "flowchart": {"nodeSpacing": 70, "rankSpacing": 85}}}%%
flowchart TB
  c2["Cell 2: Train and evaluate"]
  c3["Cell 3: Train and evaluate"]
  c4["Cell 4: Train and evaluate"]
  c2 -->|clean| c3
  c3 -->|features, target| c4
```

- Cell 2: Loads data/processed/shipments_clean.csv (score 1/10; no model call)
- Cell 3: Selects or indexes data (score 0/10; no model call)
- Cell 4: Calls len, print (score 0/10; no model call)
## Interpretation

No code was executed. The LLM does not establish run order, function side effects, inferred variable values, or reproducibility.
