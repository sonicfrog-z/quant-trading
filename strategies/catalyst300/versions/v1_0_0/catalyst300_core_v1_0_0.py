"""Catalyst 300 Phase 1B core: pure state machines and rule helpers.

No LEAN imports - fully deterministic and unit-testable. The engine in
main.py drives these classes; the same classes are used by the
deterministic test suite, so the tested logic is the traded logic.

Smart Leverage semantics per the official DMS Smart Leverage FAQ
(dualmomentumsystems.com/faq/what-is-smart-leverage) and the Catalyst /
Catalyst 300 strategy pages:
- Reference ticker QQQ (Catalyst levers the Nasdaq-100 holding).
- Arm: month-end close >= 10% below the all-time highest MONTH-END close
  (March 2000 peak is part of the reference record).
- Deploy: at a month-end strictly later than the arming month-end, with
  QQQ momentum > cash momentum and a QQQ-containing allocation. Arming and
  deploying never happen in the same decision.
- Exit (first of): 13-month cap (13 consecutive leveraged holding months,
  deployment month counts as month 1); momentum <= cash; regime without
  QQQ.
- One trigger, one deployment: when a deployment ends for ANY reason the
  drawdown that armed it is SPENT. Re-arming requires a later month-end
  still/again >= 10% below the high; deployment requires a month-end after
  that. This guarantees at least two unleveraged months between
  deployments.
- If the market recovers to within 10% of its high, the pullback is used
  up (disarm); only a new 10% decline re-arms.
"""

__version__ = "1.0.0"

DORMANT = "DORMANT"
ARMED = "ARMED"
DEPLOYED = "DEPLOYED"


def weighted_momentum(closes):
    """DMS momentum: 0.25 * 1m + 0.25 * 3m + 0.50 * 6m cumulative returns."""
    r1 = closes[-1] / closes[-2] - 1.0
    r3 = closes[-1] / closes[-4] - 1.0
    r6 = closes[-1] / closes[-7] - 1.0
    return 0.25 * r1 + 0.25 * r3 + 0.5 * r6


def regime_allocation(growth_up, level_above, rising):
    """Official DMS Catalyst six-cell allocation table."""
    if growth_up:
        if level_above:
            return {"XLE": 1.0} if rising else {"XLE": 0.5, "QQQ": 0.5}
        return {"QQQ": 1.0}
    if level_above:
        if rising:
            return {"SGOL": 1.0 / 3.0, "PDBC": 1.0 / 3.0, "DBMF": 1.0 / 3.0}
        return {"SGOL": 1.0 / 6.0, "PDBC": 1.0 / 6.0, "DBMF": 1.0 / 6.0, "CAOS": 0.5}
    return {"CAOS": 1.0}


class SmartLeverageFSM:
    """Corrected Smart Leverage state machine: DORMANT -> ARMED -> DEPLOYED.

    Transitions carry timestamps (armed_ym, event records). A deployment
    exit spends the arming: no redeployment in the same month-end
    evaluation and no redeployment without a fresh re-arming month-end.

    Phase 1C (persist=True): the ARMED state persists through drawdown
    recovery until deployed or exited. Official DMS FAQ (Oct 2026):
    "the drawdown condition is NOT re-tested at deployment"; the arm
    "can wait" many months ("QQQ sat more than 10% below its March 2000
    peak continuously from September 2000 to June 2014, so for nearly
    fourteen years the arm condition was permanently satisfied"); the
    stricter one-deployment-until-new-ATH variant was tested and
    rejected because it "would have skipped the 2003 recovery, along
    with 1982, 1988, 2012 and late 2023". The post-exit re-arm rule
    (fresh month-end >= 10% below the high + a later confirmation
    month) is unchanged and still guarantees at least two unleveraged
    months between deployments. Official Catalyst 300 deployments
    reproduced by persistence: Dec 2023 - Feb 2024 and Jun - Jul 2025.
    """

    def __init__(self, ath0=0.0, persist=False):
        self.state = DORMANT
        self.ath = float(ath0)
        self.armed_ym = 0
        self.months = 0
        self.events = []
        self.persist = bool(persist)

    def on_month_end(self, ym, qqq_close, q_wa, b_wa, has_qqq):
        """Advance one month-end. Returns dict with deployed, dd, transition."""
        transition = None
        self.ath = max(self.ath, qqq_close)
        # (ath - close)/ath instead of 1 - close/ath: exact at the 10%
        # boundary (close = 0.90 * ath must arm; 1 - 0.9 = 0.0999... in
        # binary floats and would silently miss the arming).
        dd = (self.ath - qqq_close) / self.ath if self.ath > 0 else 0.0

        # Arming / disarm (only meaningful when not deployed; a deployment
        # exit below always spends the arming).
        if self.state != DEPLOYED:
            if dd >= 0.10:
                if self.state != ARMED:
                    self.state = ARMED
                    self.armed_ym = ym
                    transition = "arm"
            else:
                if self.state == ARMED and not self.persist:
                    self.state = DORMANT
                    self.armed_ym = 0
                    transition = "disarm"

        # Exit evaluation (deployment month counts as month 1; the cap exit
        # is decided at the month-end that would begin a 14th leveraged
        # holding month).
        exited = False
        if self.state == DEPLOYED:
            self.months += 1
            reason = ""
            if self.months > 13:
                reason = "13m cap"
            elif q_wa <= b_wa:
                reason = "momentum below cash"
            elif not has_qqq:
                reason = "regime left tech"
            if reason:
                self.events[-1]["end"] = ym
                self.events[-1]["months"] = self.months - 1
                self.events[-1]["reason"] = reason
                self.state = DORMANT
                self.armed_ym = 0  # one trigger, one deployment: arming spent
                self.months = 0
                exited = True
                transition = "exit:" + reason

        # Deployment: strictly after the arming month-end, never in the
        # same evaluation as an exit.
        if (self.state == ARMED and self.armed_ym != ym and not exited
                and q_wa > b_wa and has_qqq):
            self.state = DEPLOYED
            self.months = 1
            self.events.append({"start": ym, "end": "", "months": 1, "reason": ""})
            transition = "deploy"

        return {"deployed": self.state == DEPLOYED, "dd": dd,
                "transition": transition}


class SmartLeverageLegacyFSM:
    """Exact replica of the v9 inline logic (for regression traces and to
    demonstrate the original defects in the deterministic tests).

    v9 kept two INDEPENDENT flags: _sl_armed (set whenever dd >= 10%,
    regardless of deployment) and _sl_deployed. Exits cleared only
    _sl_deployed, never the arming. Defects vs the corrected FSM:
    (a) after any exit the stale arming persists, so the very next
    month-end with momentum > cash and QQQ in the allocation redeploys
    using the OLD arming (violates 'one trigger, one deployment' and the
    two-unleveraged-months guarantee); (b) a 13-month-cap exit whose
    momentum and regime conditions still hold redeploys in the same
    month-end evaluation, defeating the duration cap.
    """

    def __init__(self, ath0=0.0):
        self.ath = float(ath0)
        self.armed = False
        self.armed_ym = 0
        self.deployed = False
        self.months = 0
        self.events = []

    @property
    def state(self):
        return DEPLOYED if self.deployed else (ARMED if self.armed else DORMANT)

    def on_month_end(self, ym, qqq_close, q_wa, b_wa, has_qqq):
        transition = None
        self.ath = max(self.ath, qqq_close)
        dd = 1.0 - qqq_close / self.ath if self.ath > 0 else 0.0
        if dd >= 0.10:
            if not self.armed:
                self.armed = True
                self.armed_ym = ym
                transition = "arm"
        else:
            if self.armed:
                self.armed = False
                transition = "disarm"

        if self.deployed:
            self.months += 1
            reason = ""
            if self.months > 13:
                reason = "13m cap"
            elif q_wa <= b_wa:
                reason = "momentum below cash"
            elif not has_qqq:
                reason = "regime left tech"
            if reason:
                self.events[-1]["end"] = ym
                self.events[-1]["months"] = self.months - 1
                self.events[-1]["reason"] = reason
                self.deployed = False
                self.months = 0
                transition = "exit:" + reason

        if (not self.deployed and self.armed and self.armed_ym != ym
                and q_wa > b_wa and has_qqq):
            self.deployed = True
            self.months = 1
            self.events.append({"start": ym, "end": "", "months": 1, "reason": ""})
            transition = "deploy"

        return {"deployed": self.deployed, "dd": dd,
                "transition": transition}


class EnergyBreakerFSM:
    """Energy circuit breaker (official: while holding energy outright, a
    15% fall from the high for that stretch moves to the tail-risk hedge;
    back to energy once recovered to within 10% of that high).

    Evaluation frequency is not specified in the official rules; we use
    daily closes (documented interpretation, applied identically in replay
    and live). The stretch high resets on recovery (documented
    interpretation A4). The active breaker must survive month-end regime
    evaluations while the regime is still XLE-full - the engine applies
    the active-breaker override when building the effective allocation.
    """

    def __init__(self):
        self.active = False
        self.trip_high = 0.0
        self.stretch_high = None

    def on_close(self, close, xle_full):
        """One daily close. Returns 'trip', 'recover' or ''."""
        if self.active:
            if close >= 0.90 * self.trip_high:
                self.active = False
                self.stretch_high = close  # recovery resets stretch high
                return "recover"
            return ""
        if xle_full:
            self.stretch_high = close if self.stretch_high is None \
                else max(self.stretch_high, close)
            if close <= 0.85 * self.stretch_high:
                self.active = True
                self.trip_high = self.stretch_high
                return "trip"
        return ""

    def on_regime_left_xle_full(self):
        """Leaving the 100% XLE regime clears the breaker for a fresh cycle."""
        self.active = False
        self.stretch_high = None
