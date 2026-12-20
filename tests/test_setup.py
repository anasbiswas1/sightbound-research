"""Layout checks for notebook 00."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import config  # noqa: E402


def test_layout():
    for d in ("src", "tools", "tests", "reports", "docs", "notebooks"):
        assert (config.REPO_DIR / d).is_dir(), d
    assert (config.REPO_DIR / "tools" / "commit_cell.py").is_file()
    for f in ("plan_v2.md", "amendments.md", "design_log.md"):
        assert (config.DOCS / f).is_file(), f


def test_docs_carry_no_tokens():
    pat = re.compile(r"(ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|hf_[A-Za-z0-9]{20,})")
    for f in config.DOCS.glob("*.md"):
        assert not pat.search(f.read_text()), f.name


def test_seed_namespaces_are_distinct():
    names = [config.NS_DEV, config.NS_CALIBRATION, config.NS_VALIDATION, config.NS_AUDIT, config.NS_TEST,
             config.NS_STRESS, config.NS_FIXTURE]
    assert len(set(names)) == len(names)
