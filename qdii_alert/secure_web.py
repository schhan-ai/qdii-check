from __future__ import annotations

import shutil
from pathlib import Path


def write_secure_shell(output_dir: str | Path = "data/web_secure") -> None:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    shutil.copyfile("data/web/style.css", output / "style.css")
    (output / "index.html").write_text(_html(), encoding="utf-8")
    (output / "app.js").write_text(_js(), encoding="utf-8")


def _html() -> str:
    return """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'">
  <meta name="referrer" content="no-referrer">
  <title>QDII额度日报</title>
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <main>
    <header class="top">
      <div>
        <p class="eyebrow">QDII Daily Monitor</p>
        <h1>QDII额度日报</h1>
      </div>
    </header>
    <section id="unlock-panel">
      <h2>解锁报告</h2>
      <p class="empty">报告数据已加密。请输入发布时生成的访问口令。</p>
      <form id="unlock-form" class="unlock-form">
        <input id="password" type="password" autocomplete="current-password" placeholder="访问口令" required>
        <button type="submit">解锁</button>
      </form>
      <p id="unlock-error" class="error" hidden></p>
    </section>
    <section id="app" hidden></section>
    <footer>静态页面不包含明文基金数据；解密仅在本机浏览器内完成。</footer>
  </main>
  <script src="app.js"></script>
</body>
</html>
"""


def _js() -> str:
    return r"""
const textDecoder = new TextDecoder();

document.getElementById('unlock-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const error = document.getElementById('unlock-error');
  error.hidden = true;
  try {
    if (!window.isSecureContext || !crypto.subtle) {
      throw new Error('insecure-context');
    }
    const password = document.getElementById('password').value;
    const encrypted = await fetch('report.enc.json', { cache: 'no-store' }).then((res) => res.json());
    const report = await decryptReport(encrypted, password);
    renderReport(report);
    document.getElementById('unlock-panel').hidden = true;
    document.getElementById('app').hidden = false;
  } catch (err) {
    error.textContent = err.message === 'insecure-context'
      ? '解锁失败：请通过 HTTPS 或 http://localhost 打开，不要直接用 file:// 打开。'
      : '解锁失败：口令错误或文件损坏。';
    error.hidden = false;
  }
});

async function decryptReport(payload, password) {
  const salt = b64(payload.salt);
  const iv = b64(payload.iv);
  const ciphertext = b64(payload.ciphertext);
  const tag = b64(payload.tag);
  const baseKey = await crypto.subtle.importKey(
    'raw',
    new TextEncoder().encode(password),
    'PBKDF2',
    false,
    ['deriveBits']
  );
  const bits = await crypto.subtle.deriveBits(
    { name: 'PBKDF2', salt, iterations: payload.iterations, hash: 'SHA-256' },
    baseKey,
    512
  );
  const keyBytes = new Uint8Array(bits);
  const encKey = await crypto.subtle.importKey('raw', keyBytes.slice(0, 32), 'AES-CBC', false, ['decrypt']);
  const macKey = await crypto.subtle.importKey('raw', keyBytes.slice(32), { name: 'HMAC', hash: 'SHA-256' }, false, ['verify']);
  const authenticated = concatBytes(salt, iv, ciphertext);
  const ok = await crypto.subtle.verify('HMAC', macKey, tag, authenticated);
  if (!ok) throw new Error('bad mac');
  const plain = await crypto.subtle.decrypt({ name: 'AES-CBC', iv }, encKey, ciphertext);
  return JSON.parse(textDecoder.decode(plain));
}

function renderReport(report) {
  const funds = report.funds || [];
  const nasdaq = funds.filter((item) => item.index_type === 'nasdaq100');
  const sp500 = funds.filter((item) => item.index_type === 'sp500');
  const app = document.getElementById('app');
  app.innerHTML = `
    <div class="tabs">
      <button class="tab active" type="button" data-target="nasdaq">纳斯达克100<br><b>${nasdaq.length}</b>只</button>
      <button class="tab" type="button" data-target="sp500">标普500<br><b>${sp500.length}</b>只</button>
    </div>
    <section class="summary">
      <button type="button" class="summary-filter active" data-filter="all"><span>全部基金</span><strong>${funds.length}只</strong></button>
      <button type="button" class="summary-filter" data-filter="buyable"><span>可购</span><strong class="good">${funds.filter((item) => Number(item.quota_amount || 0) > 0).length}只</strong></button>
      <button type="button" class="summary-filter" data-filter="suspended"><span>暂停</span><strong class="bad">${funds.filter((item) => item.quota_status === 'suspended').length}只</strong></button>
      <button type="button" class="summary-filter" data-filter="all"><span>近一年平均收益</span><strong class="bad">${avgReturn(funds)}</strong></button>
    </section>
    ${sectionCards('纳斯达克100 QDII', nasdaq, 'nasdaq')}
    ${sectionCards('标普500 QDII', sp500, 'sp500')}
  `;
  bindInteractions();
}

function sectionCards(title, items, group) {
  return `<section class="fund-section" data-group="${escapeAttr(group)}"><h2>${escapeHtml(title)}</h2><div class="fund-list">${items.map(fundCard).join('')}</div></section>`;
}

function fundCard(item) {
  const canBuy = Number(item.quota_amount || 0) > 0;
  const quotaClass = canBuy ? 'quota buy' : 'quota stop';
  const quotaLabel = canBuy ? '可申购' : '不可申购';
  const status = { open: '开放', limited: '限购', suspended: '暂停/不可买', unknown: '未知' }[item.quota_status] || item.quota_status || '未知';
  return `<article class="fund-card" data-buyable="${canBuy ? '1' : '0'}" data-status="${escapeAttr(item.quota_status || '')}">
    <div class="fund-main">
      <div class="code-line"><span class="code">${escapeHtml(item.code)}</span><span class="badge">QDII</span><span class="badge direct">直</span></div>
      <div class="fund-name">${escapeHtml(item.name)}</div>
      <div class="type-badge">指数型</div>
    </div>
    <div class="${quotaClass}">
      <span>公开额度(元)</span>
      <strong>${formatAmount(item.quota_amount)}</strong>
      <b>${quotaLabel}</b>
    </div>
    <div class="${quotaClass} direct-quota">
      <span>申购状态</span>
      <strong>${escapeHtml(status)}</strong>
      <b>${quotaLabel}</b>
    </div>
    <div class="metrics">
      <span>近一年收益</span>
      <strong>${formatPercent(item.returns && item.returns['1y'])}</strong>
      <hr>
      <em>费率 ${escapeHtml(totalFee(item.fees || {}))}</em>
      <em>跟踪误差 ${escapeHtml(item.tracking_error || '缺失')}</em>
    </div>
  </article>`;
}

function bindInteractions() {
  document.querySelectorAll('.tab').forEach((tab) => {
    tab.addEventListener('click', () => {
      const target = tab.dataset.target;
      document.querySelectorAll('.tab').forEach((item) => item.classList.toggle('active', item === tab));
      document.body.classList.toggle('show-sp500', target === 'sp500');
    });
  });
  document.querySelectorAll('.summary-filter').forEach((button) => {
    button.addEventListener('click', () => {
      const filter = button.dataset.filter || 'all';
      document.querySelectorAll('.summary-filter').forEach((item) => item.classList.toggle('active', item === button));
      document.querySelectorAll('.fund-card').forEach((card) => {
        const hidden = (filter === 'buyable' && card.dataset.buyable !== '1') ||
          (filter === 'suspended' && card.dataset.status !== 'suspended');
        card.classList.toggle('hidden-by-filter', hidden);
      });
    });
  });
}

function avgReturn(items) {
  const values = items.map((item) => item.returns && item.returns['1y']).filter((value) => value !== null && value !== undefined);
  if (!values.length) return '缺失';
  return `${(values.reduce((sum, value) => sum + Number(value), 0) / values.length).toFixed(2)}%`;
}

function totalFee(fees) {
  const keys = ['管理费', '托管费', '销售服务费'];
  let seen = false;
  const total = keys.reduce((sum, key) => {
    if (!fees[key]) return sum;
    seen = true;
    return sum + Number(String(fees[key]).replace('%', ''));
  }, 0);
  return seen ? `${total.toFixed(2)}%` : '缺失';
}

function formatAmount(value) {
  if (value === null || value === undefined) return '未知';
  const num = Number(value);
  if (num >= 100000000) return `${(num / 100000000).toFixed(2)}亿元`;
  if (num >= 10000) return `${(num / 10000).toFixed(2)}万元`;
  return `${num.toFixed(0)}元`;
}

function formatPercent(value) {
  return value === null || value === undefined ? '缺失' : `${Number(value).toFixed(2)}%`;
}

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char]));
}

function escapeAttr(value) {
  return escapeHtml(value).replace(/`/g, '&#96;');
}

function b64(value) {
  return Uint8Array.from(atob(value), (char) => char.charCodeAt(0));
}

function concatBytes(...arrays) {
  const length = arrays.reduce((sum, item) => sum + item.length, 0);
  const result = new Uint8Array(length);
  let offset = 0;
  arrays.forEach((item) => {
    result.set(item, offset);
    offset += item.length;
  });
  return result;
}
"""
