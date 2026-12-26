/** 无刷新路由：站内链接改为 fetch + 局部替换 <body>，保留页面模块按需重新执行。 */

const ROUTER_PATH = '/core/router.js';
const SKIP_PREFIXES = ['/api/', '/files/'];
let token = 0;

function sameOrigin(url) {
  return url.origin === location.origin;
}

function shouldHandle(link, event) {
  if (event.defaultPrevented || event.button !== 0) return false;
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return false;
  if (!link || link.target || link.hasAttribute('download')) return false;
  if (link.dataset.noSpa !== undefined) return false;
  const href = link.getAttribute('href');
  if (!href || href.startsWith('#') || href.startsWith('mailto:') || href.startsWith('tel:')) return false;
  let url;
  try {
    url = new URL(link.href, location.href);
  } catch (error) {
    return false;
  }
  if (!sameOrigin(url)) return false;
  if (SKIP_PREFIXES.some((prefix) => url.pathname.startsWith(prefix))) return false;
  return true;
}

function collectStyleLinks(doc) {
  const existing = new Set(
    Array.from(document.querySelectorAll('head link[rel="stylesheet"]')).map((node) => node.getAttribute('href'))
  );
  doc.querySelectorAll('head link[rel="stylesheet"]').forEach((node) => {
    const href = node.getAttribute('href');
    if (!href || existing.has(href)) return;
    const link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = href;
    document.head.appendChild(link);
    existing.add(href);
  });
}

async function loadPage(url, { push = true, restoreScroll = null } = {}) {
  const current = ++token;
  const response = await fetch(url, {
    headers: { Accept: 'text/html', 'X-Requested-With': 'spa' },
    credentials: 'same-origin',
  });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  const html = await response.text();
  if (current !== token) return;

  const doc = new DOMParser().parseFromString(html, 'text/html');

  window.dispatchEvent(new Event('spa:leave'));
  if (typeof window.__pageCleanup === 'function') {
    try {
      window.__pageCleanup();
    } catch (error) {
      console.warn('页面清理失败', error);
    }
  }
  window.__pageCleanup = null;

  if (push) {
    const scroll = window.scrollY;
    history.replaceState({ ...(history.state || {}), scroll }, '', location.href);
    history.pushState({ scroll: 0 }, '', url);
  }

  document.title = doc.title;
  document.body.className = doc.body.className;
  document.body.innerHTML = doc.body.innerHTML;
  collectStyleLinks(doc);

  const scripts = Array.from(doc.querySelectorAll('script[type="module"][src]'));
  for (const script of scripts) {
    const src = script.getAttribute('src') || '';
    if (!src || src.includes(ROUTER_PATH)) continue;
    const separator = src.includes('?') ? '&' : '?';
    try {
      await import(`${src}${separator}spa=${current}`);
    } catch (error) {
      console.error('页面脚本加载失败', src, error);
    }
  }
  if (current !== token) return;

  if (restoreScroll != null) {
    window.scrollTo(0, restoreScroll);
  } else {
    window.scrollTo(0, 0);
  }
}

async function navigate(url, options) {
  try {
    await loadPage(url, options);
  } catch (error) {
    console.warn('无刷新跳转失败，改为整页加载', error);
    location.assign(url);
  }
}

function init() {
  history.replaceState({ ...(history.state || {}), scroll: window.scrollY }, '', location.href);
  window.__spaNavigate = navigate;

  document.addEventListener('click', (event) => {
    const link = event.target.closest && event.target.closest('a');
    if (!link || !shouldHandle(link, event)) return;
    event.preventDefault();
    const url = new URL(link.href, location.href).href;
    if (url === location.href) return;
    navigate(url);
  });

  window.addEventListener('popstate', (event) => {
    const scroll = event.state && typeof event.state.scroll === 'number' ? event.state.scroll : 0;
    navigate(location.href, { push: false, restoreScroll: scroll });
  });
}

init();
