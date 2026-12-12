// أدوات مشتركة لكل الصفحات
(function () {
  const cfg = window.PMAU_CONFIG || {};
  const ready = Boolean(cfg.SUPABASE_URL && cfg.SUPABASE_ANON_KEY);

  window.db = ready ? window.supabase.createClient(cfg.SUPABASE_URL, cfg.SUPABASE_ANON_KEY) : null;

  window.esc = function (s) {
    return String(s ?? '').replace(/[&<>"']/g, (c) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[c]));
  };

  window.param = (name) => new URLSearchParams(location.search).get(name);

  window.stars = function (value) {
    const v = Number(value) || 0;
    let out = '';
    for (let i = 1; i <= 5; i++) {
      const fill = Math.max(0, Math.min(1, v - (i - 1)));
      out += `<span class="star" style="--fill:${Math.round(fill * 100)}%">★</span>`;
    }
    return `<span class="stars" aria-label="${v} من 5">${out}</span>`;
  };

  window.fmt = (n) => (n === null || n === undefined ? '—' : Number(n).toFixed(1));

  window.monthLabel = (iso) =>
    new Date(iso).toLocaleDateString('ar-SA-u-ca-gregory', { year: 'numeric', month: 'long' });

  window.CRITERIA = [
    ['clarity', 'وضوح الشرح'],
    ['responsiveness', 'التجاوب على الإيميل'],
    ['grading_time', 'رصد الدرجات بوقت مناسب'],
    ['fairness', 'عدالة التصحيح'],
  ];

  window.showError = function (el, msg) {
    el.innerHTML = `<div class="notice error">${esc(msg)}</div>`;
  };

  document.addEventListener('DOMContentLoaded', () => {
    if (!ready) {
      const bar = document.createElement('div');
      bar.className = 'notice warn setup';
      bar.textContent = 'الموقع يحتاج إعداد: عبّي رابط Supabase والمفتاح في ملف js/config.js';
      document.querySelector('main')?.prepend(bar);
    }
  });
})();
