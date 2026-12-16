"""Single-page observability dashboard HTML."""

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>local-slm-router</title>
  <script src="https://cdn.tailwindcss.com"></script>
</head>
<body class="bg-slate-950 text-slate-100 min-h-screen">
  <div class="max-w-6xl mx-auto px-4 py-8">
    <header class="mb-8">
      <h1 class="text-3xl font-bold tracking-tight text-emerald-400">local-slm-router</h1>
      <p class="text-slate-400 mt-1">Live routing telemetry — local SLM vs cloud</p>
    </header>

    <div class="grid grid-cols-1 md:grid-cols-4 gap-4 mb-8">
      <div class="rounded-xl bg-slate-900 border border-slate-800 p-4">
        <p class="text-xs uppercase text-slate-500">Local %</p>
        <p id="local-pct" class="text-2xl font-semibold text-emerald-400">—</p>
      </div>
      <div class="rounded-xl bg-slate-900 border border-slate-800 p-4">
        <p class="text-xs uppercase text-slate-500">Cloud %</p>
        <p id="cloud-pct" class="text-2xl font-semibold text-sky-400">—</p>
      </div>
      <div class="rounded-xl bg-slate-900 border border-slate-800 p-4">
        <p class="text-xs uppercase text-slate-500">USD saved (cum.)</p>
        <p id="savings" class="text-2xl font-semibold text-amber-400">—</p>
      </div>
      <div class="rounded-xl bg-slate-900 border border-slate-800 p-4">
        <p class="text-xs uppercase text-slate-500">Total requests</p>
        <p id="total" class="text-2xl font-semibold">—</p>
      </div>
    </div>

    <div class="grid grid-cols-1 md:grid-cols-2 gap-4 mb-8">
      <div class="rounded-xl bg-slate-900 border border-slate-800 p-4">
        <h2 class="text-sm font-medium text-slate-300 mb-3">Latency (ms)</h2>
        <dl class="grid grid-cols-2 gap-2 text-sm">
          <dt class="text-slate-500">Local P50</dt><dd id="lat-local-p50" class="text-right">—</dd>
          <dt class="text-slate-500">Local P95</dt><dd id="lat-local-p95" class="text-right">—</dd>
          <dt class="text-slate-500">Cloud P50</dt><dd id="lat-cloud-p50" class="text-right">—</dd>
          <dt class="text-slate-500">Cloud P95</dt><dd id="lat-cloud-p95" class="text-right">—</dd>
        </dl>
      </div>

      <div class="rounded-xl bg-slate-900 border border-slate-800 p-4">
        <h2 class="text-sm font-medium text-slate-300 mb-3">Prompt tester</h2>
        <textarea id="test-prompt" rows="4" class="w-full rounded-lg bg-slate-950 border border-slate-700 p-2 text-sm mb-2" placeholder="Enter a prompt to classify and complete..."></textarea>
        <button id="test-btn" class="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-sm font-medium">Send</button>
        <pre id="test-result" class="mt-2 text-xs text-slate-400 whitespace-pre-wrap max-h-32 overflow-auto"></pre>
      </div>
    </div>

    <div class="rounded-xl bg-slate-900 border border-slate-800 p-4">
      <h2 class="text-sm font-medium text-slate-300 mb-3">Recent routing decisions</h2>
      <div class="overflow-x-auto">
        <table class="w-full text-xs">
          <thead class="text-slate-500 border-b border-slate-800">
            <tr>
              <th class="text-left py-2">Target</th>
              <th class="text-left">Reason</th>
              <th class="text-left">Model</th>
              <th class="text-right">Latency</th>
              <th class="text-right">Saved $</th>
              <th class="text-left">Preview</th>
            </tr>
          </thead>
          <tbody id="decisions-body"></tbody>
        </table>
      </div>
    </div>
  </div>
  <script>
    async function refresh() {
      const r = await fetch('/api/telemetry');
      const d = await r.json();
      document.getElementById('local-pct').textContent = d.local_percent + '%';
      document.getElementById('cloud-pct').textContent = d.cloud_percent + '%';
      document.getElementById('savings').textContent = '$' + d.cumulative_savings_usd;
      document.getElementById('total').textContent = d.total_requests;
      document.getElementById('lat-local-p50').textContent = d.latency_ms.local.p50;
      document.getElementById('lat-local-p95').textContent = d.latency_ms.local.p95;
      document.getElementById('lat-cloud-p50').textContent = d.latency_ms.cloud.p50;
      document.getElementById('lat-cloud-p95').textContent = d.latency_ms.cloud.p95;
      const tbody = document.getElementById('decisions-body');
      tbody.innerHTML = '';
      (d.recent_decisions || []).forEach(row => {
        const tr = document.createElement('tr');
        tr.className = 'border-b border-slate-800/50';
        tr.innerHTML = `<td class="py-2"><span class="${row.target === 'local' ? 'text-emerald-400' : 'text-sky-400'}">${row.target}</span></td>
          <td>${row.reason_code}</td><td>${row.model_id}</td>
          <td class="text-right">${row.latency_ms}</td>
          <td class="text-right">${row.savings_usd}</td>
          <td class="truncate max-w-xs">${row.prompt_preview}</td>`;
        tbody.appendChild(tr);
      });
    }
    document.getElementById('test-btn').addEventListener('click', async () => {
      const prompt = document.getElementById('test-prompt').value;
      const res = await fetch('/v1/chat/completions', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ messages: [{ role: 'user', content: prompt }], model: 'auto' })
      });
      const txt = await res.text();
      const headers = ['X-Router-Target','X-Router-Model','X-Router-Reason','X-Estimated-Savings-USD']
        .map(h => h + ': ' + res.headers.get(h)).join('\\n');
      document.getElementById('test-result').textContent = headers + '\\n\\n' + txt;
      refresh();
    });
    refresh();
    setInterval(refresh, 3000);
  </script>
</body>
</html>
"""