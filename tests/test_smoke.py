"""No external dependencies: unittest-based tests."""
import tempfile
import unittest
from pathlib import Path

from ml_xray.scanner import scan_project
from ml_xray.report import write_report


HERE = Path(__file__).resolve().parents[1]
EXAMPLE = HERE / "example_project"


class ProjectXRayTests(unittest.TestCase):
    def test_infers_cross_file_dataset_flow_and_package_imports(self):
        with tempfile.TemporaryDirectory() as temp:
            result = scan_project(EXAMPLE, Path(temp))
            self.assertEqual(len(result["files"]), 4)
            by_path = {record["path"]: record for record in result["files"]}
            self.assertIn("data/raw/shipments.csv", by_path["scripts/preprocess.py"]["reads"])
            self.assertIn("data/processed/shipments_clean.csv", by_path["scripts/preprocess.py"]["writes"])
            self.assertIn("data/processed/shipments_clean.csv", by_path["scripts/train.py"]["reads"])
            self.assertIn("models/delivery_model.joblib", by_path["scripts/train.py"]["writes"])
            self.assertIn("scripts/preprocess.py", by_path["notebooks/01_explore.ipynb"]["local_imports"])
            self.assertIn("pandas", result["third_party_imports"])
            self.assertEqual(result["potentially_undeclared"], [])

    def test_report_writes_markdown_and_json_without_execution(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            result = scan_project(EXAMPLE, output)
            write_report(result, output)
            self.assertTrue((output / "architecture.md").exists())
            self.assertIn("```mermaid", (output / "architecture.md").read_text())
            self.assertIn("shipments_clean.csv", (output / "overview.md").read_text())
            self.assertTrue((output / "report.json").exists())


class DocumentationAndFlowTests(unittest.TestCase):
    def test_function_docs_and_clean_architecture_diagram(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = scan_project(EXAMPLE, Path(tmp))
            write_report(result, Path(tmp))
            docs = (Path(tmp) / "functions.md").read_text()
            arch = (Path(tmp) / "architecture.md").read_text()
            deps = (Path(tmp) / "dependencies.md").read_text()
            self.assertIn("def clean_shipments()", docs)
            self.assertIn("Likely purpose: clean shipments", docs)
            self.assertIn("data/processed/shipments_clean.csv", docs)
            self.assertIn("2 notebook(s), 2 Python script(s)", docs)
            self.assertIn("possible handoff", arch)
            self.assertNotIn('classDef package', arch)
            self.assertNotIn('pandas', arch.replace("pandas, NumPy and scikit-learn", ""))
            self.assertIn("pandas", deps)

    def test_explicit_notebook_handoff_and_docstring(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "notebooks").mkdir()
            def notebook(src):
                return {"cells": [{"cell_type": "code", "source": [src]}], "metadata": {}}
            (root / "notebooks/01_prepare.ipynb").write_text(json.dumps(notebook(
                'import pandas as pd\npd.DataFrame().to_csv("intermediate.csv")\n')))
            (root / "notebooks/02_analyse.ipynb").write_text(json.dumps(notebook(
                'import pandas as pd\ndf = pd.read_csv("intermediate.csv")\n')))
            (root / "helper.py").write_text(
                'class Utils:\n'
                '    def calculate(self, number: int) -> int:\n'
                '        """Return the number plus one."""\n'
                '        return number + 1\n')
            out = root / "xray-report"
            data = scan_project(root, out)
            write_report(data, out)
            self.assertTrue(any(e["kind"] == "shared_artifact" for e in data["notebook_flow"]))
            doc = (out / "functions.md").read_text()
            self.assertIn("Utils.calculate", doc)
            self.assertIn("def calculate(self, number: int) -> int", doc)
            self.assertIn("Return the number plus one.", doc)
            self.assertIn("shared data", (out / "architecture.md").read_text())

    def test_numbered_notebooks_are_labeled_suggested_only(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "notebooks").mkdir()
            for name in ("01_first.ipynb", "02_second.ipynb"):
                (root / "notebooks" / name).write_text(json.dumps({"cells": [], "metadata": {}}))
            data = scan_project(root, root / "xray-report")
            self.assertEqual(data["notebook_flow"][0]["kind"], "filename_order")
            self.assertIn("Suggested reading order", data["notebook_flow"][0]["reason"])


if __name__ == "__main__":
    unittest.main()


class LocalLLMTests(unittest.TestCase):
    def test_mocked_ollama_explanations_without_model_install(self):
        from unittest.mock import patch
        from ml_xray.llm import enrich_report

        prompts = []
        def model_stub(prompt, **kwargs):
            prompts.append(prompt)
            if '"project_summary"' in prompt:
                return {"project_summary": "This project prepares data and trains a model."}
            if '"function_explanation"' in prompt:
                return {"function_explanation": "Reads shipment data and writes the cleaned CSV."}
            if '"cell_explanation"' in prompt:
                return {"cell_explanation": "This cell transforms values defined in earlier cells."}
            if '"file_summary"' in prompt:
                return {"file_summary": "This file is one step of the ML workflow."}
            return {}

        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            data = scan_project(EXAMPLE, output)
            with patch("ml_xray.llm._ask_ollama", side_effect=model_stub):
                enrich_report(data, EXAMPLE, model="fake-model", min_complexity=0)
            write_report(data, output)
            functions = (output / "functions.md").read_text()
            overview = (output / "overview.md").read_text()
            cells = (output / "cells.md").read_text()
            self.assertIn("Reads shipment data", functions)
            self.assertIn("This project prepares data", overview)
            self.assertIn("This cell transforms", cells)
            self.assertEqual(data["llm_warnings"], [])
            # A function is explained before its containing file, cells before notebook.
            self.assertLess(next(i for i,p in enumerate(prompts) if '"function_explanation"' in p),
                            next(i for i,p in enumerate(prompts) if '"file_summary"' in p and 'scripts/' in p))
            self.assertLess(next(i for i,p in enumerate(prompts) if '"cell_explanation"' in p),
                            next(i for i,p in enumerate(prompts) if '"file_summary"' in p and 'notebooks/' in p))
            self.assertIn('earlier_summary', next(p for p in prompts if '"cell_explanation"' in p and '"earlier_summary"' in p))

    def test_blocks_remote_ollama_endpoint(self):
        from ml_xray.llm import LocalLLMError, enrich_report
        with tempfile.TemporaryDirectory() as temp:
            data = scan_project(EXAMPLE, Path(temp))
            with self.assertRaises(LocalLLMError):
                enrich_report(data, EXAMPLE, base_url="https://external-llm.example")

    def test_mermaid_uses_bigger_fonts_and_full_size_svg_when_available(self):
        import shutil
        with tempfile.TemporaryDirectory() as temp:
            data = scan_project(EXAMPLE, Path(temp))
            write_report(data, Path(temp))
            mermaid = (Path(temp) / "architecture.md").read_text()
            self.assertIn('"fontSize": "21px"', mermaid)
            self.assertIn("flowchart TB", mermaid)
            if shutil.which("dot"):
                self.assertTrue((Path(temp) / "architecture-large.svg").exists())
                self.assertIn("Open workflow as large", mermaid)


class CellLineageTests(unittest.TestCase):
    def test_saved_order_cell_lineage_and_no_library_clutter(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            notebook = {"cells": [
                {"cell_type": "markdown", "source": ["# Experiment"], "metadata": {}},
                {"cell_type": "code", "source": ['import pandas as pd\ndf = pd.read_csv("input.csv")'], "metadata": {}},
                {"cell_type": "code", "source": ['clean = df.dropna()'], "metadata": {}},
                {"cell_type": "code", "source": ['model = train(clean)'], "metadata": {}},
                {"cell_type": "code", "source": ['score = evaluate(model, clean)'], "metadata": {}},
            ], "metadata": {}}
            (root / 'train.ipynb').write_text(json.dumps(notebook))
            data = scan_project(root, root / 'xray-report')
            cells = data['files'][0]['cells']
            self.assertEqual([c['cell'] for c in cells], [2, 3, 4, 5])
            self.assertEqual(cells[1]['depends_on'], [{'cell': 2, 'symbols': ['df']}])
            self.assertEqual(cells[2]['depends_on'], [{'cell': 3, 'symbols': ['clean']}])
            self.assertEqual(cells[3]['depends_on'], [
                {'cell': 3, 'symbols': ['clean']},
                {'cell': 4, 'symbols': ['model']},
            ])
            self.assertNotIn('pd', str(cells[1]['depends_on']))
            write_report(data, root / 'xray-report')
            doc = (root / 'xray-report/cells.md').read_text()
            self.assertIn('c3 -->|clean| c4', doc)
            self.assertIn('c4 -->|model| c5', doc)
            self.assertIn('not runtime evidence', doc)

    def test_does_not_visit_function_body_as_executed_cell(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nb = {"cells": [{"cell_type": "code", "source": [
                'def f():\n    return unknown_value\nx = 2\n'
            ], "metadata": {}}, {"cell_type": "code", "source": ['z = f()'], "metadata": {}}]}
            (root / 'demo.ipynb').write_text(json.dumps(nb))
            cells = scan_project(root, root / 'xray-report')['files'][0]['cells']
            self.assertNotIn('unknown_value', cells[0]['uses'])
            self.assertEqual(cells[1]['depends_on'], [{'cell': 1, 'symbols': ['f']}])


class SelectiveIntelligenceTests(unittest.TestCase):
    def test_complexity_scores_skip_simple_filters_and_select_ml(self):
        from ml_xray.selective import score_code
        simple, _ = score_code("df = df[df.age > 25]")
        read, _ = score_code("df = pd.read_csv('data.csv')", file_reads=["data.csv"])
        training, why = score_code("for epoch in range(epochs):\n    loss.backward()\n    optimizer.step()")
        groupby, _ = score_code("summary = df.groupby('region').agg({'revenue': 'sum'}).merge(other)")
        self.assertLess(simple, 5)
        self.assertLess(read, 5)
        self.assertGreaterEqual(training, 5)
        self.assertGreaterEqual(groupby, 5)
        self.assertTrue(any("model" in reason for reason in why))

    def test_only_selected_cells_call_ollama_and_keep_skipped_context(self):
        import json
        from unittest.mock import patch
        from ml_xray.llm import enrich_report
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            notebook = {"cells": [
                {"cell_type": "code", "source": "import pandas as pd\ndf = pd.read_csv('train.csv')"},
                {"cell_type": "code", "source": "df = df[df.age > 25]"},
                {"cell_type": "code", "source": "model = Model()\nfor epoch in range(epochs):\n    loss = model(df)\n    loss.backward()\n    optimizer.step()"},
                {"cell_type": "code", "source": "print(model)"},
            ], "metadata": {}}
            (root / "experiment.ipynb").write_text(json.dumps(notebook))
            result = scan_project(root, root / "xray-report")
            prompts = []
            def reply(prompt, **kwargs):
                prompts.append(prompt)
                if '"cell_explanation"' in prompt:
                    return {"cell_explanation": "A training loop updates the model."}
                if '"file_summary"' in prompt:
                    return {"file_summary": "Notebook loads, filters and trains."}
                if '"project_summary"' in prompt:
                    return {"project_summary": "Project overview."}
                return {"function_explanation": "Model component."}
            with patch("ml_xray.llm._ask_ollama", side_effect=reply):
                enrich_report(result, root, model="fake-model", min_complexity=5)
            cells = result['files'][0]['cells']
            self.assertEqual([c['cell'] for c in cells if c['explanation_status']=='explained'], [3])
            self.assertEqual(len([p for p in prompts if '"cell_explanation"' in p]), 1)
            self.assertIn('earlier_summary', next(p for p in prompts if '"cell_explanation"' in p))
            self.assertIn('Filters data using a condition', prompts[-2])  # notebook summary context
            write_report(result, root / "xray-report")
            doc = (root / 'xray-report/cells.md').read_text()
            self.assertIn('no model call', doc)
            self.assertIn('A training loop updates the model.', doc)
