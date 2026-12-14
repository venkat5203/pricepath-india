from datetime import date, timedelta
from statistics import mean, pstdev
from collections import defaultdict
from pricepath.db import fetch_all


def smart_deals():
    today = date.today()
    rows = fetch_all("SELECT id, commodity, geography, source, base_unit, market_level, observed_date, price_value FROM price_observations WHERE is_simulated = 0 AND price_type = 'retail' AND quality_status = 'valid' AND price_value > 0 AND observed_date >= ? AND observed_date <= ? ORDER BY observed_date, id", ((today-timedelta(days=35)).isoformat(), today.isoformat()))
    groups = defaultdict(dict)
    for row in rows:
        key = tuple(row[k] for k in ('commodity','geography','source','base_unit','market_level'))
        groups[key][str(row['observed_date'])[:10]] = row
    result = []
    for key, history in groups.items():
        latest = max(history)
        day = date.fromisoformat(latest)
        current = float(history[latest]['price_value'])
        prior = [float(r['price_value']) for d,r in history.items() if 0 < (day-date.fromisoformat(d)).days <= 28]
        if len(prior) < 7 or (today-day).days > 2:
            continue
        avg = mean(prior)
        sd = pstdev(prior)
        z = (current-avg)/sd if sd else None
        old = history.get((day-timedelta(days=7)).isoformat())
        change = 100*(current/float(old['price_value'])-1) if old else None
        drop = (z is not None and z <= -2) or (change is not None and change <= -15)
        spike = (z is not None and z >= 2) or (change is not None and change >= 15)
        signal = 'mixed' if drop and spike else 'drop' if drop else 'spike' if spike else 'normal'
        score = round(max(0,min(100,50+100*(avg-current)/avg)))
        advice = 'Consider buying if needed' if signal == 'drop' and score >= 60 else 'Consider waiting if practical' if signal == 'spike' and score <= 40 else 'Compare local prices'
        result.append(dict(zip(('commodity','geography','source','unit','market_level'),key), date=latest, price=current, average=round(avg,2), z_score=round(z,2) if z is not None else None, change_7d=round(change,2) if change is not None else None, score=score, signal=signal, advice=advice, baseline_count=len(prior), evidence_id=history[latest]['id'], cause='Not established by price history alone.'))
    return sorted(result,key=lambda r:abs(r['score']-50),reverse=True)[:100]
