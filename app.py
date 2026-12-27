"""Privacy-conscious dashboard using published aggregates only.
One exact cube row per selection: never sum overlapping rollups.
"""
from pathlib import Path
import json
import pandas as pd
import streamlit as st
import altair as alt

ROOT=Path(__file__).parent
DIMS=["city","band","week","experiment_group","store"]
LABELS={"city":"City","band":"Hour band","week":"Week","experiment_group":"Experiment group","store":"Store"}
st.set_page_config(page_title="Zippto Night Owl",page_icon="🌙",layout="wide")

@st.cache_data
def load():
    return pd.read_csv(ROOT/"public_aggregate.csv",dtype={d:str for d in DIMS})
cube=load()
assert not cube.duplicated(DIMS).any()
answers=json.loads((ROOT/"answers.json").read_text())
audit=json.loads((ROOT/"audit.json").read_text())
exp=pd.read_csv(ROOT/"experiment.csv")
weekly=pd.read_csv(ROOT/"experiment_weekly.csv")

def options(d):
    v=cube.loc[cube[d]!="All",d].unique().tolist()
    return ["All"]+sorted(v,key=int if d=="week" else str)
def exact(selection):
    mask=pd.Series(True,index=cube.index)
    for d in DIMS:
        mask &= cube[d].eq(str(selection.get(d,"All")))
    return cube.loc[mask]
def breakdown(selection,dim):
    return pd.concat([exact({**selection,dim:v}) for v in options(dim)[1:]],ignore_index=True)
def money(v):
    return f"₹{v:,.2f}"
def chart(df,dim,metric,title,fmt=","):
    if df.empty:
        st.info("No reportable slices for this selection.")
        return
    data=df.copy()
    if dim=="week": data[dim]=data[dim].astype(int)
    x=alt.X(f"{dim}:O",title=LABELS[dim],sort=sorted(data[dim].unique().tolist()) )
    col=alt.condition(alt.datum[metric]<0,alt.value("#db6674"),alt.value("#2ba7a0"))
    c=alt.Chart(data).mark_bar(cornerRadiusTopLeft=4,cornerRadiusTopRight=4).encode(
       x=x,y=alt.Y(f"{metric}:Q",title=title),color=col,
       tooltip=[alt.Tooltip(f"{dim}:O",title=LABELS[dim]),alt.Tooltip(f"{metric}:Q",title=title,format=fmt)])
    st.altair_chart(c.properties(height=250),use_container_width=True)

st.title("Zippto Night Owl")
st.caption("Unit economics • launch cohort • 28 Sep–22 Nov 2026 (IST)")
st.sidebar.header("Explore the rollout")
selection={d:st.sidebar.selectbox(LABELS[d],options(d),key=d) for d in DIMS}
st.sidebar.caption("One selection per dimension. All uses a separately computed aggregate; small customer slices are suppressed.")
st.sidebar.markdown("[Analysis notebook](https://github.com/HARIHARASUDHAN-28/zippto-night-owl/blob/main/answers.ipynb) · [CFO report](https://github.com/HARIHARASUDHAN-28/zippto-night-owl/blob/main/Zippto_Night_Owl_Report.pdf)")
row=exact(selection)
if row.empty:
    st.warning("This combination has no reportable data (zero orders or a suppressed small slice). Change a filter.")
else:
    r=row.iloc[0]
    cards=st.columns(3)
    cards[0].metric("Delivered orders",f"{int(r.orders):,}")
    cards[1].metric("GMV",money(r.gmv))
    cards[2].metric("AOV",money(r.aov))
    cards=st.columns(3)
    cards[0].metric("Contribution margin / order",money(r.cm_per_order))
    cards[1].metric("Repeat customers",f"{100*r.repeat_rate:.2f}%")
    cards[2].metric("On-time delivery",f"{100*r.on_time_pct:.2f}%")
    st.caption("Repeat rate is distinct customers with ≥2 delivered orders within the selected slice. Select Night for night repeat rate.")
overview,unit,experiment,quality,bonus_tab,ask_tab=st.tabs(["Business overview","Unit economics","Experiment","Data quality","Bonus insights","Ask the Data"])
with overview:
    st.subheader("Orders across cities and hour bands")
    a,b=st.columns(2)
    with a: chart(breakdown(selection,"city"),"city","orders","Delivered orders")
    with b: chart(breakdown(selection,"band"),"band","orders","Delivered orders")
    st.subheader("Weekly demand")
    chart(breakdown(selection,"week"),"week","orders","Delivered orders")
    st.subheader("Store drill-down")
    sd=breakdown(selection,"store")
    if len(sd):
        st.dataframe(sd[["store","orders","gmv","aov","cm_per_order","repeat_rate","on_time_pct"]].sort_values("orders",ascending=False),
          hide_index=True,column_config={"store":"Store","orders":"Orders","gmv":st.column_config.NumberColumn("GMV",format="₹%.2f"),
          "aov":st.column_config.NumberColumn("AOV",format="₹%.2f"),"cm_per_order":st.column_config.NumberColumn("CM/order",format="₹%.2f"),
          "repeat_rate":st.column_config.NumberColumn("Repeat rate (fraction)",format="%.3f"),"on_time_pct":st.column_config.NumberColumn("On-time (fraction)",format="%.3f")})
    else: st.info("No reportable store slices.")
    st.caption("Breakdown charts compare all categories of the chart dimension while retaining the other filters.")
with unit:
    st.subheader("Margin per order: day versus night")
    chart(breakdown(selection,"band"),"band","cm_per_order","Margin per order (₹)",",.2f")
    st.subheader("City economics")
    chart(breakdown(selection,"city"),"city","cm_per_order","Margin per order (₹)",",.2f")
    if not row.empty:
        r=row.iloc[0]
        if r.orders:
            costs=pd.DataFrame({"Component":["Net revenue","Rider cost","Packaging","Night store cost","Contribution margin"],
              "INR per order":[r.net_revenue/r.orders,-r.rider_cost/r.orders,-r.packaging/r.orders,-r.store_cost/r.orders,r.cm_per_order]})
            st.dataframe(costs,hide_index=True,column_config={"INR per order":st.column_config.NumberColumn(format="₹%.2f")})
    st.caption("Costs follow the supplied cost sheet; day store operating cost is not supplied. Contribution margin is not total corporate profit.")
with experiment:
    st.subheader("Free delivery versus control")
    st.caption("Full randomized assigned population; not restricted by the dashboard filters.")
    a,b,c=st.columns(3)
    a.metric("Free delivery users",f"{answers['Q12']['free_delivery_users']:,}")
    b.metric("Control users",f"{answers['Q12']['control_users']:,}")
    c.metric("Night frequency lift",f"{answers['Q12']['frequency_lift_pct']:.2f}%")
    st.dataframe(exp,hide_index=True)
    st.caption("95% confidence intervals and p-values are differences at user level. Conversion is fraction; margin is INR per assigned user; AOV INR per order.")
    w=alt.Chart(weekly).mark_line(point=True).encode(x=alt.X("week:O",title="Week"),y=alt.Y("orders_per_assigned:Q",title="Night orders per assigned user"),color="experiment_group:N",tooltip=["week","experiment_group","orders_per_assigned"])
    st.altair_chart(w.properties(height=280),use_container_width=True)
    st.caption(f"Assignment split test p={answers['Q12']['split_p']:.3f}; city balance p={answers['Q12']['city_balance_p']:.3f}.")
with quality:
    st.subheader("Cleaning audit • full 16 weeks")
    stages=pd.DataFrame({"Stage":["Raw rows","After removing tests","After exact deduplication","After normalized ID deduplication","Delivered orders"],"Rows":[audit[k] for k in ["raw_rows","after_test_removal","after_exact_dedup","clean_rows_all_statuses","delivered_clean"]]})
    st.dataframe(stages,hide_index=True)
    st.write(f"UTC raw rows: {audit['raw_utc_rows']:,}; normalized city rows: {audit['city_rows_standardized']:,}; refund records: {audit['refund_rows']:,}; unmatched refunds: {audit['unmatched_refund_rows']:,}.")
    st.write(f"Enabled store-nights: {audit['store_nights']:,}; zero-order store-nights: {audit['zero_order_store_nights']:,}.")
    st.caption("Public aggregates only; no customer or order identifiers. See the repository for reproducible cleaning and analysis.")

with bonus_tab:
    bonus=json.loads((ROOT/"bonus.json").read_text())
    st.subheader("Do night users place more day orders?")
    st.caption("All 42,000 assigned users; cohort defined by whether the user purchased at night after launch. This is descriptive, not causal.")
    behavior=pd.DataFrame(bonus["day_behavior"])
    st.dataframe(behavior,hide_index=True)
    st.write("Post-launch daytime orders per assigned user are nearly identical in the two cohorts.")
    itt=bonus["day_itt"]
    st.write(f"Randomized free-delivery effect on day orders/user: {itt['difference']:+.3f} (95% CI {itt['ci_low']:+.3f} to {itt['ci_high']:+.3f}; p={itt['p_value']:.3f}). No statistically clear effect.")
    st.subheader("4-week night demand forecast")
    f=bonus["forecast"]
    a,b=st.columns(2)
    a.metric("Weekly forecast",f"{f['future'][0]['orders']:,}")
    b.metric("Next 4 weeks",f"{f['total_4_weeks']:,}")
    hist=pd.DataFrame(f["history"]).assign(series="Actual")
    future=pd.DataFrame(f["future"]).assign(series="Forecast")
    combined=pd.concat([hist,future],ignore_index=True)
    fc=alt.Chart(combined).mark_line(point=True).encode(x=alt.X("week:O",title="Dataset week"),y=alt.Y("orders:Q",title="Delivered night orders",scale=alt.Scale(zero=False)),color="series:N",tooltip=["week","orders","series"])
    st.altair_chart(fc.properties(height=280),use_container_width=True)
    st.dataframe(future[["week","orders","low","high"]],hide_index=True)
    st.dataframe(pd.DataFrame(f["backtests"]).T.reset_index(names="model"),hide_index=True)
    st.caption(f"Best one-step rolling backtest by MAE: {f['model']}. Weeks 17–20 are 23 Nov–20 Dec 2026, relative to the data cutoff. Low/high = forecast ± backtest MAE, illustrative only (not a calibrated prediction interval). Only eight observed weeks; not suitable for long-term extrapolation.")
with ask_tab:
    from ask_data import answer
    st.subheader("Ask the Data")
    st.caption("Rule-based natural-language lookup. Reads public aggregate metrics only; no LLM, external API, or personal data.")
    st.markdown("Try: **How many night orders in Bengaluru?** · **Night margin in Hyderabad** · **Forecast next 4 weeks** · **Free delivery lift**")
    if "questions_history" not in st.session_state: st.session_state.questions_history=[]
    for message in st.session_state.questions_history:
        with st.chat_message(message["role"]): st.markdown(message["text"])
    question=st.chat_input("Ask about an aggregate metric",key="bonus_ask")
    if question:
        result=answer(question,cube,answers,audit,bonus)
        st.session_state.questions_history += [{"role":"user","text":question},{"role":"assistant","text":result}]
        with st.chat_message("user"): st.markdown(question)
        with st.chat_message("assistant"): st.markdown(result)
