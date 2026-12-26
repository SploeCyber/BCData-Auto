"""Run verification and write one GitHub Actions summary."""
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from verify_releases import verify


def main():
    rows = []
    success = False
    try:
        # Keep simulated updater runs out of the workflow's output files.
        with patch.dict(os.environ):
            for name in ("GITHUB_STEP_SUMMARY", "GITHUB_OUTPUT"):
                os.environ.pop(name, None)
            suite = unittest.defaultTestLoader.discover("tests")
            total = suite.countTestCases()
            tests = unittest.TextTestRunner(verbosity=2).run(suite)
        if not total or not tests.wasSuccessful() or tests.skipped:
            rows.append(("Unit Tests", f"❌ {tests.testsRun} run, {len(tests.skipped)} skipped"))
            raise SystemExit("Unit tests failed or incomplete")
        rows.append(("Unit Tests", f"✅ {tests.testsRun}/{total}"))
        try:
            results = verify()
        except (Exception, SystemExit):
            rows.append(("Release Verification", "❌ See job log"))
            raise
        assets = [info for versions in results.values() for info in versions.values()]
        files = sum(info["files"] for info in assets)
        regions = ", ".join(sorted(cc.upper() for cc in results))
        rows.extend([
            ("Release Assets", f"✅ {len(assets)}/{len(assets)}"),
            ("SHA256 Integrity", "✅ Passed"),
            ("Files Verified", f"✅ {files:,}"),
            ("Regions", f"✅ {regions}"),
        ])
        success = True
    finally:
        icon = "✅" if success else "❌"
        lines = [f"## {icon} Verification Summary", "", "| Check | Result |", "|---|---|"]
        lines.extend(f"| {key} | {value} |" for key, value in rows)
        report = "\n".join(lines) + "\n"
        print(report)
        if path := os.getenv("GITHUB_STEP_SUMMARY"):
            with Path(path).open("a", encoding="utf-8") as summary:
                summary.write(report)


if __name__ == "__main__":
    main()
