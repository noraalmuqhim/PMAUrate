// فلتر المحتوى: يرفض الكلام المسيء ومعلومات التواصل الشخصية.
// تقدرين تضيفين كلمات للقائمة تحت.

const BAD_WORDS = [
  // عربي
  'غبي', 'غبيه', 'حمار', 'حماره', 'كلب', 'كلبه', 'تافه', 'تافهه', 'حقير', 'حقيره',
  'وسخ', 'وسخه', 'زباله', 'حيوان', 'حيوانه', 'منحط', 'منحطه', 'قذر', 'قذره', 'يلعن',
  'ملعون', 'ملعونه', 'خرا', 'خرى', 'سافل', 'سافله', 'واطي', 'واطيه', 'معفن', 'معفنه',
  'متخلف', 'متخلفه', 'اهبل', 'هبله', 'نذل', 'نذله', 'كذاب', 'كذابه',
  // English
  'stupid', 'idiot', 'dumb', 'fuck', 'fucking', 'shit', 'bitch', 'moron', 'trash', 'loser',
];

// توحيد الحروف العربية عشان "غبيّة" و"غبيه" و"غبــي" تنمسك كلها
function normalize(text) {
  return String(text || '')
    .toLowerCase()
    .replace(/[ً-ْـ]/g, '')        // التشكيل والتطويل
    .replace(/[أإآ]/g, 'ا')
    .replace(/ة/g, 'ه')
    .replace(/ى/g, 'ي')
    .replace(/[٠-٩]/g, (d) => '٠١٢٣٤٥٦٧٨٩'.indexOf(d))
    .replace(/(.)\1{2,}/g, '$1');                  // "غبيييي" ← "غبي"
}

const BAD_SET = new Set(BAD_WORDS.map(normalize));
const PREFIXES = ['وال', 'بال', 'فال', 'لل', 'ال', 'يا', 'و', 'ف', 'ب'];

function hasBadWord(text) {
  const tokens = normalize(text).split(/[^a-zء-ي]+/).filter(Boolean);
  return tokens.some((t) => {
    if (BAD_SET.has(t)) return true;
    return PREFIXES.some((p) => t.startsWith(p) && BAD_SET.has(t.slice(p.length)));
  });
}

function hasContactInfo(text) {
  const t = normalize(text);
  return (
    /\d[\d\s-]{6,}\d/.test(t) ||                       // أرقام جوال أو أرقام جامعية
    /[^\s@]+@[^\s@]+\.[^\s@]+/.test(t) ||              // إيميل
    /(^|\s)@\w{3,}/.test(t) ||                         // حسابات
    /(https?:\/\/|www\.|t\.me|wa\.me)/.test(t) ||      // روابط
    /(سناب|واتس|تيليجرام|تلقرام|تليقرام|انستا)/.test(t)
  );
}

// يرجع null إذا النص سليم، أو رسالة الخطأ
function checkText(text) {
  if (!text) return null;
  if (hasBadWord(text)) return 'التعليق فيه كلمات غير لائقة، عدّليه لو سمحت.';
  if (hasContactInfo(text)) return 'لا تكتب أرقام أو إيميلات أو حسابات أو روابط في التعليق.';
  return null;
}

module.exports = { checkText, normalize };
