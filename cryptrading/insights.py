"""Comparaisons sur clôtures communes et explication des décisions archivées."""
import json
from collections import defaultdict
from statistics import mean

from fastapi import HTTPException

from . import multi
from .engine import PAIRS
from .experiment import VARIANTS
from .monitor import read_db


def prices(control, folder):
    from .dashboard import candles
    many=(folder/"selection.json").exists()
    codes=multi.universe(folder) if many else PAIRS
    history=(folder if many else control.data)/"history"
    result={}
    for pair,code in codes.items():
        path=history/f"{code}_60.parquet"
        result[pair]={r[0]:r[4] for r in candles(path,path.stat().st_mtime_ns)} if path.exists() else {}
    return result


def metrics(values):
    peak=values[0]
    draw=0
    for v in values:
        peak=max(peak,v)
        draw=min(draw,100*(v/peak-1))
    return dict(values=[100*(v/values[0]-1) for v in values],draw=draw)


def activity(events,start,end):
    paid={}
    count=fees=wins=closed=0
    for ts,pair,side,qty,price,fee in events:
        amount=float(qty)*float(price)
        if side=="achat":
            paid[pair]=amount+float(fee)
        if not start<ts<=end:
            continue
        count+=1
        fees+=float(fee)
        if side=="vente" and pair in paid:
            closed+=1
            wins+=amount-float(fee)>paid.pop(pair)
    return dict(count=count,fees=fees,closed=closed,win=100*wins/closed if closed else None)


def compare(control, keys, hours):
    sessions={}
    common=None
    for key in dict.fromkeys(keys):
        folder=control.selected(key)
        group={}
        for name in VARIANTS:
            with read_db(folder/f"{name}.sqlite3") as db:
                points={h:(t,float(v)) for h,t,v in db.execute(
                    "SELECT hour,ts,equity FROM decisions ORDER BY hour DESC LIMIT 721")}
                common=set(points) if common is None else common.intersection(points)
                group[name]=points
        sessions[key]=(folder,group)
    if not common:
        return dict(times=[],rows=[])
    times=sorted(h for h in common if h>=max(common)-hours*3600)
    if len(times)<2:
        return dict(times=times,rows=[])
    rows=[]
    for key,(folder,group) in sessions.items():
        for name,points in group.items():
            first,last=points[times[0]][0],points[times[-1]][0]
            with read_db(folder/f"{name}.sqlite3") as db:
                cfg=json.loads(db.execute("SELECT settings FROM portfolio").fetchone()[0])
                events=db.execute("""SELECT ts,pair,action,qty,price,fee FROM journal
                    WHERE action IN ('achat','vente') AND ts<=? ORDER BY id""",(last,))
                rows.append(dict(key=key,name=name,**metrics([points[h][1] for h in times]),
                                 **activity(events,first,last)))
        basket=prices(control,folder)
        if basket and all(all(h in series for h in times) for series in basket.values()):
            fee=float(cfg["fee_pct"])/100
            slip=float(cfg["slippage_pct"])/100
            factor=(1-fee)*(1-slip)/((1+fee)*(1+slip))
            values=[1]+[factor*mean(series[h]/series[times[0]] for series in basket.values()) for h in times[1:]]
            rows.append(dict(key=key,name="conservation",**metrics(values)))
    return dict(times=times,rows=sorted(rows,key=lambda r:-r["values"][-1]))


def decision(control,key,name,pair,hour):
    folder=control.selected(key)
    if name not in VARIANTS:
        raise HTTPException(404,"Variante inconnue.")
    with read_db(folder/f"{name}.sqlite3") as db:
        row=db.execute("SELECT ts,detail FROM decisions WHERE hour=?",(hour,)).fetchone()
        item=json.loads(row[1]).get(pair) if row else None
        if not item:
            raise HTTPException(404,"Décision introuvable.")
        events=[dict(x) for x in db.execute("SELECT action,reason,price,qty,fee FROM journal WHERE ts=? AND pair=? ORDER BY id",(row[0],pair))]
    articles=[]
    refs=item.get("alerts") or []
    if not refs and item["blocked"].startswith("alerte négative "):
        refs=[item["blocked"].split()[-1]]
    if refs:
        with read_db(control.root/"news.sqlite3") as db:
            for ref in refs:
                articles.extend(dict(x) for x in db.execute("""SELECT title,url,published,provider
                    FROM headlines LEFT JOIN classifiers USING(id) WHERE id LIKE ? AND classified<=?""",
                    (ref+"%",row[0])))
    return dict(ts=row[0],detail=item,events=events,articles=articles)


def alerts(control,key):
    folder=control.selected(key)
    basket=prices(control,folder)
    if not basket or not (control.root/"news.sqlite3").exists():
        return []
    groups=defaultdict(list)
    with read_db(control.root/"news.sqlite3") as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='classifiers'").fetchone():
            return []
        for ts,raw,provider,source in db.execute("""SELECT classified,assets,provider,source
                FROM headlines JOIN classifiers USING(id) WHERE tone='negative' AND classified IS NOT NULL"""):
            h=((ts+3599)//3600)*3600
            assets=json.loads(raw)
            returns=[100*(series[h+21600]/series[h]-1) for pair,series in basket.items()
                     if ("MARKET" in assets or pair.split("/")[0] in assets) and h in series and h+21600 in series]
            if returns:
                groups[provider,source].append(mean(returns))
    return [dict(model=k[0],url=k[1],count=len(v),down=sum(x<0 for x in v),change=mean(v))
            for k,v in groups.items()]


def impact(folder):
    """Match vetoes to completed reference trades on the same pair and UTC hour."""
    from collections import Counter
    from .experiment import closed_trades

    results = []
    for name in VARIANTS:
        with read_db(folder / f"{name}.sqlite3") as db:
            if name == "référence":
                trades = closed_trades(db.execute(
                    "SELECT ts,pair,action,reason,qty,price,fee FROM journal ORDER BY id"))
                baseline = {(ts // 3600, pair): value for (ts, pair), value in trades.items()}
            reasons = Counter()
            matched = []
            vetoes = 0
            for hour, detail in db.execute("SELECT hour,detail FROM decisions"):
                for pair, row in json.loads(detail).items():
                    reason = row.get("blocked")
                    if reason:
                        reasons["alerte négative" if reason.startswith("alerte négative") else reason] += 1
                        if reason != "pause manuelle":
                            vetoes += 1
                            gain = baseline.get((hour // 3600, pair))
                            if gain is not None:
                                matched.append(gain)
                    elif row.get("unavailable"):
                        reasons["données indisponibles"] += 1
                    elif row.get("forwarded") == "achat":
                        reasons["achat transmis"] += 1
                    elif row.get("signal") == "achat":
                        reasons["position déjà ouverte"] += 1
                    else:
                        reasons["sans signal d’achat"] += 1
            refusals = dict(db.execute(
                "SELECT reason,count(*) FROM journal WHERE action='refus' GROUP BY reason"))
            results.append(dict(name=name, reasons=dict(reasons.most_common()), refusals=refusals,
                                vetoes=vetoes, matched=len(matched),
                                missed=sum(v for v in matched if v > 0),
                                avoided=-sum(v for v in matched if v < 0)))
    return results
