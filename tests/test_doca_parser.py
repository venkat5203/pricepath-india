from pricepath.sources.doca import fetch_doca_report, parse_doca_html


def test_parse_doca_retail_snapshot():
    html = """
    <html><body>
      <div>Date: 07/12/2026</div>
      <table>
        <tr><th>Commodities</th><th>Unit</th><th>Daily Average Retail Price</th></tr>
        <tr><td>Price As On</td><td></td><td>07/12/2026</td><td>30/11/2026</td><td>07/11/2026</td><td>07/06/2026</td><td>07/12/2025</td><td>07/12/2024</td></tr>
        <tr><td>Rice</td><td>1 Kg</td><td>48.59</td><td>48.42 (0.35)</td><td>48.27 (0.66)</td><td>42.39 (14.63)</td><td>41.90 (15.97)</td><td>43.11 (12.71)</td></tr>
      </table>
    </body></html>
    """
    rows = parse_doca_html(html, "retail", "https://example.gov.in/retail")
    assert len(rows) == 6
    by_date = {row["observed_date"]: row for row in rows}
    assert by_date["2026-12-07"]["price_value"] == 48.59
    assert by_date["2026-06-07"]["price_value"] == 42.39
    assert by_date["2026-12-07"]["geography"] == "India"
    assert by_date["2026-12-07"]["is_simulated"] is False


def test_doca_fetch_retries_once_after_timeout(monkeypatch):
    import requests
    import pricepath.sources.doca as module

    html = """
    <html><body>
      <div>Date: 07/12/2026</div>
      <table>
        <tr><th>Commodities</th><th>Unit</th><th>Daily Average Retail Price</th></tr>
        <tr><td>Price As On</td><td></td><td>07/12/2026</td><td>30/11/2026</td><td>07/11/2026</td><td>07/06/2026</td><td>07/12/2025</td><td>07/12/2024</td></tr>
        <tr><td>Rice</td><td>1 Kg</td><td>48.59</td><td>48.42</td><td>48.27</td><td>42.39</td><td>41.90</td><td>43.11</td></tr>
      </table>
    </body></html>
    """

    class Response:
        status_code = 200
        text = html

        @staticmethod
        def raise_for_status():
            return None

    calls = []

    def fake_get(*args, **kwargs):
        calls.append((args, kwargs))
        if len(calls) == 1:
            raise requests.exceptions.Timeout("temporary timeout")
        return Response()

    monkeypatch.setattr(module.requests, "get", fake_get)
    monkeypatch.setattr(module.time, "sleep", lambda seconds: None)

    rows = fetch_doca_report("https://example.gov.in/retail", "retail")

    assert len(calls) == 2
    assert len(rows) == 6


def test_parser_refuses_to_fabricate_missing_historical_dates():
    import pytest
    html = """
    <html><body>
      <div>Date: 07/12/2026</div>
      <table>
        <tr><th>Commodities</th><th>Unit</th><th>Daily Average Retail Price</th></tr>
        <tr><td>Rice</td><td>1 Kg</td><td>48.59</td></tr>
      </table>
    </body></html>
    """
    with pytest.raises(ValueError, match="explicit date anchors"):
        parse_doca_html(html, "retail", "https://example.gov.in/retail")
