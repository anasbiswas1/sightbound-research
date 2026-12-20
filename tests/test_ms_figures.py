"""Tests for the manuscript figures (notebook 18): every figure is drawn from the committed reports, at 600 dpi or more
at its printed width, as an RGB image, with no overlapping labels and lettering of 8 pt or more."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import config  # noqa: E402
import ms_figures as M  # noqa: E402

PRINTED = {"F01_framework": 6.3, "F02_mechanism": 6.3, "F03_monitor": 6.3, "F04_failure_rate": 6.3,
           "F05_calibration": 5.6, "F06_change_rate": 5.6, "F07_value_energy": 6.3, "F08_tighter_bounds": 6.3,
           "F09_note_cost": 4.4, "F10_stress3": 6.3, "F11_timeline": 6.3, "F12_thin_audit": 6.3, "F13_px4": 5.0}


def test_lettering_at_least_8pt():
    let = M.lettering()
    assert let["explanatory_min_pt"] >= 8.0 and let["result_min_pt"] >= 8.0


def test_all_figures_from_reports(tmp_path):
    from PIL import Image
    M.OVERLAPS.clear()
    made = M.make_all(config.REPORTS, tmp_path)
    assert made["px4_mission"].startswith("A1_") and made["px4_mission"].endswith("_SB")
    for key, inches in PRINTED.items():
        im = Image.open(made[key])
        assert im.mode == "RGB", key
        assert im.size[0] / inches >= 599, key                      # 600 dpi at the printed width
    assert not any(M.OVERLAPS.values()), {k: v for k, v in M.OVERLAPS.items() if v}
