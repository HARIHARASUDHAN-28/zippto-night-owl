"""Deterministic natural-language lookup over public aggregate data; no LLM or raw data."""
import re

DIMS = ["city","band","week","experiment_group","store"]
ALIASES = {"bengaluru":"Bengaluru","bangalore":"Bengaluru","blr":"Bengaluru",
           "mumbai":"Mumbai","bombay":"Mumbai","hyderabad":"Hyderabad","hyd":"Hyderabad",
           "gurugram":"Gurugram","gurgaon":"Gurugram"}

def answer(question, cube, answers, audit, bonus):
    q=question.lower().strip().replace("_"," ")
    if not q:
        return "Enter a question."
    if any(x in q for x in ("forecast","predict","next four","next 4")):
        f=bonus["forecast"]
        return f"Forecast from the dataset cutoff (weeks 17–20): {f['future'][0]['orders']:,} delivered night orders each week; {f['total_4_weeks']:,} total. Model: {f['model']}. Rolling one-week MAE: {f['backtests'][f['model']]['mae']:.0f}. Not a guaranteed prediction."
    if ("night user" in q or "night purchaser" in q) and ("day" in q or "daytime" in q):
        b={x["cohort"]:x for x in bonus["day_behavior"]}
        return f"Since launch, night purchasers average {b['Night purchaser']['post_day_orders_per_user']:.3f} daytime orders/user versus {b['No night purchase']['post_day_orders_per_user']:.3f} among users with no night order. This observational comparison is not causal."
    if "lift" in q and ("free" in q or "experiment" in q):
        return f"Free-delivery night-order frequency lift: {answers['Q12']['frequency_lift_pct']:.2f}% versus control (all assigned users)."
    if "duplicate" in q:
        return f"{audit['duplicates_removed']:,} duplicate rows removed after tests; {audit['remaining_duplicate_ids']} remaining duplicate IDs."
    if "utc" in q:
        return f"{audit['raw_utc_rows']:,} raw UTC rows."
    if ("worst" in q or "most negative" in q) and "city" in q and ("margin" in q or "night" in q):
        city=answers["Q7_worst_city"]; row=cube[(cube.city==city)&(cube.band=="Night")&(cube.week=="All")&(cube.experiment_group=="All")&(cube.store=="All")].iloc[0]
        return f"{city} had the most negative night contribution margin per order: ₹{row.cm_per_order:,.2f}."
    if "share" in q and "night" in q and not any(re.search(r"\b"+a+r"\b",q) for a in ALIASES) and "week" not in q and "control" not in q and "free delivery" not in q:
        return f"Night share since launch: {answers['Q3_night_share_pct']:.2f}% of delivered orders."
    if "all 16" in q or "after cleaning" in q or "full 16" in q:
        if "order" in q and ("delivered" in q or "clean" in q):
            return f"{audit['delivered_clean']:,} delivered orders across all 16 weeks after cleaning."
        return "Only the delivered-order count is supported across the full 16 weeks. Other dashboard metrics use the launch window."
    if "refund" in q:
        return "Since launch: " + "; ".join(f"{b} refund rate {v:.2f}%" for b,v in answers["Q9_refund_pct"].items()) + ". Filtered refund rates are not exported."
    if any(x in q for x in ("customer id","order id","rider id","personal","email","phone","raw data")):
        return "Only published aggregate metrics are available; individual-level data is not accessible."
    sel={d:"All" for d in DIMS}
    cities={v for a,v in ALIASES.items() if re.search(r"\b"+a+r"\b",q)}
    if len(cities)>1:
        return "Please ask for one city at a time."
    if cities:sel["city"]=cities.pop()
    night=bool(re.search(r"\bnight\b",q))
    day=bool(re.search(r"\b(day|daytime)\b",q))
    if night and day:
        return "Please ask for Day or Night separately, or use the Unit economics comparison chart."
    sel["band"]="Night" if night else "Day" if day else "All"
    weeks=re.findall(r"\bweek\s+(\d+)\b",q)
    if len(weeks)>1:return "Please ask for one week at a time."
    if weeks:
        if not 9<=int(weeks[0])<=16:return "Dashboard metrics cover weeks 9–16 only."
        sel["week"]=weeks[0]
    if "free delivery" in q or "free-delivery" in q:
        if "control" in q:return "Please ask for one experiment group at a time or use the Experiment tab."
        sel["experiment_group"]="free_delivery"
    elif "control" in q:sel["experiment_group"]="control"
    stores=re.findall(r"\bs(?:ben|mum|gur|hyd)\d{2}\b",q)
    if len(stores)>1:return "Please ask for one store at a time."
    if stores:sel["store"]=stores[0].upper()
    if any(x in q for x in ("why","cause","recommend","compare","difference","rank","highest","lowest","top ","profit","conversion","rider","packaging","cost","frequency")):
        return "This lookup supports exact aggregates, not causal explanations, rankings, or custom analysis. Try 'night margin in Hyderabad' or use the relevant dashboard tab."
    if "net gmv" in q: metric="net_gmv";label="Net GMV";fmt=lambda x:f"₹{x:,.2f}"
    elif "gmv" in q: metric="gmv";label="GMV";fmt=lambda x:f"₹{x:,.2f}"
    elif "aov" in q or "average order value" in q:metric="aov";label="AOV";fmt=lambda x:f"₹{x:,.2f}"
    elif "margin" in q:metric="cm_per_order";label="Contribution margin/order";fmt=lambda x:f"₹{x:,.2f}"
    elif "on-time" in q or "on time" in q or "ontime" in q:metric="on_time_pct";label="On-time delivery";fmt=lambda x:f"{100*x:.2f}%"
    elif "repeat" in q:metric="repeat_rate";label="Repeat customer rate";fmt=lambda x:f"{100*x:.2f}%"
    elif "order" in q:metric="orders";label="Delivered orders";fmt=lambda x:f"{int(x):,}"
    else:return "I can answer delivered orders, GMV, net GMV, AOV, margin/order, repeat rate, on-time %, UTC, duplicates, forecast, and frequency lift. Try 'night margin in Hyderabad'."
    mask=cube[DIMS[0]].eq(sel[DIMS[0]])
    for d in DIMS[1:]:mask &= cube[d].eq(sel[d])
    row=cube.loc[mask]
    if len(row)!=1:return "No reportable aggregate for that combination. It may have zero orders or be suppressed for privacy."
    scope=", ".join(f"{k}: {v}" for k,v in sel.items() if v!="All") or "all launch orders"
    return f"**{label}: {fmt(row.iloc[0][metric])}**. Scope: {scope}; 28 Sep–22 Nov 2026, IST. Source: published aggregate cube."
