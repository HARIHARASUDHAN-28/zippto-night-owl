"""Reproduce aggregated bonus analysis. No customer-level data is exported."""
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats
from analyze import load, clean, economics, LAUNCH

def run(data):
    raw, stores, customers, riders, assignment, costs, hourly = load(data)
    _, orders, _ = clean(raw)
    post, _ = economics(orders, stores, costs, hourly)
    u = assignment.set_index("customer_id")[["experiment_group"]].copy()
    night = post[post.band.eq("Night")].groupby("customer_id").size()
    day = post[post.band.eq("Day")].groupby("customer_id").size()
    pre_day = orders[(orders.created_ist < LAUNCH) & orders.band.eq("Day")].groupby("customer_id").size()
    u["night_user"] = u.index.isin(night.index)
    u["day_orders"] = u.index.map(day).fillna(0)
    u["pre_day_orders"] = u.index.map(pre_day).fillna(0)
    behavior = []
    for flag, group in u.groupby("night_user"):
        behavior.append({"cohort": "Night purchaser" if flag else "No night purchase",
                         "users": len(group), "pre_day_orders_per_user": float(group.pre_day_orders.mean()),
                         "post_day_orders_per_user": float(group.day_orders.mean()),
                         "day_order_conversion_pct": float(100*group.day_orders.gt(0).mean())})
    # Randomized ITT effect on day ordering; includes all assigned users.
    free=u[u.experiment_group.eq("free_delivery")].day_orders
    ctrl=u[u.experiment_group.eq("control")].day_orders
    test=stats.ttest_ind(free,ctrl,equal_var=False)
    ci=test.confidence_interval()
    itt={"free":float(free.mean()),"control":float(ctrl.mean()),"difference":float(free.mean()-ctrl.mean()),
         "ci_low":float(ci.low),"ci_high":float(ci.high),"p_value":float(test.pvalue)}
    # Compare simple forecasts by rolling one-step backtests on launch weeks 13–16.
    series=post[post.band.eq("Night")].groupby("week").size().sort_index()
    y=series.to_numpy(dtype=float)
    models={"Last week": lambda a:a[-1],"Recent 4-week mean":lambda a:a[-4:].mean(),
            "Expanding mean":lambda a:a.mean()}
    scores={}
    for name, fn in models.items():
        errors=np.array([y[i]-fn(y[:i]) for i in range(4,len(y))])
        scores[name]={"mae":float(np.abs(errors).mean()),"rmse":float(np.sqrt(np.mean(errors**2)))}
    winner=min(scores,key=lambda k:scores[k]["mae"])
    estimate=float(models[winner](y))
    mae=scores[winner]["mae"]
    # Stable-level forecast. No future outcomes; ±MAE is an illustrative error band, not a confidence interval.
    future=[{"week":int(series.index[-1]+i),"orders":round(estimate),"low":round(max(0,estimate-mae)),"high":round(estimate+mae)} for i in range(1,5)]
    history=[{"week":int(w),"orders":int(n)} for w,n in series.items()]
    return {"day_behavior":behavior,"day_itt":itt,"forecast":{"history":history,"future":future,"model":winner,
            "backtests":scores,"total_4_weeks":int(sum(x["orders"] for x in future))}}
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--data",default="data");ap.add_argument("--out",default="bonus.json")
    args=ap.parse_args();result=run(args.data);Path(args.out).write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
