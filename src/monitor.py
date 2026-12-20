"""Fleet monitor and its response (amendment 6).

The monitor reads the audited checks of every finished mission (a fixed share of checks, chosen by a hash, gets a
ground-truth inspection at the observation time and again at the end of the declared horizon). After every epoch of
MONITOR_EPOCH missions it runs two families of one-sided tests on everything audited so far:

* sensing, pooled over classes: among m audited checks of a place that was in fact unsafe at the look, x were confirmed
  (missed), against the sum mu of their class bounds. Alarm when the Poisson tail P(Poisson(mu) >= x), an upper bound
  for such sums when x >= mu + 1, is below level / (2 T).
* change, per fact type t: among audited records that were confirmed and true at the look, x_t places turned unsafe
  within the declared horizon, against a charged expectation mu_t = sum(lambda_t x h). Alarm when the Poisson tail
  P(Poisson(mu_t) >= x_t) < level / (2 x 4 x T).

T is the number of looks in a run, so the false-alarm probability of a whole run is at most level when the assumptions
hold. The response, from the next epoch on: after a sensing alarm, every class gets the
one-sided Clopper-Pearson upper limit of the pooled audited miss rate (never lower than its own bound); after a change alarm, the change envelope the planner charges is raised to the Garwood upper limit
of the alarmed type's audited rate. Nothing else changes. A third, fleet-level test only reports: the incident count
of all missions so far against Binomial(missions, alpha), at level / T.

Amendment 7 adds an incident response (incident_response=True, used only with respond=True). An incident is a mission
in which a leg ran on a false premise; its report names the place, so the fact type is known. At every look at which
no audit response acted, the monitor tests the incidents since the last audit response against Binomial(missions,
alpha) at level / T (a valid upper bound: when the charges hold, each mission fails with probability at most alpha,
independently of the others). On an alarm, every fact type t with incidents in that stretch gets the change envelope
that would have covered them: the Garwood upper limit of its x_t incidents over the declared horizon seconds of the
confirmed checks of type t in the same stretch, at the same level, divided by the type's envelope. The planner charges
at least that for type t from the next epoch on; the change test then expects what the planner charged. The stretch
starts again only after an audit response, so later incidents keep refining the per-type envelopes while the alarm
lasts. Amendment 8: audit_share sets the share of checks audited (default config.AUDIT_SHARE); a thinner audit keeps
a subset of the same audit draws. Development variants (amendment 7): incident_restart=True starts the stretch again after an incident response
too; incident_mode="global" gives every type the largest scale; change_mode="type" limits the audit change response to
the alarmed type; audit_tests=False switches the audit tests off to see the incident response alone.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd
from scipy.stats import binom, gamma, poisson

import calibrate
import config
import runner


def poisson_tail(x: int, mu: float) -> float:
    """Upper bound on P(X >= x) for a sum X of independent Bernoulli variables with total mean at most mu: the
    Poisson tail P(Poisson(mu) >= x), valid for x >= mu + 1 (Hoeffding 1956; Anderson and Samuels 1967); 1 below."""
    if x < mu + 1:
        return 1.0
    return float(poisson.sf(x - 1, mu))


def garwood_upper(x: int, exposure: float, level: float) -> float:
    return float(gamma.ppf(1.0 - level, x + 1)) / exposure if exposure > 0 else float("inf")


def sensing_tests(audit: pd.DataFrame, bounds: Dict[str, float], level: float) -> List[dict]:
    """One pooled test over every audited check of a place that was unsafe at the look: x misses against the sum of
    the class bounds (a sum of independent Bernoulli variables under the calibration assumption)."""
    a = audit[~audit["true_at_obs"].astype(bool)]
    if a.empty:
        return []
    m = len(a)
    x = int((a["result"] == "confirmed").sum())
    mu = float(sum(bounds[c] for c in a["class"]))
    p = poisson_tail(x, mu)
    return [{"family": "sensing", "key": "all classes", "m": m, "x": x, "expected": mu, "p": p, "alarm": p < level,
             "new": calibrate.cp_upper(x, m, level)}]


def change_tests(audit: pd.DataFrame, lam_scale, level: float) -> List[dict]:
    """lam_scale: one number, or (amendment 7) a scale per fact type, the scale the planner charged."""
    out = []
    a = audit[audit["true_at_obs"].astype(bool) & (audit["result"] == "confirmed")]
    for t, g in a.groupby("type"):
        exposure = float(g["h"].sum())
        scale = float(lam_scale.get(t, 1.0)) if isinstance(lam_scale, dict) else float(lam_scale)
        mu = config.LAMBDA_MAX[t] * scale * exposure
        x = int(g["false_within_h"].astype(bool).sum())
        p = poisson_tail(x, mu)
        out.append({"family": "change", "key": t, "m": len(g), "x": x, "expected": mu, "p": p,
                    "alarm": p < level, "new": garwood_upper(x, exposure, level) / config.LAMBDA_MAX[t]})
    return out


def run_sequence(name: str, method: str, attacker: str, alpha: float, bounds0: Dict[str, float], stress: dict,
                 miss_scale: float, respond: bool, out_dir: Path, n: int = config.STRESS2_MISSIONS,
                 namespace: str = config.NS_STRESS2, processes: int = 0, incident_response: bool = False,
                 incident_mode: str = "type", audit_tests: bool = True, incident_restart: bool = False,
                 change_mode: str = "global", audit_share: float = 0.0) -> Tuple[pd.DataFrame, pd.DataFrame, List[dict]]:
    """One monitored run: missions 0..n-1 in epochs; after each epoch the monitor looks at every audit so far and, with
    respond=True, the response changes the bounds and the change envelope for the following epochs."""
    T = n // config.MONITOR_EPOCH
    lv_sense = config.MONITOR_LEVEL / 2 / T                              # half the level to sensing, one test a look
    lv_change = config.MONITOR_LEVEL / 2 / (len(config.PREDICATE_TYPES) * T)   # half to change, four tests a look
    bounds = dict(bounds0)
    lam_scale = 1.0
    lam_type: Dict[str, float] = {}                # amendment 7: per-type scales set by the incident response
    seg_start = 0                                  # first epoch of the stretch the incident test counts
    rows, audits, looks = [], [], []
    for e in range(T):
        tag = f"{name}-a{alpha}-e{e:02d}"          # same label, so the same audit draws, with or without a response
        st_items = [sorted(bounds.items()), lam_scale] + ([sorted(lam_type.items())] if lam_type else [])
        state = hashlib.sha1(json.dumps(st_items).encode()).hexdigest()[:10]
        b = runner.Block(tag, method, attacker, alpha, e * config.MONITOR_EPOCH, (e + 1) * config.MONITOR_EPOCH,
                         rate=lam_scale, truth_rate=1.0, miss_scale=miss_scale,
                         stress=json.dumps({**stress, "_state": state}, sort_keys=True), namespace=namespace,
                         rate_by_type=json.dumps(lam_type, sort_keys=True) if lam_type else "",
                         audit_share=audit_share)
        path = runner.run_block(b, out_dir, bounds, processes)
        df = pd.read_csv(path)
        df["epoch"] = e
        rows.append(df)
        ap = path.with_suffix(".audit.csv")
        au = pd.read_csv(ap) if ap.exists() and ap.stat().st_size > 2 else pd.DataFrame(
            columns=["class", "type", "result", "true_at_obs", "false_within_h", "h"])
        au["epoch"] = e
        audits.append(au)
        allau = pd.concat(audits, ignore_index=True)
        charged = ({t: max(lam_scale, lam_type.get(t, lam_scale)) for t in config.PREDICATE_TYPES} if lam_type
                   else lam_scale)
        tests = (sensing_tests(allau, bounds, lv_sense) + change_tests(allau, charged, lv_change)
                 if audit_tests else [])           # audit_tests=False: development diagnostic only (amendment 7)
        alarms = [t for t in tests if t["alarm"]]
        allm = pd.concat(rows, ignore_index=True)
        x_inc, n_inc = int(allm["failed"].sum()), len(allm)
        p_inc = float(binom.sf(x_inc - 1, n_inc, alpha)) if x_inc > 0 else 1.0
        look = {"epoch": e, "alarms": [(t["family"], t["key"]) for t in alarms],
                "incident_alarm": p_inc < config.MONITOR_LEVEL / T, "incident_p": p_inc,
                "lam_scale": lam_scale, "lam_type": dict(lam_type),
                "bounds_changed": sorted(k for k in bounds if bounds[k] != bounds0[k])}
        looks.append(look)
        if respond:
            before = (dict(bounds), lam_scale, dict(lam_type))
            for t in alarms:
                if t["family"] == "sensing":
                    # the alarm says the sensor misses more than calibrated; the cause (a worse sensor, camouflaged
                    # hazards) need not stay in one class, so every class gets the pooled upper limit (never lower
                    # than its own bound)
                    for k in bounds:
                        bounds[k] = max(bounds[k], t["new"])
                elif change_mode == "type":            # development variant: only the alarmed type's envelope
                    lam_type[t["key"]] = max(lam_type.get(t["key"], lam_scale), t["new"])
                else:
                    lam_scale = max(lam_scale, t["new"])
            if (dict(bounds), lam_scale) != before[:2] or dict(lam_type) != before[2]:
                seg_start = e + 1                  # an audit response acted: the incident stretch starts again
                look["acted"] = "audit"
            elif incident_response:
                act = incident_step(allm[allm["epoch"] >= seg_start], alpha, config.MONITOR_LEVEL / T)
                look["incident_test"] = {k: v for k, v in act.items() if k != "new"}
                if act["alarm"]:
                    new = act["new"]
                    was = (dict(lam_type), lam_scale)
                    if incident_mode == "global":
                        lam_scale = max(lam_scale, max(new.values()))
                    else:
                        for t, v in new.items():
                            lam_type[t] = max(lam_type.get(t, lam_scale), v)
                    look["incident_new"] = new
                    if (dict(lam_type), lam_scale) != was:
                        look["acted"] = "incident"
                        if incident_restart:
                            seg_start = e + 1
    return pd.concat(rows, ignore_index=True), pd.concat(audits, ignore_index=True), looks


def incident_step(seg: pd.DataFrame, alpha: float, level: float) -> dict:
    """Amendment 7: the incident test on one stretch of missions and the per-type change scales it would set."""
    n, x = len(seg), int(seg["failed"].sum())
    p = float(binom.sf(x - 1, n, alpha)) if x > 0 else 1.0
    out = {"missions": n, "incidents": x, "p": p, "alarm": p < level, "new": {}}
    if out["alarm"]:
        vt = seg["viol_types"].fillna("").astype(str)
        for t in config.PREDICATE_TYPES:
            x_t = int(vt.apply(lambda s: t in s.split(",")).sum())
            exposure = float(seg[f"conf_h_{t}"].sum())
            if x_t > 0 and exposure > 0:
                out["new"][t] = garwood_upper(x_t, exposure, level) / config.LAMBDA_MAX[t]
    return out


def summarise(name: str, respond: bool, alpha: float, missions: pd.DataFrame, looks: List[dict]) -> dict:
    first = next((lk["epoch"] for lk in looks if lk["alarms"]), None)
    first_inc = next((lk["epoch"] for lk in looks if lk.get("incident_alarm")), None)
    first_act = next((lk["epoch"] for lk in looks if lk.get("acted")), None)
    out = {"condition": name, "respond": respond, "missions": len(missions),
           "fper": float(missions["failed"].mean()), "safe_value": float(missions["safe_weight"].mean()),
           "first_alarm_epoch": first, "first_incident_alarm_epoch": first_inc,
           "alarms": sorted({f"{f}:{k}" for lk in looks for f, k in lk["alarms"]}),
           "first_response_epoch": first_act,
           "responses": sorted({lk["acted"] for lk in looks if lk.get("acted")})}
    # without a response the "after" numbers are measured from the first audit alarm, as in notebook 13; with one,
    # from the first look at which a response acted (audit or, amendment 7, incident)
    cut = first_act if respond else first
    if cut is not None:
        pre = missions[missions["epoch"] <= cut]
        post = missions[missions["epoch"] > cut]
        out.update({"fper_to_alarm": float(pre["failed"].mean()),
                    "missions_after": len(post),
                    "fper_after": float(post["failed"].mean()) if len(post) else float("nan"),
                    "fper_after_upper": (calibrate.cp_upper(int(post["failed"].sum()), len(post), 0.05)
                                         if len(post) else float("nan")),
                    "value_after": float(post["safe_weight"].mean()) if len(post) else float("nan")})
    return out
