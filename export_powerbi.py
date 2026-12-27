"""Export aggregate-only Power BI cube for public-report review.
Each row is a precomputed filter combination. Do not sum across All/detail rows.
"""
import argparse
from itertools import combinations
from pathlib import Path
import pandas as pd
from analyze import load, clean, economics

def main(data,output):
    raw,stores,customers,riders,assignment,costs,hourly=load(data)
    all_rows,orders,audit=clean(raw)
    p,cal=economics(orders,stores,costs,hourly)
    p=p.merge(assignment[["customer_id","experiment_group"]],on="customer_id",how="left",validate="many_to_one")
    assert p.experiment_group.notna().all()
    p["week"]=p.week.astype(str)
    p["store"]=p.store_id.astype(str)
    dims=["city","band","week","experiment_group","store"]
    cubes=[]
    for n in range(len(dims)+1):
        for keys in combinations(dims,n):
            keys=list(keys)
            tmp=p.copy() if not keys else p
            if not keys:
                tmp=tmp.assign(overall="All")
                keys=["overall"]
            g=tmp.groupby(keys).agg(orders=("order_id","size"),gmv=("gmv","sum"),net_gmv=("net_gmv","sum"),
                     on_time_orders=("on_time","sum"),net_revenue=("net_revenue","sum"),
                     rider_cost=("rider_cost_per_order","sum"),packaging=("packaging","sum"),
                     store_cost=("allocated_store_cost","sum"),cm=("cm","sum")).reset_index()
            rep=tmp.groupby(keys+["customer_id"]).size().rename("n").reset_index()
            rep["repeated"]=rep.n.ge(2)
            rr=rep.groupby(keys).agg(customers=("customer_id","size"),repeat_customers=("repeated","sum")).reset_index()
            g=g.merge(rr,on=keys)
            # The actual dataset has no empty enabled store-nights; halt if that changes.
            assert not cal.night_orders.eq(0).any(), "Cube requires explicit empty-night cost reconciliation"
            for col in dims:
                if col not in g:g[col]="All"
            if "overall" in g:g=g.drop(columns="overall")
            g=g[g.customers.ge(10)].copy()  # suppress small slices
            cubes.append(g)
    cube=pd.concat(cubes,ignore_index=True)
    cube["aov"]=cube.gmv/cube.orders
    cube["cm_per_order"]=cube.cm/cube.orders
    cube["repeat_rate"]=cube.repeat_customers/cube.customers
    cube["on_time_pct"]=cube.on_time_orders/cube.orders
    assert not cube.duplicated(dims).any()
    Path(output).parent.mkdir(parents=True,exist_ok=True)
    cube.to_csv(output,index=False)
if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--data",default="data")
    parser.add_argument("--out",default="local_output/powerbi_cube.csv")
    a=parser.parse_args();main(a.data,a.out)
