"""Reproducible Zippto analysis. Raw data stays local; aggregate output only."""
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats

LAUNCH = pd.Timestamp("2026-09-28")
END = pd.Timestamp("2026-11-23")  # exclusive end of 16-week observation
START = pd.Timestamp("2026-08-03")
CITY = {"bengaluru":"Bengaluru","bangalore":"Bengaluru","blr":"Bengaluru",
        "mumbai":"Mumbai","bombay":"Mumbai","gurugram":"Gurugram","gurgaon":"Gurugram",
        "hyderabad":"Hyderabad","hyd":"Hyderabad"}

def load(data):
    p=Path(data)
    file=p/"orders.csv"
    raw=pd.read_csv(file if file.exists() else p/"orders(1).csv")
    stores=pd.read_csv(p/"stores.csv")
    customers=pd.read_csv(p/"customers.csv")
    riders=pd.read_csv(p/"riders.csv")
    assignment=pd.read_csv(p/"experiment_assignment.csv")
    costs=json.loads((p/"cost_sheet.json").read_text())
    hourly=pd.read_csv(p/"cost_rider_by_hour.csv")
    return raw, stores, customers, riders, assignment, costs, hourly

def clean(raw):
    audit={"raw_rows":len(raw),"raw_exact_duplicate_rows":int(raw.duplicated().sum()),
           "raw_utc_rows":int(raw.created_at.str.endswith("Z").sum()),
           "raw_test_rows":int(raw.is_test.sum()),
           "raw_promo_missing":int(raw.promo_code.isna().sum()),
           "raw_delivery_minutes_missing":int(raw.delivered_minutes.isna().sum())}
    d=raw.loc[~raw.is_test].copy()
    audit["after_test_removal"]=len(d)
    audit["exact_duplicates_removed_after_tests"]=int(d.duplicated().sum())
    d=d.drop_duplicates().copy()
    audit["after_exact_dedup"]=len(d)
    city=d.city.str.strip().str.lower().map(CITY)
    assert city.notna().all(), "Unknown city spelling"
    audit["city_rows_standardized"]=int(d.city.ne(city).sum())
    d["city"]=city
    utc=d.created_at.str.endswith("Z")
    assert (utc == d.source_system.eq("legacy_pos")).all()
    audit["utc_converted_after_exact_dedup"]=int(utc.sum())
    d["created_ist"]=pd.to_datetime(d.created_at.where(~utc),errors="coerce")
    d.loc[utc,"created_ist"]=pd.to_datetime(d.loc[utc,"created_at"],utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    assert d.created_ist.notna().all()
    comparable=[c for c in d if c not in ["source_system","created_at"]]
    # Assert duplicate IDs represent exactly the same normalized business record.
    dupe=d[d.order_id.duplicated(False)]
    assert not dupe[comparable].drop_duplicates().order_id.duplicated().any(), "Conflicting order IDs require review"
    audit["normalized_duplicate_ids_removed"]=int(d.order_id.duplicated().sum())
    d=d.sort_values("source_system").drop_duplicates("order_id").copy()
    audit["duplicates_removed"]=audit["exact_duplicates_removed_after_tests"]+audit["normalized_duplicate_ids_removed"]
    audit["clean_rows_all_statuses"]=len(d)
    audit["remaining_duplicate_ids"]=int(d.order_id.duplicated().sum())
    audit["remaining_test_rows"]=int(d.is_test.sum())
    audit["status_counts"]=d.status.value_counts().to_dict()
    d["hour"]=d.created_ist.dt.hour
    d["band"]=np.where(d.hour.lt(4),"Night","Day")
    d["date"]=d.created_ist.dt.normalize()
    d["week"]=((d.date-START).dt.days//7+1)
    refunds=d.loc[d.status.eq("REFUNDED")].copy()
    assert refunds.gmv.lt(0).all()
    refunds["parent_id"]=refunds.order_id.str.replace(r"-R$","",regex=True)
    positive=d[d.status.eq("DELIVERED")].copy()
    audit["refund_rows"]=len(refunds)
    audit["unmatched_refund_rows"]=int((~refunds.parent_id.isin(positive.order_id)).sum())
    r=refunds.groupby("parent_id").gmv.sum().mul(-1)
    positive["refund_amount"]=positive.order_id.map(r).fillna(0)
    positive["net_gmv"]=positive.gmv-positive.refund_amount
    positive["on_time"]=positive.delivered_minutes.le(positive.promised_minutes)
    assert positive.delivered_minutes.notna().all()
    audit["delivered_clean"]=len(positive)
    return d,positive,audit

def economics(orders,stores,costs,hourly):
    post=orders.loc[orders.created_ist.ge(LAUNCH)&orders.created_ist.lt(END)].copy()
    post=post.merge(hourly,on="hour",how="left",validate="many_to_one")
    assert post.rider_cost_per_order.notna().all()
    post["net_revenue"]=costs["gross_margin_on_goods"]*(post.gmv-post.discount)+post.delivery_fee
    post["packaging"]=costs["packaging_cost_per_order"]
    post["variable_cm"]=post.net_revenue-post.rider_cost_per_order-post.packaging
    n=post[post.band.eq("Night")]
    enabled=stores.loc[stores.night_enabled,["store_id","city"]]
    calendar=enabled.merge(pd.DataFrame({"date":pd.date_range(LAUNCH,END-pd.Timedelta(days=1))}),how="cross")
    counts=n.groupby(["store_id","date"]).size().rename("night_orders").reset_index()
    calendar=calendar.merge(counts,on=["store_id","date"],how="left",validate="one_to_one")
    calendar.night_orders=calendar.night_orders.fillna(0).astype(int)
    calendar["store_cost"]=costs["night_store_cost_per_store_per_night_inr"]
    calendar["week"]=(calendar.date-START).dt.days//7+1
    assert n.store_id.isin(enabled.store_id).all()
    per=calendar.set_index(["store_id","date"])
    lookup=(per.store_cost/per.night_orders.replace(0,np.nan))
    post["allocated_store_cost"]=0.0
    ix=post.band.eq("Night")
    post.loc[ix,"allocated_store_cost"]=pd.MultiIndex.from_frame(post.loc[ix,["store_id","date"]]).map(lookup).to_numpy()
    post["cm"]=post.variable_cm-post.allocated_store_cost
    return post,calendar

def margin_summary(post,calendar,keys):
    g=post.groupby(keys).agg(orders=("order_id","size"),gmv=("gmv","sum"),net_gmv=("net_gmv","sum"),
          net_revenue=("net_revenue","sum"),rider=("rider_cost_per_order","sum"),
          packaging=("packaging","sum"),variable_cm=("variable_cm","sum")).reset_index()
    c=calendar.assign(band="Night")
    fixed=c.groupby(keys).store_cost.sum().reset_index()
    g=g.merge(fixed,on=keys,how="outer").fillna(0)
    g["cm"]=g.variable_cm-g.store_cost
    g["cm_per_order"]=g.cm/g.orders.replace(0,np.nan)
    return g

def experiment(post,assignment,customers,orders):
    night=post[post.band.eq("Night")]
    a=assignment[["customer_id","experiment_group"]].merge(customers[["customer_id","city"]],on="customer_id",validate="one_to_one")
    pre=orders[orders.created_ist.lt(LAUNCH)].groupby("customer_id").size()
    n=night.groupby("customer_id").agg(frequency=("order_id","size"),gmv=("gmv","sum"),margin=("cm","sum"))
    a=a.join(n,on="customer_id").fillna({"frequency":0,"gmv":0,"margin":0})
    a["conversion"]=a.frequency.gt(0).astype(int)
    a["pre_orders"]=a.customer_id.map(pre).fillna(0)
    groups=["free_delivery","control"]
    x,y=[a[a.experiment_group.eq(k)] for k in groups]
    metrics=[]
    for k in ["conversion","frequency","margin","pre_orders"]:
        u,v=x[k],y[k]
        ci=stats.ttest_ind(u,v,equal_var=False).confidence_interval()
        metrics.append({"metric":k,"free_delivery":u.mean(),"control":v.mean(),"difference":u.mean()-v.mean(),"ci_low":ci.low,"ci_high":ci.high,"p_value":stats.ttest_ind(u,v,equal_var=False).pvalue})
    # AOV ratio estimator; user-level delta method preserves randomization unit.
    def ratio(g):
        r=g.gmv.sum()/g.frequency.sum()
        z=(g.gmv-r*g.frequency)/g.frequency.mean()
        return r,z.var(ddof=1)/len(g)
    r1,v1=ratio(x);r0,v0=ratio(y);se=np.sqrt(v1+v0)
    metrics.append({"metric":"aov","free_delivery":r1,"control":r0,"difference":r1-r0,"ci_low":r1-r0-1.96*se,"ci_high":r1-r0+1.96*se,"p_value":2*stats.norm.sf(abs(r1-r0)/se)})
    weekly=night.merge(assignment[["customer_id","experiment_group"]],on="customer_id",validate="many_to_one").groupby(["week","experiment_group"]).size().rename("orders").reset_index()
    weekly["orders_per_assigned"]=weekly.orders/weekly.experiment_group.map(a.experiment_group.value_counts())
    split=stats.chisquare([len(x),len(y)]).pvalue
    city_p=stats.chi2_contingency(pd.crosstab(a.city,a.experiment_group)).pvalue
    return pd.DataFrame(metrics),weekly,{"free_delivery_users":len(x),"control_users":len(y),"split_p":split,"city_balance_p":city_p,"frequency_lift_pct":100*(x.frequency.mean()/y.frequency.mean()-1)}

def run(data):
    raw,stores,customers,riders,assignment,costs,hourly=load(data)
    all_rows,orders,audit=clean(raw)
    p,cal=economics(orders,stores,costs,hourly)
    by_band=margin_summary(p,cal,["band"])
    by_city=margin_summary(p,cal,["city","band"])
    band=p.groupby("band").agg(orders=("order_id","size"),gmv=("gmv","sum"),aov=("gmv","mean"),on_time=("on_time","mean"),refund=("refund_amount","sum"))
    band["refund_pct"]=100*band.refund/band.gmv
    band["on_time_pct"]=100*band.on_time
    net=p.groupby("city").net_gmv.sum().sort_values(ascending=False)
    repeat=p[p.band.eq("Night")].groupby("customer_id").size()
    metrics,weekly,experiment_info=experiment(p,assignment,customers,orders)
    answers={"Q1_delivered":len(orders),"Q2_net_gmv":net.to_dict(),"Q3_night_share_pct":100*p.band.eq("Night").mean(),
        "Q4_aov":band.aov.to_dict(),"Q5_ontime_pct":band.on_time_pct.to_dict(),
        "Q6_cm_per_order":by_band.set_index("band").cm_per_order.to_dict(),
        "Q7_worst_city":by_city.query("band == 'Night'").sort_values("cm_per_order").iloc[0].city,
        "Q8_repeat_pct":100*repeat.ge(2).mean(),"Q9_refund_pct":band.refund_pct.to_dict(),
        "Q10_duplicates":audit["duplicates_removed"],"Q11_utc_raw":audit["raw_utc_rows"],
        "Q12":experiment_info}
    audit["zero_order_store_nights"]=int(cal.night_orders.eq(0).sum())
    audit["store_nights"]=len(cal)
    audit["total_night_store_cost"]=float(cal.store_cost.sum())
    return answers,audit,by_band,by_city,metrics,weekly

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--data",default="data")
    ap.add_argument("--out",default="local_output")
    args=ap.parse_args()
    out=Path(args.out);out.mkdir(parents=True,exist_ok=True)
    ans,audit,band,city,exp,weekly=run(args.data)
    for name,obj in [("answers",ans),("audit",audit)]:
        (out/(name+".json")).write_text(json.dumps(obj,indent=2,default=float))
    for name,df in [("margin_by_band",band),("margin_by_city",city),("experiment",exp),("experiment_weekly",weekly)]:
        df.to_csv(out/(name+".csv"),index=False)
    print(json.dumps(ans,indent=2,default=float))
    print(json.dumps(audit,indent=2,default=float))
