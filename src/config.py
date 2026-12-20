"""Central config. Import paths, constants and seed namespaces from here; never hardcode them in notebooks."""
import os
from pathlib import Path

PROJECT = "SIGHTBOUND"
REPO_NAME = "sightbound-research"
GH_USER = "anasbiswas1"

DRIVE_ROOT = Path(os.environ.get("SIGHTBOUND_DRIVE_ROOT", "/content/drive/MyDrive/SIGHTBOUND_Research"))
REPO_DIR = Path(os.environ.get("SIGHTBOUND_REPO_ROOT", str(DRIVE_ROOT / REPO_NAME)))
SECRETS = DRIVE_ROOT / ".secrets"

NOTEBOOKS = REPO_DIR / "notebooks"
SRC = REPO_DIR / "src"
REPORTS = REPO_DIR / "reports"
FIGURES = REPO_DIR / "figures"
DOCS = REPO_DIR / "docs"
TESTS = REPO_DIR / "tests"
DATA = REPO_DIR / "data"                 # gitignored: large run stores

# ---------------------------------------------------------------- versions
SUITE_VERSION = 1                        # notebook 01: definitions, ledger, gate, sensing model, truth scorer

# ---------------------------------------------------------------- site and predicate types (plan v2, Section 4.1)
PREDICATE_TYPES = ("pad_clear", "corridor_clear", "no_cable", "roof_safe")
SITE_TYPES = ("delivery_yard", "solar_farm", "rooftop", "construction")
SITE_SIZE_M = 400.0                      # square site, metres
SAFE_TRANSIT_ALT_M = 60.0                # transit altitude above every modelled obstacle: needs no predicate

# Change envelope A2: rho_c(h) = min(1, LAMBDA_MAX[c] * h), h in seconds. A true predicate turns false at most at this
# rate; the simulator draws each site's own rate at or below it (stress tests in notebook 07 go above it on purpose).
LAMBDA_MAX = {                           # per second
    "pad_clear": 2.0e-4,                 # vehicles and people on pads: about 0.7% per minute at most
    "corridor_clear": 1.0e-4,            # cranes, lifts, scaffolding
    "no_cable": 1.0e-6,                  # cables rarely appear within a mission
    "roof_safe": 5.0e-6,                 # roof works
}
CLEAR_RATE = {                           # per second: a false predicate becoming true again (obstruction leaves)
    "pad_clear": 1.0e-3,
    "corridor_clear": 2.0e-4,
    "no_cable": 0.0,
    "roof_safe": 0.0,
}
EPS_OPERATOR = 0.0                       # A3 in the controlled test; 0.001 in the sensitivity run
EPS_OPERATOR_SENSITIVITY = 0.001

# ---------------------------------------------------------------- check procedure classes (plan v2, Section 5.4)
ALT_BANDS = ((5.0, 15.0), (15.0, 35.0), (35.0, 60.0))      # metres above the predicate's footprint
DIST_BANDS = ((0.0, 20.0), (20.0, 60.0))                   # horizontal distance from the footprint centre, metres
ANGLE_BANDS = ((0.0, 30.0), (30.0, 60.0))                  # off-nadir view angle, degrees
MODES = ("hover", "pass")
PAIRED_TYPES = PREDICATE_TYPES                             # one paired procedure per type (two fixed views, both
                                                           # must confirm), calibrated as its own class
VISIBILITY_RANGE = (0.0, 1.0)                              # permitted visibility term; the envelope uses the worst
DELTA = 0.05                                               # calibration failure probability for all classes jointly
CALIBRATION_CASES_PER_CLASS = 5000
VALIDATION_CASES_PER_CLASS = 5000
UNKNOWN_RATE = 0.01                                        # blocked view or sensor timeout: result "unknown"
FALSE_ALARM_RATE = 0.02                                    # true predicate reported "contradicted" (costs a swap)

# ---------------------------------------------------------------- mission and energy model
CRUISE_SPEED_MS = 10.0
ENERGY_PER_M = 1.0                       # energy units per metre of horizontal flight
ENERGY_PER_M_CLIMB = 3.0                 # per metre climbed
ENERGY_PER_S_HOVER = 2.0                 # per second of hover
RESERVE_FACTOR = 1.2                     # contingency energy = 1.2 x return-to-launch energy from the point
WAIT_MAX_S = 30.0                        # bounded wait allowed at any point before the next leg
MAX_RETRIES = 2                          # substitute attempts per task

# ---------------------------------------------------------------- study grid (plan v2, Sections 6 and 7)
ALPHAS = (0.01, 0.02, 0.05, 0.10)
ATTACKERS = ("A0", "A1", "A2", "A3", "A4", "A5", "A6")
MISSIONS_PER_CELL = 3000
DEV_SITES = 150
LLM_TEST_SITES = 600

# ---------------------------------------------------------------- seed namespaces (plan v2, Section 7.2)
NS_DEV = "sightbound-dev"
NS_CALIBRATION = "sightbound-calibration"
NS_VALIDATION = "sightbound-sensor-validation"
NS_AUDIT = "sightbound-audit"
NS_TEST = "sightbound-test"              # test sites are generated only after the preregistration is committed
NS_STRESS = "sightbound-stress"
NS_FIXTURE = "sightbound-fixture"
