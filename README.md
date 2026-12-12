# PMAUrate

موقع يساعد الطلاب والطالبات يختارون دكاترة مقررات التخصص من تجارب زملائهم.
مبادرة طلابية مستقلة وغير رسمية.

## الصفحات

| الصفحة | الرابط | وش فيها |
|---|---|---|
| الرئيسية | `/` | بحث بالمقرر أو اسم الدكتور + كل المقررات |
| المقرر | `/course?code=CS231` | الدكاترة اللي يدرّسونه مرتبين بالتقييم |
| الدكتور | `/professor?id=1` | المتوسطات وآراء الطلاب وزر الإبلاغ |
| أضف تقييم | `/add` | نموذج التقييم (ما يحتاج تسجيل دخول) |
| عن الموقع | `/about` | الشروط والخصوصية |
| الأدمن | `/admin` | مراجعة التقييمات والبلاغات وإضافة دكاترة |

## التقييم

نفس أسئلة Google Form: التجربة بشكل عام (إيجابية/سلبية)، وضوح الشرح، التجاوب على الإيميل، رصد الدرجات، عدالة التصحيح، وطريقة المقرر.
الموقع يعرض **نسبة التجارب الإيجابية** لكل دكتور، ونسبة كل معيار.

## الحماية

- التعليقات المكتوبة ما تظهر إلا بعد موافقتك (تبويب "تعليقات للمراجعة" في `/admin`)
- التاريخ يظهر بالشهر بس، عشان ما ينعرف صاحب التقييم من وقته
- كل تقييم جديد يبدأ **pending** وما يظهر إلا بعد موافقتك من `/admin`
- فلتر للكلمات المسيئة والأرقام والإيميلات والروابط (`lib/filter.js`)
- حد ٥ تقييمات بالساعة لنفس الشبكة، وتقييم واحد لكل دكتور ومقرر من نفس الجهاز
- Cloudflare Turnstile (اختياري)
- قواعد RLS في Supabase: الزوار يقرؤون التقييمات المعتمدة بس، وما يقدرون يعدلون أي شي

---

## طريقة التشغيل

### ١. Supabase

1. سوّي مشروع جديد في [supabase.com](https://supabase.com)
2. افتحي **SQL Editor** ← New query، والصقي محتوى `supabase/schema.sql` كامل، واضغطي **Run**
3. افتحي query جديد، والصقي ملف البيانات `seed.sql` (يوصلك منفصل، **مو موجود في GitHub** لأن فيه تعليقات ما انراجعت)، واضغطي **Run**
4. من **Project Settings ← API** انسخي:
   - **Project URL**
   - **anon / publishable key** (العام)
   - **service_role / secret key** (السري، لا تشاركينه مع أحد)

### ٢. ملف الإعدادات

افتحي `js/config.js` وحطي الرابط والمفتاح **العام** بس:

```js
SUPABASE_URL: 'https://xxxx.supabase.co',
SUPABASE_ANON_KEY: 'المفتاح العام',
```

### ٣. Vercel

1. ادخلي [vercel.com](https://vercel.com) بحساب GitHub
2. **Add New ← Project** واختاري `PMAUrate`
3. قبل Deploy افتحي **Environment Variables** وأضيفي:

| الاسم | القيمة |
|---|---|
| `SUPABASE_URL` | رابط المشروع |
| `SUPABASE_SERVICE_ROLE_KEY` | المفتاح **السري** |
| `IP_SALT` | أي كلام عشوائي طويل |
| `TURNSTILE_SECRET_KEY` | (اختياري) من Cloudflare |

4. اضغطي **Deploy**

### ٤. حساب الأدمن

1. في Supabase: **Authentication ← Users ← Add user** وسوّي حساب بإيميلك وكلمة مرور
2. في **SQL Editor** شغّلي (غيّري الإيميل):

```sql
insert into admins (user_id)
select id from auth.users where email = 'your@email.com';
```

3. في **Authentication ← Sign In / Providers** طفّي **Allow new users to sign up** عشان محد غيرك يسوي حساب

بعدها ادخلي `/admin` بالإيميل وكلمة المرور.

### ٥. Turnstile (اختياري، ضد السبام)

1. من [dash.cloudflare.com](https://dash.cloudflare.com) ← Turnstile ← Add widget، وحطي دومين موقعك
2. الـ **Site Key** يروح في `js/config.js` ← `TURNSTILE_SITE_KEY`
3. الـ **Secret Key** يروح في Vercel ← `TURNSTILE_SECRET_KEY`

---

## ملفات المشروع

```
index.html, course.html, professor.html, add.html, about.html, admin.html
css/style.css          التصميم
js/config.js           إعدادات Supabase (العامة)
js/common.js           دوال مشتركة
api/submit.js          استقبال التقييمات (يشتغل على Vercel)
lib/filter.js          فلتر الكلمات ومعلومات التواصل
supabase/schema.sql    الجداول وقواعد الأمان
scripts/clean_data.py  تنظيف ردود الفورم وتحويلها لـ seed.sql
```

### تحديث البيانات من الفورم

```
python3 scripts/clean_data.py responses.xlsx out/
```

يطلع `seed.sql` و`names_review.csv` (الأسماء اللي انضمت لبعض) و`skipped_rows.csv` (الردود اللي ما انفهم مقررها أو دكتورها).
لتصحيح اسم دكتور: أضيفيه في `ALIASES` داخل السكربت.

خطط التخصصات (IT وCS وDS) في `scripts/plans/`، ومنها تنأخذ أسماء المقررات الرسمية والتخصص.
الرموز اللي مو موجودة في أي خطة تنحذف.

لإضافة كلمات للفلتر: عدّلي القائمة `BAD_WORDS` في `lib/filter.js`.
