// Vercel Serverless Function: POST /api/submit
// يستقبل التقييم، يتحقق منه، ويحفظه في Supabase كـ pending.
//
// متغيرات البيئة في Vercel (Settings ← Environment Variables):
//   SUPABASE_URL               رابط مشروع Supabase
//   SUPABASE_SERVICE_ROLE_KEY  المفتاح السري (service_role) — لا تحطينه في أي ملف بالكود
//   IP_SALT                    أي كلام عشوائي طويل
//   TURNSTILE_SECRET_KEY       (اختياري) من Cloudflare Turnstile

const crypto = require('crypto');
const { checkText } = require('../lib/filter');

const MAX_PER_HOUR = 5;
const MODES = ['حضوري', 'أونلاين'];

// يرجع الرقم إذا من الخيارات المسموحة، null إذا فاضي، undefined إذا غلط
function choice(v, allowed, required) {
  if (v === null || v === undefined || v === '') return required ? undefined : null;
  const n = Number(v);
  return allowed.includes(n) ? n : undefined;
}

async function sb(path, options = {}) {
  const url = `${process.env.SUPABASE_URL}/rest/v1/${path}`;
  const key = process.env.SUPABASE_SERVICE_ROLE_KEY;
  return fetch(url, {
    ...options,
    headers: {
      apikey: key,
      Authorization: `Bearer ${key}`,
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
  });
}

async function verifyTurnstile(token, ip) {
  const secret = process.env.TURNSTILE_SECRET_KEY;
  if (!secret) return true; // Turnstile مو مفعّل
  if (!token) return false;
  const form = new URLSearchParams({ secret, response: token, remoteip: ip });
  const r = await fetch('https://challenges.cloudflare.com/turnstile/v0/siteverify', {
    method: 'POST',
    body: form,
  });
  const data = await r.json().catch(() => ({}));
  return data.success === true;
}

module.exports = async (req, res) => {
  if (req.method !== 'POST') return res.status(405).json({ error: 'Method not allowed' });
  if (!process.env.SUPABASE_URL || !process.env.SUPABASE_SERVICE_ROLE_KEY) {
    return res.status(500).json({ error: 'الموقع مو مجهّز بعد (متغيرات Supabase ناقصة).' });
  }

  let body = req.body || {};
  if (typeof body === 'string') {
    try { body = JSON.parse(body); } catch { body = {}; }
  }

  const professorId = Number(body.professor_id);
  const courseCode = String(body.course_code || '').toUpperCase().replace(/\s+/g, '');
  const review = {
    professor_id: professorId,
    course_code: courseCode,
    clarity: choice(body.clarity, [0, 1]),
    responsiveness: choice(body.responsiveness, [0, 1, 2]),
    grading_time: choice(body.grading_time, [0, 1, 2]),
    fairness: choice(body.fairness, [0, 1]),
    overall: choice(body.overall, [0, 1], true),
    mode: MODES.includes(body.mode) ? body.mode : null,
    comment: String(body.comment || '').trim().slice(0, 600) || null,
    comment_status: 'pending',
    status: 'pending',
    source: 'site',
  };

  if (!Number.isInteger(professorId) || professorId <= 0 || !/^[A-Z]{2,5}\d{3}[A-Z]?$/.test(courseCode)) {
    return res.status(400).json({ error: 'اختر المقرر والدكتور.' });
  }
  if (Object.values(review).some((v) => v === undefined)) {
    return res.status(400).json({ error: 'جاوب على سؤال التجربة بشكل عام على الأقل.' });
  }
  const textError = checkText(review.comment);
  if (textError) return res.status(400).json({ error: textError });

  const ip = String(req.headers['x-forwarded-for'] || '').split(',')[0].trim() || 'unknown';
  if (!(await verifyTurnstile(body.turnstile_token, ip))) {
    return res.status(400).json({ error: 'فشل التحقق، حدّث الصفحة وحاول مرة ثانية.' });
  }

  // حد عدد التقييمات بالساعة
  const ipHash = crypto.createHash('sha256').update(ip + (process.env.IP_SALT || 'pmaurate')).digest('hex');
  const since = new Date(Date.now() - 60 * 60 * 1000).toISOString();
  const countRes = await sb(
    `submissions?select=id&ip_hash=eq.${ipHash}&created_at=gte.${encodeURIComponent(since)}`,
    { method: 'HEAD', headers: { Prefer: 'count=exact' } }
  );
  const total = Number((countRes.headers.get('content-range') || '*/0').split('/')[1]) || 0;
  if (total >= MAX_PER_HOUR) {
    return res.status(429).json({ error: 'وصلت الحد المسموح من التقييمات، جرّب بعد ساعة.' });
  }

  // نتأكد إن الدكتور يدرّس هذا المقرر
  const linkRes = await sb(
    `professor_courses?select=professor_id&professor_id=eq.${professorId}&course_code=eq.${courseCode}`
  );
  const link = await linkRes.json().catch(() => []);
  if (!Array.isArray(link) || link.length === 0) {
    return res.status(400).json({ error: 'هذا الدكتور غير مرتبط بهذا المقرر.' });
  }

  const insertRes = await sb('reviews', {
    method: 'POST',
    headers: { Prefer: 'return=minimal' },
    body: JSON.stringify(review),
  });
  if (!insertRes.ok) {
    return res.status(500).json({ error: 'صار خطأ أثناء الحفظ، حاول مرة ثانية.' });
  }
  await sb('submissions', {
    method: 'POST',
    headers: { Prefer: 'return=minimal' },
    body: JSON.stringify({ ip_hash: ipHash }),
  });

  return res.status(200).json({ ok: true });
};
