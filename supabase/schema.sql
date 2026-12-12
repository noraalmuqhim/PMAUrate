-- =====================================================================
-- PMAUrate — قاعدة البيانات
-- الصقي هذا الملف كامل في Supabase ← SQL Editor ← New query ← Run
-- =====================================================================

-- الدكاترة
create table if not exists professors (
  id          bigint generated always as identity primary key,
  name        text not null unique check (char_length(name) between 2 and 120),
  created_at  timestamptz not null default now()
);

-- المقررات
create table if not exists courses (
  code    text primary key check (code ~ '^[A-Z]{2,5}[0-9]{3}[A-Z]?$'),
  name    text,
  majors  text[] not null default '{}'   -- التخصصات اللي المقرر في خطتها: IT / CS / DS
);

-- مين يدرّس أي مقرر
create table if not exists professor_courses (
  professor_id  bigint not null references professors(id) on delete cascade,
  course_code   text   not null references courses(code)  on delete cascade,
  primary key (professor_id, course_code)
);

-- التقييمات — نفس أسئلة الفورم:
--   clarity        طريقة الشرح واضحة:           1 اتفق، 0 لا اتفق
--   responsiveness التجاوب على الإيميل:         2 دائمًا، 1 أحيانًا، 0 لم يتم الرد أبدًا
--   grading_time   رصد الدرجات في وقت مناسب:   2 نعم، 1 أحيانًا، 0 متأخر جدًا
--   fairness       التصحيح عادل:               1 اتفق، 0 لا اتفق
--   overall        التجربة بشكل عام:           1 إيجابية، 0 سلبية
-- status: التقييم كامل (pending ما يظهر، approved يظهر)
-- comment_status: التعليق المكتوب لحاله (pending ما يظهر، approved يظهر، hidden مخفي)
create table if not exists reviews (
  id              bigint generated always as identity primary key,
  professor_id    bigint not null references professors(id) on delete cascade,
  course_code     text   not null references courses(code)  on delete cascade,
  clarity         smallint check (clarity in (0, 1)),
  responsiveness  smallint check (responsiveness between 0 and 2),
  grading_time    smallint check (grading_time between 0 and 2),
  fairness        smallint check (fairness in (0, 1)),
  overall         smallint not null check (overall in (0, 1)),
  mode            text check (mode in ('حضوري', 'أونلاين')),
  comment         text check (char_length(comment) <= 600),
  comment_status  text not null default 'pending' check (comment_status in ('pending', 'approved', 'hidden')),
  flagged         boolean not null default false,   -- الفلتر شك فيه
  status          text not null default 'pending' check (status in ('pending', 'approved', 'rejected')),
  source          text not null default 'site',     -- site أو form (البيانات القديمة)
  created_at      timestamptz not null default now()
);
create index if not exists reviews_prof_idx    on reviews (professor_id, status);
create index if not exists reviews_course_idx  on reviews (course_code, status);
create index if not exists reviews_comment_idx on reviews (comment_status) where comment is not null;

-- لحد عدد التقييمات من نفس الجهاز/الشبكة (ما ينقرأ من الموقع أبدًا)
create table if not exists submissions (
  id          bigint generated always as identity primary key,
  ip_hash     text not null,
  created_at  timestamptz not null default now()
);
create index if not exists submissions_ip_idx on submissions (ip_hash, created_at);

-- البلاغات
create table if not exists reports (
  id          bigint generated always as identity primary key,
  review_id   bigint not null references reviews(id) on delete cascade,
  reason      text check (char_length(reason) <= 300),
  created_at  timestamptz not null default now()
);

-- الأدمن (أنتِ)
create table if not exists admins (
  user_id uuid primary key references auth.users(id) on delete cascade
);

create or replace function is_admin() returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from admins where user_id = auth.uid());
$$;

-- ---------------------------------------------------------------------
-- قواعد الأمان (RLS)
-- ---------------------------------------------------------------------
alter table professors        enable row level security;
alter table courses           enable row level security;
alter table professor_courses enable row level security;
alter table reviews           enable row level security;
alter table submissions       enable row level security;
alter table reports           enable row level security;
alter table admins            enable row level security;

-- الكل يقرأ الدكاترة والمقررات، والأدمن بس يعدّل
create policy "public read professors" on professors for select using (true);
create policy "admin write professors" on professors for all using (is_admin()) with check (is_admin());
create policy "public read courses" on courses for select using (true);
create policy "admin write courses" on courses for all using (is_admin()) with check (is_admin());
create policy "public read prof_courses" on professor_courses for select using (true);
create policy "admin write prof_courses" on professor_courses for all using (is_admin()) with check (is_admin());

-- الزوار ما يقرؤون جدول reviews مباشرة، يقرؤون view اسمه public_reviews (تحت)
-- والأدمن يشوف الكل ويعتمد ويحذف. إضافة تقييم جديد تصير من /api/submit بس
create policy "admin read reviews" on reviews for select using (is_admin());
create policy "admin update reviews" on reviews for update using (is_admin()) with check (is_admin());
create policy "admin delete reviews" on reviews for delete using (is_admin());

-- أي أحد يقدر يبلّغ، والأدمن بس يشوف البلاغات
create policy "anyone can report" on reports for insert with check (true);
create policy "admin read reports" on reports for select using (is_admin());
create policy "admin delete reports" on reports for delete using (is_admin());

create policy "admin read admins" on admins for select using (is_admin());
-- submissions: بدون أي policy = محد يوصل لها إلا السيرفر

-- ---------------------------------------------------------------------
-- اللي يشوفه الزوار: التقييمات المعتمدة بس، والتعليق ما يظهر إلا إذا انعتمد،
-- والتاريخ بالشهر بس (عشان ما ينعرف مين كتب التقييم من وقته)
-- ---------------------------------------------------------------------
create or replace view public_reviews as
select
  id, professor_id, course_code, clarity, responsiveness, grading_time, fairness, overall, mode,
  case when comment_status = 'approved' then comment end as comment,
  date_trunc('month', created_at)::date as month
from reviews
where status = 'approved';

-- إحصائيات كل دكتور في كل مقرر (نسب مئوية)
create or replace view professor_course_stats as
select
  r.professor_id,
  p.name                                                     as professor_name,
  r.course_code,
  c.name                                                     as course_name,
  count(*)::int                                              as review_count,
  round(100.0 * avg(r.overall))::int                         as pct_positive,
  round(100.0 * avg(r.clarity))::int                         as pct_clarity,
  round(100.0 * avg(r.responsiveness) / 2)::int              as pct_responsiveness,
  round(100.0 * avg(r.grading_time) / 2)::int                as pct_grading_time,
  round(100.0 * avg(r.fairness))::int                        as pct_fairness,
  count(*) filter (where r.mode = 'أونلاين')::int            as online_count,
  count(*) filter (where r.mode = 'حضوري')::int              as inperson_count
from reviews r
join professors p on p.id = r.professor_id
join courses    c on c.code = r.course_code
where r.status = 'approved'
group by r.professor_id, p.name, r.course_code, c.name;

-- ---------------------------------------------------------------------
-- الصلاحيات
-- ---------------------------------------------------------------------
revoke all on reviews from anon;
grant select on professors, courses, professor_courses, public_reviews, professor_course_stats to anon, authenticated;
grant select on reviews to authenticated;
grant insert on reports to anon, authenticated;
grant insert, update, delete on professors, courses, professor_courses to authenticated;
grant update, delete on reviews to authenticated;
grant select, delete on reports to authenticated;
grant select on admins to authenticated;
