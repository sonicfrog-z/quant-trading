"""Execution completion/safety predicates (3D-3A-2C S-corrections).

Pure functions extracted from RebalanceController so the completion
predicate stays authoritative without bloating execution.py:
- hist_conflict: S1 historical unresolved work vs a new target
- cross_conflict: 4b direction-mismatch across batches
- completion: T/P/R/Z/N + S1/S2 completion-safety predicates
- initial_holdings: R2d stable per-symbol holding snapshot
- sell_gate_holdings: R2d focused finite/holdings sell-gate check
- expected_book: continuity book; the b.reconciled_adjustments
  term is SYNTHETIC-ONLY (R2d-R: no production writer remains)
- register_adjustment: R2d-R unconditional rejection - a matching
  discrepancy plus a nonempty reason is NOT evidence; unsupported
  external adjustments are rejected fail-closed (the BLOCKED/
  MANUAL safety net is retained; no corporate-action subsystem)
- ensure_snapshot: R2d-R explained-delta guard + absorb/rebase -
  a plan-boundary refresh accepts only deltas explained by other
  batches' native fills (or a declared adjustment, counted
  exactly once); unexplained mutations block the batch
"""
from AlgorithmImports import *
from math import isfinite
from catalyst300_observer import (EV_OK, EV_AUTH, EV_NONFIN, EV_MUT,
                                  EV_SUP)

SHARE_TOL = 1e-9
BLOCKED = "BLOCKED"
COMPLETE = "COMPLETE"
MANUAL = "MANUAL"


def terminal(status):
    return status in (OrderStatus.Filled, OrderStatus.Canceled,
                      OrderStatus.Invalid)


def hist_conflict(batches, b):
    """S1: historical unresolved work on a ticker this batch touches.
    Directive section 6: the restriction to b.desired is dropped - an
    unknown order on a symbol the batch does NOT desire is still a
    foreign book mutation completion cannot reason about (B1 keeps
    "QQQ"; B8 self-excluded stays None)."""
    for ob in batches:
        if ob is b:
            continue
        for ol in ob.legs:
            if ol.unresolved():
                return ol.ticker
    return None


def pending_sells(c, b, ticker):
    """Directive section 6: net residual of OTHER batches' unresolved
    SELL legs on ticker (negative = shares already committed for
    sale). Used by the gate holdings check and the sell-plan clamp so
    repeated reductions can never oversell."""
    return sum(ol.residual() for ob in c._batches if ob is not b
               for ol in ob.legs
               if ol.ticker == ticker and ol.unresolved()
               and ol.residual() < 0)


def cross_gate(c, b, leg, qty):
    """Directive section 6 corrected S3 exemption: a risk-reducing
    sell may pass another batch's pending order ONLY when that pending
    order is itself a SELL and the combined position stays
    non-negative. A pending BUY on the same ticker is a direction
    conflict and blocks. Returns (ok, reason)."""
    for ob in c._batches:
        if ob is b:
            continue
        pend = sum(ol.residual() for ol in ob.legs
                   if ol.ticker == leg.ticker and ol.unresolved())
        if pend == 0:
            continue
        if leg.kind in ("sell", "zero") \
                and c._qty(leg.symbol) > SHARE_TOL \
                and pend < -SHARE_TOL \
                and c._qty(leg.symbol) + qty + pend >= -SHARE_TOL:
            continue
        return False, f"cross_batch_outstanding:{leg.ticker}"
    return True, "ok"


def has_pending_work(c):
    """Directive section 3: on_data may advance the controller ONLY
    when work is pending; it never drains the breaker queue or
    registers intents (single-owner advancement preserved)."""
    if c._reconcile_needed:
        return True
    for b in (c._breaker, c._intent):
        if b is None or b.superseded or b.phase in (COMPLETE, MANUAL):
            continue
        if any(l.unresolved() for l in b.legs):
            return True
        if not b.sells_planned or not b.buys_planned:
            return True
        if any(not l.done() for l in b.legs):
            return True
    return False


def close_review(c):
    """After-close reconciliation: terminal statuses land in the
    attempt ledger; orders still unresolved after the final
    reconcile are OBSERVED (log-only, never silently dropped)."""
    c._reconcile()
    for oid, (b, leg) in c._owned.items():
        for a in leg.attempts:
            if a["id"] == oid and a["status"] is None:
                c._log(f"CAT300_EXEC_UNRESOLVED oid={oid} "
                       f"leg={leg.ticker}")
    return None


RESIDUAL_PCT = 0.005


def plan_buys(c, b, leg_cls):
    """Stage 2 (s2): fresh sizing AFTER sells terminal+satisfied.
    Directive section 7: a late reduction is not a block - an
    immaterial residual is skipped (completion is per-leg); a material
    one gets a residual-revision SELL leg (replacement-budget
    charged; exhaustion -> justified MANUAL escalation).
    P0-C (R2): a non-finite account (cash or TPV NaN/inf) fails closed
    BEFORE sizing - calculate_order_quantity would raise on NaN.
    """
    tpv0 = c._algo.portfolio.total_portfolio_value
    if not (isfinite(c._algo.portfolio.cash) and tpv0 is not None
            and isfinite(tpv0)):
        return c._plan_block(b, "nonfinite_account")
    held = c._held_book()
    legs = []
    for t in sorted(b.desired):
        w = float(b.desired.get(t, 0.0))
        if w <= 0.0:
            continue
        if not c._px_ok(t):
            return c._plan_block(b, f"px_unverified:{t}")
        sec = c._data._securities[t]
        delta = int(round(c._algo.calculate_order_quantity(
            sec.symbol, w)))
        base = held.get(t, 0)
        if delta > 0:
            legs.append(leg_cls(sec.symbol, t, delta, "buy", base))
        elif delta < 0:
            tpv = c._algo.portfolio.total_portfolio_value or 0.0
            if not isfinite(tpv):  # P0-C
                return c._plan_block(b, "nonfinite_tpv")
            # residual-materiality threshold (frozen, no parameter
            # tuning): a residual sell is only worth a charged
            # replacement round when its notional at the CURRENT px
            # exceeds max($100, RESIDUAL_PCT of TPV). $100 floor =
            # minimum economically meaningful share value (rounding
            # dust); RESIDUAL_PCT of TPV = below the reconciliation
            # noise of the 1% native buffer; smaller residuals are
            # left to natural drift.
            if -delta * sec.price <= max(100.0, RESIDUAL_PCT * tpv):
                continue
            rl = leg_cls(sec.symbol, t, delta, "sell", base)
            rl.revision = True
            legs.append(rl)
            c._log("CAT300_EXEC_RESIDUAL_REVISION leg=%s qty=%d"
                   % (t, delta))
    b.legs.extend(legs)
    b.buys_planned = True
    return True


def cross_conflict(batches, b):
    """4b: direction-mismatch blocks; same-direction exempt."""
    for ob in batches:
        if ob is b:
            continue
        for leg in ob.legs:
            w = float(b.desired.get(leg.ticker, 0.0))
            for a in leg.unresolved():
                if (a["qty"] > 0.0) != (w > 0.0):
                    return leg.ticker
    return None


def completion(b, quantities, cash=None, hist=None, foreign=None):
    """T/P/R/Z/N + S1/S2 completion-safety predicates."""
    if not (b.sells_planned and b.buys_planned):
        return False, "plans_not_ready"  # S2
    if foreign:
        return False, "foreign_open_order"  # S1
    if hist:
        return False, f"historical_unresolved:{hist}"  # S1
    for leg in b.legs:
        for a in leg.attempts:
            if a["status"] is None or not terminal(a["status"]):
                return False, f"T:{leg.ticker}:{a['id'] or 'unknown'}"
    for leg in b.legs:
        if not leg.done():
            return False, f"P:{leg.ticker} {leg.filled_total}" \
                          f"/{leg.planned_qty}"
    # R predicate (P0-B, R2b CONTINUITY, R2c shared reconstruction):
    # reconcile each ticker's ACTUAL holdings against the ORIGINAL
    # approved per-symbol position (FIRST approved leg's baseline)
    # plus SIGNED native cumulative fills across ALL legs/attempts
    # plus explicitly JUSTIFIED reconciled account adjustments
    # (b.reconciled_adjustments; registered via the controller's
    # register_adjustment - absent on batches without one). A later
    # leg adopting a mutated baseline can NO LONGER absorb an
    # unexplained account change: revision baselines are ignored by
    # the reconstruction. Legitimate px-driven revisions still
    # complete - native fills move the reconstruction and the actual
    # book equally (400 -> -361 -> 39 -> revision -20 -> 19:
    # 400-361-20 = 19). Unexplained mutations fail closed (+100
    # external absorbed by revision -100: 400-361-100 = -61 != 39).
    # Non-finite values fail closed (P0-C).
    exp = expected_book(b)
    for t in sorted(exp):
        q = quantities.get(t, 0.0)
        e = exp[t]
        if not (isfinite(q) and isfinite(e)) \
                or abs(q - e) > SHARE_TOL:
            return False, f"R:{t} {q}/{e}"
    for leg in b.legs:
        if leg.kind == "zero" \
                and abs(quantities[leg.ticker]) > SHARE_TOL:
            return False, f"Z:{leg.ticker}"
    # X census (R2c): an unexplained position on a symbol ABSENT
    # from both the approved plan and the desired allocation must
    # not permit COMPLETE. quantities carries the FULL held book
    # (controller _quantities adds non-leg holdings); leg tickers
    # and desired members are exempt (a desired ticker without a
    # leg is a normal pre-buy state).
    for t in sorted(quantities):
        if t in exp or t in b.desired:
            continue
        if abs(quantities[t]) > SHARE_TOL:
            return False, f"X:{t}"
    # Z2 census (R2d directive item 3): reconciliation is NOT
    # target satisfaction. A residual position on a DESIRED-ZERO
    # ticker (declared adjustment or otherwise) is still an open
    # liquidation obligation: it must not permit COMPLETE. Zero
    # legs cover the leg case; Z2 covers the leg-less case.
    for t in sorted(quantities):
        if float(b.desired.get(t, 0.0)) <= 0.0 \
                and abs(quantities[t]) > SHARE_TOL:
            return False, f"Z2:{t}"
    if cash is not None and not isfinite(cash):
        return False, "N:nonfinite_cash"  # P0-C
    if cash is not None and cash < 0:
        return False, "N:negative_cash"
    return True, "complete"


def nonfinite_account(algo, securities):
    """P0-C (R2b): focused account-finite census. Returns the labels
    of every relevant NON-FINITE quantity - cash, TPV and the
    holding quantity of EVERY data-layer security (not merely symbols
    represented by existing execution legs) - so sizing, integer
    conversion, reduction authorization and completion all validate
    finite inputs BEFORE they run. Empty list = account finite."""
    bad = []
    if algo is not None:
        pf = algo.portfolio
        cash = getattr(pf, "cash", None)
        if cash is not None and not isfinite(cash):
            bad.append("cash")
        tpv = getattr(pf, "total_portfolio_value", None)
        if tpv is not None and not isfinite(tpv):
            bad.append("tpv")
    if securities:
        for t in sorted(securities):
            q = algo.portfolio[securities[t].symbol].quantity
            if not isfinite(q):
                bad.append(f"holding:{t}")
    return bad


def init_authority(c):
    """Session-authority state (R2c: consolidated INTO the single
    production RebalanceController - no subclass, no factory)."""
    c._auth_day = c._auth_scope = None
    c._nonfinite_logged = False


def authorize(c, scope):
    """Grant submission authority for the CURRENT session only.
    scope 'all' = monthly + breaker; 'breaker' = independently
    authorized breaker actions ONLY (missing current monthly
    decision data must not implicitly authorize obsolete monthly
    recovery)."""
    if c._algo is None:
        return
    c._auth_day = c._algo.time.date()
    c._auth_scope = scope
    c._log("CAT300_EXEC_AUTH day=%s scope=%s"
           % (c._auth_day, scope))


def invalidate_authority(c):
    """Revoke BEFORE operations that may fail (P0-A 2)."""
    c._auth_day = c._auth_scope = None


def auth_ok(c, scope):
    # yesterday's grant expires with its session
    if c._auth_day is None or c._auth_day != c._algo.time.date():
        return False
    if c._auth_scope == "all":
        return True
    return scope == c._auth_scope


def initial_holdings(c):
    """R2d directive item 1: STABLE per-symbol holding snapshot
    captured at the FIRST eligible execution-plan boundary (batch
    registration). Includes ALL tracked tickers INCLUDING zeros:
    a desired-but-leg-less ticker's continuity starts from zero,
    so an unexplained pre-first-leg change is visible to the
    drive-head reconcile and the completion census instead of
    being absorbed by a later leg's baseline adoption.
    Non-finite holdings are EXCLUDED (fail-closed: a NaN holding
    on a tracked ticker surfaces through the targeted checks
    below, and the completion N census blocks on the book)."""
    out = {}
    for t, sec in c._data._securities.items():
        q = c._qty(sec.symbol)
        if isfinite(q):
            out[t] = int(round(q))
    return out


def fills_watermark(c):
    """Account-wide native cumulative-fill watermark, keyed by
    ticker: the signed per-attempt fill reconstruction (sum of
    leg.filled_total) across ALL batches - the authoritative
    native-fill total known to the controller at the call instant.
    Native tickets are the ONLY production fill source."""
    out = {}
    for ob in c._batches:
        for leg in ob.legs:
            ft = leg.filled_total
            if ft:
                out[leg.ticker] = out.get(leg.ticker, 0.0) + ft
    return out


def ensure_snapshot(c, b):
    """R2d: per-symbol holding snapshot. ORIGIN = batch registration
    (register_intent/register_breaker); REFRESHED at the plan
    boundary (_plan_sells). R2d-R: the refresh is NOT unconditional -
    each per-symbol delta must be EXPLAINED. R2d-E: explanation
    compares the holding change against INCREMENTAL native fills
    ONLY. Directive: authoritative expected holding = registration
    holding + (current cumulative fills - fills watermark at
    registration, b.reg_fills) + declared (synthetic-only)
    adjustments. Fills accumulated BEFORE registration are already
    inside the registration observation and can NEVER explain a
    later change; the legacy full-history comparison wrongly reused
    them, and the zero-delta shortcut wrongly accepted any mutation
    whenever an over-counting history matched. A legitimate
    incremental predecessor fill is accepted: the declared
    adjustment is zeroed (counted EXACTLY ONCE) and the baseline is
    rebased. The baseline is FROZEN after successful validation -
    never refreshed during buy planning, revisions or replacements.
    Any other change fails closed: BLOCKED with reason
    snapshot_mutation_unexplained, NO rebase, NO baseline update,
    repeated failures cannot silently commit or rebase. Returns
    True (validated) / False (blocked) UNAMBIGUOUSLY; the caller
    treats False as a hard stop of the submission-capable drive.
    Direct constructions without the attribute skip the guard
    (nothing to compare) and take the fresh baseline."""
    c._reconcile()
    new = initial_holdings(c)
    old = getattr(b, "initial_holdings", None)
    if old is not None:
        reg = getattr(b, "reg_fills", None) or {}
        cur = fills_watermark(c)
        inc = {}
        for t in set(reg) | set(cur):
            d = cur.get(t, 0.0) - reg.get(t, 0.0)
            if abs(d) > SHARE_TOL:
                inc[t] = d
        adj = getattr(b, "reconciled_adjustments", None) or {}
        bad = []
        for t in sorted(set(old) | set(new)):
            dv = new.get(t, 0) - old.get(t, 0)
            e = inc.get(t, 0.0) + adj.get(t, 0.0)
            if not (isfinite(dv) and isfinite(e)
                    and abs(dv - e) <= SHARE_TOL):
                bad.append("%s:%d" % (t, dv))
        if bad:
            b.phase = BLOCKED
            b.block_reason = "snapshot_mutation_unexplained"
            c._log("CAT300_EXEC_SNAPSHOT_UNEXPLAINED ticker=%s"
                   % ",".join(bad))
            # R4-B10-CORR: persist the anomaly in the observer census
            # (same notify as mutation_clear) so a later recovery cannot
            # conceal it from the final batch census.
            if c._obs is not None:
                c._obs.event(EV_MUT)
            return False
        if adj:
            b.reconciled_adjustments = {}
            c._log("CAT300_EXEC_SNAPSHOT_ABSORBED baseline=actual")
        b.reg_fills = cur
    else:
        # registration ORIGIN: capture the watermark atomically with
        # the baseline - fills accumulated BEFORE registration are
        # part of the observation and must never explain later deltas
        b.reg_fills = fills_watermark(c)
    b.initial_holdings = new
    return True


def sell_gate_holdings(c, b, leg, qty):
    """R2d directive item 4: focused sell-gate holdings check
    (extracted from the controller's _gate sell/zero branch).
    Returns (ok, reason). A non-finite holding on a sell leg is a
    silent-overflow hazard (NaN + qty + pend < -tol is False, so
    the old check passed it): it is now rejected explicitly.
    The insufficient-holdings reason string is unchanged."""
    h = c._qty(leg.symbol)
    if not isfinite(h):
        return False, f"holdings_nonfinite:{leg.ticker}"
    if h + qty + pending_sells(c, b, leg.ticker) < -SHARE_TOL:
        return False, f"insufficient_holdings:{leg.ticker}"
    return True, "ok"


def held_book_finite(c):
    # finite-safe held census: exclude non-finite tickers (never
    # raises; the drive choke blocks drives before planning anyway)
    held = {}
    for t, sec in c._data._securities.items():
        q = c._qty(sec.symbol)
        if isfinite(q):
            q = int(round(q))
            if q:
                held[t] = q
    return held


def expected_book(b):
    """Continuity reconstruction shared by completion and the
    drive-head reconcile: the batch's STABLE initial per-symbol
    holding snapshot + signed native cumulative fills across ALL
    legs/attempts + declared account adjustments (b.reconciled_
    adjustments - SYNTHETIC-ONLY since R2d-R: register_adjustment
    rejects unconditionally, so no production writer remains; the
    term is kept for synthetic accounting tests). A later leg adopting
    a mutated baseline can NOT absorb an unexplained change:
    revision baselines are IGNORED.
    R2d correction (directive item 1): the ORIGIN is the snapshot
    captured at the first eligible execution-plan boundary
    (b.initial_holdings, taken by the controller at batch
    registration; zeros INCLUDED so a desired-but-leg-less
    ticker's continuity starts from zero - an unexplained
    pre-first-leg change is visible to both the drive-head
    reconcile and the completion census). The legacy first-leg
    baseline origin is kept for batches without the attribute
    (2C direct constructions)."""
    fills = {}
    for leg in b.legs:
        fills[leg.ticker] = fills.get(leg.ticker, 0.0) \
            + leg.filled_total
    adj = getattr(b, "reconciled_adjustments", None) or {}
    init = getattr(b, "initial_holdings", None)
    if init is None:
        # legacy origin: FIRST approved leg's baseline per ticker
        init = {}
        for leg in b.legs:
            if leg.ticker not in init:
                init[leg.ticker] = leg.baseline_qty
    out = {}
    for t in set(init) | set(fills) | set(adj):
        out[t] = float(init.get(t, 0.0)) + fills.get(t, 0.0) \
            + float(adj.get(t, 0.0))
    return out


def register_adjustment(c, ticker, delta, reason=""):
    """R2d-R (review corrections): UNCONDITIONAL rejection.

    There is no authoritative-evidence mechanism in the production
    path: a matching observed discrepancy plus a nonempty reason is
    NOT evidence (an operator could simply restate an unexplained
    mutation), and an accepted declaration would authorize buys and
    completion on an unexplained change. Legitimate predecessor-
    order fills reconcile from the native tickets themselves; the
    BLOCKED/MANUAL safety net is retained for genuinely unexplained
    mutations. No corporate-action subsystem is introduced.
    b.reconciled_adjustments therefore has NO production writer
    (the expected_book term stays as synthetic-only input)."""
    b = c._active()
    if b is None:
        c._log("CAT300_EXEC_ADJ_REJECT no_active_batch")
        return False
    c._log("CAT300_EXEC_ADJ_REJECT unsupported_adjustment")
    return False


def mutation_clear(c, b):
    """Reconcile-before-plan (R2c): recompute the continuity
    expected book and compare ACTUAL holdings BEFORE any new
    planning or submission. An unexplained mutation blocks this
    drive fail-closed (log-only, no state mutation). R2d-R: there
    is NO healing path via register_adjustment (it rejects
    unconditionally) - the census clears only when other batches'
    native fills or legitimate revisions reconcile the book; the
    plan-boundary ensure_snapshot guard handles the pre-plan
    window by the same explained-delta rule.
    R2d: never-planned batches SKIP the census - their only
    origin is the registration snapshot, which other batches'
    legitimate executions invalidate before planning; the
    plan-boundary snapshot refresh absorbs them."""
    if not b.sells_planned and not b.buys_planned:
        return True
    exp = expected_book(b)
    bad = []
    for t in sorted(exp):
        actual = c._qty(c._data._securities[t].symbol)
        if not isfinite(actual) \
                or abs(actual - exp[t]) > SHARE_TOL:
            bad.append(f"{t} exp={exp[t]} act={actual}")
    if bad:
        c._log("CAT300_EXEC_MUTATION " + ";".join(bad))
        return False
    return True


def drive_ok(c, b):
    """Single drive choke (R2c): session-bound authority, finite
    account census, then reconcile-before-plan. Returns True when
    the drive may plan/submit. Authority maps a breaker batch to
    the 'breaker' scope and everything else to 'monthly'."""
    if not auth_ok(c, "breaker" if b.priority == "breaker"
                   else "monthly"):
        if c._obs is not None:
            c._obs.event(EV_AUTH)
        return False
    bad = nonfinite_account(c._algo, c._data._securities)
    if bad:
        if not c._nonfinite_logged:
            c._nonfinite_logged = True
            c._log("CAT300_EXEC_NONFINITE_ACCOUNT "
                   + ",".join(bad[:6]))
        if c._obs is not None:
            c._obs.event(EV_NONFIN)
        return False
    c._nonfinite_logged = False
    mc = mutation_clear(c, b)
    if c._obs is not None:
        c._obs.event(EV_MUT if not mc else EV_OK)
    return mc


def _same_alloc(a, d):
    if set(a) != set(d):
        return False
    return all(abs(float(a[t]) - float(d[t])) <= 1e-9 for t in a)


def invalidate_stale_intent(c, sig, desired):
    """R2c HOLD path: an older unfinished monthly intent whose
    target no longer matches the newest confirmed decision loses
    execution eligibility even when the newest decision itself
    requires no trade. Ownership of unresolved historical orders
    and their cancellation/reconciliation requirements are
    RETAINED: open owned tickets are cancelled (_owned entries
    persist) and the superseded batch stays inert for every later
    drive (the authorize('all') recovery grant cannot revive it).
    Returns True when an intent was invalidated."""
    b = c._intent
    if b is None or b.superseded or b.phase == COMPLETE:
        return False
    if b.sig == sig or _same_alloc(b.desired, desired):
        return False
    b.superseded = True
    c._cancel_open_owned(b)
    c._log("CAT300_EXEC_INTENT_INVALIDATED old_sig=%s by=HOLD"
           % b.sig)
    if c._obs is not None:
        c._obs.event(EV_SUP)
    return True
