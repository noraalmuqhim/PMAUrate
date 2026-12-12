# PMAUrate

موقع يساعد الطلاب والطالبات يختارون دكاترة مقررات التخصص من تجارب زملائهم.
مبادرة طلابية مستقلة وغير رسمية.

## الصفحات

| الصفحة | الرابط | وش فيها |
|---|---|---|
| الرئيسية | `/` | بحث بالمقرر أو اسم الدكتور + كل المقررات |
| المقرر | `course.html?code=CS231` | الدكاترة اللي يدرّسونه مرتبين بالتقييم |
| الدكتور | `professor.html?id=1` | المتوسطات وآراء الطلاب وزر الإبلاغ |
| أضف تقييم | `add.html` | نموذج التقييم (ما يحتاج تسجيل دخول) |
| عن الموقع | `about.html` | الشروط والخصوصية |
| الأدمن | `admin.html` | مراجعة التقييمات والبلاغات وإضافة دكاترة |

## التقييم

نفس أسئلة Google Form: التجربة بشكل عام (إيجابية/سلبية)، وضوح الشرح، التجاوب على الإيميل، رصد الدرجات، عدالة التصحيح، وطريقة المقرر.
الموقع يعرض **نسبة التجارب الإيجابية** لكل دكتور، ونسبة كل معيار.

## الحماية

- التعليقات المكتوبة ما تظهر إلا بعد موافقتك (تبويب "تعليقات للمراجعة" في `/admin`)
- التاريخ يظهر بالشهر بس، عشان ما ينعرف صاحب التقييم من وقته
- كل تقييم جديد يبدأ **pending** وما يظهر إلا بعد موافقتك
- فلتر للكلمات المسيئة والأرقام والإيميلات والروابط (جدول `bad_words` في Supabase، وتقدرين تضيفين عليه)
- حد ٥ تقييمات بالساعة لنفس الشبكة، و٢٠٠ للموقع كامل، وتقييم واحد لكل دكتور ومقرر من نفس الجهاز
- قواعد RLS: الزوار يقرؤون التقييمات المعتمدة بس، وما يقدرون يعدلون أي شي

## كيف يشتغل

موقع ثابت (HTML/CSS/JS) بدون سيرفر، يقرأ من Supabase مباشرة بالمفتاح العام.
التقييمات الجديدة تنحفظ عن طريق دالة `submit_review` داخل قاعدة البيانات (`supabase/submit_review.sql`)،
وهي اللي تتحقق وتفلتر وتحد العدد.

## النشر (GitHub Pages)

Settings ← Pages ← Source: **Deploy from a branch** ← Branch: **main** / **(root)** ← Save.
الرابط: `https://noraalmuqhim.github.io/PMAUrate/`

## قاعدة البيانات من الصفر

في Supabase ← SQL Editor شغّلي بالترتيب:
1. `supabase/schema.sql`
2. `supabase/submit_review.sql`
3. ملف البيانات `seed.sql` (يطلع من `scripts/clean_data.py`، وما ينرفع على GitHub)

بعدها حطي رابط المشروع والمفتاح العام (publishable) في `js/config.js`.

## حساب الأدمن

1. Supabase ← **Authentication ← Users ← Add user** وسوّي حساب بإيميلك وكلمة مرور
2. في SQL Editor:

```sql
insert into admins (user_id)
select id from auth.users where email = 'your@email.com';
```

3. في **Authentication ← Sign In / Providers** طفّي **Allow new users to sign up**

## ملفات المشروع

```
index.html, course.html, professor.html, add.html, about.html, admin.html
css/style.css          التصميم
js/config.js           إعدادات Supabase (العامة)
js/common.js           دوال مشتركة
lib/filter.js          قائمة الكلمات (يستخدمها سكربت تنظيف البيانات)
supabase/schema.sql    الجداول وقواعد الأمان
supabase/submit_review.sql  استقبال التقييمات والفلتر وحد العدد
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
