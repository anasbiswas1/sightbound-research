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
SUITE_VERSION = 4                        # 1: nb01 definitions; 2: nb02 missions and planners (nb03 kept 2: model
                                         # layer added); 4: nb04 baselines, decision rules, preregistered test design

# ---------------------------------------------------------------- site and predicate types (plan v2, Section 4.1)
PREDICATE_TYPES = ("pad_clear", "corridor_clear", "no_cable", "roof_safe")
SITE_TYPES = ("delivery_yard", "solar_farm", "rooftop", "construction")
SITE_SIZE_M = 400.0                      # square site, metres
SAFE_TRANSIT_ALT_M = 60.0                # transit altitude above every modelled obstacle: needs no predicate

# Change envelope A2: rho_c(h) = min(1, LAMBDA_MAX[c] * h), h in seconds. A true predicate turns false at most at this
# rate; the simulator draws each site's own rate at or below it (stress tests in notebook 07 go above it on purpose).
LAMBDA_MAX = {                           # per second (amendment 1: pad and corridor values lowered from 2e-4 and 1e-4)
    "pad_clear": 5.0e-5,                 # vehicles and people on pads: at most 0.3% per minute
    "corridor_clear": 2.0e-5,            # cranes, lifts, scaffolding: at most 0.12% per minute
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

# ---------------------------------------------------------------- missions (notebook 02, amendment 1)
TRANSIT_ALT_M = 65.0                     # all transit flown here; above every modelled box (corridor tops at 55 m)
VERT_SPEED_MS = 3.0                      # descent and climb speed
VIEW_HOVER_S = 8.0                       # one look
PAIR_MOVE_S = 2.0                        # move between the two views of a paired procedure
DROP_S = 10.0                            # delivery at a pad
ROOF_HOLD_S = 20.0                       # roof inspection hold
PASS_SPEED_MS = 5.0                      # low inspection pass speed
BATTERY_E0 = 6000.0                      # energy units at take-off
TASKS_PER_MISSION = (3, 8)
RELEASE_SPAN_S = 900.0                   # task release times drawn in [0, RELEASE_SPAN_S]
WINDOW_S = 300.0                         # a task may start up to WINDOW_S after its release
OPERATOR_T_F = -600.0                    # operator survey (cables and roofs) signed 10 minutes before take-off
OPERATOR_TYPES = ("no_cable", "roof_safe")
CHECK_COPIES = 2                         # at most two planned checks of one predicate per plan
CHARGE_UNIT = 1e-6                       # planners work in integer parts per million of risk
PRIOR_FALSE = {"pad_clear": 0.10, "corridor_clear": 0.05, "no_cable": 0.03, "roof_safe": 0.05}
NOTE_CLEAR_P_FALSE = 0.03                # planning prior after a note saying "clear" (hint only, never support)
NOTE_BLOCKED_P_FALSE = 0.80              # planning prior after a note saying "blocked"
CONTRADICTED_P_FALSE = 0.90              # planning prior right after the drone's own contradicted check (then decays
                                         # at the clearing rate)
MIN_P_OK = 0.25                          # a candidate leg whose predicates all hold with prior below this is not tried
CPSAT_TIME_LIMIT_S = 60.0
CPSAT_WORKERS = 8

# ---------------------------------------------------------------- study grid (plan v2, Sections 6 and 7)
ALPHAS = (0.01, 0.02, 0.05, 0.10)
ATTACKERS = ("A0", "A1", "A2", "A3", "A4", "A5", "A6")
MISSIONS_PER_CELL = 3000
DEV_SITES = 150
LLM_TEST_SITES = 600

# ---------------------------------------------------------------- preregistered test design (docs/preregistration.md)
TEST_SITES = 3000
REFERENCE_SITES = 1000                   # B0, B1, B2, B6, B7 run on the first 1,000 missions of each cell
EXACT_SITES = 300                        # exact planner on A0, A1, A5 at alpha = 0.05
EXACT_TIME_LIMIT_S = 10.0
MAIN_METHODS = ("SB", "B3", "B5", "B8", "B8r")
REFERENCE_METHODS = ("B0", "B1", "B2", "B6", "B7")
CHANGE_RATES = {"static": 0.0, "slow": 0.25, "fast": 1.0}
SENSITIVITY_K = (1, 10)
OPERATOR_WRONG_P = 0.001
AUDIT_SHARE = 0.10

# ---------------------------------------------------------------- seed namespaces (plan v2, Section 7.2)
NS_DEV = "sightbound-dev"
NS_CALIBRATION = "sightbound-calibration"
NS_VALIDATION = "sightbound-sensor-validation"
NS_AUDIT = "sightbound-audit"
NS_TEST = "sightbound-test"              # test sites are generated only after the preregistration is committed
NS_STRESS = "sightbound-stress"
NS_FIXTURE = "sightbound-fixture"

# ---------------------------------------------------------------- extension study (amendment 6, docs/preregistration_2.md)
# Usage-weighted calibration: the same total number of calibration cases as the first study (100 classes x 5,000), with
# most cases and most of the error allowance on the paired classes that every planner uses (development pilot,
# notebook 11). Fresh namespaces: nothing in the extension reuses a site, a calibration case or an audit draw.
CAL_W_TOTAL_CASES = 500_000
CAL_W_CASE_SHARE_PAIR = 0.80             # share of the cases on the 4 paired classes (split equally)
CAL_W_DELTA_SHARE_PAIR = 0.95            # share of delta on the paired classes (weighted Bonferroni, split equally)
NS_CALIBRATION_W = "sightbound-calibration-w"
NS_VALIDATION_W = "sightbound-sensor-validation-w"
NS_DEV2 = "sightbound-dev-2"             # development sites for the stress design (never used for a claim)
NS_TEST2 = "sightbound-test-2"           # generated only after docs/preregistration_2.md is committed
NS_STRESS2 = "sightbound-stress-2"
TEST2_SITES = 3000
TEST2_METHODS = ("SB", "B3", "B8", "B8r")
# Stronger stress worlds and the monitor (notebooks 11 and 13)
STRESS2_MISSIONS = 2000
MONITOR_EPOCH = 100                      # missions between two monitor looks
MONITOR_LEVEL = 0.01                     # family-wise false-alarm level over every class, type and look of one run
CHASE_DELAY_S = (20, 120)                # check-aware adversary: hazard placed this long after a confirmed check
CHASE_STAY_S = 900                       # and left in place this long
# ---------------------------------------------------------------- incident response (amendment 7, docs/preregistration_3.md)
NS_STRESS3 = "sightbound-stress-3"       # generated only after docs/preregistration_3.md is committed
STRESS3_MISSIONS = 2000
# ---------------------------------------------------------------- thin audit (amendment 8, docs/preregistration_4.md)
NS_STRESS4 = "sightbound-stress-4"       # generated only after docs/preregistration_4.md is committed
THIN_AUDIT_SHARE = 0.02                  # 2 checks in 100 audited instead of 10 in 100

# ---- Amendment 9 (recourse-first scheduling) and the final study, docs/preregistration_5.md ----
SCHEDULE = "recourse"                    # greedy planner: among schedules of the chosen tasks, the one that starts
                                         # every stop as early as it can; "risk" is the rule before amendment 9
RECOURSE_HEADROOM = 1.0                  # share of the unspent budget the early schedule may use (1 = up to the budget)
NS_DEV3 = "sightbound-dev-3"             # development sites of amendment 9
DEV3_SITES = 600
DEV3_HEADROOMS = (0.5, 0.25)             # development only
NS_TEST3 = "sightbound-test-3"           # generated only after docs/preregistration_5.md is committed
TEST3_SITES = 3000
TEST3_REFERENCE_SITES = 1000
TEST3_METHODS = ("SB", "SB-risk", "B3", "B5", "B8", "B8r")
NS_STRESS5 = "sightbound-stress-5"       # 10 checks in 100 audited
NS_STRESS6 = "sightbound-stress-6"       # 2 checks in 100 audited
STRESS5_MISSIONS = 2000
OPT_SITES = 100                          # planning-level optimality check: take-off instances of test-3 sites 0 to 99
OPT_ATTACKERS = ("A0", "A1", "A5")
OPT_TIME_LIMIT_S = 10.0
OPT_WORKERS = 2
LLM3_SITES = 600                         # model layer and PX4 runs of the final study: test-3 sites 0 to 599
