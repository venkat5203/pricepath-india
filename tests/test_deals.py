from datetime import date, timedelta
from unittest.mock import patch
from pricepath.services.deals import smart_deals


def records(current=30, age=0, count=10):
    end = date.today()-timedelta(days=age)
    return [dict(id=i, commodity='Tomato', geography='Hyderabad', source='test', base_unit='kg', market_level='retail', observed_date=(end-timedelta(days=count-i)).isoformat(), price_value=40 if i<count else current) for i in range(count+1)]


def test_drop():
    with patch('pricepath.services.deals.fetch_all',return_value=records()):
        row=smart_deals()[0]
        assert row['signal']=='drop' and row['score']==75 and row['change_7d']==-25
        assert row['baseline_count']==10 and row['z_score'] is None


def test_spike():
    with patch('pricepath.services.deals.fetch_all',return_value=records(60)):
        assert smart_deals()[0]['signal']=='spike'


def test_stale_and_short_history():
    for rows in (records(age=3),records(count=6)):
        with patch('pricepath.services.deals.fetch_all',return_value=rows):
            assert smart_deals()==[]
