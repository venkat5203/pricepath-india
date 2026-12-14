(() => {
  const panel = document.getElementById('smartDeals');
  if (!panel) return;
  const output = panel.querySelector('[data-deals]');
  const button = panel.querySelector('button');
  button.addEventListener('click', async () => {
    button.disabled = true; output.textContent = 'Checking reported retail history...';
    try {
      const config = await fetch('/api/config').then(r => r.json());
      if (!config.apiBaseUrl) throw Error('Unavailable');
      const response = await fetch(config.apiBaseUrl.replace(/\/$/, '') + '/analytics/smart-deals');
      if (!response.ok) throw Error('Unavailable');
      const rows = await response.json();
      output.replaceChildren();
      if (!rows.length) output.textContent = 'No recent retail series has enough comparable history yet.';
      for (const row of rows.slice(0,12)) {
        const item = document.createElement('article');
        const heading = document.createElement('strong'); heading.textContent = `${row.commodity} · ${row.geography}`;
        const detail = document.createElement('p'); detail.textContent = `₹${row.price}/${row.unit} · prior average ₹${row.average} · ${row.date} · ${row.source}`;
        const advice = document.createElement('p'); advice.textContent = `${row.advice} · Deal score ${row.score}/100. ${row.cause}`;
        item.append(heading,detail,advice); output.append(item);
      }
    } catch (_) { output.textContent = 'Price intelligence is temporarily unavailable. Please try again later.'; }
    finally { button.disabled = false; }
  });
})();
