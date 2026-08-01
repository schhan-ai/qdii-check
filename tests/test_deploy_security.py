from __future__ import annotations

import re
import unittest
from pathlib import Path


class DeploySecurityTests(unittest.TestCase):
    def test_railway_upload_excludes_local_data_and_secrets(self):
        ignore = Path(".railwayignore").read_text(encoding="utf-8")
        for pattern in ["data/", ".git/", ".env", ".env.*", "*.log", "tests/"]:
            self.assertIn(pattern, ignore)

    def test_gitignore_excludes_local_data_and_agent_metadata(self):
        ignore = Path(".gitignore").read_text(encoding="utf-8")
        for pattern in ["data/", ".agents/", ".codex/", ".env", "*.log"]:
            self.assertIn(pattern, ignore)

    def test_no_actual_secret_literals_in_deployable_sources(self):
        deployable_files = [
            *Path("qdii_alert").glob("*.py"),
            Path("Procfile"),
            Path("requirements.txt"),
            Path("render.yaml"),
            Path("README.md"),
        ]
        content = "\n".join(path.read_text(encoding="utf-8", errors="ignore") for path in deployable_files)
        self.assertIsNone(re.search(r"SCT[A-Za-z0-9_-]{8,}", content))
        self.assertNotIn("schhan", content)

    def test_github_pages_workflow_is_static_and_secret_free(self):
        workflow = Path(".github/workflows/publish-pages.yml").read_text(encoding="utf-8")
        self.assertIn("QDII_NOTIFY_CHANNEL: none", workflow)
        self.assertIn("--notify-channel none", workflow)
        self.assertIn("path: data/web", workflow)
        self.assertIn("contents: read", workflow)
        self.assertIn("pages: write", workflow)
        self.assertIn("id-token: write", workflow)
        self.assertNotRegex(workflow, r"SCT[A-Za-z0-9_-]{8,}")
        self.assertNotIn("SERVERCHAN_SENDKEY", workflow)


if __name__ == "__main__":
    unittest.main()
