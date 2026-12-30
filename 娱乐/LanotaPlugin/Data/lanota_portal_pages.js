const data = window.__LANOTA_DATA__;
const byId = id => document.getElementById(id);
function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = String(text);
  if (className) node.className = className;
  return node;
}
function metric(value, label, alert = false) {
  const box = el('div', null, alert ? 'metric alert' : 'metric');
  box.append(el('b', value), el('small', label));
  return box;
}
function song(row) {
  const title = el('span', row.name, 'title');
  title.append(el('span', '#' + row.id, 'song-id'));
  return title;
}
function difficulty(row) {
  const text = row.difficulty || '—';
  const diff = el('span', text + (row.level == null ? '' : ' ' + row.level), 'badge');
  const key = String(text).toLowerCase();
  if (['whisper', 'acoustic', 'ultra', 'master'].includes(key)) diff.style.color = `var(--${key})`;
  return diff;
}
function chapter(value) {
  const label = el('span', value || '—', 'chapter');
  const chapterKey = String(value || '').split('-')[0];
  let hash = 0;
  for (const c of chapterKey) hash = (hash * 31 + c.codePointAt(0)) >>> 0;
  const palette = ['whisper', 'master', 'gold', 'acoustic', 'ultra'];
  label.style.setProperty('--chapter', `var(--${palette[hash % palette.length]})`);
  return label;
}
function cell(value, className) {
  const td = el('td', null, className);
  td.append(value);
  return td;
}
function fitPage() {
  const page = document.querySelector('main');
  if (!page) return;
  // 正常窗口高度由 Python 端预留充足上界并裁底，恒以 100% 原始字号渲染；
  // 用不受 transform 影响的 offsetHeight 量高度，并在 resize/rAF/字体就绪后复算，
  // 避免浏览器 resize 到最终窗口前内联脚本读到过小 innerHeight 而误缩放。
  const fit = () => {
    page.style.transform = '';
    const pageStyle = getComputedStyle(page);
    const bodyStyle = getComputedStyle(document.body);
    const outerY = (parseFloat(bodyStyle.paddingTop) || 0) + (parseFloat(bodyStyle.paddingBottom) || 0)
      + (parseFloat(pageStyle.marginTop) || 0) + (parseFloat(pageStyle.marginBottom) || 0);
    const needed = page.offsetHeight + outerY;
    if (needed > innerHeight - 2) {
      const scale = Math.max(0.2, (innerHeight - 4) / needed);
      page.style.transformOrigin = 'top center';
      page.style.transform = `scale(${scale})`;
    }
  };
  fit();
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(fit);
  window.addEventListener('resize', fit);
  if (window.requestAnimationFrame) requestAnimationFrame(fit);
}
