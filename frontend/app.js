const API_BASE = window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1'
  ? 'http://localhost:8000'
  : '';  // same origin when served by FastAPI

function showResult(containerId, ok, data) {
  const el = document.getElementById(containerId);
  el.classList.remove('hidden');

  const isTable = Array.isArray(data?.rankings);

  el.innerHTML = `
    <div class="result-header ${ok ? 'success' : 'error'}">
      ${ok ? '✓ Success' : '✗ Error'} &nbsp;·&nbsp; ${new Date().toLocaleTimeString()}
    </div>
    <div class="result-body">${isTable ? buildRankingTable(data) : JSON.stringify(data, null, 2)}</div>
  `;
}

function buildRankingTable(data) {
  const maxScore = data.rankings[0]?.score || 1;
  const rows = data.rankings.map(r => {
    const medalClass = r.rank <= 3 ? `rank-${r.rank}` : '';
    const barWidth = Math.round((r.score / maxScore) * 100);
    const lastActive = r.last_activity
      ? new Date(r.last_activity).toLocaleDateString()
      : '—';
    return `
      <tr>
        <td class="rank-medal ${medalClass}">${r.rank <= 3 ? ['🥇','🥈','🥉'][r.rank-1] : r.rank}</td>
        <td><strong>${escHtml(r.user_id)}</strong></td>
        <td>
          <div class="score-bar-wrap">
            <div class="score-bar" style="width:${barWidth}px"></div>
            <span>${r.score.toFixed(4)}</span>
          </div>
        </td>
        <td>$${r.total_credits.toLocaleString()}</td>
        <td>${r.transaction_count}</td>
        <td>${lastActive}</td>
      </tr>`;
  }).join('');

  return `<table class="ranking-table">
    <thead>
      <tr>
        <th>#</th><th>User</th><th>Score</th>
        <th>Credits</th><th>Txns</th><th>Last Active</th>
      </tr>
    </thead>
    <tbody>${rows}</tbody>
  </table>
  <div style="margin-top:0.8rem;color:#5a5f7a;font-size:0.8rem;">
    ${data.total_users} users ranked
  </div>`;
}

function escHtml(s) {
  return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

function setLoading(btn, loading) {
  if (loading) {
    btn.disabled = true;
    btn.dataset.orig = btn.innerHTML;
    btn.innerHTML = '<span class="spinner"></span> Loading…';
  } else {
    btn.disabled = false;
    btn.innerHTML = btn.dataset.orig || btn.innerHTML;
  }
}

async function apiFetch(url, options = {}) {
  const res = await fetch(url, options);
  const json = await res.json().catch(() => ({ detail: 'Non-JSON response' }));
  return { ok: res.ok, status: res.status, data: json };
}

// ─── POST /transaction ───
document.getElementById('tx-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const btn = e.target.querySelector('button[type=submit]');
  setLoading(btn, true);

  const body = {
    user_id: document.getElementById('tx-user').value.trim(),
    amount: parseFloat(document.getElementById('tx-amount').value),
    type: document.getElementById('tx-type').value,
    description: document.getElementById('tx-desc').value.trim() || undefined,
    idempotency_key: document.getElementById('tx-idem').value.trim() || undefined,
  };

  const headers = { 'Content-Type': 'application/json' };
  if (body.idempotency_key) {
    headers['X-Idempotency-Key'] = body.idempotency_key;
    delete body.idempotency_key;
  }

  const { ok, data } = await apiFetch(`${API_BASE}/transaction`, {
    method: 'POST',
    headers,
    body: JSON.stringify(body),
  }).catch(err => ({ ok: false, data: { detail: err.message } }));

  showResult('tx-result', ok, data);
  setLoading(btn, false);
});

// ─── GET /summary/:userId ───
document.getElementById('summary-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const btn = e.target.querySelector('button[type=submit]');
  setLoading(btn, true);

  const userId = document.getElementById('s-user').value.trim();
  const { ok, data } = await apiFetch(`${API_BASE}/summary/${encodeURIComponent(userId)}`)
    .catch(err => ({ ok: false, data: { detail: err.message } }));

  showResult('summary-result', ok, data);
  setLoading(btn, false);
});

// ─── GET /ranking ───
async function loadRanking() {
  const btn = document.getElementById('ranking-btn');
  setLoading(btn, true);

  const { ok, data } = await apiFetch(`${API_BASE}/ranking`)
    .catch(err => ({ ok: false, data: { detail: err.message } }));

  showResult('ranking-result', ok, data);
  setLoading(btn, false);
}

document.getElementById('ranking-btn').addEventListener('click', loadRanking);

// Auto-load rankings on page open
loadRanking();
