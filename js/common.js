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

  // نفس أسئلة الفورم
  window.QUESTIONS = [
    { key: 'overall', label: 'تجربتك مع الدكتور/ة بشكل عام', required: true,
      options: [[1, 'إيجابية'], [0, 'سلبية']] },
    { key: 'clarity', label: 'طريقة الشرح كانت واضحة ومفهومة',
      options: [[1, 'اتفق'], [0, 'لا اتفق']] },
    { key: 'responsiveness', label: 'سرعة الرد والتجاوب على الإيميل',
      options: [[2, 'دائمًا'], [1, 'أحيانًا'], [0, 'لم يتم الرد أبدًا']] },
    { key: 'grading_time', label: 'موعد رصد الدرجات كان في وقت مناسب',
      options: [[2, 'نعم'], [1, 'أحيانًا'], [0, 'كان متأخر جدًا']] },
    { key: 'fairness', label: 'تصحيح الدرجات كان عادل',
      options: [[1, 'اتفق'], [0, 'لا اتفق']] },
  ];

  // المعايير اللي تنعرض كنسب
  window.CRITERIA = [
    ['clarity', 'وضوح الشرح', 1],
    ['responsiveness', 'التجاوب على الإيميل', 2],
    ['grading_time', 'رصد الدرجات بوقته', 2],
    ['fairness', 'عدالة التصحيح', 1],
  ];

  window.answerLabel = function (key, value) {
    const q = QUESTIONS.find(x => x.key === key);
    const o = q && q.options.find(x => x[0] === value);
    return o ? o[1] : null;
  };

  // نسبة من قائمة تقييمات (0..100)
  window.pctOf = function (list, key, max = 1) {
    const v = list.map(r => r[key]).filter(x => x !== null && x !== undefined);
    return v.length ? Math.round(100 * v.reduce((a, b) => a + b, 0) / (v.length * max)) : null;
  };

  window.level = (p) => (p === null || p === undefined ? '' : p >= 70 ? 'good' : p >= 40 ? 'mid' : 'low');

  window.pctBadge = function (p, suffix = 'إيجابية') {
    if (p === null || p === undefined) return '<span class="sub">لا توجد تقييمات بعد</span>';
    return `<span class="pct ${level(p)}">${p}٪ ${suffix}</span>`;
  };

  // حلقة النسبة
  window.pctRing = function (p, big = false, label = 'إيجابية') {
    if (p === null || p === undefined) return '<div class="ring-wrap"><div class="ring" style="--p:0"><b>—</b></div><small>ما فيه تقييم</small></div>';
    return `<div class="ring-wrap"><div class="ring ${big ? 'big ' : ''}${level(p)}" style="--p:${p}" role="img" aria-label="${p}٪ ${label}"><b>${p}٪</b></div><small>${label}</small></div>`;
  };

  window.bar = function (label, p) {
    if (p === null || p === undefined) return '';
    return `<div><div class="bar-label"><span>${label}</span><span>${p}٪</span></div>
      <div class="bar ${level(p)}"><i style="width:${p}%"></i></div></div>`;
  };

  window.monthLabel = (d) =>
    new Date(d).toLocaleDateString('ar-SA-u-ca-gregory', { year: 'numeric', month: 'long' });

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
