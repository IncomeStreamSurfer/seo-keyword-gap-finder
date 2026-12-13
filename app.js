'use strict'

const $ = id => document.getElementById(id)
const STORE_PREFIX = 'iss_seo_suite:v2:'
const PRESETS = {
  quick: { rival_count: 2, limit_per_rival: 120, est: 0.07 },
  standard: { rival_count: 3, limit_per_rival: 180, est: 0.12 },
  deep: { rival_count: 5, limit_per_rival: 220, est: 0.22 },
}

const state = {
  tools: [],
  activeTool: 'gap-finder',
  report: null,
  activeTab: 'all',
  selectedGroupId: null,
  activeDrawerTab: 'brief',
  sessionSpend: 0,
  balance: null,
  envConnected: false,
  envLogin: '',
  creds: { login: '', password: '' },
  ai: { provider: 'openai', model: '', api_key: '' },
  history: [],
}

/* ---------- Storage helpers ---------- */
function sGet(key, fallback = null) {
  try {
    const raw = localStorage.getItem(STORE_PREFIX + key)
    return raw ? JSON.parse(raw) : fallback
  } catch { return fallback }
}
function sSet(key, val) {
  try { localStorage.setItem(STORE_PREFIX + key, JSON.stringify(val)) } catch {}
}
function sDel(key) {
  try { localStorage.removeItem(STORE_PREFIX + key) } catch {}
}

/* ---------- Formatting helpers ---------- */
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))
const fmtNum = n => (n == null || Number.isNaN(n)) ? '—' : Number(n).toLocaleString('en-US')
const fmtMoney = n => (n == null || Number.isNaN(n)) ? '—' : '$' + Number(n).toFixed(2)
const safeLink = (url, text) => /^https?:\/\//i.test(url || '')
  ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(text || url)}</a>`
  : esc(text || '')

let toastTimer = null
function toast(msg) {
  const el = $('toast')
  el.textContent = msg
  el.hidden = false
  clearTimeout(toastTimer)
  toastTimer = setTimeout(() => { el.hidden = true }, 2800)
}

function setStatus(msg, kind = 'loading') {
  const bar = $('status-bar')
  if (!msg) { bar.hidden = true; return }
  bar.hidden = false
  bar.className = 'status-bar' + (kind === 'error' ? ' error' : kind === 'warn' ? ' warn' : '')
  $('status-spinner').hidden = kind !== 'loading'
  $('status-text').textContent = msg
}

function addSpend(amount) {
  const n = Number(amount || 0)
  if (n > 0) {
    state.sessionSpend += n
    $('session-spend').textContent = `Session: $${state.sessionSpend.toFixed(4)}`
    if (state.balance != null) {
      state.balance = Math.max(0, state.balance - n)
      renderConnPill()
    }
  }
}

async function apiPost(path, payload) {
  const res = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok || data.error) {
    throw new Error(data.error || `Request failed (${res.status})`)
  }
  return data
}

/* ---------- Inline SVG 12-month sparkline ---------- */
function renderSparkline(points, w = 64, h = 20) {
  if (!points || points.length < 2) return ''
  const max = Math.max(...points, 1)
  const min = Math.min(...points, 0)
  const span = Math.max(1, max - min)
  const step = w / (points.length - 1)
  const coords = points.map((v, i) => {
    const x = (i * step).toFixed(1)
    const y = (h - 2 - ((v - min) / span) * (h - 4)).toFixed(1)
    return `${x},${y}`
  }).join(' ')
  const rising = points[points.length - 1] >= points[0]
  const color = rising ? '#16a374' : '#dc2626'
  return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-hidden="true"><polyline fill="none" stroke="${color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" points="${coords}"/></svg>`
}

function kdClass(kd) {
  if (kd == null) return 'kd-na'
  if (kd <= 25) return 'kd-easy'
  if (kd <= 50) return 'kd-med'
  return 'kd-hard'
}

function actionClass(action) {
  return {
    'Title Fix': 'b-title-fix',
    'Money Page': 'b-money-page',
    'Optimize': 'b-optimize',
    'Guide': 'b-guide',
    'Brand Noise': 'b-brand-noise',
  }[action] || 'b-money-page'
}

function scoreClass(score) {
  if (score >= 70) return 'score-hi'
  if (score >= 48) return 'score-mid'
  return 'score-lo'
}

/* ---------- Credentials & Settings Modal ---------- */
function loadSavedConfig() {
  const savedCreds = sGet('creds')
  if (savedCreds && savedCreds.login && savedCreds.password) {
    state.creds = savedCreds
    $('api-login').value = savedCreds.login
    $('api-password').value = savedCreds.password
    $('remember-creds').checked = true
  }
  const savedAi = sGet('ai')
  if (savedAi) {
    state.ai = { ...state.ai, ...savedAi }
    $('ai-provider').value = state.ai.provider || 'openai'
    $('ai-model').value = state.ai.model || ''
    $('ai-key').value = state.ai.api_key || ''
  }
  const savedForm = sGet('form')
  if (savedForm) {
    for (const k of ['site', 'market', 'preset', 'rivals', 'focus', 'max-rival-rank', 'min-volume', 'max-kd-api', 'budget', 'pages']) {
      if (savedForm[k] != null && $(k)) $(k).value = savedForm[k]
    }
  }
  state.history = sGet('history', [])
  renderConnPill()
  renderHistory()
  updateCostEstimate()
}

function renderConnPill() {
  const has = Boolean((state.creds.login && state.creds.password) || state.envConnected)
  const who = (state.creds.login || state.envLogin || '').split('@')[0]
  $('conn-dot').className = 'dot' + (has ? ' ok' : '')
  if (!has) {
    $('conn-label').textContent = 'Connect DataForSEO'
  } else if (state.balance != null) {
    $('conn-label').textContent = `Connected · $${state.balance.toFixed(2)} left`
  } else {
    $('conn-label').textContent = `Connected · ${who || '.env'}`
  }
}

function openSettings() {
  $('settings-modal').hidden = false
  $('api-login').focus()
}
function closeSettings() { $('settings-modal').hidden = true }

function saveSettingsFromModal() {
  state.creds = { login: $('api-login').value.trim(), password: $('api-password').value }
  if ($('remember-creds').checked && state.creds.login && state.creds.password) {
    sSet('creds', state.creds)
  } else {
    sDel('creds')
  }
  state.ai = {
    provider: $('ai-provider').value,
    model: $('ai-model').value.trim(),
    api_key: $('ai-key').value.trim(),
  }
  sSet('ai', state.ai)
  renderConnPill()
  closeSettings()
  toast('Settings saved locally')
}

function requireCreds() {
  if ((!state.creds.login || !state.creds.password) && !state.envConnected) {
    openSettings()
    setStatus('Enter your DataForSEO API login & password first (free $5 credit available).', 'warn')
    return false
  }
  return true
}

/* ---------- Suite Sidebar & Tool Switching ---------- */
async function initSuite() {
  try {
    const res = await fetch('/api/suite')
    const data = await res.json()
    state.tools = data.tools || []
    state.envConnected = Boolean(data.env_connected)
    state.envLogin = data.env_login || ''
    if (data.version) $('suite-version').textContent = 'v' + data.version
    renderConnPill()
    if (state.envConnected || (state.creds.login && state.creds.password)) {
      apiPost('/api/balance', { login: state.creds.login, password: state.creds.password })
        .then(b => { state.balance = b.balance; renderConnPill() })
        .catch(() => {})
    }
  } catch {
    state.tools = [{ id: 'gap-finder', episode: 'EP 01', short_name: 'Gap Finder', name: 'Keyword Gap & Money Pages', status: 'live' }]
  }
  renderSidebar()
}

function renderSidebar() {
  $('tool-nav').innerHTML = state.tools.map(t => `
    <button type="button" class="tool-item ${t.id === state.activeTool ? 'active' : ''}" data-tool="${esc(t.id)}">
      <span><span class="ep">${esc(t.episode)}</span>${esc(t.short_name)}</span>
      <span class="tag ${t.status === 'live' ? 'tag-live' : 'tag-soon'}">${t.status === 'live' ? 'LIVE' : 'SOON'}</span>
    </button>
  `).join('')

  for (const btn of $('tool-nav').querySelectorAll('.tool-item')) {
    btn.onclick = () => selectTool(btn.dataset.tool)
  }
}

function selectTool(toolId) {
  const t = state.tools.find(x => x.id === toolId)
  if (!t) return
  state.activeTool = toolId
  $('sidebar').classList.remove('open')
  renderSidebar()

  if (t.status === 'live') {
    $('active-crumb').textContent = `${t.episode} · LIVE MODULE`
    $('active-title').textContent = t.name
    $('view-gap-finder').hidden = false
    $('view-coming-soon').hidden = true
  } else {
    $('active-crumb').textContent = `${t.episode} · UPCOMING EPISODE`
    $('active-title').textContent = t.name
    $('view-gap-finder').hidden = true
    $('view-coming-soon').hidden = false
    $('cs-episode').textContent = `${t.episode} · COMING SOON`
    $('cs-title').textContent = t.name
    $('cs-tagline').textContent = t.tagline
    $('cs-replaces').textContent = t.replaces
    $('cs-cost').textContent = t.est_cost
  }
}

/* ---------- Scan History ---------- */
function saveToHistory(report) {
  const entry = {
    id: `${report.site}:${report.market}:${Date.now()}`,
    site: report.site,
    country: report.country,
    opps: (report.groups || []).length,
    cost: report.cost || 0,
    scanned_at: report.scanned_at || '',
    report,
  }
  state.history = [entry, ...state.history.filter(h => !(h.site === report.site && h.country === report.country))].slice(0, 6)
  // Guard localStorage quota by trimming oldest if needed
  for (let keep = state.history.length; keep >= 1; keep--) {
    try {
      localStorage.setItem(STORE_PREFIX + 'history', JSON.stringify(state.history.slice(0, keep)))
      state.history = state.history.slice(0, keep)
      break
    } catch {}
  }
  renderHistory()
}

function renderHistory() {
  const sec = $('history-section')
  if (!state.history.length) { sec.hidden = true; return }
  sec.hidden = false
  $('history-list').innerHTML = state.history.map((h, i) => `
    <button type="button" class="history-btn" data-hidx="${i}" title="Reload saved report ($0.00)">
      <span>${esc(h.site)}</span>
      <small>${h.opps} gaps</small>
    </button>
  `).join('')
  for (const btn of $('history-list').querySelectorAll('.history-btn')) {
    btn.onclick = () => {
      const item = state.history[Number(btn.dataset.hidx)]
      if (!item) return
      selectTool('gap-finder')
      renderReport(item.report)
      setStatus(`Loaded saved report for ${item.site} (${item.scanned_at}) — $0.00 credits used.`, 'info')
    }
  }
}

/* ---------- Cost Estimator ---------- */
function updateCostEstimate() {
  const preset = PRESETS[$('preset').value] || PRESETS.standard
  const customRivals = $('rivals').value.split(',').map(s => s.trim()).filter(Boolean)
  const rCount = customRivals.length ? Math.min(5, customRivals.length) : preset.rival_count
  const discovery = customRivals.length ? 0 : (0.012 + 0.00012 * 25)
  const perRival = 0.012 + 0.00012 * preset.limit_per_rival
  const est = discovery + rCount * perRival
  $('cost-estimate').textContent = `Est. max: $${est.toFixed(3)} (${rCount} rivals) · Sitemap crawl: $0.00`
}

/* ---------- Scan & Discovery Flows ---------- */
function collectForm() {
  const preset = PRESETS[$('preset').value] || PRESETS.standard
  const form = {
    site: $('site').value.trim(),
    market: $('market').value,
    rivals: $('rivals').value.trim(),
    focus: $('focus').value.trim(),
    max_rival_rank: Number($('max-rival-rank').value || 20),
    min_volume: Number($('min-volume').value || 30),
    max_kd: $('max-kd-api').value,
    budget: Number($('budget').value || 0.30),
    rival_count: preset.rival_count,
    limit_per_rival: preset.limit_per_rival,
    pages: $('pages').value.trim(),
    login: state.creds.login,
    password: state.creds.password,
  }
  sSet('form', {
    site: form.site,
    market: form.market,
    preset: $('preset').value,
    rivals: form.rivals,
    focus: form.focus,
    'max-rival-rank': $('max-rival-rank').value,
    'min-volume': $('min-volume').value,
    'max-kd-api': $('max-kd-api').value,
    budget: $('budget').value,
    pages: form.pages,
  })
  return form
}

async function runScan(e) {
  e.preventDefault()
  if (!requireCreds()) return
  const form = collectForm()
  if (!form.site) { $('site').focus(); return }

  $('run-scan').disabled = true
  setStatus(`Crawling ${form.site} sitemap & <title> tags ($0.00), then pulling filtered DataForSEO gaps...`, 'loading')
  try {
    const data = await apiPost('/api/tools/gap-finder/scan', form)
    addSpend(data.cost)
    renderReport(data)
    saveToHistory(data)
    if (data.warning) {
      setStatus(data.warning, 'warn')
    } else {
      setStatus('', '')
      toast(`Found ${data.groups.length} opportunities for $${Number(data.cost).toFixed(4)}`)
    }
  } catch (err) {
    setStatus(err.message, 'error')
  } finally {
    $('run-scan').disabled = false
  }
}

async function previewRivals() {
  if (!requireCreds()) return
  const site = $('site').value.trim()
  if (!site) { $('site').focus(); toast('Enter your website first'); return }
  $('btn-preview-rivals').disabled = true
  setStatus(`Discovering organic peer competitors for ${site}...`, 'loading')
  try {
    const data = await apiPost('/api/tools/gap-finder/rivals', {
      site,
      market: $('market').value,
      login: state.creds.login,
      password: state.creds.password,
    })
    addSpend(data.cost)
    setStatus('', '')
    const peers = data.peers || []
    $('rival-picker').hidden = false
    $('rival-picker-meta').textContent = ` · ${peers.length} peers found ($${Number(data.cost).toFixed(4)}) — pick up to 5`
    if (!peers.length) {
      $('rival-chips').innerHTML = '<div class="muted">No organic peers returned. Enter competitors manually under Filters &amp; Options.</div>'
      return
    }
    const existing = new Set($('rivals').value.split(',').map(s => s.trim().toLowerCase()).filter(Boolean))
    $('rival-chips').innerHTML = peers.map((p, i) => {
      const checked = existing.size ? existing.has(p.domain) : i < 3
      return `
        <label class="rival-chip ${checked ? 'selected' : ''}">
          <input type="checkbox" value="${esc(p.domain)}" ${checked ? 'checked' : ''}>
          <div>
            <span class="r-dom">${esc(p.domain)}</span>
            <span class="r-meta">${fmtNum(p.intersections)} shared kws · ${fmtNum(p.total_keywords)} total</span>
          </div>
        </label>
      `
    }).join('')

    const syncRivals = () => {
      const picked = [...$('rival-chips').querySelectorAll('input:checked')].map(el => el.value).slice(0, 5)
      for (const chip of $('rival-chips').querySelectorAll('.rival-chip')) {
        const cb = chip.querySelector('input')
        chip.classList.toggle('selected', cb.checked)
      }
      $('rivals').value = picked.join(', ')
      updateCostEstimate()
    }
    for (const cb of $('rival-chips').querySelectorAll('input')) cb.onchange = syncRivals
    syncRivals()
  } catch (err) {
    setStatus(err.message, 'error')
  } finally {
    $('btn-preview-rivals').disabled = false
  }
}

async function testFreeCrawl() {
  const site = $('site').value.trim()
  if (!site) { $('site').focus(); toast('Enter your website first'); return }
  $('btn-test-crawl').disabled = true
  setStatus(`Running $0.00 sitemap & title crawl on ${site}...`, 'loading')
  try {
    const data = await apiPost('/api/tools/gap-finder/crawl-preview', { site })
    setStatus('', '')
    $('crawl-preview').hidden = false
    $('crawl-preview-meta').textContent = ` · ${fmtNum(data.total_urls)} URLs found · ${data.meta_fetched} titles fetched · Sources: ${(data.sources || []).join(', ')}`
    $('crawl-preview-list').innerHTML = (data.sample || []).map(p => `
      <div class="crawl-item">
        <div class="c-url">${esc(p.url.replace(/^https?:\/\//, ''))}</div>
        <div class="c-title">${esc(p.title || '(no title fetched in preview)')}</div>
      </div>
    `).join('')
  } catch (err) {
    setStatus(err.message, 'error')
  } finally {
    $('btn-test-crawl').disabled = false
  }
}

/* ---------- Render Results Workspace ---------- */
function renderReport(data) {
  state.report = data
  state.activeTab = 'all'
  $('intro-section').hidden = true
  $('results-section').hidden = false

  const s = data.summary || {}
  const ac = s.action_counts || {}
  const quickWins = (ac['Title Fix'] || 0) + (ac['Optimize'] || 0)

  $('kpi-grid').innerHTML = `
    <div class="kpi highlight">
      <div class="kpi-label">Title Fixes &amp; Quick Wins</div>
      <div class="kpi-val">${fmtNum(quickWins)}</div>
      <div class="kpi-sub">${fmtNum(ac['Title Fix'] || 0)} missing title words · fastest ROI</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">New Money Pages</div>
      <div class="kpi-val">${fmtNum(ac['Money Page'] || 0)}</div>
      <div class="kpi-sub">Commercial gaps you don't have yet</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Easy Wins (KD ≤ 30)</div>
      <div class="kpi-val">${fmtNum(s.easy_wins || 0)}</div>
      <div class="kpi-sub">${fmtNum(s.opportunities || 0)} total clusters (${fmtNum(s.unique_keywords || 0)} kws)</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Addressable Demand</div>
      <div class="kpi-val">${fmtNum(s.total_primary_volume || 0)}</div>
      <div class="kpi-sub">Deduplicated primary monthly searches</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Actual API Cost</div>
      <div class="kpi-val">$${Number(data.cost || 0).toFixed(4)}</div>
      <div class="kpi-sub">vs. $129/mo Ahrefs · ${fmtNum(data.crawl?.total_urls || data.pages)} site URLs crawled</div>
    </div>
  `

  const crawlSources = (data.crawl?.sources || []).join(', ') || 'none'
  $('meta-ribbon').innerHTML = `
    <span class="meta-pill"><strong>${esc(data.site)}</strong> · ${esc(data.country || '')}</span>
    <span class="meta-pill">Rivals: ${esc((data.rivals || []).join(', ') || 'none')}</span>
    <span class="meta-pill">Free Crawl: ${fmtNum(data.crawl?.total_urls || data.pages)} URLs (${fmtNum(data.crawl?.meta_fetched || 0)} titles via ${esc(crawlSources)})</span>
    ${data.focus ? `<span class="meta-pill">Topic: ${esc(data.focus)}</span>` : ''}
    <span class="meta-pill">Auto-filtered Brand Noise: ${fmtNum((data.noise || []).length)}</span>
  `

  renderTabs()
  renderTable()
}

function renderTabs() {
  const data = state.report
  const ac = data.summary?.action_counts || {}
  const defs = [
    { id: 'all', label: 'All Opportunities', count: (data.groups || []).length },
    { id: 'Title Fix', label: 'Title Fixes', count: ac['Title Fix'] || 0 },
    { id: 'Money Page', label: 'New Money Pages', count: ac['Money Page'] || 0 },
    { id: 'Optimize', label: 'Optimize Existing', count: ac['Optimize'] || 0 },
    { id: 'Guide', label: 'Guides', count: ac['Guide'] || 0 },
    { id: 'noise', label: 'Hidden Brand Noise', count: (data.noise || []).length },
  ]
  $('action-tabs').innerHTML = defs.map(d => `
    <button type="button" class="tab ${state.activeTab === d.id ? 'active' : ''}" data-tab="${esc(d.id)}">
      ${esc(d.label)} <span class="cnt">${d.count}</span>
    </button>
  `).join('')
  for (const btn of $('action-tabs').querySelectorAll('.tab')) {
    btn.onclick = () => {
      state.activeTab = btn.dataset.tab
      renderTabs()
      renderTable()
    }
  }
}

function getFilteredGroups() {
  if (!state.report) return []
  const pool = state.activeTab === 'noise' ? (state.report.noise || []) : (state.report.groups || [])
  const q = $('f-search').value.trim().toLowerCase()
  const intent = $('f-intent').value
  const maxKd = Number($('f-kd').value || 100)
  const sort = $('f-sort').value

  let list = pool.filter(g => {
    if (state.activeTab !== 'all' && state.activeTab !== 'noise' && g.action !== state.activeTab) return false
    if (intent !== 'all' && g.intent !== intent) return false
    if (maxKd < 100 && g.kd != null && g.kd > maxKd) return false
    if (q) {
      const hay = [
        g.topic,
        g.page || '',
        g.page_title || '',
        ...(g.terms || []).map(t => t.q),
        ...(g.terms || []).flatMap(t => (t.hits || []).map(h => h.host)),
      ].join(' ').toLowerCase()
      if (!hay.includes(q)) return false
    }
    return true
  })

  list = [...list].sort((a, b) => {
    if (sort === 'volume') return (b.primary_volume || 0) - (a.primary_volume || 0)
    if (sort === 'kd') return (a.kd ?? 999) - (b.kd ?? 999)
    if (sort === 'cpc') return (b.cpc || 0) - (a.cpc || 0)
    if (sort === 'sites') return (b.sites || 0) - (a.sites || 0) || (b.primary_volume || 0) - (a.primary_volume || 0)
    if (sort === 'trend') return (b.trend?.pct ?? -999) - (a.trend?.pct ?? -999)
    return (b.score || 0) - (a.score || 0) || (b.primary_volume || 0) - (a.primary_volume || 0)
  })
  return list
}

function renderTable() {
  const list = getFilteredGroups()
  $('empty-filter').hidden = list.length > 0
  $('results-tbody').innerHTML = list.map(g => {
    const tr = g.trend || {}
    const trendTxt = tr.pct == null ? '' : (tr.pct > 0 ? `+${tr.pct}%` : `${tr.pct}%`)
    const trendCls = tr.pct > 10 ? 't-up' : tr.pct < -10 ? 't-down' : 't-flat'
    const isExistingAction = g.action === 'Title Fix' || g.action === 'Optimize'
    const shortPath = g.page ? g.page.replace(/^https?:\/\/[^/]+/, '') || '/' : ''
    const missingHtml = isExistingAction && (g.missing_title_words || []).length
      ? `<span class="missing-chip">Missing in title: ${esc(g.missing_title_words.join(', '))}</span>`
      : ''
    const subPathHtml = isExistingAction && shortPath
      ? `<span>Matched: <code>${esc(shortPath)}</code></span>`
      : `<span>Suggested: <code>/${esc(g.slug)}</code></span>`
    const xrayBadge = g.xray
      ? `<span class="xray-chip ${g.xray.beatable_score >= 65 ? 'x-easy' : g.xray.beatable_score >= 45 ? 'x-win' : 'x-hard'}">SERP ${g.xray.beatable_score}/100</span>`
      : ''

    return `
      <tr data-gid="${esc(g.id)}">
        <td class="col-score">
          <div class="score-pill ${scoreClass(g.score)}">${g.score}</div>
        </td>
        <td class="col-topic">
          <div class="topic-main">
            <span class="badge ${actionClass(g.action)}">${esc(g.action)}</span>
            <span class="topic-title">${esc(g.topic)}</span>
            ${g.terms.length > 1 ? `<span class="kw-count">+${g.terms.length - 1} kws</span>` : ''}
          </div>
          <div class="topic-sub">
            ${missingHtml}
            ${subPathHtml}
          </div>
        </td>
        <td class="col-intent">
          <span class="intent-pill i-${esc(g.intent)}">${esc(g.intent)}</span>
        </td>
        <td class="col-vol">
          <div class="vol-cell">
            <div>
              <div class="vol-num">${fmtNum(g.primary_volume)}</div>
              <div class="vol-sub">${g.terms.length > 1 && g.cluster_volume ? `sum ${fmtNum(g.cluster_volume)}` : '/mo'}</div>
            </div>
            <div class="spark-wrap">
              ${renderSparkline(tr.points)}
              <span class="trend-tag ${trendCls}">${esc(tr.label === 'Seasonal' ? 'Seasonal' : trendTxt)}</span>
            </div>
          </div>
        </td>
        <td class="col-kd">
          <span class="kd-badge ${kdClass(g.kd)}"><span class="kd-dot"></span>${g.kd == null ? '—' : g.kd}</span>
        </td>
        <td class="col-cpc">
          <div style="font-weight:650">${fmtMoney(g.cpc)}</div>
          <div class="vol-sub">${g.etv ? `ETV ${fmtNum(Math.round(g.etv))}` : '—'}</div>
        </td>
        <td class="col-rivals">
          <div style="font-weight:650">${g.sites}/${(state.report.rivals || []).length || 1} rivals</div>
          <div class="vol-sub">${g.best_rival_rank ? `Best #${g.best_rival_rank}` : '—'}</div>
        </td>
        <td class="col-act">
          <div class="row-btns">
            ${xrayBadge || `<button type="button" class="btn btn-ghost btn-sm js-quick-xray" data-gid="${esc(g.id)}" title="Inspect live Top 10 Google SERP ($0.002)">X-Ray</button>`}
            <button type="button" class="btn btn-primary btn-sm js-open-drawer" data-gid="${esc(g.id)}">Brief →</button>
          </div>
        </td>
      </tr>
    `
  }).join('')

  for (const row of $('results-tbody').querySelectorAll('tr')) {
    row.onclick = e => {
      if (e.target.closest('.js-quick-xray')) return
      openDrawer(row.dataset.gid, 'brief')
    }
  }
  for (const btn of $('results-tbody').querySelectorAll('.js-quick-xray')) {
    btn.onclick = e => {
      e.stopPropagation()
      openDrawer(btn.dataset.gid, 'xray')
      runSerpXray(btn.dataset.gid)
    }
  }
}

/* ---------- Action Drawer ---------- */
function findGroup(gid) {
  if (!state.report) return null
  return (state.report.groups || []).find(g => g.id === gid) || (state.report.noise || []).find(g => g.id === gid) || null
}

function openDrawer(gid, tab = 'brief') {
  const g = findGroup(gid)
  if (!g) return
  state.selectedGroupId = gid
  state.activeDrawerTab = tab
  $('drawer-backdrop').hidden = false
  $('drawer').hidden = false
  renderDrawer()
}

function closeDrawer() {
  $('drawer-backdrop').hidden = true
  $('drawer').hidden = true
  state.selectedGroupId = null
}

function renderDrawer() {
  const g = findGroup(state.selectedGroupId)
  if (!g) return
  const b = g.brief || {}

  $('d-badges').innerHTML = `
    <span class="badge ${actionClass(g.action)}">${esc(g.action)}</span>
    <span class="intent-pill i-${esc(g.intent)}">${esc(g.intent)}</span>
    <span class="kd-badge ${kdClass(g.kd)}"><span class="kd-dot"></span>KD ${g.kd ?? '—'}</span>
  `
  $('d-title').textContent = g.topic

  $('d-kpis').innerHTML = `
    <div class="dkpi"><span>Opp Score</span><strong>${g.score}/100</strong></div>
    <div class="dkpi"><span>Primary Vol</span><strong>${fmtNum(g.primary_volume)}/mo</strong></div>
    <div class="dkpi"><span>CPC / ETV</span><strong>${fmtMoney(g.cpc)}</strong></div>
    <div class="dkpi"><span>Best Rival</span><strong>${g.best_rival_rank ? '#' + g.best_rival_rank : '—'} (${g.sites} sites)</strong></div>
  `

  for (const btn of $('drawer').querySelectorAll('.dtab')) {
    btn.classList.toggle('active', btn.dataset.dtab === state.activeDrawerTab)
  }
  $('dpanel-brief').hidden = state.activeDrawerTab !== 'brief'
  $('dpanel-xray').hidden = state.activeDrawerTab !== 'xray'
  $('dpanel-keywords').hidden = state.activeDrawerTab !== 'keywords'

  // PANEL 1: BRIEF & AGENT PROMPT
  const isExistingAction = g.action === 'Title Fix' || g.action === 'Optimize'
  const siteDiag = g.page && isExistingAction ? `
    <div class="dbox ${g.action === 'Title Fix' ? 'alert-box' : ''}">
      <h4>Your Existing Page Diagnosis</h4>
      <div class="spec-row"><strong>Matched URL:</strong> ${safeLink(g.page, g.page)}</div>
      <div class="spec-row"><strong>Current &lt;title&gt;:</strong> ${esc(g.page_title || '(not fetched)')}</div>
      ${g.page_h1 ? `<div class="spec-row"><strong>Current &lt;h1&gt;:</strong> ${esc(g.page_h1)}</div>` : ''}
      ${(g.missing_title_words || []).length ? `<div class="spec-row"><strong>Missing high-value words:</strong> ${(g.missing_title_words || []).map(w => `<span class="missing-chip">${esc(w)}</span>`).join(' ')}</div>` : ''}
      ${g.top_rival_title ? `<div class="spec-row"><strong>Top Rival &lt;title&gt;:</strong> <em>${esc(g.top_rival_title)}</em></div>` : ''}
    </div>
  ` : (g.page ? `
    <div class="dbox">
      <h4>Closest Existing Page (Create a Dedicated New Page)</h4>
      <div class="spec-row"><strong>Closest URL:</strong> ${safeLink(g.page, g.page)} ${g.page_title ? `— <em>${esc(g.page_title)}</em>` : ''}</div>
      <div class="spec-row muted">Too broad/different for this specific search intent — build a dedicated page and cross-link with this URL.</div>
    </div>
  ` : '')

  const internalHtml = (b.internal_links || []).length
    ? `<ul class="h2-list">${b.internal_links.map(l => `<li>${safeLink(l.url, l.url.replace(/^https?:\/\/[^/]+/, '') || '/')}${l.title ? ` — ${esc(l.title)}` : ''}</li>`).join('')}</ul>`
    : '<div class="muted">No related crawled pages found yet.</div>'

  $('dpanel-brief').innerHTML = `
    ${siteDiag}
    <div class="dbox">
      <h4>Ready-to-Ship SEO Page Spec</h4>
      <div class="spec-row">${esc(b.summary || '')}</div>
      <div class="spec-row"><strong>Target URL:</strong> <code>${esc(b.recommended_url || '')}</code></div>
      <div class="spec-row"><strong>Proposed &lt;title&gt; (${(b.proposed_title || '').length} chars):</strong> ${esc(b.proposed_title || '')}</div>
      <div class="spec-row"><strong>Proposed &lt;h1&gt;:</strong> ${esc(b.proposed_h1 || '')}</div>
      <div class="spec-row"><strong>Suggested H2 Outline:</strong>
        <ul class="h2-list">${(b.h2s || []).map(h => `<li>${esc(h)}</li>`).join('')}</ul>
      </div>
    </div>

    <div class="dbox">
      <h4>Internal Links (from your crawled sitemap)</h4>
      ${internalHtml}
    </div>

    <div class="dbox">
      <h4>
        <span>Claude Code / Antigravity Prompt</span>
        <span style="display:flex;gap:6px">
          <button type="button" class="btn btn-primary btn-sm" id="btn-copy-prompt">Copy Prompt</button>
          <button type="button" class="btn btn-ghost btn-sm" id="btn-ai-brief">AI Strategist ✨</button>
        </span>
      </h4>
      <div class="muted">Paste directly into Claude Code, Antigravity, or Codex to build/update this page with real keyword &amp; competitor evidence.</div>
      <pre class="prompt-pre">${esc(b.agent_prompt || '')}</pre>
      <div id="ai-brief-out" style="margin-top:12px" ${g.ai_brief ? '' : 'hidden'}>
        ${g.ai_brief ? `<strong>AI Strategist Output (${esc(g.ai_brief.model)}):</strong><pre class="prompt-pre">${esc(g.ai_brief.markdown)}</pre>` : ''}
      </div>
    </div>
  `

  $('btn-copy-prompt').onclick = async () => {
    await navigator.clipboard.writeText(b.agent_prompt || '')
    toast('Copied Claude Code / Antigravity prompt!')
  }
  $('btn-ai-brief').onclick = () => runAiBrief(g.id)

  // PANEL 2: LIVE SERP X-RAY
  if (!g.xray) {
    $('dpanel-xray').innerHTML = `
      <div class="dbox" style="text-align:center;padding:28px 20px">
        <h3 style="margin:0 0 8px">Live SERP Weakness X-Ray</h3>
        <p class="muted" style="max-width:440px;margin:0 auto 16px">Pull the live Top 10 Google results for <strong>"${esc(g.topic)}"</strong> ($0.002) to detect Reddit/Quora forums, weak titles, stale 2020–2024 articles, AI Overviews, and real People Also Ask questions.</p>
        <button type="button" class="btn btn-primary" id="btn-run-xray">Run Live SERP X-Ray ($0.002)</button>
        <div id="xray-status" class="muted" style="margin-top:10px"></div>
      </div>
    `
    $('btn-run-xray').onclick = () => runSerpXray(g.id)
  } else {
    const x = g.xray
    const vCls = x.beatable_score >= 65 ? 'x-easy' : x.beatable_score >= 45 ? 'x-win' : 'x-hard'
    $('dpanel-xray').innerHTML = `
      <div class="dbox">
        <h4>
          <span>Live Google SERP Verdict</span>
          <span class="xray-chip ${vCls}">${x.beatable_score}/100 · ${esc(x.verdict)}</span>
        </h4>
        <ul class="h2-list" style="margin-top:4px">${(x.signals || []).map(s => `<li>${esc(s)}</li>`).join('')}</ul>
        ${(x.features || []).length ? `<div class="serp-flags" style="margin-top:10px">${x.features.map(f => `<span class="sflag">${esc(f)}</span>`).join('')}</div>` : ''}
      </div>
      ${(x.paa || []).length ? `
        <div class="dbox">
          <h4>People Also Ask (Auto-added to your Brief)</h4>
          <ul class="h2-list">${x.paa.map(q => `<li>${esc(q)}</li>`).join('')}</ul>
        </div>
      ` : ''}
      <div class="dbox">
        <h4>Live Top 10 Organic Results ($${Number(x.cost || 0.002).toFixed(4)})</h4>
        ${(x.organic || []).map(r => `
          <div class="serp-row">
            <div class="serp-rank">#${r.rank}</div>
            <div>
              <div class="serp-title">${safeLink(r.url, r.title || r.domain)}</div>
              <div class="serp-url">${esc(r.url)}</div>
              ${(r.flags || []).length ? `<div class="serp-flags">${r.flags.map(fl => `<span class="sflag ${fl.includes('Forum') ? 'forum' : ''}">${esc(fl)}</span>`).join('')}</div>` : ''}
            </div>
          </div>
        `).join('')}
      </div>
    `
  }

  // PANEL 3: KEYWORDS & RIVALS
  const rowsHtml = (g.terms || []).flatMap(t => (t.hits || []).map(h => `
    <tr>
      <td><strong>${esc(t.q)}</strong></td>
      <td>${fmtNum(t.volume)}</td>
      <td>${t.kd ?? '—'}</td>
      <td>${fmtMoney(t.cpc)}</td>
      <td>#${h.rank ?? '—'}</td>
      <td>
        <div>${safeLink(h.url, h.host)}</div>
        ${h.title ? `<div class="muted" style="font-size:11px">${esc(h.title)}</div>` : ''}
      </td>
    </tr>
  `)).join('')

  $('dpanel-keywords').innerHTML = `
    <div class="dbox">
      <h4>Cluster Keywords &amp; Ranking Competitors (${g.terms.length} keywords)</h4>
      <div class="table-wrap">
        <table class="sub-table">
          <thead><tr><th>Keyword</th><th>Vol</th><th>KD</th><th>CPC</th><th>Rank</th><th>Competitor Page</th></tr></thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>
    </div>
  `
}

async function runSerpXray(gid) {
  if (!requireCreds()) return
  const g = findGroup(gid)
  if (!g) return
  const statusEl = $('xray-status')
  if (statusEl) statusEl.textContent = `Fetching live Google Top 10 for "${g.topic}"...`
  const btn = $('btn-run-xray')
  if (btn) btn.disabled = true

  try {
    const data = await apiPost('/api/tools/gap-finder/xray', {
      keyword: g.topic,
      market: state.report.market,
      site: state.report.site,
      group: g,
      login: state.creds.login,
      password: state.creds.password,
    })
    g.xray = data.xray
    if (data.brief) g.brief = data.brief
    addSpend(data.xray?.cost)
    renderTable()
    if (state.selectedGroupId === gid) renderDrawer()
    toast(`SERP X-Ray complete: ${data.xray.beatable_score}/100 (${data.xray.verdict})`)
  } catch (err) {
    if (statusEl) statusEl.textContent = err.message
    toast(err.message)
  } finally {
    if (btn) btn.disabled = false
  }
}

async function runAiBrief(gid) {
  const g = findGroup(gid)
  if (!g) return
  if (state.ai.provider !== 'ollama' && !state.ai.api_key) {
    openSettings()
    toast('Add an optional OpenAI, Anthropic, OpenRouter key — or pick local Ollama')
    return
  }
  const btn = $('btn-ai-brief')
  btn.disabled = true
  btn.textContent = 'Writing brief...'
  try {
    const res = await apiPost('/api/tools/gap-finder/ai-brief', {
      provider: state.ai.provider,
      api_key: state.ai.api_key,
      model: state.ai.model,
      site: state.report.site,
      market: state.report.market,
      group: g,
    })
    g.ai_brief = res
    renderDrawer()
    toast(`AI Strategist brief generated (${res.model})`)
  } catch (err) {
    toast(err.message)
  } finally {
    if ($('btn-ai-brief')) {
      $('btn-ai-brief').disabled = false
      $('btn-ai-brief').textContent = 'AI Strategist ✨'
    }
  }
}

/* ---------- Exports ---------- */
function exportCsv() {
  const list = getFilteredGroups()
  if (!list.length) return
  const rows = [['Site', 'Market', 'Score', 'Action', 'Intent', 'Topic', 'Primary Volume', 'Cluster Volume', 'KD', 'CPC', 'Trend %', 'Matched URL', 'Missing Title Words', 'Keyword', 'Keyword Volume', 'Rival', 'Rank', 'Rival Title', 'Rival URL']]
  for (const g of list) {
    for (const t of g.terms || []) {
      for (const h of t.hits || []) {
        rows.push([
          state.report.site, state.report.country, g.score, g.action, g.intent, g.topic,
          g.primary_volume, g.cluster_volume, g.kd, g.cpc, g.trend?.pct,
          g.page || '', (g.missing_title_words || []).join(', '),
          t.q, t.volume, h.host, h.rank, h.title || '', h.url || '',
        ])
      }
    }
  }
  const cell = v => '"' + String(v ?? '').replace(/^([\s]*[=+@-])/, "'$1").replaceAll('"', '""') + '"'
  downloadBlob(
    '\ufeff' + rows.map(r => r.map(cell).join(',')).join('\r\n'),
    `${state.report.site}-seo-gaps.csv`,
    'text/csv;charset=utf-8',
  )
}

function exportMarkdownBriefs() {
  const list = getFilteredGroups().slice(0, 25)
  if (!list.length) return
  const lines = [
    `# SEO Content & Money Page Plan — ${state.report.site} (${state.report.country})`,
    `Generated by ISS Open SEO Suite v2.0 · Rivals: ${(state.report.rivals || []).join(', ')} · API cost: $${Number(state.report.cost || 0).toFixed(4)}`,
    '',
  ]
  list.forEach((g, idx) => {
    const b = g.brief || {}
    lines.push(`## ${idx + 1}. [${g.action}] ${g.topic} (Score ${g.score}/100)`)
    lines.push(`- **Primary Volume:** ${fmtNum(g.primary_volume)}/mo | **KD:** ${g.kd ?? 'n/a'} | **Intent:** ${g.intent} | **CPC:** ${fmtMoney(g.cpc)}`)
    lines.push(`- **Target URL:** \`${b.recommended_url || ''}\``)
    lines.push(`- **Proposed Title:** ${b.proposed_title || ''}`)
    lines.push(`- **Proposed H1:** ${b.proposed_h1 || ''}`)
    if ((g.missing_title_words || []).length) {
      lines.push(`- **Missing Words in Existing Title:** ${g.missing_title_words.join(', ')}`)
    }
    lines.push(`- **Cluster Keywords:** ${(g.terms || []).map(t => t.q).join(', ')}`)
    lines.push('')
  })
  downloadBlob(lines.join('\n'), `${state.report.site}-seo-briefs.md`, 'text/markdown;charset=utf-8')
}

function downloadBlob(content, filename, mime) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([content], { type: mime }))
  a.download = filename
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}

/* ---------- Event Wiring ---------- */
$('scan-form').onsubmit = runScan
$('btn-preview-rivals').onclick = previewRivals
$('btn-test-crawl').onclick = testFreeCrawl
$('btn-toggle-advanced').onclick = () => {
  const p = $('advanced-panel')
  p.hidden = !p.hidden
  $('btn-toggle-advanced').textContent = p.hidden ? 'Filters & Options ▾' : 'Filters & Options ▴'
}
$('close-rival-picker').onclick = () => { $('rival-picker').hidden = true }
$('close-crawl-preview').onclick = () => { $('crawl-preview').hidden = true }
$('preset').onchange = updateCostEstimate
$('rivals').oninput = updateCostEstimate

for (const id of ['f-search', 'f-intent', 'f-kd', 'f-sort']) {
  $(id).addEventListener(id === 'f-search' ? 'input' : 'change', renderTable)
}
$('btn-export-csv').onclick = exportCsv
$('btn-export-md').onclick = exportMarkdownBriefs

$('open-settings').onclick = openSettings
$('close-settings').onclick = closeSettings
$('save-settings').onclick = saveSettingsFromModal
$('settings-modal').onclick = e => { if (e.target === $('settings-modal')) closeSettings() }

$('btn-clear-creds').onclick = () => {
  state.creds = { login: '', password: '' }
  state.balance = null
  $('api-login').value = ''
  $('api-password').value = ''
  sDel('creds')
  $('balance-status').textContent = 'Cleared.'
  renderConnPill()
}

$('btn-test-balance').onclick = async () => {
  const login = $('api-login').value.trim()
  const password = $('api-password').value
  if ((!login || !password) && !state.envConnected) { $('balance-status').textContent = 'Enter both fields first.'; return }
  $('btn-test-balance').disabled = true
  $('balance-status').textContent = 'Checking...'
  try {
    const res = await apiPost('/api/balance', { login, password })
    if (login && password) {
      state.creds = { login, password }
      if ($('remember-creds').checked) sSet('creds', state.creds)
    }
    state.balance = res.balance
    renderConnPill()
    $('balance-status').textContent = `Connected ✓ · $${res.balance.toFixed(2)} balance`
    $('balance-status').style.color = '#15803d'
  } catch (err) {
    $('balance-status').textContent = err.message
    $('balance-status').style.color = '#dc2626'
  } finally {
    $('btn-test-balance').disabled = false
  }
}

$('drawer-close').onclick = closeDrawer
$('drawer-backdrop').onclick = closeDrawer
for (const btn of $('drawer').querySelectorAll('.dtab')) {
  btn.onclick = () => {
    state.activeDrawerTab = btn.dataset.dtab
    renderDrawer()
  }
}
$('cs-back').onclick = () => selectTool('gap-finder')
$('menu-toggle').onclick = () => $('sidebar').classList.toggle('open')
$('clear-history').onclick = () => {
  state.history = []
  sDel('history')
  renderHistory()
  toast('Saved scan history cleared')
}
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') { closeDrawer(); closeSettings() }
})

/* ---------- Boot ---------- */
loadSavedConfig()
initSuite()
if (state.history.length) {
  renderReport(state.history[0].report)
}
