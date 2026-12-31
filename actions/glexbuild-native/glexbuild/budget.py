"""Conservative budget sizing from provider-verified metered compute snapshots.
No API dispatch. Dollars here measure included credits, not charges."""
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR
from datetime import datetime, timezone
from .model import GlexBuildError

MAX_SNAPSHOT_AGE_SECONDS=900
def _decimal(value):
    try:v=Decimal(str(value))
    except InvalidOperation as err:raise GlexBuildError("Invalid budget amount") from err
    if not v.is_finite() or v<0 or v>1000000:raise GlexBuildError("Invalid budget amount")
    return v

def github_private_budget(included,used,rate,job_seconds,reserve_minutes,observed_at,hard_stop=False,now=None):
    """Estimate only, based on a fresh manually/independently observed account snapshot."""
    total,spent,per_min=map(_decimal,(included,used,rate))
    seconds=_decimal(job_seconds);reserve=_decimal(reserve_minutes)
    if per_min<=0 or seconds<=0:raise GlexBuildError("Runner rate and job duration must be positive")
    try:
        observed=datetime.fromisoformat(observed_at.replace('Z','+00:00'))
        if observed.tzinfo is None:raise ValueError()
        age=(now or datetime.now(timezone.utc))-observed
    except (ValueError,TypeError) as err:raise GlexBuildError("Require timezone-aware observation timestamp") from err
    remaining=max(Decimal(0),total-spent)
    minutes=int((remaining/per_min).to_integral_value(rounding=ROUND_FLOOR))
    job=int((seconds/60).to_integral_value(rounding=ROUND_CEILING))
    minimum=job+int(reserve.to_integral_value(rounding=ROUND_CEILING))
    issues=[]
    if not (0<=age.total_seconds()<=MAX_SNAPSHOT_AGE_SECONDS):issues.append("provider quota snapshot is stale or in the future")
    if not hard_stop:issues.append("zero-cost hard stop not confirmed")
    if minutes<minimum:issues.append("insufficient included compute for requested job plus reserve")
    return {"provider":"github-private","included_usd":str(total),"used_usd":str(spent),"remaining_usd":str(remaining),"runner_rate_per_minute_usd":str(per_min),"max_whole_minutes":minutes,"estimated_job_minutes":job,"required_with_reserve_minutes":minimum,"estimated_included_cost_usd":str(per_min*job),"fits_observed_quota":not issues,"issues":issues,"max_paid_cost_usd":0,"remote_dispatch_authorized":False,"note":"Estimate only. Reconfirm current quota, runner rate, storage, hard stop and permissions before any dispatch."}
