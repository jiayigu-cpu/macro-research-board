/* ============================================================
   宏观量化看板 · 渲染逻辑 v5
   结构：顶端三结论卡 → 01 指标体系 → 02 周期定位
        → 03 政策互动 → 04 资产配置 → 05 行业择时
   铁律：默认只显示结论；点击卡片/读数才展开判定规则、公式、底层数值。
   ============================================================ */
(function () {
  const $ = function (s, r) { return (r || document).querySelector(s); };
  const $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  const CFG = window.MACRO_CFG || {};
  const el = function (t, cls, html) {
    const n = document.createElement(t);
    if (cls) n.className = cls;
    if (html != null) n.innerHTML = html;
    return n;
  };

  let DATA = null;
  let EV_ALL = false;
  let EV_Q = '';

  /* ---------------- 数字 ---------------- */
  function isNil(v) { return v === null || v === undefined || (typeof v === 'number' && isNaN(v)); }
  function smart(v) {
    if (isNil(v)) return '—';
    const parts = String(v).split('.');
    return parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',') + (parts[1] ? '.' + parts[1] : '');
  }
  function n(v, nd) {
    if (isNil(v)) return '—';
    const x = Number(v);
    if (nd == null) return smart(v);
    let s = x.toFixed(nd);
    if (nd > 0) s = s.replace(/0+$/, '').replace(/\.$/, '');
    return s;
  }
  function signed(v, nd, unit) {
    if (isNil(v)) return '—';
    const x = Number(v);
    return (x > 0 ? '+' : '') + n(x, nd) + (unit || '');
  }
  function pct(v) { return isNil(v) ? '—' : Math.round(Number(v) * 100) + '%'; }
  function uniq(a) { const o = Object.create(null), r = []; a.forEach(function (x) { if (x && !o[x]) { o[x] = 1; r.push(x); } }); return r; }
  function cssVar(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || '#888'; }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }

  function MV() { return (DATA && DATA.macro_v2) || {}; }
  function pts(k) { if (!DATA) return null; const s = (DATA.series || {})[k]; return s && s.points ? s.points : null; }
  function freqOf(k) { if (!DATA) return 'D'; const s = (DATA.series || {})[k]; return s ? s.freq : 'D'; }
  function lines(k, name, idx) {
    const p = pts(k);
    if (!p) return null;
    // 不用红绿：多线一红一绿会被读成涨跌（A 股语义），这里用中性的青 / 紫
    const cols = [cssVar('--accent'), cssVar('--alt'), cssVar('--up')];
    return { name: name, points: p, color: cols[idx || 0] };
  }

  /* ---------------- 数据加载 ---------------- */
  let DATA_SRC = null;
  /* 根路径前缀：首页为 ''，详情页（/sector/、/autonomy/、/macro/、/policy/、/asset/）为 '../'。
     详情页通过 <body data-page="..."> 标记，据此回退到站点根目录取数据与静态快照。 */
  const BASE = (function () {
    const p = document.body.getAttribute('data-page');
    return p ? '../' : '';
  })();
  function loadJSON(url, opts) {
    return fetch(url, opts).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    });
  }
  async function fetchData(bust) {
    const q = bust ? '?t=' + Date.now() : '';
    const opt = { cache: bust ? 'no-store' : 'no-cache' };
    if (DATA_SRC !== 'static') {
      try {
        const d = await loadJSON(BASE + 'api/dashboard' + q, opt);
        DATA_SRC = 'api';
        return d;
      } catch (e) { /* 静态托管时回退快照 */ }
    }
    const d = await loadJSON(BASE + 'data.json' + q, opt);
    DATA_SRC = 'static';
    return d;
  }
  function toast(msg) {
    let t = document.getElementById('toast');
    if (!t) { t = el('div', 'toast'); t.id = 'toast'; document.body.appendChild(t); }
    t.textContent = msg;
    t.classList.add('on');
    clearTimeout(t._t);
    t._t = setTimeout(function () { t.classList.remove('on'); }, 6000);
  }

  /* ---------------- 抽屉 ---------------- */
  function openDrawer(o) {
    $('#d-title').textContent = o.title || '';
    $('#d-sub').textContent = o.sub || '';
    $('#d-body').innerHTML = o.html || '';
    $('#drawer').classList.add('on');
    $('#drawer').setAttribute('aria-hidden', 'false');
    $('#scrim').classList.add('on');
    if (o.chart) {
      requestAnimationFrame(function () {
        const host = $('#d-chart');
        if (host && window.MC) MC.draw(host, o.chart);
      });
    }
  }
  function closeDrawer() {
    $('#drawer').classList.remove('on');
    $('#drawer').setAttribute('aria-hidden', 'true');
    $('#scrim').classList.remove('on');
  }
  function sec(t, html) { return '<div class="dsec"><div class="dsec-t">' + t + '</div>' + html + '</div>'; }
  function metricsHTML(ms) {
    return '<div class="dmetrics">' + (ms || []).map(function (m) {
      return '<div class="dm"><em>' + m.k + '</em><b>' + m.v + '</b><i>' + (m.n || '') + '</i></div>';
    }).join('') + '</div>';
  }
  function stepsHTML(list) {
    return '<ol class="dsteps">' + (list || []).map(function (s) { return '<li>' + s + '</li>'; }).join('') + '</ol>';
  }
  function noteHTML(s) { return s ? '<div class="dsrc">' + s + '</div>' : ''; }

  /* 因子 z 分数统一保留两位小数（避免出现「2」与「1.11」并排） */
  function z2(v) { return isNil(v) ? '—' : (v > 0 ? '+' : '') + Number(v).toFixed(2); }

  /* 抽屉统一带上数据时点，满足「点开能看到规则 / 数值 / 更新时间」 */
  function stampNote(s) {
    const t = String(DATA.updated_at || '').slice(5, 16);
    const a = (DATA.asof || {}).trade_date || '';
    return noteHTML(esc(s || '') + (s ? '　' : '') + '数据更新：' + esc(t) + (a ? '　行情截至：' + esc(a) : ''));
  }

  function bindCard(node, fn) {
    node.tabIndex = 0;
    node.addEventListener('click', fn);
    node.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); fn(); }
    });
  }

  /* ---------------- 顶栏 ---------------- */
  function renderTop() {
    const a = DATA.asof || {};
    const asof = $('#asof');
    if (asof) asof.textContent = a.trade_date || (DATA.updated_at || '').slice(0, 10);
    const upd = $('#upd');
    if (upd) upd.textContent = (DATA.updated_at || '').slice(5, 16);
  }

  /* ---------------- 行业分组与阶段 ---------------- */
  function groupOf(name) {
    const g = CFG.indGroups || {};
    for (const k in g) if (g[k].indexOf(name) > -1) return k;
    return '';
  }
  function stageNow() {
    const mv = MV();
    const oid = (mv.octant || {}).id;
    let sid = (CFG.octantStage || {})[oid] || 1;
    const inv = mv.inventory || {};
    // 库存阶段只做边界修正：主动补库且仍在宽松期 → 提前进入复苏初期；主动去库且已过热 → 退回宽松期
    if (inv.available && sid === 1 && inv.stage_id === 2) sid = 2;
    if (inv.available && sid >= 3 && inv.stage_id === 4) sid = 1;
    return sid;
  }
  function stageDef(sid) { return (CFG.stages || []).filter(function (s) { return s.id === sid; })[0] || { groups: [] }; }
  function recSet(sid) {
    const s = new Set();
    (stageDef(sid).groups || []).forEach(function (g) {
      ((CFG.indGroups || {})[g] || []).forEach(function (x) { s.add(x); });
    });
    return s;
  }
  function industryItems() { return (MV().industry || {}).items || []; }

  function industrySplit() {
    const items = industryItems();
    const sid = stageNow();
    const rec = recSet(sid);
    const dbl = items.filter(function (i) { return i.triggered && rec.has(i.name); });
    const evtOnly = items.filter(function (i) { return i.triggered && !rec.has(i.name); });
    const stageOnly = items.filter(function (i) { return !i.triggered && rec.has(i.name); });
    const hot = items.filter(function (i) { return (i.heat_pct || 0) > 0.9; });
    return { sid: sid, rec: rec, dbl: dbl, evtOnly: evtOnly, stageOnly: stageOnly, hot: hot, items: items };
  }

  /* ============================================================
     顶端三张结论卡
     ============================================================ */
  function renderTopCards() {
    const box = $('#topcards');
    if (!box) return;
    box.innerHTML = '';
    const mv = MV();
    if (!mv.available) {
      box.innerHTML = '<article class="v3card mid"><div class="v3top"><span class="v3no">结论</span></div>' +
        '<div class="v3head">数据更新中</div><p class="v3text">' + esc(mv.note || '计算层尚未产出结果') + '</p></article>';
      return;
    }
    const oct = mv.octant || {}, inv = mv.inventory || {}, pos = mv.position || {};
    const ax = mv.axes || {};
    const sp = industrySplit();
    const tone = oct.tone || 'mid';

    // 卡 1 周期定位
    const c1 = el('article', 'v3card ' + tone);
    const trail = (oct.trail || []).map(function (t) {
      const o = (CFG.octants || []).filter(function (x) { return x.id === t.id; })[0] || {};
      return '<span class="trd ' + (o.tone || 'mid') + (t.id === oct.id ? ' on' : '') + '" title="' + t.m + ' ' + esc(o.name || '') + '">' +
        (o.name ? o.name.slice(0, 2) : '·') + '</span>';
    }).join('');
    const rel = mv.release || {};
    const st = mv.state || {};
    const health = rel.status === 'stopped' ? '数据健康度：不可判'
      : rel.status === 'degraded' ? '数据健康度：弱结论' : '数据健康度：正常';
    const healthCls = rel.status === 'stopped' ? 'bad' : rel.status === 'degraded' ? 'warn' : 'ok';
    const safe = function (v, d) { return (v === null || v === undefined || v === '') ? (d || '—') : v; };
    c1.innerHTML =
      '<div class="v3top"><span class="v3no">01 周期定位</span><span class="badge ' + tone + '">' +
        esc(safe(oct.name, '待定')) + '</span></div>' +
      '<div class="v3head">' + esc(safe(st.headline || oct.headline, '状态待判')) + '</div>' +
      '<p class="v3text">' + esc(safe(st.facts, '')) + '</p>' +
      '<div class="v3metrics">' +
        metric('增长', ax.growth && ax.growth.label, ax.growth && (n(ax.growth.value, 1) + '%')) +
        metric('通胀类型', ax.inflation && ax.inflation.type,
          ax.inflation && ('CPI ' + n((ax.inflation.cpi || {}).value, 1) + ' · PPI ' + n(ax.inflation.value, 1))) +
        metric('资金价格', (ax.liquidity || {}).price && ax.liquidity.price.label,
          (ax.liquidity || {}).price && (n(ax.liquidity.price.value, 2) + '%')) +
      '</div>' +
      '<div class="v3gate"><em>信用闸门</em><b>' + esc(safe((mv.credit_gate || {}).label, '不可判')) + '</b>' +
        '<span>库存 ' + esc(safe(inv.stage, '不可判')) + (inv.months_in ? ' · 第 ' + inv.months_in + ' 月' : '') + '</span></div>' +
      '<div class="v3trail">' + trail + '</div>' +
      '<div class="v3foot"><span class="dh ' + healthCls + '">' + health + '</span> · 卦限 ' +
        esc(oct.since || '—') + ' 起（第 ' + (oct.months_in || 1) + ' 月）· 点击看判定</div>';
    bindCard(c1, function () { octantDrawer(); });
    box.appendChild(c1);

    // 卡 2 仓位
    const pTone = pos.tier === 'full' ? 'pos' : pos.tier === 'empty' ? 'neg' : 'mid';
    const bud = mv.budget || {};
    const c2 = el('article', 'v3card ' + (pos.available ? pTone : 'mid'));
    c2.innerHTML = pos.available
      ? '<div class="v3top"><span class="v3no">02 仓位</span><span class="badge ' + pTone + '">' + esc(pos.label) + '</span></div>' +
        '<div class="v3head">' + esc(pos.reason) + '</div>' +
        '<p class="v3text">' + esc(pos.season_note || '') + '</p>' +
        '<div class="v3metrics">' +
          metric('宏观总仓位', bud.available ? bud.total_pct + '%' : '—', esc(pos.label || '')) +
          metric('风险资产执行', bud.available ? bud.risk_exec_pct + '%' : '—', '总仓位 × 执行权重') +
          metric('现金及未执行', bud.available ? bud.cash_pct + '%' : '—', '含破位减仓部分') +
        '</div>' +
        '<div class="v3foot">华鑫基钦 × 季节矩阵 · 点击看四类资产的目标、执行与实际暴露</div>'
      : '<div class="v3top"><span class="v3no">02 仓位</span><span class="badge mid">待接入</span></div>' +
        '<div class="v3head">仓位建议暂不给出</div><p class="v3text">' + esc(pos.note || '') + '</p>';
    bindCard(c2, function () { positionDrawer(); });
    box.appendChild(c2);

    // 卡 3 行业配置（双引擎裁决）
    const vb = mv.industry_verdict || {};
    const vbExe = vb.executable || [];
    const vbWatch = vb.watch || [];
    const vbTrade = vb.trade_only || [];
    const vbBadge = vb.verdict === 'executable' ? ('可执行 ' + vbExe.length + ' 个')
      : vb.verdict === 'observe' ? ('仅观察 ' + (vbWatch.length + vbTrade.length) + ' 个') : '无观点';
    const names = vbExe.slice(0, 3).map(function (i) { return i.name; });
    const c3 = el('article', 'v3card ' + (vbExe.length ? 'pos' : 'mid'));
    c3.innerHTML =
      '<div class="v3top"><span class="v3no">03 行业配置</span><span class="badge ' + (vbExe.length ? 'pos' : 'mid') + '">' +
        esc(vbBadge) + '</span></div>' +
      '<div class="v3head">' + (names.length ? esc(names.join(' · ')) : esc(vb.label || '本期无行业结论')) + '</div>' +
      '<p class="v3text">当前阶段：<b>' + esc(vb.stage_name || stageDef(sp.sid).name) + '</b>' +
        '　观察池 ' + vbWatch.length + ' 个 · 仅事件 ' + vbTrade.length + ' 个' +
        (vb.conflict ? '<br><span class="tag warn">阶段与增长轴方向冲突，本期只观察</span>' : '') + '</p>' +
      '<div class="v3metrics">' +
        metric('可执行', vbExe.length + ' 个', '宏观 × 事件双确认') +
        metric('观察池', vbWatch.length + ' 个', '单方信号，不绑仓位') +
        metric('仅事件', vbTrade.length + ' 个', '单独风险预算') +
      '</div>' +
      autoBriefHTML() +
      '<div class="v3foot">点击看双引擎裁决链与拥挤度 · 国产替代一行看策略结论</div>';
    bindCard(c3, function () { industryCardDrawer(); });
    // 国产替代摘要块是独立入口：拦住冒泡，避免误开行业抽屉
    const ac = c3.querySelector('[data-auto]');
    if (ac) {
      const openAuto = function (e) { e.stopPropagation(); e.preventDefault(); autoDrawer(); };
      ac.addEventListener('click', openAuto);
      ac.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') openAuto(e); });
    }
    box.appendChild(c3);
  }

  function metric(k, v, sub) {
    return '<div class="cm"><em>' + k + '</em><b>' + (v || '—') + '</b><i>' + (sub || '') + '</i></div>';
  }

  /* ============================================================
     首页 01-04 模块结论卡：每模块一张卡，详情全跳转全幅页
     ============================================================ */
  /* 通用结论卡：一行结论 + 数个指标 + 「查看详情」跳转链接 */
  function sumCard(no, title, badge, headline, text, metrics, href) {
    const badgeCls = (badge && badge.tone) ? badge.tone : 'mid';
    return '<a class="sumcard" href="' + href + '">' +
      '<div class="sum-top"><span class="sum-no">' + no + '</span>' +
      (badge ? '<span class="sum-badge ' + badgeCls + '">' + esc(badge.txt) + '</span>' : '') + '</div>' +
      '<div class="sum-name">' + title + '</div>' +
      (headline ? '<div class="sum-head">' + headline + '</div>' : '') +
      (text ? '<div class="sum-text">' + text + '</div>' : '') +
      (metrics ? '<div class="sum-metrics">' + metrics + '</div>' : '') +
      '<div class="sum-go">查看详情 →</div></a>';
  }

  function renderDimSummary() {
    const box = $('#dimsummary');
    if (!box) return;
    if (!DATA) return;
    const dims = DATA.dims || {};
    const mv = MV();
    // 六维方向标签，复用 dimState
    const states = DIMS.map(function (d) {
      const st = dimState(d.k);
      return { k: d.k, name: d.name, label: st.label || '待定', tone: st.tone || 'mid' };
    });
    const tone = function (up, flat) { return flat ? 'mid' : (up ? 'pos' : 'neg'); };
    const chips = states.map(function (s) {
      return '<span class="sumchip ' + s.tone + '"><em>' + s.name + '</em><b>' + esc(s.label) + '</b></span>';
    }).join('');
    // 关键读数：增长（工业增加值/PMI）、通胀（CPI/PPI）、流动性（DR007）
    const ax = mv.axes || {};
    const ind = mv.indicators || {};
    const readRow = function (k, name, idx) {
      const v = ind[k];
      if (!v || isNil(v.value)) return '<span class="sum-mv"><em>' + name + '</em><b>—</b></span>';
      return '<span class="sum-mv"><em>' + name + '</em><b>' + n(v.value, 1) + (v.unit || '') + '</b></span>';
    };
    const headline = (mv.state || {}).headline || '';
    box.innerHTML = sumCard('01', '指标体系', { txt: '六维 · 双频', tone: 'mid' },
      headline || '增长 / 通胀 / 流动性 / 财政 / 外部 / 政策',
      '正式数据定方向、高频数据定节奏，每个指标标注领先性与传导链位置。',
      '<div class="sum-chips">' + chips + '</div>',
      'indicators/index.html');
  }

  function renderCycleSummary() {
    const box = $('#cyclesummary');
    if (!box) return;
    if (!DATA) return;
    const mv = MV();
    const oct = mv.octant || {}, inv = mv.inventory || {}, pos = mv.position || {};
    const tone = oct.tone || 'mid';
    const metrics = [
      '<span class="sum-mv"><em>卦限</em><b>' + esc(oct.name || '待定') + '</b></span>',
      '<span class="sum-mv"><em>库存</em><b>' + esc(inv.stage || '待定') + (inv.months_in ? ' · ' + inv.months_in + '月' : '') + '</b></span>',
      '<span class="sum-mv"><em>总仓位</em><b>' + (pos.available && pos.label ? pos.label : '—') + '</b></span>'
    ].join('');
    box.innerHTML = sumCard('02', '周期定位',
      { txt: oct.name || '待定', tone: tone },
      (mv.state || {}).headline || oct.headline || '',
      esc(oct.meaning || '') + (inv.stage ? '　库存处在「' + esc(inv.stage) + '」阶段。' : ''),
      '<div class="sum-metrics">' + metrics + '</div>',
      'cycle/index.html');
  }

  function renderPolicySummary() {
    const box = $('#policysummary');
    if (!box) return;
    if (!DATA) return;
    const p = MV().policy || {};
    const badgeTone = p.status === 'stopped' ? 'neg' : p.percentile > 0.7 ? 'pos' : p.percentile > 0.3 ? 'mid' : 'neg';
    let headline, text;
    if (!p.available) {
      headline = '政策强度数据待接入';
      text = esc(p.note || '');
    } else if (p.status === 'stopped') {
      headline = '本期不作定量判定';
      text = esc(p.degraded_reason || '证据不足，仅作背景参考');
    } else {
      headline = '政策强度 ' + pct(p.percentile) + ' 分位';
      text = '指数 ' + n(p.index, 2) + ' · 直接数据覆盖 ' + pct(p.direct_coverage) + (p.asof ? ' · 截至 ' + esc(p.asof) : '');
    }
    box.innerHTML = sumCard('03', '政策互动',
      { txt: p.status === 'stopped' ? '证据不足' : (p.available ? pct(p.percentile) + ' 分位' : '待接入'), tone: badgeTone },
      headline, text, null, 'policy/index.html');
  }

  function renderAssetSummary() {
    const box = $('#assetsummary');
    if (!box) return;
    if (!DATA) return;
    const mv = MV();
    const bud = mv.budget || {}, st = mv.style || {};
    let headline, text, metrics;
    if (bud.available) {
      headline = '宏观总仓位 ' + bud.total_pct + '%　·　风险资产执行 ' + bud.risk_exec_pct + '%';
      text = '现金及未执行 ' + bud.cash_pct + '%' + (st.available ? '　·　风格 ' + esc(st.label || '') + '（' + n(st.score, 2) + '）' : '');
      metrics = (bud.rows || []).slice(0, 4).map(function (r) {
        return '<span class="sum-mv"><em>' + r.asset + '</em><b>' + r.exec_w.toFixed(1) + '%</b></span>';
      }).join('');
    } else {
      headline = '资产目标权重待接入';
      text = esc(bud.note || '');
      metrics = null;
    }
    box.innerHTML = sumCard('04', '资产配置落地',
      { txt: bud.available ? (bud.total_pct + '%') : '待接入', tone: bud.available ? 'pos' : 'mid' },
      headline, text, metrics ? '<div class="sum-metrics">' + metrics + '</div>' : null,
      'asset/index.html');
  }

  /* ---- 卡 1 抽屉 ---- */
  function octantDrawer() {
    const mv = MV(), oct = mv.octant || {}, ax = mv.axes || {};
    const rows = (CFG.axis || []).map(function (a) {
      const x = ax[a.k] || {};
      const dir = x.direction;
      const tone = dir === 'up' ? 'up' : (dir === 'flat' ? 'mid' : 'down');
      // 通胀轴不能只写「通胀上行」：主判定必须带来源类型（双端 / 成本推升 / 居民端 / 低通胀）
      const verdict = (a.k === 'inflation' && x.headline)
        ? x.headline + '（' + (x.label || '') + '）' : (x.label || '待定');
      // 通胀来源不同，资产含义必须不同：成本推升压中下游毛利，居民端通胀才对应消费与政策收紧
      const extra = (a.k === 'inflation' && x.asset_read)
        ? '<div class="axasset">' + esc(x.asset_read) + '</div>' : '';
      return '<tr><td>' + a.n + '</td><td class="' + tone + '">' + esc(verdict) + '</td>' +
        '<td>' + esc(x.note || '—') + extra + '</td></tr>';
    }).join('');
    const table = '<div class="table-wrap"><table class="tbl"><thead><tr><th style="width:12%">轴</th><th style="width:22%">判定</th><th>依据</th></tr></thead><tbody>' + rows + '</tbody></table></div>';
    const trail = (oct.trail || []).map(function (t) {
      const o = (CFG.octants || []).filter(function (x) { return x.id === t.id; })[0] || {};
      return '<span class="trd ' + (o.tone || 'mid') + (t.id === oct.id ? ' on' : '') + '">' + t.m.slice(2) + '<b>' + esc(o.name || '') + '</b></span>';
    }).join('');
    const octs = (CFG.octants || []).map(function (o) {
      return '<tr' + (o.id === oct.id ? ' class="on"' : '') + '><td>' + o.name + '</td><td>' + o.bits + '</td><td>' + o.assets + '</td></tr>';
    }).join('');
    const octTable = '<div class="table-wrap"><table class="tbl"><thead><tr><th style="width:20%">卦限</th><th style="width:32%">三轴组合</th><th>资产倾向</th></tr></thead><tbody>' + octs + '</tbody></table></div>';
    openDrawer({
      title: '周期定位 · ' + (oct.name || '待定'),
      sub: '卦限判定 = 三轴方向合成，与模块 2.1 同源',
      html: sec('结论', '<div class="dheadline">' + esc(oct.meaning || '') + '</div>' +
        '<p class="dtext">' + esc(oct.assets || '') + '</p>') +
        sec('三轴当前值与判定', table) +
        sec('判定规则', stepsHTML((CFG.axis || []).map(function (a) { return a.n + '：' + a.dir; })
          .concat([oct.formula || 'octant_id = 4×增长上行 + 2×通胀上行 + 1×流动性宽松 + 1']))) +
        sec('近 12 个月轨迹', '<div class="trailrow">' + (trail || '轨迹待接入') + '</div>') +
        sec('八卦限定义', octTable) +
        stampNote('数据：国家统计局（PMI / 工业增加值 / CPI / PPI）、中国人民银行（M1 / M2）')
    });
  }

  /* ---- 卡 2 抽屉 ---- */
  function positionDrawer() {
    const pos = MV().position || {};
    const inv = MV().inventory || {};
    const mx = (CFG.position || {}).matrix || [];
    const tbl = mx.map(function (r) {
      const on = r.kitchin === pos.kitchin && r.season === pos.season;
      return '<tr' + (on ? ' class="on"' : '') + '><td>' + r.kitchinLabel + ' × ' + r.seasonLabel + '</td>' +
        '<td>' + r.label + '</td><td>' + r.reason + '</td></tr>';
    }).join('');
    openDrawer({
      title: '仓位 · ' + (pos.label || '待定'),
      sub: '基钦周期方向 × 季节周期方向',
      html: sec('结论', '<div class="dheadline">' + esc(pos.reason || pos.note || '') + '</div>' +
        '<p class="dtext">' + esc(pos.season_note || '') + '</p>') +
        sec('仓位矩阵（华鑫规则）',
          '<div class="table-wrap"><table class="tbl"><thead><tr><th style="width:40%">组合</th><th style="width:18%">档位</th><th>含义</th></tr></thead><tbody>' + tbl + '</tbody></table></div>') +
        sec('基钦方向依据', '<p class="dtext">库存周期阶段：<b>' + esc(inv.stage || '待定') + '</b>（进入第 ' + (inv.months_in || '—') + ' 个月）。' +
          '被动去库 / 主动补库＝向上，主动去库 / 被动补库＝向下。' + esc(inv.note || '') + '</p>') +
        sec('季节方向依据', stepsHTML(pos.detail || ['成交额与融资余额数据待接入'])) +
        sec('边界', '<div class="dact">' + esc((CFG.position || {}).boundary || '') + '</div>') +
        stampNote((pos.history || '') + '　数据：东方财富（成交额）、上交所（融资余额）')
    });
  }

  /* ---- 卡 3 抽屉 ---- */
  function industryCardDrawer() {
    const sp = industrySplit();
    const block = function (i) {
      const ev = (i.events || []).map(function (e) {
        return '<li>' + e.name + ' · IR ' + (e.ir == null ? '—' : e.ir) + ' · 历史 ' + e.n + ' 次 · 20 日均值 ' + (e.avg == null ? '—' : e.avg + '%') +
          (e.effective ? ' <span class="tag ok">有效</span>' : ' <span class="tag">未达阈值</span>') + '</li>';
      }).join('') || '<li>本月无触发事件</li>';
      return '<div class="indblk"><div class="indblk-h"><b>' + i.name + '</b>' +
        '<span class="tag ' + (i.label === '高拥挤筑顶' ? 'warn' : '') + '">' + i.label + '</span>' +
        '<span class="heat">热度 ' + pct(i.heat_pct) + '</span></div>' +
        '<ul class="rule">' + ev + '</ul>' +
        '<div class="indsrc">阶段推导：' + esc(stageDef(sp.sid).name) + ' → ' + esc(groupOf(i.name) || '未分组') + ' → ' + i.name +
        (i.best_ir ? '；最高 IR ' + i.best_ir : '') + '</div></div>';
    };
    let html = sec('双确认（事件库 × 阶段映射）',
      sp.dbl.length ? sp.dbl.map(block).join('') : '<p class="dtext">本月没有同时被两套引擎命中的行业。按框架，此时以「单方信号 + 交易性思路」处理，不追高。</p>');
    if (sp.evtOnly.length) html += sec('仅事件库命中', '<p class="dtext">' + sp.evtOnly.map(function (i) { return i.name + '（' + (i.events[0] ? i.events[0].name : '') + '）'; }).join('、') + '</p>');
    if (sp.stageOnly.length) html += sec('仅阶段映射命中', '<p class="dtext">' + sp.stageOnly.map(function (i) { return i.name; }).join('、') + '</p>');
    if (sp.hot.length) html += sec('高拥挤警示', '<p class="dtext">' + sp.hot.map(function (i) { return i.name + '（热度 ' + pct(i.heat_pct) + '）'; }).join('、') + '　即使双确认也应减仓或等回踩。</p>');
    html += sec('当前阶段', '<div class="dact">' + esc(stageDef(sp.sid).name) + '：' + esc(stageDef(sp.sid).note || '') + '</div>');
    html += stampNote('数据：申万一级行业指数（31 个）、东方财富');
    openDrawer({ title: '行业配置 · 双引擎', sub: '事件库（广发口径）× 阶段映射（东财口径）', html: html });
  }

  /* ============================================================
     国产替代择时（概览卡 03 摘要 + 模块 5.6 详细展开）
     数据：autonomy.json —— 由国产替代因子模型产出，本页只读、不改算
     ============================================================ */
  let AUTO = null;

  function p1(v) { return isNil(v) ? '—' : (Number(v) * 100).toFixed(1) + '%'; }
  function pp(v) { return isNil(v) ? '—' : Math.round(Number(v) * 100) + 'pp'; }
  function f2(v) { return isNil(v) ? '—' : Number(v).toFixed(2); }
  function gv(v) { return isNil(v) ? '—' : Number(v).toFixed(2); }
  function sx2(v) { return isNil(v) ? '—' : (Number(v) > 0 ? '+' : '') + Number(v).toFixed(2) + '%'; }

  async function loadAuto() {
    try {
      AUTO = await loadJSON(BASE + 'autonomy.json?t=' + Math.floor(Date.now() / 60000), { cache: 'no-cache' });
    } catch (e) { AUTO = null; }
    if (DATA) { renderTopCards(); }
    renderAutoFramework();
    renderAutoCards();
  }

  /* 概览卡 03 里的国产替代摘要：只放结论与三个数，细节留给模块 06 */
  function autoBriefHTML() {
    if (!AUTO) {
      return '<div class="autocall"><div class="ac-h"><b>国产替代</b><span>载入中</span></div>' +
        '<div class="ac-b">模型快照读取中，稍后自动出现。</div></div>';
    }
    const d = AUTO.D || {}, ex = AUTO.exposure || {}, es = AUTO.event_study || {};
    const lastEra = (es.by_era || []).slice(-1)[0] || {};
    return '<div class="autocall" data-auto="1" role="button" tabindex="0" aria-label="国产替代事件驱动信号源详情">' +
      '<div class="ac-h"><b>国产替代</b><span>事件驱动 · 监控</span></div>' +
      '<div class="ac-b">风险覆盖 D 闸门 <b>' + gv(d.gate) + '</b>（合同负债/TTM ' + p1(d.ratio) + '）；' +
        '最近事件窗 <b>' + (lastEra.era || '—') + '</b> 主题−非主题 <b>' + sx2(lastEra.h20_mean) + '</b>（n=' + (lastEra.h20_n || 0) + '）。</div>' +
      '<div class="ac-nums">' +
        '<i><em>D 闸门</em>' + gv(d.gate) + '</i>' +
        '<i><em>主题价差</em>' + p1(ex.theme_spread_monthly) + '/月</i>' +
        '<i><em>纯度价差</em>' + p1(ex.purity_spread_monthly) + '/月</i>' +
      '</div></div>';
  }

  /* ---- 首页 05 双命中行业 + 两张策略卡 ---- */
  function renderDoubleHit() {
    const box = $('#dblhit');
    if (!box) return;
    const sp = industrySplit();
    const vb = MV().industry_verdict || {};
    const hit = vb.executable || [];
    const names = hit.length ? hit.map(function (i) { return i.name; })
      : sp.dbl.map(function (i) { return i.name; });
    if (!names.length) {
      box.innerHTML = '<div class="pend">本期没有两套引擎同时命中的行业；单方信号不绑仓位。</div>';
      return;
    }
    const chips = names.map(function (n) {
      return '<span class="dblchip">' + esc(n) + '</span>';
    }).join('');
    box.innerHTML =
      '<div class="dblhit-h"><b>' + names.length + '</b> 个行业被两套引擎同时命中' +
      '<span class="dblhit-sub">事件库 × 阶段映射交叉确认</span></div>' +
      '<div class="dblhit-chips">' + chips + '</div>' +
      '<div class="dblhit-foot">完整裁决链、事件表与拥挤度 → <a class="lnk" href="sector/index.html">查看行业择时详情</a></div>';
  }

  function renderStrategyCards() {
    const box = $('#stratgrid');
    if (!box) return;
    const vb = MV().industry_verdict || {};
    const cnt = vb.counts || {};
    const card = function (no, name, tag, desc, meta) {
      return '<a class="stratcard" href="sector/index.html">' +
        '<div class="sc-top"><span class="sc-no">' + no + '</span><span class="sc-tag">' + tag + '</span></div>' +
        '<div class="sc-name">' + name + '</div>' +
        '<div class="sc-desc">' + desc + '</div>' +
        '<div class="sc-meta">' + meta + '</div>' +
        '<div class="sc-go">查看详情 →</div></a>';
    };
    box.innerHTML =
      card('A', '广发式事件库', '事件驱动',
        '本月有事件触发的行业清单，按 IR 有效性与拥挤度排序。',
        '本月触发 ' + (cnt.triggered || 0) + ' 个行业') +
      card('B', '东财式阶段映射', '阶段映射',
        '卦限 → 库存阶段 → 推荐行业组，宏观自上而下给候选池。',
        '当前阶段覆盖 ' + (vb.pool_size || 0) + ' 个行业') +
      '<div class="stratfoot">两套引擎交叉确认的可执行行业见上方「双命中行业」。</div>';
  }

  /* ---- 首页 06 国产替代：框架定性 + 三张小卡 ---- */
  function renderAutoFramework() {
    const box = $('#auto-fw');
    if (!box) return;
    if (!AUTO) { box.innerHTML = '<div class="pend">国产替代模型快照待接入（autonomy.json）</div>'; return; }
    const d = AUTO.D || {};
    box.innerHTML =
      '<div class="fwinline"><span class="fw-badge">监控 · 非择时</span>' +
      '<span class="fw-txt">风险覆盖（D 闸门）+ 事件驱动（A2）+ 敞口监控（theme/exposure）。' +
      '横截面视角，不产出月度调仓信号。当前 D 闸门 g_D = <b>' + gv(d.gate) + '</b>（合同负债/TTM ' + p1(d.ratio) + '）。</span></div>' +
      '<div class="fwinline fw-muted">三块分工各司其职：D 闸门管尾部风险、A2 事件管横截面机会、theme/exposure 管组合敞口。详细口径与历史读数见全幅页。</div>';
  }

  function renderAutoCards() {
    const box = $('#autogrid');
    if (!box) return;
    if (!AUTO) { box.innerHTML = '<div class="pend">国产替代模型快照待接入（autonomy.json）</div>'; return; }
    const d = AUTO.D || {}, ex = AUTO.exposure || {}, es = AUTO.event_study || {};
    const lastEra = (es.by_era || []).slice(-1)[0] || {};
    const card = function (no, name, tag, desc, meta) {
      return '<a class="stratcard" href="autonomy/index.html">' +
        '<div class="sc-top"><span class="sc-no">' + no + '</span><span class="sc-tag">' + tag + '</span></div>' +
        '<div class="sc-name">' + name + '</div>' +
        '<div class="sc-desc">' + desc + '</div>' +
        '<div class="sc-meta">' + meta + '</div>' +
        '<div class="sc-go">查看详情 →</div></a>';
    };
    box.innerHTML =
      card('D', '风险覆盖 · D 闸门', '尾部风险',
        '合同负债 ÷ TTM 收入，5 家公司中位数，季频、按披露日 PIT。',
        'g_D = ' + gv(d.gate) + ' · 比值 ' + p1(d.ratio)) +
      card('A2', '事件驱动 · A2 事件研究', '横截面',
        '事件后 20 日主题股相对非主题的超额，分四段时代读数。',
        '最近段 ' + (lastEra.era || '—') + ' ' + sx2(lastEra.h20_mean) + '（n=' + (lastEra.h20_n || 0) + '）') +
      card('EX', '敞口监控 · theme/exposure', '敞口',
        '主题敞口与纯度的月度读数，指导用宽基/ETF 表达主题。',
        '主题价差 ' + p1(ex.theme_spread_monthly) + '/月 vs 纯度 ' + p1(ex.purity_spread_monthly));
  }

  /* ---- 国产替代：从卡片跳转到全幅详情页（不再用侧栏） ---- */
  function autoDrawer() {
    location.href = 'autonomy/index.html';
  }

  /* ---- 国产替代全幅详情页（/autonomy/）的完整渲染 ---- */
  function renderAutoDetail() {
    const box = $('#auto-detail');
    if (!box) return;
    if (!AUTO) { box.innerHTML = '<div class="pend">国产替代模型快照待接入（autonomy.json）</div>'; return; }
    const v = AUTO.verdict || {}, d = AUTO.D || {}, es = AUTO.event_study || {};
    const ex = AUTO.exposure || {}, c = AUTO.C || {}, c3 = AUTO.C3 || {};
    const bt = AUTO.backtest || {};

    /* 1) 框架定性与终止说明 */
    const opts = (v.options || []).map(function (o) {
      return '<tr><td>' + esc(o.name) + '</td><td class="num">n=' + o.n + '</td>' +
        '<td class="num">' + f2(o.ic) + '</td><td class="num">' + f2(o.ci_lo) + ' ~ ' + f2(o.ci_hi) + '</td>' +
        '<td class="num">' + f2(o.mde) + '</td></tr>';
    }).join('');
    const fwBlock =
      '<div class="autobox"><div class="ab-h">框架定性<em>风险覆盖 + 事件驱动信号源</em></div>' +
      '<div class="dheadline mid">' + esc(AUTO.framework_note || AUTO.exec_block || '') + '</div>' +
      '<p class="dtext">三个设计选项（' + (v.stop_rule || '') + '）95% 置信区间全部含 0：既不能证明有效，也不能证明无效。' +
      '在现有 ' + ((v.base_ic || {}).n || 0) + ' 个月样本上，任何 |IC| &lt; ' + f2((v.base_ic || {}).mde) + ' 的效应都不可检出。</p>' +
      '<div class="table-wrap"><table class="tbl"><thead><tr><th>设计选项</th><th class="num">n</th>' +
      '<th class="num">IC</th><th class="num">95% CI</th><th class="num">MDE</th></tr></thead><tbody>' + opts + '</tbody></table></div>' +
      '<div class="autolegend">结论是「未能证明月度择时信号有效」，不是「证明了它无效」；两者必须分开表述。</div></div>';

    /* 2) D 闸门风险覆盖 */
    const disp = (d.dispersion || []).map(function (x) {
      const up = (x.chg || 0) > 0;
      return '<div class="abar"><div class="ab-l">' + esc(x.company) + '</div>' +
        '<div class="ab-t"><div class="ab-f ' + (up ? 'up' : 'dn') + '" style="left:50%;width:' +
        Math.min(50, Math.abs(x.chg || 0) * 100) + '%' + (up ? '' : ';margin-left:-' +
          Math.min(50, Math.abs(x.chg || 0) * 100) + '%') + '"></div></div>' +
        '<div class="ab-v">' + (up ? '+' : '') + f2((x.chg || 0) * 100) + '%</div></div>';
    }).join('');
    const cv = (d.curve || []).filter(function (x) { return x.ratio != null; });
    let curve = '';
    if (cv.length > 2) {
      const W = 660, H = 132, PL = 34, PR = 8, PT = 10, PB = 18;
      const ymax = Math.max(0.25, Math.max.apply(null, cv.map(function (x) { return x.ratio; })) * 1.05);
      const X = function (i) { return PL + i / (cv.length - 1) * (W - PL - PR); };
      const Y = function (vv) { return PT + (1 - vv / ymax) * (H - PT - PB); };
      const path = cv.map(function (x, i) { return (i ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(x.ratio).toFixed(1); }).join(' ');
      const area = path + ' L' + X(cv.length - 1).toFixed(1) + ' ' + Y(0) + ' L' + X(0).toFixed(1) + ' ' + Y(0) + ' Z';
      const thr = Y(0.25).toFixed(1);
      const ticks = [0, ymax / 2, ymax].map(function (vv) {
        return '<line class="cl-axis" x1="' + PL + '" y1="' + Y(vv).toFixed(1) + '" x2="' + (W - PR) + '" y2="' + Y(vv).toFixed(1) + '"/>' +
          '<text class="cl-lab" x="' + (PL - 6) + '" y="' + (Y(vv) + 3).toFixed(1) + '" text-anchor="end">' + (vv * 100).toFixed(0) + '%</text>';
      }).join('');
      const xl = [0, Math.floor(cv.length / 2), cv.length - 1].map(function (i) {
        return '<text class="cl-lab" x="' + X(i).toFixed(1) + '" y="' + (H - 4) + '" text-anchor="' + (i === 0 ? 'start' : i === cv.length - 1 ? 'end' : 'middle') + '">' + esc(cv[i].date.slice(0, 7)) + '</text>';
      }).join('');
      curve = '<div class="acurve"><svg viewBox="0 0 ' + W + ' ' + H + '" preserveAspectRatio="none" role="img" aria-label="D 闸门比值历史曲线">' + ticks +
        '<line class="cl-thr" x1="' + PL + '" y1="' + thr + '" x2="' + (W - PR) + '" y2="' + thr + '"/>' +
        '<path class="cl-area" d="' + area + '"/><path class="cl-line" d="' + path + '"/>' +
        '<circle class="cl-pt" cx="' + X(cv.length - 1).toFixed(1) + '" cy="' + Y(cv[cv.length - 1].ratio).toFixed(1) + '" r="3"/>' + xl + '</svg></div>';
    }
    const dBlock =
      '<div class="autobox"><div class="ab-h">风险覆盖 · D 闸门<em>' + esc(d.rule || '') + '</em></div>' +
      '<div class="dheadline ' + (d.gate < 0.8 ? 'neg' : 'mid') + '">合同负债 / TTM 收入 ' + p1(d.ratio) +
      '（上期 ' + p1(d.prev) + '，Δ ' + f2((d.delta || 0) * 100) + 'pp）→ g_D = ' + gv(d.gate) + '</div>' +
      '<p class="dtext">' + (d.measured ? '基于 ' + (d.n_obs || 0) + ' 期实测观测' : '锚点不足，按最保守档强制') +
      (d.stale ? '；当期公告滞后，触发陈旧档' : '') + '。分子为 5 家公司合同负债，分母为 TTM 收入；D 闸门只做尾部风险覆盖，不用于择时。</p>' +
      '<div class="abars">' + (disp || '<div class="pend">分散度待接入</div>') + '</div>' +
      (curve ? curve : '') +
      '<div class="autolegend">失职记账：主题组 3 个月内回撤 &gt; 15% 且当时 g_D = 1.00 → 记一次失职；累计 2 次 → D 退役。</div></div>';

    /* 3) A2 事件驱动 */
    const eras = (es.by_era || []).map(function (e) {
      return '<tr><td>' + esc(e.era) + '</td><td class="num">' + e.n_events + '</td>' +
        '<td class="num">' + e.h20_n + '</td><td class="num ' + (e.h20_mean > 0 ? 'up' : e.h20_mean < 0 ? 'down' : '') + '">' + sx2(e.h20_mean) + '</td>' +
        '<td class="num">' + Math.round(e.h20_hit * 100) + '%</td></tr>';
    }).join('');
    const a2Block =
      '<div class="autobox"><div class="ab-h">事件驱动 · A2 事件研究<em>事件后 20 交易日横截面机会，不月度择时</em></div>' +
      '<div class="dheadline pos">最近一段（2025–2026 规则重构）事件窗主题−非主题 ' + sx2(((es.by_era || []).slice(-1)[0] || {}).h20_mean) + '（n=' + (((es.by_era || []).slice(-1)[0] || {}).h20_n || 0) + '）</div>' +
      '<p class="dtext">全样本 h20 均值 ' + sx2((ex.event_h20_all || {}).mean) + '（n=' + ((ex.event_h20_all || {}).n || 0) + '）。横截面机会 ≠ 月度方向性——正读数与月度 IC 转负并不矛盾。</p>' +
      '<div class="table-wrap"><table class="tbl"><thead><tr><th>时代</th><th class="num">事件数</th>' +
      '<th class="num">h20 样本</th><th class="num">h20 均值</th><th class="num">命中率</th></tr></thead><tbody>' + eras + '</tbody></table></div>' +
      '<div class="autolegend">事件窗内主题股相对非主题收益，不做显著性（窗口重叠、同年多事件高度相关）。</div></div>';

    /* 4) 敞口监控 */
    const tiers = ex.tiers || {};
    const exBlock =
      '<div class="autobox"><div class="ab-h">敞口监控 · theme / exposure<em>回答「暴露多深」，不做权重倾斜</em></div>' +
      '<div class="vnums">' +
        '<div class="vnum"><b>' + (tiers['1.0'] || 0) + '</b><span>exposure 1.0 直接替代</span></div>' +
        '<div class="vnum"><b>' + (tiers['0.5'] || 0) + '</b><span>exposure 0.5 代工·间接</span></div>' +
        '<div class="vnum"><b>' + (tiers['0.0'] || 0) + '</b><span>exposure 0.0 其余</span></div>' +
        '<div class="vnum alt"><b>' + p1(ex.w_hi_share_of_theme) + '</b><span>高纯度组占主题池</span></div>' +
      '</div>' +
      '<div class="dheadline pos">主题/非主题价差 ' + p1(ex.theme_spread_monthly) + '/月 vs 池内纯度价差 ' + p1(ex.purity_spread_monthly) + '/月</div>' +
      '<p class="dtext">主题超额主要在「进不进主题」这条边界，不在「门内站哪」。对配置实践的含义：<b>主题敞口用低成本宽基/ETF 表达即可，个股精选在这条主题上没有证实的增量。</b></p>' +
      '<div class="autolegend">theme 逐年 as-of（替代相关收入占比 ≥50%）；exposure 静态三档 137 只全量。</div></div>';

    /* 5) 进度斜率 C（数据资产，保留展示） */
    const cLegs = (c.legs || []).map(function (l) {
      const live = l.basis === 'slope' || l.basis === 'level';
      return '<tr><td>' + esc(l.label) + '</td><td>' + (live ? '实测' : '待交数') + '</td>' +
        '<td class="num">' + gv(l.weight) + '</td><td class="num">' + (isNil(l.signal) ? '—' : f2(l.signal)) + '</td>' +
        '<td>' + esc(l.basis === 'slope' && l.from && l.to
          ? l.from[0] + ' ' + p1(l.from[1]) + ' → ' + l.to[0] + ' ' + p1(l.to[1])
          : (l.note || l.reason || '—')) + '</td></tr>';
    }).join('');
    const cBlock =
      '<div class="autobox"><div class="ab-h">进度斜率 C<em>数据资产，不再作为择时输入</em></div>' +
      '<div class="table-wrap"><table class="tbl"><thead><tr><th>腿</th><th>状态</th>' +
      '<th class="num">权重</th><th class="num">信号</th><th>依据</th></tr></thead><tbody>' + cLegs + '</tbody></table></div>' +
      '<div class="autolegend">C3 中池国产化率（口径 ' + esc(c3.caliber || '') + '）：' + (c3.n_points || 0) + ' 个季度点，可用斜率 ' + (c3.n_tail || 0) + ' 个。</div></div>';

    /* 6) 口径与局限 */
    const limBlock =
      '<div class="autobox"><div class="ab-h">口径与局限<em>读之前先看</em></div>' +
      '<ol class="dsteps">' + (AUTO.limits || []).map(function (s) { return '<li>' + esc(s) + '</li>'; }).join('') + '</ol>' +
      '<div class="autolegend">数据来源：' + Object.keys(AUTO.sources || {}).map(function (k) { return k + ' = ' + AUTO.sources[k]; }).join('；') +
      '　模型版本 ' + esc(AUTO.schema || '') + '</div></div>';

    box.innerHTML = '<div class="autostack">' + fwBlock + dBlock + a2Block + exBlock + cBlock + limBlock + '</div>';
  }


  /* ============================================================
     模块 1 指标体系
     ============================================================ */
  const DIMS = [
    { k: 'growth', name: '增长', en: 'GROWTH' },
    { k: 'inflation', name: '通胀', en: 'INFLATION' },
    { k: 'liquidity', name: '流动性', en: 'LIQUIDITY' },
    { k: 'fiscal', name: '财政', en: 'FISCAL' },
    { k: 'external', name: '外部', en: 'EXTERNAL' },
    { k: 'policy', name: '政策', en: 'POLICY' }
  ];

  function metricVal(m) {
    const sg = function (v) { return isNil(v) ? '—' : (v > 0 ? '+' : '') + smart(v); };
    if (!isNil(m.m1) || !isNil(m.m2)) return 'M1 <b>' + n(m.m1, 1) + '</b>% / M2 <b>' + n(m.m2, 1) + '</b>%';
    if (!isNil(m.lpr1y)) return '1Y <b>' + Number(m.lpr1y).toFixed(2) + '</b>% / 5Y <b>' + Number(m.lpr5y).toFixed(2) + '</b>%';
    if (!isNil(m.net_1d)) return '<b>' + sg(m.net_1d) + '</b> 亿元<small>投放 ' + smart(m.inject) + ' / 到期 ' + smart(m.mature) + '</small>';
    if (!isNil(m.net_total)) return '<b>' + sg(m.net_total) + '</b> 亿元<small>MLF ' + sg(m.mlf_net) + ' · 结构性 ' + sg(m.struct_net) + '</small>';
    if (!isNil(m.amount)) return '<b>' + smart(m.amount) + '</b> 亿元' + (m.term ? '<small>' + m.term + '</small>' : '');
    if (!isNil(m.fx_yi_usd)) return '<b>' + smart(m.fx_yi_usd) + '</b> 亿美元' + (isNil(m.gold_wan_oz) ? '' : '<small>黄金 ' + smart(m.gold_wan_oz) + ' 万盎司</small>');
    if (!isNil(m.us10y)) return '<b>' + n(m.us10y, 2) + '</b>% <small>中美利差 ' + n(m.cnus10, 2) + 'pp</small>';
    if (String(m.name || '').indexOf('财政收入') === 0) return '<b>' + smart(m.value) + '</b> 亿元' + (isNil(m.cum_yoy) ? '' : '<small>累计同比 ' + n(m.cum_yoy, 1) + '%</small>');
    return '<b>' + smart(m.value) + '</b>' + (m.unit === '%' ? '%' : (m.unit ? ' ' + m.unit : ''));
  }

  function tagsOf(dimKey, name) {
    return (CFG.tags || {})[name] || (CFG.dimDefaultTag || {})[dimKey] || [];
  }

  /* 指标行的方向描述必须与指标字典同源：单一序列的指标优先用 macro_v2 生成的 read_cn，
     避免同一指标在增长卡写「环比回落」、在增长轴写「动能改善」。复合行（M1/M2、LPR）
     一次展示多个口径，仍用数据层原有 read。 */
  function readOf(name, fallback) {
    const ks = guessSeries(name);
    if (ks.length !== 1) return fallback;
    const ind = ((MV().indicators) || {})[ks[0]];
    return (ind && ind.read_cn) ? ind.read_cn : fallback;
  }

  function metricRow(dimKey, m) {
    if (!m) return '';
    if (m.pending) return '<div class="pend">' + m.note + '</div>';
    const nm = String(m.name || '');
    const hasVal = !isNil(m.value) || !isNil(m.m1) || !isNil(m.lpr1y) || !isNil(m.fx_yi_usd) || !isNil(m.us10y) ||
      !isNil(m.net_1d) || !isNil(m.net_total) || !isNil(m.amount);
    const tg = tagsOf(dimKey, nm);
    const tagHTML = tg.length ? '<span class="itag">' + tg.join(' · ') + '</span>' : '';
    if (!hasVal) return '<div class="mrow"><span class="mn">' + nm + tagHTML + '</span><span class="mv">未取到</span></div>';
    const sub = [m.date, readOf(nm, m.read)].filter(Boolean).join(' · ');
    let bar = '';
    if (!isNil(m.pctile_1y)) {
      const p = Math.max(2, Math.round(m.pctile_1y * 100));
      bar = '<div class="bar"><i class="' + (p > 65 ? 'high' : p < 35 ? 'low' : '') + '" style="width:' + p + '%"></i></div>';
    }
    return '<button class="mrow mbtn" type="button" data-dim="' + dimKey + '" data-name="' + esc(nm) + '">' +
      '<span class="mn">' + nm + tagHTML + '</span>' +
      '<span class="mv">' + metricVal(m) + (sub ? '<small>' + sub + '</small>' : '') + '</span></button>' + bar;
  }

  function dimState(k) {
    const st = ((DATA.dims || {})[k] || {}).state || {};
    const ax = (MV().axes || {})[k];
    if (!ax) return st;
    // 流动性：价与量分开，标签用组合结论，不合并成单一「宽松/收紧」
    if (k === 'liquidity') {
      const pstate = ((ax.price || {}).state) || 'na';
      const tone = pstate === 'loose' ? 'pos' : pstate === 'tight' ? 'neg' : 'mid';
      return { label: ax.combo || '不可判', tone: tone, note: ax.combo_note || ax.note };
    }
    // 通胀：标签用来源类型，不写笼统的「通胀上行」
    if (k === 'inflation') {
      const tone = ax.type_id === 'low' ? 'pos' : ax.type_id === 'both' ? 'neg' : 'mid';
      return { label: ax.type || ax.label, tone: tone, note: ax.lead || ax.note };
    }
    const up = ax.direction === 'up';
    const flat = ax.direction === 'flat';
    const short = flat ? '走平' : (up ? '上行' : '下行');
    const tone = flat ? 'mid' : (up ? 'pos' : 'neg');
    return { label: short, tone: tone, note: ax.note };
  }

  function renderDims() {
    const dims = DATA.dims || {};
    const strip = $('#dimstrip');
    if (strip) strip.innerHTML = DIMS.map(function (d) {
      const st = dimState(d.k);
      return '<div class="dchip ' + (st.tone || 'mid') + '"><em>' + d.name + '</em><b>' + (st.label || '待定') + '</b><span>' + (st.note || '—') + '</span></div>';
    }).join('');

    const box = $('#dims');
    box.innerHTML = '';
    DIMS.forEach(function (d) {
      const g = dims[d.k] || {};
      const st = dimState(d.k);
      // 流动性拆成两个子卡：资金价格与信用数量可以给出相反结论，不合并、不抵消
      if (d.k === 'liquidity') {
        const ax = (MV().axes || {}).liquidity || {};
        const pc = ax.price || {}, qs = ax.quantity || {};
        const card = el('div', 'dim dim-liq');
        card.innerHTML = '<div class="dim-head"><b>' + d.name + '<em>' + d.en + '</em></b>' +
          '<span class="dim-state ' + (st.tone || 'mid') + '">' + esc(ax.combo || '不可判') + '</span></div>' +
          '<div class="liqpair">' +
            '<div class="liqsub"><div class="ls-t">A 资金价格<span>' + esc(pc.src || '') + '</span></div>' +
              '<b class="ls-v ' + (pc.state === 'loose' ? 'up' : pc.state === 'tight' ? 'down' : 'flat') + '">' +
              esc(pc.label || '不可判') + '</b>' +
              '<p>' + esc(pc.note || '缺数据') + '</p></div>' +
            '<div class="liqsub"><div class="ls-t">B 信用数量<span>社融存量 + 贷款</span></div>' +
              '<b class="ls-v ' + (qs.state === 'expanding' ? 'up' : qs.state === 'contracting' ? 'down' : 'flat') + '">' +
              esc(qs.label || '不可判') + '</b>' +
              '<p>' + esc(qs.note || '缺数据') + '</p></div>' +
          '</div>' +
          '<div class="liqfoot">' + esc(ax.combo_note || '') +
            (ax.conflict ? '　<b class="warn">价与量方向相反，不做平均</b>' : '') + '</div>' +
          '<div class="liqfoot dsrc">M1−M2 与 M1−PPI 仅作辅助，不再单独决定流动性方向</div>';
        box.appendChild(card);
        return;
      }
      const col = function (list, title, hint) {
        const items = (list || []).filter(Boolean);
        const body = items.length ? items.map(function (m) { return metricRow(d.k, m); }).join('') : '<div class="pend">本栏数据待接入</div>';
        return '<div class="dcol"><div class="dcol-t">' + title + '<span>' + hint + '</span></div>' + body + '</div>';
      };
      const card = el('div', 'dim');
      card.innerHTML = '<div class="dim-head"><b>' + d.name + '<em>' + d.en + '</em></b>' +
        '<span class="dim-state ' + (st.tone || 'mid') + '">' + (st.label || '待定') + '</span></div>' +
        '<div class="dim-cols">' + col(g.official, '正式数据', '低频 · 权威') + col(g.highfreq, '高频数据', '领先 · 可验证') + '</div>';
      box.appendChild(card);
    });

    $$('.mbtn').forEach(function (b) {
      b.addEventListener('click', function () {
        const dim = b.dataset.dim, name = b.dataset.name;
        const dd = (DATA.dims || {})[dim] || {};
        const all = (dd.official || []).concat(dd.highfreq || []);
        const m = all.filter(function (x) { return x && x.name === name; })[0] || {};
        const tg = tagsOf(dim, name);
        const keys = guessSeries(name);
        const lns = keys.map(function (k, i) { return lines(k, SERIES_LABEL[k] || k, i); })
          .filter(function (x) { return x && x.points && x.points.length; });
        const hasChart = lns.length > 0;
        // 两条以上才需要图例，单线时标题已经说明画的是什么
        const legend = lns.length > 1 ? '<div class="chart-legend">' + lns.map(function (l) {
          return '<span><i style="background:' + l.color + '"></i>' + esc(l.name) + '</span>';
        }).join('') + '</div>' : '';
        // 只有跨零的序列（剪刀差、利差）才以 0 为基准，否则收益率曲线的差异会被压平
        const crossZero = lns.some(function (l) {
          return l.points.some(function (q) { return q[1] < 0; });
        });
        const fr = hasChart ? freqOf(keys[0]) : '';
        const freqTxt = fr === 'M' ? '月频' : fr === 'Q' ? '季频' : fr ? '日频' : '—';
        openDrawer({
          title: name,
          sub: (m.date || '') + '　' + (tg.length ? tg.join(' · ') : ''),
          html: sec('当前读数', '<div class="dheadline">' + metricVal(m).replace(/<\/?small>/g, '') + '</div>' +
            (readOf(name, m.read) ? '<p class="dtext">' + esc(readOf(name, m.read)) + '</p>' : '')) +
            (hasChart ? sec('走势', '<div class="chart-body" id="d-chart"></div>' + legend) : '') +
            sec('标签', '<div class="dact">' + (tg[0] ? '领先性：' + tg[0] + '　' : '') + (tg[1] ? '传导链位置：' + tg[1] : '') +
              '<br><span class="dsrc">领先 / 同步 / 滞后按东财框架；政策目标 → 中间过程 → 经济结果按长江框架</span></div>') +
            sec('判定与口径', stepsHTML([
              (m.unit ? '单位：' + m.unit + '；' : '') + '频率：' + freqTxt,
              m.pctile_1y != null ? '近一年分位：' + pct(m.pctile_1y) : '分位数据待接入',
              m.src ? '来源：' + m.src : '来源见页脚'
            ])) +
            noteHTML(m.note || ''),
          chart: hasChart ? { lines: lns, unit: m.unit || '', nd: 2, height: 180, zero: crossZero } : null
        });
      });
    });
  }

  /* 指标名 → 序列 key。值统一为数组，双序列指标（M1/M2、LPR、美债曲线）画多条线。
     名字必须与 data.json 里 dims 的实际 name 完全一致，否则会退化为「没有走势图」。 */
  const SERIES_GUESS = {
    // 增长
    '官方制造业 PMI': ['pmi'],
    '制造业 PMI': ['pmi'],
    '非制造业 PMI': ['pmi_non'],
    '规模以上工业增加值同比': ['iav'],
    '规模以上工业增加值累计同比': ['iav_cum'],
    '工业增加值同比': ['iav'],
    '工业增加值累计同比': ['iav_cum'],
    // 通胀
    'CPI 同比': ['cpi'], 'CPI 环比': ['cpi_mom'], 'PPI 同比': ['ppi'],
    // 流动性
    'M1 / M2 同比': ['m1', 'm2'],
    'M1 同比': ['m1'], 'M2 同比': ['m2'],
    'M1 − M2 剪刀差': ['scissors'],
    'SHIBOR 隔夜': ['shibor_on'], 'SHIBOR 7天': ['shibor_7d'],
    '新增人民币贷款（社融主项）': ['credit_inc'],
    // 政策
    'LPR 1Y / 5Y 报价': ['lpr1y', 'lpr5y'],
    'LPR 1Y / 5Y': ['lpr1y', 'lpr5y'],
    '央行公开市场操作': ['omo_net'],
    '中央银行各项工具（月度）': ['pbc_net'],
    'MLF 操作（1 年期）': ['mlf_op'],
    // 财政
    '财政收入（当月 / 累计同比）': ['fiscal_rev'],
    '超长端利差 30Y − 10Y': ['us30y', 'us10y'],
    // 外部
    '外汇储备 / 黄金储备': ['fxres'],
    '美债 10Y / 中美利差': ['us10y', 'cnus10'],
    '美国 10Y 国债收益率': ['us10y'],
    '中美 10Y 利差': ['cnus10'],
    'USD/CNY 中间价': ['usdcny'],
    // 市场
    '国债收益率 10Y / 1Y': ['y10', 'y1'],
    '期限利差 10Y − 1Y': ['slope'],
    '沪深 300 与 60 日均线': ['hs300', 'hs300_ma60'],
    '两市成交额': ['amount'],
    '股权风险溢价 ERP': ['erp'],
    '螺纹钢主力连续': ['rb'], 'INE 原油主力': ['sc']
  };

  /* 图例用短名：序列 key 的全称太长，图上放不下 */
  const SERIES_LABEL = {
    pmi: 'PMI', pmi_non: '非制造业', iav: '工业增加值', iav_cum: '累计同比',
    cpi: 'CPI', cpi_mom: 'CPI 环比', ppi: 'PPI',
    m1: 'M1', m2: 'M2', scissors: '剪刀差',
    lpr1y: 'LPR 1Y', lpr5y: 'LPR 5Y',
    us10y: '美债 10Y', us30y: '美债 30Y', cnus10: '中美利差',
    y10: '国债 10Y', y1: '国债 1Y', slope: '期限利差',
    fxres: '外汇储备', hs300: '沪深 300', hs300_ma60: 'MA60',
    amount: '成交额', erp: 'ERP', rb: '螺纹钢', sc: '原油',
    shibor_on: 'SHIBOR 隔夜', shibor_7d: 'SHIBOR 7D', credit_inc: '新增贷款',
    fiscal_rev: '财政收入', usdcny: 'USD/CNY',
    omo_net: '日净投放', omo_net20: '20 日累计', omo_op7d: '7 天期操作量',
    omo_opon: '隔夜操作量', omo_r7d: '7 天逆回购利率',
    pbc_net: '净投放合计', pbc_mlf: 'MLF', pbc_struct: '结构性工具',
    pbc_repo: '逆回购', mlf_op: 'MLF 操作量'
  };

  /* 返回序列 key 数组。先精确匹配；再按 key 长度降序做包含匹配，
     避免「工业增加值同比」抢先匹配到「规模以上工业增加值累计同比」。 */
  function guessSeries(name) {
    if (!name) return [];
    if (SERIES_GUESS[name]) return SERIES_GUESS[name];
    const keys = Object.keys(SERIES_GUESS).sort(function (a, b) { return b.length - a.length; });
    for (let i = 0; i < keys.length; i++) {
      if (name.indexOf(keys[i]) > -1) return SERIES_GUESS[keys[i]];
    }
    return [];
  }

  /* ============================================================
     模块 2 周期定位
     ============================================================ */
  const CUBE = { yaw: -0.66, pitch: 0.42, proj2d: false, drag: false, x: 0, y: 0 };

  function octantColor(tone) {
    if (tone === 'pos') return cssVar('--up');
    if (tone === 'neg') return cssVar('--down');
    return cssVar('--alt');
  }

  function renderCube() {
    const host = $('#oct-cube');
    if (!host) return;
    const mv = MV(), oct = mv.octant || {};
    if (!mv.available) { host.innerHTML = '<div class="chart-empty">卦限数据更新中</div>'; return; }
    if (CUBE.proj2d) { renderProj2D(host); return; }

    const W = Math.max(host.clientWidth || 460, 320), H = 372;
    const head = host.parentNode && host.parentNode.querySelector('.ptitle');
    if (head) head.innerHTML = '卦限立方体 · <b>' + esc(oct.name || '') + '</b>';
    const S = Math.min(W * 0.32, H * 0.56);
    const cx = W / 2, cy = H / 2 + 8;
    const yaw = CUBE.yaw, pitch = CUBE.pitch;
    const cyw = Math.cos(yaw), syw = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);

    function project(p) {
      let x = p[0] - 0.5, y = p[1] - 0.5, z = p[2] - 0.5;
      const X = x * cyw + z * syw;
      const Z = -x * syw + z * cyw;
      const Y = y * cp - Z * sp;
      const D = y * sp + Z * cp;
      return { x: cx + X * S, y: cy - Y * S, d: D };
    }

    const NS = 'http://www.w3.org/2000/svg';
    host.innerHTML = '';
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
    svg.setAttribute('class', 'cube-svg');
    svg.setAttribute('width', '100%');
    svg.setAttribute('height', H);
    host.appendChild(svg);
    const mk = function (tag, at) {
      const e = document.createElementNS(NS, tag);
      for (const k in at) e.setAttribute(k, at[k]);
      svg.appendChild(e);
      return e;
    };

    // 8 个卦限子立方体
    const subs = [];
    for (let gi = 0; gi < 2; gi++) for (let ii = 0; ii < 2; ii++) for (let li = 0; li < 2; li++) {
      subs.push({ g: gi, i: ii, l: li, id: 4 * gi + 2 * ii + li + 1 });
    }
    const facesOf = function (x0, y0, z0, s) {
      const x1 = x0 + s, y1 = y0 + s, z1 = z0 + s;
      return [
        { n: [0, 0, 1], p: [[x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]] },
        { n: [0, 0, -1], p: [[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0]] },
        { n: [1, 0, 0], p: [[x1, y0, z0], [x1, y0, z1], [x1, y1, z1], [x1, y1, z0]] },
        { n: [-1, 0, 0], p: [[x0, y0, z0], [x0, y0, z1], [x0, y1, z1], [x0, y1, z0]] },
        { n: [0, 1, 0], p: [[x0, y1, z0], [x1, y1, z0], [x1, y1, z1], [x0, y1, z1]] },
        { n: [0, -1, 0], p: [[x0, y0, z0], [x1, y0, z0], [x1, y0, z1], [x0, y0, z1]] }
      ];
    };

    const polys = [];
    subs.forEach(function (s) {
      const def = (CFG.octants || []).filter(function (o) { return o.id === s.id; })[0] || {};
      const x0 = s.g ? 0.5 : 0, y0 = s.i ? 0.5 : 0, z0 = s.l ? 0.5 : 0;
      const center = project([x0 + 0.25, y0 + 0.25, z0 + 0.25]);
      facesOf(x0, y0, z0, 0.5).forEach(function (f) {
        // 面法向旋转后朝观察者才画
        const nn = project([f.p[0][0] + f.n[0] * 0.001, f.p[0][1] + f.n[1] * 0.001, f.p[0][2] + f.n[2] * 0.001]);
        const base = project(f.p[0]);
        const toward = (nn.d - base.d) >= 0;
        if (!toward) return;
        const pts2 = f.p.map(project);
        const depth = pts2.reduce(function (a, p) { return a + p.d; }, 0) / 4;
        polys.push({ id: s.id, def: def, pts: pts2, depth: depth, center: center });
      });
    });
    polys.sort(function (a, b) { return a.depth - b.depth; });
    polys.forEach(function (f) {
      const cur = f.id === oct.id;
      const col = octantColor(f.def.tone);
      mk('polygon', {
        points: f.pts.map(function (p) { return p.x.toFixed(1) + ',' + p.y.toFixed(1); }).join(' '),
        fill: col, 'fill-opacity': cur ? 0.34 : 0.10,
        stroke: cur ? col : cssVar('--line-2'), 'stroke-width': cur ? 1.4 : 0.6,
        'stroke-opacity': cur ? 0.95 : 0.5,
        'data-id': f.id
      });
    });

    // 当前点 + 名称
    const cur = subs.filter(function (s) { return s.id === oct.id; })[0];
    if (cur) {
      const c = project([cur.g ? 0.75 : 0.25, cur.i ? 0.75 : 0.25, cur.l ? 0.75 : 0.25]);
      mk('circle', { cx: c.x, cy: c.y, r: 12, fill: octantColor(oct.tone), 'fill-opacity': 0.16 });
      mk('circle', { cx: c.x, cy: c.y, r: 3.4, fill: octantColor(oct.tone) });
      const tx = c.x + 9, ty = c.y + 3;
      const t2 = mk('text', { x: tx, y: ty, fill: cssVar('--muted'), 'font-size': 9 });
      t2.textContent = '第 ' + (oct.months_in || 1) + ' 月';
    }

    // 三轴
    const axis = [
      { a: [0, 0, 0], b: [1.18, 0, 0], t: '增长 →', off: [10, 4] },
      { a: [0, 0, 0], b: [0, 1.18, 0], t: '↑ 通胀', off: [-34, -6] },
      { a: [0, 0, 0], b: [0, 0, 1.18], t: '流动性 →', off: [-40, 12] }
    ];
    axis.forEach(function (ax) {
      const p1 = project(ax.a), p2 = project(ax.b);
      mk('line', { x1: p1.x, y1: p1.y, x2: p2.x, y2: p2.y, stroke: cssVar('--line-2'), 'stroke-width': 1, 'stroke-dasharray': '3 3' });
      const t = mk('text', { x: p2.x + ax.off[0], y: p2.y + ax.off[1], fill: cssVar('--muted'), 'font-size': 9.5 });
      t.textContent = ax.t;
    });

    // 图例
    const lg = [['pos', '权益友好'], ['neg', '防御'], ['mid', '结构性']];
    lg.forEach(function (x, i) {
      const gx = 12 + i * 76;
      mk('rect', { x: gx, y: H - 18, width: 8, height: 8, rx: 2, fill: octantColor(x[0]), 'fill-opacity': 0.8 });
      const t = mk('text', { x: gx + 13, y: H - 10, fill: cssVar('--muted'), 'font-size': 9 });
      t.textContent = x[1];
    });

    // 交互：拖动旋转 + 点击当前块
    svg.addEventListener('pointerdown', function (e) {
      CUBE.drag = true; CUBE.x = e.clientX; CUBE.y = e.clientY;
      svg.setPointerCapture && svg.setPointerCapture(e.pointerId);
    });
    svg.addEventListener('pointermove', function (e) {
      if (!CUBE.drag) return;
      CUBE.yaw += (e.clientX - CUBE.x) * 0.01;
      CUBE.pitch = Math.max(-1.1, Math.min(1.1, CUBE.pitch + (e.clientY - CUBE.y) * 0.006));
      CUBE.x = e.clientX; CUBE.y = e.clientY;
      renderCube();
    });
    ['pointerup', 'pointerleave', 'pointercancel'].forEach(function (ev) {
      svg.addEventListener(ev, function () { CUBE.drag = false; });
    });
    $$('polygon', svg).forEach(function (p) {
      p.addEventListener('click', function () {
        const id = Number(p.getAttribute('data-id'));
        const o = (CFG.octants || []).filter(function (x) { return x.id === id; })[0];
        if (!o) return;
        openDrawer({
          title: '卦限 ' + o.name,
          sub: o.bits,
          html: sec('含义', '<div class="dheadline">' + o.meaning + '</div>') +
            sec('资产倾向', '<div class="dact">' + o.assets + '</div>') +
            sec('判定', '<p class="dtext">' + (id === oct.id ? '这是当前所处卦限。' : '不是当前卦限，当前为「' + oct.name + '」。') +
              '三轴方向合成：增长' + (o.bits.indexOf('增长↑') > -1 ? '上行' : '下行') + '、' +
              '通胀' + (o.bits.indexOf('通胀↑') > -1 ? '上行' : '下行') + '、' +
              '流动性' + (o.bits.indexOf('流动性松') > -1 ? '宽松' : '收紧') + '。</p>')
        });
      });
    });
  }

  function renderProj2D(host) {
    const mv = MV(), bits = (mv.octant || {}).bits || {};
    const pairs = [
      { a: 'growth', b: 'inflation', an: '增长', bn: '通胀' },
      { a: 'growth', b: 'liquidity', an: '增长', bn: '流动性' },
      { a: 'inflation', b: 'liquidity', an: '通胀', bn: '流动性' }
    ];
    const cell = function (on, txt) { return '<div class="pjcell' + (on ? ' on' : '') + '">' + txt + '</div>'; };
    host.innerHTML = '<div class="pjgrid">' + pairs.map(function (p) {
      const rows = [1, 0], cols = [0, 1];
      let g = '<div class="pj"><div class="pj-t">' + p.an + ' × ' + p.bn + '</div><div class="pj-m">';
      g += '<div class="pj-h"></div>' + cols.map(function (c) { return '<div class="pj-h">' + (c ? p.bn + '↑' : p.bn + '↓') + '</div>'; }).join('');
      rows.forEach(function (r) {
        g += '<div class="pj-h">' + (r ? p.an + '↑' : p.an + '↓') + '</div>';
        cols.forEach(function (c) {
          g += cell(bits[p.a] === r && bits[p.b] === c, '');
        });
        g += '</div>';
      });
      g += '</div>';
      return g;
    }).join('') + '</div><div class="pj-note">二分位投影，高亮格为当前组合；立体视图不可用时以此替代。</div>';
  }

  function renderOctRead() {
    const mv = MV(), ax = mv.axes || {}, oct = mv.octant || {};
    const host = $('#oct-read');
    if (!host) return;
    if (!mv.available) { host.innerHTML = '<div class="pend">卦限数据更新中</div>'; return; }
    const row = function (k, label, val, note) {
      return '<div class="axrow"><div class="axrow-t">' + label + '<span>' + val + '</span></div><p>' + note + '</p></div>';
    };
    const gc = mv.credit_gate || {};
    const liq = ax.liquidity || {};
    const inf = ax.inflation || {};
    host.innerHTML =
      '<div class="octhead">' + esc((mv.state || {}).headline || oct.headline || '') + '</div>' +
      '<div class="octname"><b>' + esc(oct.name) + '</b><span>' + esc(oct.meaning) + '</span></div>' +
      row('g', '增长轴', ax.growth ? ax.growth.label : '待定', esc((ax.growth || {}).note || '')) +
      row('i', '通胀轴 · ' + esc(inf.type || '待分类'),
        esc(inf.label || '待定'),
        esc(inf.note || '')) +
      row('l', '资金价格', esc((liq.price || {}).label || '待定'), esc((liq.price || {}).note || '')) +
      '<div class="axrow gate"><div class="axrow-t">信用闸门<span>' + esc(gc.label || '不可判') + '</span></div>' +
        '<p>' + esc(gc.note || '信用数量数据不足') + '</p></div>' +
      '<div class="octasset">资产倾向：' + esc(oct.assets || '—') + '</div>' +
      '<div class="octasset dsrc">流动性轴只用资金价格；信用数量单列，不参与卦限合成</div>' +
      '<button class="btn ghost mt8" id="oct-more" type="button">看判定规则与近 12 个月轨迹</button>';
    const b = $('#oct-more');
    if (b) b.addEventListener('click', octantDrawer);
  }

  function renderKitchin() {
    const inv = MV().inventory || {};
    const box = $('#kitchin');
    if (!inv.available) { box.innerHTML = '<div class="pend">' + esc(inv.note || '库存周期数据更新中') + '</div>'; return; }
    const stages = CFG.kitchinStages || [];
    box.innerHTML =
      '<div class="kbar">' + stages.map(function (s) {
        const on = s.id === inv.stage_id;
        return '<button class="kstep ' + (s.tone || 'mid') + (on ? ' on' : '') + '" type="button" data-id="' + s.id + '">' +
          '<em>阶段 ' + s.id + '</em><b>' + s.name + '</b>' +
          (on ? '<span class="kmonths">第 ' + inv.months_in + ' 个月</span>' : '<span class="kmonths">需求' + (s.demand === 'up' ? '↑' : '↓') + ' × 库存' + (s.stock === 'up' ? '↑' : '↓') + '</span>') +
          '</button>';
      }).join('<i class="karrow">→</i>') + '</div>' +
      '<div class="kread">' + esc(inv.note || '') + '</div>' +
      '<div class="kfoot">判定：需求（工业增加值同比）× 库存（名义工业增长）两个方向；' +
      (inv.proxy ? '<span class="warn2">库存用名义增长代理，产成品存货同比接口不可得</span>' : '') +
      '　<span class="dsrc">点击阶段看规则</span></div>';

    $$('.kstep', box).forEach(function (b) {
      b.addEventListener('click', function () {
        const s = stages.filter(function (x) { return String(x.id) === b.dataset.id; })[0] || {};
        openDrawer({
          title: '库存周期 · ' + s.name,
          sub: s.id === inv.stage_id ? '当前阶段' : '非当前阶段',
          html: sec('含义', '<div class="dheadline">' + s.mean + '</div>') +
            sec('判定组合', '<div class="dact">需求' + (s.demand === 'up' ? '上行' : '下行') + ' × 库存' + (s.stock === 'up' ? '上行' : '下行') + ' → ' + s.name + '</div>') +
            sec('当前读数', metricsHTML([
              { k: '需求（工业增加值同比）', v: n(inv.value_demand, 1) + '%', n: inv.demand },
              { k: '库存（名义工业增长）', v: n(inv.value_stock, 1) + '%', n: inv.stock }
            ])) +
            noteHTML(esc(inv.rule || ''))
        });
      });
    });
  }

  function renderCycles() {
    const box = $('#cycles');
    const inv = MV().inventory || {};
    const rows = (CFG.cycles || []).map(function (c, i) {
      const pos = c.pos == null ? (inv.available ? (inv.stage_id - 0.5) / 4 : 0.5) : c.pos;
      return '<div class="cycrow"><div class="cyc-n">' + c.n + '<span>' + c.span + '</span></div>' +
        '<div class="cyc-track"><i style="left:' + Math.round(pos * 100) + '%"></i>' +
        ['谷', '升', '顶', '降'].map(function (t, j) { return '<b style="left:' + (j * 28 + 3) + '%">' + t + '</b>'; }).join('') + '</div>' +
        '<div class="cyc-now">' + esc(c.now) + '<span>' + esc(c.note) + '</span></div></div>';
    }).join('');
    box.innerHTML = rows + '<div class="cyc-note">康波 / 库兹涅茨 / 朱格拉为结构性背景，仅作参考，<b>不参与任何结论判定</b>；基钦周期见 2.2。人工复核：' +
      esc(CFG.cyclesUpdated || '—') + '</div>';
  }

  /* ============================================================
     模块 3 政策互动
     ============================================================ */
  function renderPolicy() {
    const p = MV().policy || {};
    const host = $('#pol-chart');
    const read = $('#pol-read');
    if (!host && !read) return;
    if (!p.available) {
      if (host) host.innerHTML = '<div class="chart-empty">政策强度数据待接入</div>';
      if (read) read.innerHTML = '<div class="pend">' + esc(p.note || '') + '</div>';
      return;
    }
    const line = { name: '政策强度', points: (p.series || []).map(function (x) { return [x.m, x.v]; }), color: cssVar('--accent') };
    MC.draw(host, { lines: [line], nd: 2, zero: true, height: Math.max(host.clientHeight || 196, 170) });
    const stopped = p.status === 'stopped';
    const partsHTML = (p.parts || []).map(function (x) {
      return '<li>' + x.k + '：z = ' + x.z + '（权重 ' + x.w + '，' +
        (x.kind === 'proxy' ? '代理数据' : '直接数据') + '）　<span class="dsrc">' + esc(x.detail || '') + '</span></li>';
    }).join('') +
      (stopped ? '<li class="miss">专项债进度：权重 0.2，<b>未知</b>（接口不可得，不重新归一）</li>' : '');
    // 证据不足时主页面不下定量标签，但仍保留走势与成分，供查看与复核
    read.innerHTML = stopped
      ? '<div class="polbig stopped"><b>证据不足</b><span>本期不作定量判定</span>' +
        '<em>' + esc(p.degraded_reason || '') + '</em></div>' +
        '<ul class="rule">' + partsHTML + '</ul>' +
        '<div class="kfoot">指数 ' + n(p.index, 2) + '、近 5 年分位 ' + pct(p.percentile) +
        ' 在口径上仍可计算，但代理与缺失权重合计 ' + pct(p.non_direct_share) +
        '，因此仅作背景参考，不参与主结论投票，也不据此给出「观望」「宽松」这类确定标签。</div>' +
        '<button class="btn ghost mt8" id="pol-more" type="button">看公式与口径</button>'
      : '<div class="polbig"><b>' + pct(p.percentile) + '</b><span>近 5 年分位</span>' +
        '<em>指数 ' + n(p.index, 2) + (p.asof ? '　·　数据截至 ' + esc(p.asof) : '') +
        '　·　直接数据覆盖 ' + pct(p.direct_coverage) + '</em></div>' +
        '<ul class="rule">' + partsHTML + '</ul>' +
        '<div class="kfoot">' + esc(p.missing_note || '') + '</div>' +
        '<button class="btn ghost mt8" id="pol-more" type="button">看公式与口径</button>';
    const b = $('#pol-more');
    if (b) b.addEventListener('click', function () {
      openDrawer({
        title: '政策强度指数',
        sub: (stopped ? '证据不足' : '分位 ' + pct(p.percentile)) + '　指数 ' + n(p.index, 2),
        html: sec('公式', '<div class="dact">' + esc(p.formula) + '</div>') +
          sec('成分与来源', metricsHTML((p.parts || []).map(function (x) {
            return { k: x.k + '（w=' + x.w + '，' + (x.kind === 'proxy' ? '代理' : '直接') + '）', v: 'z ' + x.z, n: x.detail };
          }))) +
          sec('权重与覆盖率', metricsHTML([
            { k: '直接数据覆盖', v: pct(p.direct_coverage), n: '直接可用权重占总权重' },
            { k: '代理权重', v: pct(p.proxy_share), n: '以代理口径代替' },
            { k: '缺失权重', v: pct(1 - (p.coverage || 0)), n: '专项债进度接口不可得' },
            { k: '非直接合计', v: pct(p.non_direct_share), n: '超过 50% 即不作定量判定' }
          ])) +
          sec('缺口与处理', '<p class="dtext">' + esc(p.degraded_reason || p.missing_note || '') + '</p>' +
            noteHTML(esc(p.note))) +
          sec('走势', '<div class="chart-body" id="d-chart"></div>'),
        chart: { lines: [line], nd: 2, zero: true, height: 190 }
      });
    });
  }

  function dynVal(kind) {
    const dims = DATA.dims || {};
    const find = function (list, kw) {
      return (list || []).filter(function (x) { return x && String(x.name || '').indexOf(kw) > -1; })[0];
    };
    /* 政策工具箱人工口径：fetch_data.py 把 manual.json 并入 data.manual.items */
    const man = (DATA.manual || {}).items || {};
    if (man[kind] && man[kind].v) return man[kind].v;
    if (kind === 'lpr') {
      const m = find((dims.policy || {}).official, 'LPR');
      return m && !isNil(m.lpr1y) ? Number(m.lpr1y).toFixed(2) + '% / ' + Number(m.lpr5y).toFixed(2) + '%' : null;
    }
    if (kind === 'shibor7') {
      const m = find((dims.liquidity || {}).highfreq, '7天');
      return m && !isNil(m.value) ? Number(m.value).toFixed(2) + '%' : null;
    }
    return null;
  }

  function renderToolbox() {
    const box = $('#toolbox');
    if (!box) return;
    const tb = CFG.toolbox || [];
    const man = (DATA.manual || {}).items || {};
    const tn = $('#tool-note');
    if (tn) tn.textContent = '复核 ' + ((DATA.manual || {}).updated || CFG.toolboxUpdated || '—') +
      ' · 存准率自动抓取，其余按官方公告更新';
    box.innerHTML = tb.map(function (p) {
      return '<div class="tool ' + (p.tone || 'mid') + '"><div class="tool-h">' + p.pillar + '</div>' +
        p.items.map(function (it) {
          const m = it.dyn ? man[it.dyn] : null;
          const v = it.dyn ? (dynVal(it.dyn) || it.v) : it.v;
          const todo = v.indexOf('待人工更新') > -1;
          const note = (m && m.note) ? m.note : it.note;
          const tip = m ? String((m.src || '') + (m.asof ? ' · ' + m.asof : '')).replace(/"/g, '') : '';
          return '<div class="tool-row"><span class="tk">' + it.k + '</span>' +
            '<b class="' + (todo ? 'todo' : '') + '"' + (tip ? ' title="' + tip + '"' : '') + '>' + v + '</b>' +
            '<span class="tn">' + note + '</span></div>';
        }).join('') + '</div>';
    }).join('');
  }

  function renderCalendar() {
    const box = $('#calendar');
    if (!box) return;
    const now = new Date();
    const list = (CFG.calendar || []).map(function (c) {
      const d = new Date(c.d + 'T00:00:00');
      return { c: c, d: d, days: Math.round((d - now) / 86400000), past: d < now };
    }).sort(function (a, b) { return a.d - b.d; });
    const next = list.filter(function (x) { return !x.past; })[0];
    const cn = $('#cal-note');
    if (cn) cn.textContent = '排期为惯例区间，以官方公告为准 · 复核 ' + (CFG.calendarUpdated || '—');
    box.innerHTML = (next ? '<div class="calnext"><em>最近事件</em><b>' + next.c.t + '</b><span>' + next.c.d + '（' + next.days + ' 天后）· ' + next.c.note + '</span></div>' : '') +
      '<div class="calgrid">' + list.map(function (x) {
        return '<div class="calrow' + (x.past ? ' past' : '') + '"><span class="cd">' + x.c.d.slice(5) + '</span>' +
          '<span class="ct">' + x.c.t + '</span><span class="cy">' + x.c.type + '</span></div>';
      }).join('') + '</div>';
  }

  function renderChain() {
    const mv = MV(), p = mv.policy || {};
    const box = $('#chain');
    if (!box) return;
    const last = function (k) { const a = pts(k); return a && a.length ? a[a.length - 1][1] : null; };
    const pmi = last('pmi'), iac = last('credit_cum_yoy');
    const status = [
      p.available ? '强度 ' + pct(p.percentile) + ' 分位' : '待接入',
      iac == null ? '待接入' : '贷款累计同比 ' + n(iac, 1) + '%',
      pmi == null ? '待接入' : 'PMI ' + n(pmi, 1) + '（' + (pmi >= 50 ? '扩张' : '收缩') + '）',
      (mv.erp || {}).available ? 'ERP ' + pct(mv.erp.pctile) + ' 分位' : '待接入'
    ];
    box.innerHTML = '<div class="chaingrid">' + (CFG.chain || []).map(function (c, i) {
      return '<div class="chainnode"><div class="ch-k">' + c.k + '</div><div class="ch-n">' + c.n + '</div>' +
        '<div class="ch-s">' + status[i] + '</div><div class="ch-d">时滞 ' + c.delay + '</div>' +
        '<p>' + c.read + '</p></div>' + (i < 3 ? '<i class="chainarrow">→</i>' : '');
    }).join('') + '</div><div class="cyc-note">四环节当前状态来自同一套数据；时滞为经验区间（3–6 个月），不是精确预测。</div>';
  }

  /* ============================================================
     模块 4 资产配置
     ============================================================ */
  function renderFactors() {
    const box = $('#factors');
    const fac = MV().factors || [];
    if (!fac.length) { box.innerHTML = '<div class="pend">因子数据待接入</div>'; return; }
    box.innerHTML = fac.map(function (f) {
      if (!f.available) return '<div class="facbox mid"><div class="t">' + f.name + '</div><div class="n">—</div><div class="p">' + f.note + '</div></div>';
      const tone = f.direction === 'up' ? 'up' : f.direction === 'down' ? 'down' : 'flat';
      const w = Math.max(4, Math.round(f.strength * 50));
      return '<button class="facbox ' + tone + '" type="button" data-id="' + f.id + '">' +
        '<div class="t">' + f.name + '<span>' + z2(f.score) + '</span></div>' +
        '<div class="fbar"><i class="' + (f.score > 0 ? 'pos' : 'neg') + '" style="width:' + w + '%"></i></div>' +
        '<div class="p">' + f.read + '</div></button>';
    }).join('');
    $$('.facbox', box).forEach(function (b) {
      if (!b.dataset.id) return;
      b.addEventListener('click', function () {
        const f = fac.filter(function (x) { return x.id === b.dataset.id; })[0];
        openDrawer({
          title: '因子 · ' + f.name,
          sub: '得分 ' + z2(f.score) + '（z 分数，截断 ±2）',
          html: sec('当前读数', '<div class="dheadline">' + f.read + '</div>' +
            '<p class="dtext">强度 ' + pct(f.strength) + '，方向' + (f.direction === 'up' ? '为正' : f.direction === 'down' ? '为负' : '中性') + '。</p>') +
            sec('构造方式', '<div class="dact">' + esc((CFG.factorNote || {})[f.id] || f.construct) + '</div>') +
            sec('口径', stepsHTML([f.construct, '得分＝该合成序列的 60 个月 z 分数，截断到 ±2', '强度＝|得分| / 2', '来源：' + f.src]))
        });
      });
    });
  }

  function renderBudget() {
    const box = $('#budget');
    const b = MV().budget || {};
    if (!b.available) { box.innerHTML = '<div class="pend">' + esc(b.note || '资产目标权重待接入') + '</div>'; return; }
    const rows = b.rows || [];
    const tone = function (r) { return r.trend_broken === false ? 'pos' : r.trend_broken === true ? 'neg' : 'mid'; };
    box.innerHTML =
      '<div class="table-wrap"><table class="tbl budtbl"><thead><tr>' +
        '<th style="width:12%">资产</th><th style="width:9%">基准</th><th style="width:9%">目标</th>' +
        '<th style="width:14%">趋势</th><th style="width:9%">执行</th><th style="width:11%">实际暴露</th><th>偏离原因</th>' +
      '</tr></thead><tbody>' +
      rows.map(function (r) {
        return '<tr><td><b>' + r.asset + '</b></td>' +
          '<td>' + r.base + '%</td>' +
          '<td>' + r.target.toFixed(1) + '%</td>' +
          '<td class="' + tone(r) + '">' + esc(r.trend_state) + '</td>' +
          '<td>' + r.exec_w.toFixed(1) + '%</td>' +
          '<td>' + r.exposure.toFixed(1) + '%</td>' +
          '<td class="bs">' + esc(r.reason) + '</td></tr>';
      }).join('') +
      '</tbody></table></div>' +
      '<div class="budtotal"><span>宏观总仓位 <b>' + b.total_pct + '%</b></span>' +
        '<span>风险资产执行 <b>' + b.risk_exec_pct + '%</b></span>' +
        '<span>现金及未执行 <b>' + b.cash_pct + '%</b></span></div>' +
      '<div class="kfoot">实际总暴露 = 宏观总仓位 × 执行权重。破位资产的执行权重不超过基准，强破位只执行目标的三到五成，' +
      '减仓部分留作现金、不强行归一化。' +
      '<button class="linkbtn" id="bud-more" type="button">看暴露矩阵与四层裁决</button></div>';
    const btn = $('#bud-more');
    if (btn) btn.addEventListener('click', function () {
      const facs = MV().factors || [];
      const head = '<tr><th>资产</th>' + facs.map(function (f) { return '<th>' + f.name + '</th>'; }).join('') +
        '<th>得分</th><th>目标</th></tr>';
      const body = rows.map(function (r) {
        const ex = (CFG.exposure || {})[r.asset] || {};
        return '<tr><td>' + r.asset + '</td>' +
          facs.map(function (f) { return '<td>' + (ex[f.id] == null ? '—' : ex[f.id]) + '</td>'; }).join('') +
          '<td>' + r.score.toFixed(2) + '</td><td>' + r.target.toFixed(1) + '%</td></tr>';
      }).join('');
      const detail = rows.map(function (r) {
        return '<tr><td>' + r.asset + '</td><td>' + r.target.toFixed(1) + '%</td>' +
          '<td>' + esc(r.trend_state) + '</td><td>' + r.exec_w.toFixed(1) + '%</td>' +
          '<td>' + r.exposure.toFixed(1) + '%</td><td>' + esc(r.exec_rule || '') + '</td></tr>';
      }).join('');
      openDrawer({
        title: '资产配置 · 四层裁决',
        sub: '数据健康度 → 宏观总仓位 → 资产目标权重 → 趋势执行权重',
        html: sec('结果', '<div class="dheadline">总仓位 ' + b.total_pct + '%（' + esc(b.total_label || '') +
            '），风险资产执行 ' + b.risk_exec_pct + '%，现金及未执行 ' + b.cash_pct + '%</div>') +
          sec('暴露矩阵', '<div class="table-wrap"><table class="tbl"><thead>' + head + '</thead><tbody>' + body +
            '</tbody></table></div>') +
          sec('四层裁决顺序', stepsHTML([
            '第一层 数据健康度：决定结论能否发布，当前为 ' + esc((MV().release || {}).label || '—'),
            '第二层 宏观总仓位：基钦方向 × 季节方向 → ' + esc(b.total_label || '—'),
            '第三层 资产目标权重：基准 × 2^得分 后归一化到 100%，只代表目标不等于成交',
            '第四层 趋势执行权重：破位不超配、强破位分步执行、减仓留现金不强制归一'
          ])) +
          sec('逐资产执行', '<div class="table-wrap"><table class="tbl"><thead><tr>' +
            '<th>资产</th><th>目标</th><th>趋势</th><th>执行</th><th>实际暴露</th><th>执行规则</th></tr></thead><tbody>' +
            detail + '</tbody></table></div>') +
          sec('基准与底数', '<div class="dact">A股 ' + (CFG.assetBase || {})['A股'] + '%　利率债 ' +
            (CFG.assetBase || {})['利率债'] + '%　商品 ' + (CFG.assetBase || {})['商品'] + '%　黄金 ' +
            (CFG.assetBase || {})['黄金'] + '%　底数 2（得分每 +1，权重翻倍）</div>') +
          noteHTML((b.rule || '') + '　' + (b.formula || ''))
      });
    });
  }

  function renderStyle() {
    const s = MV().style || {};
    const box = $('#style');
    if (!s.available) { box.innerHTML = '<div class="pend">' + esc(s.note || '风格信号待接入') + '</div>'; return; }
    const tone = (s.score || 0) > 0.2 ? 'up' : (s.score || 0) < -0.2 ? 'down' : 'flat';
    box.innerHTML =
      '<div class="stylehead"><b class="' + tone + '">' + s.label + '</b><em>总分 ' + n(s.score, 2) + '</em>' +
      '<span>' + s.n_available + '/' + s.n_total + ' 个信号可用</span></div>' +
      '<div class="sigrow">' + (s.signals || []).map(function (x) {
        const meta = (window.MACRO_STYLE_META || {})[x.id] || {};
        const cls = !x.available ? 'na' : x.v > 0 ? 'up' : 'down';
        return '<button class="sig ' + cls + '" type="button" data-id="' + x.id + '" title="' + esc(x.detail) + '">' +
          '<i></i>' + (meta.n || x.id) + '</button>';
      }).join('') + '</div>' +
      '<div class="kfoot">' + esc(s.note) + '　<span class="dsrc">点信号看口径</span></div>';
    $$('.sig', box).forEach(function (b) {
      b.addEventListener('click', function () {
        const x = (s.signals || []).filter(function (y) { return y.id === b.dataset.id; })[0];
        const meta = (window.MACRO_STYLE_META || {})[x.id] || {};
        openDrawer({
          title: '风格信号 · ' + (meta.n || x.id),
          sub: (meta.g || '') + '　' + (x.available ? (x.v > 0 ? '指向成长' : '指向价值') : '未接入'),
          html: sec('当前', '<div class="dheadline">' + esc(x.detail) + '</div>') +
            sec('规则', '<div class="dact">' + (meta.rule || '') + '</div>') +
            sec('说明', '<p class="dtext">' + esc(s.rule || '') + '。缺失信号不插补，直接不计入分母。</p>')
        });
      });
    });
  }

  function renderErp() {
    const e = MV().erp || {};
    const box = $('#erp');
    if (!e.available) { box.innerHTML = '<div class="pend">ERP 数据待接入</div>'; return; }
    box.innerHTML = '<div class="erpbig"><b>' + n(e.value, 2) + '%</b><span>近 5 年 ' + pct(e.pctile) + ' 分位</span></div>' +
      '<div class="chart-body" id="erp-chart"></div>' +
      '<div class="kfoot">盈利收益率 − 10 年国债收益率；分位越高，股票相对债券越便宜。</div>';
    const host = $('#erp-chart');
    const line = { name: 'ERP', points: (e.series || []).map(function (x) { return [x.m, x.v]; }), color: cssVar('--accent-2') };
    if (line.points.length) MC.draw(host, { lines: [line], unit: '%', nd: 1, height: 130 });
  }

  function renderTrend() {
    const t = MV().trend || {};
    const box = $('#trend');
    if (!t.available) { box.innerHTML = '<div class="pend">趋势数据待接入</div>'; return; }
    box.innerHTML = (t.rows || []).map(function (r) {
      if (!r.available) return '<div class="trow"><span class="ta">' + r.asset + '</span><span class="tpend">' + (r.note || '月线不足') + '</span></div>';
      const dot = function (k, label) {
        return '<span class="tdot ' + (r.signals[k] === 'up' ? 'ok' : 'bad') + '" title="' + label + '">' + label + '</span>';
      };
      return '<div class="trow"><span class="ta">' + r.asset + '</span>' +
        '<span class="tdots">' + dot('ma', '均线') + dot('macd', 'MACD') + dot('boll', '布林') + '</span>' +
        '<span class="tstate ' + (r.broken ? 'bad' : 'ok') + '">' + (r.broken ? '趋势破位' : '趋势完好') + '</span></div>';
    }).join('') + '<div class="kfoot">' + esc(t.note) + '</div>' +
      '<button class="btn ghost mt8" id="tr-more" type="button">看判定细节</button>';
    const b = $('#tr-more');
    if (b) b.addEventListener('click', function () {
      openDrawer({
        title: '趋势保护',
        sub: '月频三指标，任一破位即警示',
        html: sec('规则', '<div class="dact">' + esc(t.rule) + '</div>') +
          sec('明细', '<div class="table-wrap"><table class="tbl"><thead><tr><th>资产</th><th>收盘</th><th>MA10 / MA30</th><th>MACD</th><th>布林下轨</th><th>结论</th></tr></thead><tbody>' +
            (t.rows || []).map(function (r) {
              if (!r.available) return '<tr><td>' + r.asset + '</td><td colspan="5">' + (r.note || '') + '</td></tr>';
              return '<tr><td>' + r.asset + '</td><td>' + r.close + '</td><td>' + r.ma10 + ' / ' + r.ma30 + '</td>' +
                '<td>' + r.dif + ' / ' + r.dea + '</td><td>' + r.boll_lower + '</td><td>' + (r.broken ? '破位：' + r.broken_parts.join('、') : '完好') + '</td></tr>';
            }).join('') + '</tbody></table></div>') +
          noteHTML(esc(t.note))
      });
    });
  }

  /* ============================================================
     模块 5 行业择时
     ============================================================ */
  function renderEvents() {
    const ind = MV().industry || {};
    const box = $('#evtable');
    if (!box) return;
    if (!ind.available) {
      box.innerHTML = '<tbody><tr><td>行业数据待接入</td></tr></tbody>';
      $('#ev-count').textContent = '';
      return;
    }
    const items = (ind.items || []).filter(function (i) {
      if (!EV_ALL && !(i.events || []).length) return false;
      if (!EV_Q) return true;
      const hay = (i.name + ' ' + (i.events || []).map(function (e) { return e.name; }).join(' ')).toLowerCase();
      return hay.indexOf(EV_Q.toLowerCase()) > -1;
    });
    $('#ev-count').textContent = '显示 ' + items.length + ' / ' + (ind.items || []).length + ' 个行业' +
      (EV_ALL ? '' : '（仅本月触发）') + '　灰底事件＝IR 未达 0.7 或次数 < 8';
    // 双引擎裁决类别，直接标在事件库里，避免只在别处看结论
    const vb = MV().industry_verdict || {};
    const cat = {};
    (vb.executable || []).forEach(function (x) { cat[x.name] = ['可执行', 'pos']; });
    (vb.watch || []).forEach(function (x) { cat[x.name] = ['观察', 'mid']; });
    (vb.trade_only || []).forEach(function (x) { cat[x.name] = ['仅事件', 'alt']; });
    (vb.crowded || []).forEach(function (x) { cat[x.name] = ['拥挤降级', 'warn']; });
    box.innerHTML =
      '<thead><tr><th style="width:11%">行业</th><th style="width:30%">触发事件</th><th style="width:7%">IR</th>' +
      '<th style="width:7%">次数</th><th style="width:10%">结论</th><th style="width:16%">拥挤度</th><th>生命周期</th></tr></thead><tbody>' +
      (items.length ? items.map(function (i) {
        const ev = (i.events || []);
        const evTxt = ev.length ? ev.map(function (e) {
          return '<span class="evtag' + (e.effective ? ' ok' : '') + '">' + e.name + '</span>';
        }).join('') : '<span class="dsrc">本月无触发</span>';
        const best = ev.length ? ev.slice().sort(function (a, b) { return (b.ir || -9) - (a.ir || -9); })[0] : null;
        const heat = i.heat_pct;
        const hcls = heat > 0.9 ? 'high' : heat < 0.35 ? 'low' : '';
        const cc = cat[i.name];
        return '<tr data-name="' + esc(i.name) + '"><td>' + i.name + '</td><td>' + evTxt + '</td>' +
          '<td class="' + (best && best.ir >= 0.7 ? 'up' : '') + '">' + (best && best.ir != null ? best.ir : '—') + '</td>' +
          '<td>' + (best ? best.n : '—') + '</td>' +
          '<td>' + (cc ? '<span class="vtag ' + cc[1] + '">' + cc[0] + '</span>' : '<span class="dsrc">—</span>') + '</td>' +
          '<td><div class="hbar"><i class="' + hcls + '" style="width:' + Math.max(3, Math.round((heat || 0) * 100)) + '%"></i></div>' +
          '<span class="hval">' + pct(heat) + '</span></td>' +
          '<td><span class="ltag ' + labCls(i.label) + '">' + i.label + '</span></td></tr>';
      }).join('') : '<tr><td colspan="7" class="chart-empty">没有匹配的行业</td></tr>') + '</tbody>';

    $$('tr[data-name]', box).forEach(function (tr) {
      tr.addEventListener('click', function () {
        const i = (ind.items || []).filter(function (x) { return x.name === tr.dataset.name; })[0];
        industryDrawer(i);
      });
    });
  }

  function labCls(l) {
    return { '高拥挤筑顶': 'hot', '困境反转': 'rev', '超跌反弹': 'reb', '趋势跟踪': 'trd', '弱势整理': 'weak' }[l] || 'weak';
  }

  function industryDrawer(i) {
    if (!i) return;
    const ev = (i.events || []).map(function (e) {
      return '<tr><td>' + e.name + '</td><td>' + (e.group || '') + '</td><td>' + (e.ir == null ? '—' : e.ir) + '</td>' +
        '<td>' + e.n + '</td><td>' + pct(e.win) + '</td><td>' + (e.avg == null ? '—' : e.avg + '%') + '</td>' +
        '<td>' + (e.effective ? '有效' : '未达阈值') + '</td></tr>';
    }).join('');
    openDrawer({
      title: i.name + ' · ' + i.label,
      sub: '申万一级 ' + i.code + '　收盘 ' + i.close,
      html: sec('结论', '<div class="dheadline">' + esc(i.label_why) + '</div>') +
        sec('读数', metricsHTML([
          { k: '20 日动量', v: signed(i.mom20, 1, '%'), n: '短期' },
          { k: '60 日动量', v: signed(i.mom60, 1, '%'), n: '中期' },
          { k: '成交热度', v: pct(i.heat_pct), n: 'MA20 近 3 年分位' },
          { k: '价格分位', v: pct(i.price_pctile), n: '近 3 年（估值代理）' },
          { k: 'PE(TTM)', v: n(i.pe, 1), n: '行业整体' },
          { k: 'PB', v: n(i.pb, 2), n: '行业整体' }
        ])) +
        (ev ? sec('本月触发事件', '<div class="table-wrap"><table class="tbl"><thead><tr><th>事件</th><th>类型</th><th>IR</th><th>次数</th><th>胜率</th><th>20 日均值</th><th>判定</th></tr></thead><tbody>' + ev + '</tbody></table></div>') : sec('本月触发事件', '<p class="dtext">无。该行业本周期的信号来自阶段映射，不来自事件库。</p>')) +
        sec('口径', stepsHTML([
          'IR = 事件后 20 日收益均值 / 标准差 × √(252/20)（年化口径），有效标准 IR ≥ 0.7 且次数 ≥ 8',
          '拥挤度 = 成交额 MA20 的近 3 年分位，> 90% 判高拥挤',
          '价格分位作估值分位代理（行业估值历史序列接口不可得）',
          '数据：申万指数（index_hist_sw）'
        ]))
    });
  }

  /* 5.0 本期裁决：把双引擎的最终结论放到模块最前面，避免读者从 5.1 的事件表里自己推 */
  function renderIndustryVerdict() {
    const box = $('#indverdict');
    if (!box) return;
    const vb = MV().industry_verdict || {};
    if (!vb.available) {
      box.innerHTML = '<div class="pend">行业裁决待接入</div>';
      return;
    }
    const tone = vb.verdict === 'executable' ? 'pos' : vb.verdict === 'none' ? 'neg' : 'mid';
    const cnt = vb.counts || {};
    const tag = function (label, v, cls) {
      return '<div class="vnum ' + cls + '"><b>' + (v || 0) + '</b><span>' + label + '</span></div>';
    };
    box.innerHTML =
      '<div class="dheadline ' + tone + '">' + esc(vb.label || '本期无行业结论') + '</div>' +
      '<div class="vnums">' +
        tag('可执行（双确认）', cnt.executable, 'pos') +
        tag('宏观观察池', cnt.watch, 'mid') +
        tag('仅事件（交易性）', cnt.trade_only, 'alt') +
        tag('高拥挤降级', cnt.crowded, 'warn') +
      '</div>' +
      (vb.conflict ? '<p class="vconflict"><b>冲突提示</b>' + esc(vb.conflict_note || '') +
        '。两套引擎方向不一致时不取其一，整体降级为观察。</p>' : '') +
      sec('推导链', stepsHTML(vb.chain || [])) +
      '<p class="dtext">' + esc(vb.rule || '') + '</p>';
  }

  function renderStageMap() {
    const box = $('#stagemap');
    if (!box) return;
    if (!industryItems().length) { box.innerHTML = '<div class="pend">行业数据待接入</div>'; return; }
    const sp = industrySplit();
    box.innerHTML = '<div class="stages">' + (CFG.stages || []).map(function (s) {
      const on = s.id === sp.sid;
      const names = [];
      (s.groups || []).forEach(function (g) { ((CFG.indGroups || {})[g] || []).forEach(function (x) { if (names.indexOf(x) < 0) names.push(x); }); });
      return '<div class="stagecell' + (on ? ' on' : '') + '"><div class="sc-h">阶段 ' + s.id + ' · ' + s.name + (on ? '<span class="now">当前</span>' : '') + '</div>' +
        '<div class="sc-note">' + s.note + '</div>' +
        '<div class="sc-chips">' + names.map(function (x) {
          const hit = industryItems().filter(function (i) { return i.name === x; })[0];
          return '<span class="scchip' + (hit && hit.triggered ? ' hit' : '') + '">' + x + '</span>';
        }).join('') + '</div></div>';
    }).join('') + '</div>' +
      '<div class="kfoot">映射：卦限 ' + (MV().octant || {}).id + ' → 阶段 ' + sp.sid + '；库存阶段做边界修正。' +
      '<span class="sclegend"><i></i>带点＝本月有有效事件</span></div>';
  }

  function renderLifecycle() {
    const box = $('#lifecycle');
    if (!box) return;
    const items = industryItems();
    if (!items.length) { box.innerHTML = '<div class="pend">行业数据待接入</div>'; return; }
    const order = ['趋势跟踪', '困境反转', '超跌反弹', '高拥挤筑顶', '弱势整理'];
    const map = {};
    items.forEach(function (i) { (map[i.label] = map[i.label] || []).push(i); });
    box.innerHTML = '<div class="life">' + order.filter(function (k) { return map[k]; }).map(function (k) {
      return '<div class="lifecol ' + labCls(k) + '"><div class="lc-h">' + k + '<em>' + map[k].length + '</em></div>' +
        '<div class="lc-body">' + map[k].map(function (i) {
          return '<button class="lcchip" type="button" data-name="' + esc(i.name) + '">' + i.name + (i.triggered ? '<i class="dot"></i>' : '') + '</button>';
        }).join('') + '</div></div>';
    }).join('') + '</div>' +
      '<div class="kfoot">判定顺序：高拥挤筑顶（热度 > 90%）→ 超跌反弹（20 日 < −8%）→ 困境反转（价格分位 < 20% 且动量转正）→ 趋势跟踪（60 日 > 0）→ 弱势整理。点行业看明细。</div>';
    $$('.lcchip', box).forEach(function (b) {
      b.addEventListener('click', function () {
        industryDrawer(items.filter(function (i) { return i.name === b.dataset.name; })[0]);
      });
    });
  }

  function renderCrowd() {
    const box = $('#crowd');
    if (!box) return;
    const C = (DATA.factors || {}).crowd || {};
    const item = function (k, v, sub) {
      const p = isNil(v) ? 0 : Math.max(2, Math.round(v * 100));
      const cls = p > 65 ? 'high' : p < 35 ? 'low' : '';
      return '<div class="gitem"><em>' + k + '</em><b>' + (isNil(v) ? '—' : p + '%') + '</b>' +
        '<div class="gbar"><i class="' + cls + '" style="width:' + p + '%"></i></div><span>' + sub + '</span></div>';
    };
    box.innerHTML = '<div class="gauge">' +
      item('成交额分位（三年）', C.turnover_pctile_3y, 'MA20 成交额分位') +
      item('波动率分位（一年）', C.vol_pctile_1y, '沪深 300 60 日年化') +
      item('成交集中度分位', C.conc_pctile_3y, '沪深 300 占两市成交 ' + (isNil(C.conc_pct) ? '—' : C.conc_pct + '%')) +
      '</div><div class="crowd-read"><b>合成拥挤度 ' + (isNil(C.score) ? '—' : C.score) + '（' + (C.tier || '—') + '）</b>　' + (C.read || '') + '</div>';
  }

  function renderConflicts() {
    const box = $('#conflicts');
    if (!box) return;
    const items = industryItems();
    if (!items.length) { box.innerHTML = '<div class="pend">行业数据待接入</div>'; return; }
    const sp = industrySplit();
    if (!sp.evtOnly.length && !sp.stageOnly.length) { box.innerHTML = '<div class="dtext">本月两套引擎没有分歧行业。</div>'; return; }
    box.innerHTML = '<div class="confgrid">' +
      '<div class="confcol"><div class="cc-h">仅事件库命中<em>' + sp.evtOnly.length + '</em></div>' +
      (sp.evtOnly.length ? sp.evtOnly.map(function (i) {
        return '<div class="confrow"><b>' + i.name + '</b><span>' + (i.events[0] ? i.events[0].name + '（IR ' + i.events[0].ir + '）' : '') + '</span>' +
          '<em>不在当前阶段推荐组</em></div>';
      }).join('') : '<div class="dsrc">无</div>') + '</div>' +
      '<div class="confcol"><div class="cc-h">仅阶段映射命中<em>' + sp.stageOnly.length + '</em></div>' +
      (sp.stageOnly.length ? sp.stageOnly.map(function (i) {
        return '<div class="confrow"><b>' + i.name + '</b><span>' + esc(groupOf(i.name)) + ' · 属「' + stageDef(sp.sid).name + '」推荐组</span>' +
          '<em>无有效事件触发</em></div>';
      }).join('') : '<div class="dsrc">无</div>') + '</div></div>' +
      '<div class="kfoot">分歧处理：按「博弈性行情」思路——基本面弱、叙事强时只做交易性机会，不当作趋势仓位。</div>';
  }

  /* ---------------- 页脚 ---------------- */
  function renderFoot() {
    const fsrc = $('#foot-src'), fnote = $('#foot-note'), fpend = $('#foot-pending');
    if (!fsrc && !fnote && !fpend) return;
    const srcs = [];
    Object.keys(DATA.dims || {}).forEach(function (k) {
      ['official', 'highfreq'].forEach(function (s) {
        (((DATA.dims || {})[k] || {})[s] || []).forEach(function (x) { if (x && x.src) srcs.push(x.src); });
      });
    });
    const extra = ['申万指数', '东方财富', '上交所', '美国财政部'];
    if (fsrc) fsrc.textContent = uniq(srcs.concat(extra)).join('　·　');

    if (fnote) fnote.innerHTML =
      '序列窗口：日频 250 个交易日、月频 48–84 个月；涨跌颜色遵循 A 股习惯（红涨绿跌），因子与强度的正负不代表涨跌。' +
      '三轴：增长=工业增加值同比 3MA 或 PMI 连续 2 月 > 50；通胀=0.4CPI+0.6PPI 的 3MA；流动性=M1−M2 或 M1−PPI。' +
      '库存：需求=工业增加值方向，库存=名义工业增长方向（产成品存货接口不可得，以量价合成代理）。' +
      'IR 为自算年化口径；行业估值分位以价格分位代理。';

    if (!fpend) return;
    const pend = [];
    ((MV().industry || {}).missed || []).forEach(function (x) { pend.push('行业未取到：' + x); });
    if ((MV().policy || {}).missing) {
      const _m = MV().policy.missing;
      const _k = (typeof _m === 'object' && _m) ? Object.keys(_m).filter(function (x) { return !/^\d+$/.test(x); }) : [];
      pend.push('政策指数：' + (_k.length ? _k.slice(0, 4).join('、') : '部分分项未取到'));
    }
    ((MV().style || {}).signals || []).forEach(function (s) {
      if (!s.available) pend.push('风格信号未接入：' + s.id + '（' + s.detail + '）');
    });
    (DATA.errors || []).forEach(function (e) {
      pend.push('<span class="warn">' + Object.keys(e).map(function (k) { return k + '：' + String(e[k]).slice(0, 46); }).join('') + '</span>');
    });
    fpend.innerHTML = pend.length ? pend.slice(0, 6).map(function (x) { return '· ' + x; }).join('<br>') : '无';
  }

  /* ---------------- 左侧导航：滚动联动高亮 ---------------- */
  function initRail() {
    const rail = $('#rail');
    if (!rail) return;
    const links = $$('.rnav', rail);
    if (!links.length) return;
    const targets = links.map(function (a) {
      return document.getElementById(String(a.getAttribute('href') || '').slice(1));
    });
    let lock = 0;   // 点击后平滑滚动期间，不让滚动联动把高亮抢回去
    const setOn = function (i) { links.forEach(function (a, j) { a.classList.toggle('on', j === i); }); };
    links.forEach(function (a, i) {
      a.addEventListener('click', function () { setOn(i); lock = Date.now() + 800; });
    });
    const pick = function () {
      if (Date.now() < lock) return;
      if (window.scrollY <= 4) { setOn(0); return; }   // 停在顶部一律算「概览」
      const line = window.innerHeight * 0.34;
      let idx = 0;
      targets.forEach(function (t, i) {
        if (t && t.getBoundingClientRect().top <= line) idx = i;
      });
      if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 6) idx = links.length - 1;
      setOn(idx);
    };
    let raf = 0;
    window.addEventListener('scroll', function () {
      if (raf) return;
      raf = requestAnimationFrame(function () { raf = 0; pick(); });
    }, { passive: true });
    window.addEventListener('resize', pick);
    pick();
  }

  /* ---------------- 主题 ---------------- */
  function applyTheme(t) {
    document.documentElement.setAttribute('data-theme', t);
    const btm = $('#btn-theme');
    if (btm) btm.textContent = t === 'dark' ? '日间' : '夜间';
    localStorage.setItem('macro-theme', t);
    if (DATA) renderAll();
  }

  function renderAll() {
    if (!DATA) return;
    // 详情页模式：只渲染本页相关的详情区块，跳过首页整套模块
    const page = document.body.getAttribute('data-page');
    if (page === 'sector') {
      renderTop(); renderFoot();
      renderIndustryVerdict(); renderEvents(); renderStageMap();
      renderLifecycle(); renderCrowd(); renderConflicts();
      return;
    }
    if (page === 'autonomy') {
      renderTop(); renderFoot();
      renderAutoFramework(); renderAutoDetail();
      return;
    }
    if (page === 'indicators') {
      renderTop(); renderFoot();
      renderDims();
      return;
    }
    if (page === 'cycle') {
      renderTop(); renderFoot();
      renderCube(); renderOctRead(); renderKitchin(); renderCycles();
      return;
    }
    if (page === 'policy') {
      renderTop(); renderFoot();
      renderPolicy(); renderToolbox(); renderCalendar(); renderChain();
      return;
    }
    if (page === 'asset') {
      renderTop(); renderFoot();
      renderFactors(); renderBudget(); renderStyle(); renderErp(); renderTrend();
      return;
    }
    renderTop();
    renderTopCards();
    renderDimSummary();
    renderDims();
    renderCycleSummary();
    renderPolicySummary();
    renderAssetSummary();
    renderDoubleHit();
    renderStrategyCards();
    renderAutoFramework();
    renderAutoCards();
    renderFoot();
  }

  /* ---------------- 轮询 ---------------- */
  const POLL_MS = (function () {
    const q = new URLSearchParams(location.search).get('poll');
    if (q !== null) return Math.max(0, Number(q) || 0) * 1000;
    return 60000;
  })();
  let FP = '';
  let pollTimer = null, pollCount = null, pollNext = 0, pollFails = 0, pollBusy = false;

  function fpOf(d) {
    const p = [d.updated_at || '', (d.asof || {}).trade_date || ''];
    const s = d.series || {};
    Object.keys(s).sort().forEach(function (k) {
      const a = (s[k] || {}).points;
      if (a && a.length) p.push(k + ':' + a.length + ':' + a[a.length - 1][0] + '=' + a[a.length - 1][1]);
    });
    p.push(JSON.stringify((d.macro_v2 || {}).octant || {}));
    p.push(JSON.stringify((d.factors || {}).crowd || {}));
    return p.join('|');
  }
  function changedKeys(a, b) {
    const out = [];
    const sa = a.series || {}, sb = b.series || {};
    Object.keys(sb).forEach(function (k) {
      const x = (sa[k] || {}).points, y = (sb[k] || {}).points;
      if (!y || !y.length) return;
      if (!x || !x.length || x.length !== y.length) { out.push(k); return; }
      const p = x[x.length - 1], q = y[y.length - 1];
      if (String(p[0]) !== String(q[0]) || Number(p[1]) !== Number(q[1])) out.push(k);
    });
    return out;
  }
  function setPollUI(state) {
    const box = $('#poll');
    if (!box) return;
    box.dataset.state = state;
    const b = box.querySelector('b'), em = box.querySelector('em');
    const map = { checking: '检查中', error: '重试中', paused: '已暂停', off: '手动刷新', wait: '自动刷新' };
    if (b) b.textContent = map[state] || '自动刷新';
    if (em && state !== 'wait') em.textContent = '';
  }
  function tickCount() {
    const box = $('#poll');
    if (!box || box.dataset.state !== 'wait' || !pollNext) return;
    const em = box.querySelector('em');
    if (em) em.textContent = Math.max(0, Math.round((pollNext - Date.now()) / 1000)) + 's';
  }
  function schedule() {
    clearTimeout(pollTimer); clearInterval(pollCount);
    if (!POLL_MS) { setPollUI('off'); return; }
    if (document.hidden) { setPollUI('paused'); return; }
    const wait = pollFails ? Math.min(POLL_MS * Math.pow(2, Math.min(pollFails, 3)), 300000) : POLL_MS;
    pollNext = Date.now() + wait;
    setPollUI('wait'); tickCount();
    pollCount = setInterval(tickCount, 1000);
    pollTimer = setTimeout(function () { poll(false); }, wait);
  }
  async function poll(manual) {
    if (pollBusy) return;
    pollBusy = true;
    clearInterval(pollCount);
    setPollUI('checking');
    try {
      const d = await fetchData(!!manual);
      const fp = fpOf(d);
      const first = !DATA;
      if (first || fp !== FP) {
        const changed = first ? [] : changedKeys(DATA, d);
        DATA = d; FP = fp;
        renderAll();
        if (!first) notify(changed);
      }
      pollFails = 0; setPollUI('wait');
    } catch (e) {
      pollFails++; setPollUI('error');
      if (pollFails === 1) toast('自动刷新失败，稍后重试：' + String((e && e.message) || e));
    }
    pollBusy = false;
    schedule();
  }
  function notify(keys) {
    document.body.classList.add('data-pulse');
    setTimeout(function () { document.body.classList.remove('data-pulse'); }, 1500);
    if (!keys.length) return;
    toast('数据已更新：' + keys.slice(0, 4).join('、') + (keys.length > 4 ? ' 等 ' + keys.length + ' 项' : '') +
      '　抓取时间 ' + String(DATA.updated_at || '').slice(5, 16));
  }

  /* ---------------- 手动刷新 ---------------- */
  function applyLive(live) {
    const changed = [];
    Object.keys(live.series || {}).forEach(function (k) {
      const tgt = DATA.series && DATA.series[k];
      const p = live.series[k];
      if (!tgt || !p || !p.length) return;
      const old = tgt.points && tgt.points.length ? tgt.points[tgt.points.length - 1][1] : null;
      tgt.points = p;
      tgt.first = p[0][0]; tgt.last = p[p.length - 1][0]; tgt.n = p.length;
      if (old === null || Math.abs(p[p.length - 1][1] - old) > 1e-9) changed.push(k);
    });
    if (live.date) { DATA.asof = DATA.asof || {}; DATA.asof.trade_date = live.date; }
    FP = fpOf(DATA);
    return Array.from(new Set(changed.map(function (k) {
      return (window.MCLive && window.MCLive.labels && window.MCLive.labels[k]) || k;
    })));
  }

  async function manualRefresh() {
    const b = $('#btn-refresh');
    if (b.disabled) return;
    b.disabled = true; b.textContent = '抓取中…';
    let done = false;
    try {
      let j = {};
      try { j = await (await fetch(BASE + 'api/refresh?force=1', { method: 'POST' })).json(); } catch (e) { j = { status: 'error' }; }
      if (j.status && j.status !== 'error') {
        if (j.status === 'started' || j.status === 'running') {
          toast('已启动抓取，约 2–4 分钟完成，完成后页面自动更新（含行业层）');
          b.textContent = '抓取中'; done = true;
        } else {
          await new Promise(function (r) { setTimeout(r, 900); });
          await poll(true);
          b.textContent = '已更新'; done = true;
        }
      }
    } catch (e) { /* 落到在线兜底 */ }
    if (!done) {
      if (!window.MCLive) { toast('当前环境不支持在线取数'); b.textContent = '静态快照'; }
      else {
        b.textContent = '取行情…';
        try {
          const live = await window.MCLive.fetchLive(DATA.series);
          const names = applyLive(live);
          renderAll();
          b.textContent = '已更新';
          toast(names.length ? '已更新 ' + names.join('、') + ' → ' + live.date.slice(5) : '行情已是最新（' + live.date.slice(5) + '）');
        } catch (e) { b.textContent = '刷新失败'; toast('在线取行情失败：' + String((e && e.message) || e)); }
      }
    }
    setTimeout(function () { b.disabled = false; b.textContent = '刷新数据'; }, 1600);
  }

  /* ---------------- 初始化 ---------------- */
  function init() {
    applyTheme(localStorage.getItem('macro-theme') || 'dark');
    const bt = $('#btn-theme');
    if (bt) bt.addEventListener('click', function () {
      applyTheme(document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark');
    });
    const br = $('#btn-refresh');
    if (br) br.addEventListener('click', manualRefresh);
    const sc = $('#scrim');
    if (sc) sc.addEventListener('click', closeDrawer);
    const dc = $('#d-close');
    if (dc) dc.addEventListener('click', closeDrawer);
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') closeDrawer(); });

    const search = $('#ev-search');
    if (search) search.addEventListener('input', function () { EV_Q = search.value.trim(); renderEvents(); });
    const tog = $('#ev-toggle');
    if (tog) tog.addEventListener('click', function () {
      EV_ALL = !EV_ALL;
      tog.setAttribute('aria-pressed', String(EV_ALL));
      tog.textContent = EV_ALL ? '只看本月触发' : '展开全部行业';
      renderEvents();
    });

    document.addEventListener('visibilitychange', function () {
      if (document.hidden) { clearTimeout(pollTimer); clearInterval(pollCount); setPollUI('paused'); }
      else if (POLL_MS) poll(false);
    });

    let rt;
    window.addEventListener('resize', function () {
      clearTimeout(rt);
      rt = setTimeout(function () { if (DATA) { renderCube(); renderPolicy(); renderErp(); } }, 180);
    });

    initRail();
    loadAuto();
    poll(true);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
