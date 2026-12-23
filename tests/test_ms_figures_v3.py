"""Tests for the manuscript figures of the final study (notebook 24): drawn from the committed reports of notebooks 20
to 23, at 600 dpi or more at the printed width, as RGB images, with no overlapping labels."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import config  # noqa: E402
import ms_figures as M  # noqa: E402

PRINTED = {"F01_framework": 6.3, "F02_mechanism": 6.3, "F03_recourse": 6.3, "F04_monitor": 6.3,
           "F05_failure_rate": 6.3, "F06_calibration": 5.6, "F07_calibration_value": 6.3, "F08_recourse_gain": 5.6,
           "F09_change_rate": 5.6, "F10_value_energy": 6.3, "F11_note_cost": 4.4, "F12_stress": 6.3,
           "F13_timeline": 6.3, "F14_thin_audit": 6.3, "F15_px4": 5.0}
NEEDED = ("20_values.csv", "20_leads.csv", "20_claims.json", "20_c8.csv", "20_note_cost.csv", "21_stress5.csv",
          "21_stress5_epochs.csv", "21_stress6.csv")


@pytest.mark.skipif(not all((config.REPORTS / f).exists() for f in NEEDED), reason="final-study reports not present")
def test_final_figures_from_reports(tmp_path):
    from PIL import Image
    M.OVERLAPS.clear()
    made = M.make_all_v3(config.REPORTS, tmp_path)
    for key, inches in PRINTED.items():
        if key not in made:
            assert key == "F15_px4"                                 # drawn once notebook 23 has run
            continue
        im = Image.open(made[key])
        assert im.mode == "RGB", key
        assert im.size[0] / inches >= 599, key                      # 600 dpi at the printed width
    assert not any(M.OVERLAPS.values()), {k: v for k, v in M.OVERLAPS.items() if v}
