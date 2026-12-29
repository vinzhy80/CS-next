import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.planning import create_plan
from engine.projects import create_project
from engine.quality_control import build_project_qc_report
from engine.workspaces import create_workspace


class ProjectQualityControlTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "workspaces"
        self.env = patch.dict(os.environ, {"CSNEXT_WORKSPACES_DIR": str(self.root)})
        self.env.start()
        self.workspace = create_workspace("QC Lab")
        self.project = create_project(self.workspace["id"], "QC Project")

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_report_combines_plan_and_explicit_manual_review_gates(self):
        create_plan(
            self.workspace["id"], self.project["id"],
            concept={"angle": "A clear, evidence-led angle"},
            script=[{"label": "Opening", "text": "A complete opening."}],
            scenes=[{"title": "Opening", "narration": "A complete opening.", "visual_direction": "A clear establishing shot", "duration_seconds": 5}],
        )
        report = build_project_qc_report(self.workspace["id"], self.project["id"])
        self.assertEqual(report["kind"], "csnext_project_qc_report")
        self.assertEqual(report["status"], "needs_owner_review")
        self.assertIn("workspace_dna", report["manual_checks_required"])
        self.assertIn("visual_quality", report["manual_checks_required"])
        self.assertTrue(report["id"])
        saved = self.root / self.workspace["id"] / "projects" / self.project["id"] / "qc_reports" / (report["id"] + ".json")
        self.assertTrue(saved.is_file())
        self.assertEqual(json.loads(saved.read_text(encoding="utf-8"))["id"], report["id"])

    def test_report_blocks_missing_plan_errors(self):
        report = build_project_qc_report(self.workspace["id"], self.project["id"])
        self.assertEqual(report["status"], "blocked")
        self.assertGreaterEqual(report["summary"]["errors"], 1)


if __name__ == "__main__":
    unittest.main()
