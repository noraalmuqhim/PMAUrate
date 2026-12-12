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
  code  text primary key check (code ~ '^[A-Z]{2,5}[0-9]{3}[A-Z]?$'),
  name  text
);

-- مين يدرّس أي مقرر
create table if not exists professor_courses (
  professor_id  bigint not null references professors(id) on delete cascade,
  course_code   text   not null references courses(code)  on delete cascade,
  primary key (professor_id, course_code)
);

-- التقييمات (كلها تبدأ pending وما تنعرض إلا بعد موافقة الأدمن)
create table if not exists reviews (
  id              bigint generated always as identity primary key,
  professor_id    bigint not null references professors(id) on delete cascade,
  course_code     text   not null references courses(code)  on delete cascade,
  clarity         smallint check (clarity        between 1 and 5),  -- وضوح الشرح
  responsiveness  smallint check (responsiveness between 1 and 5),  -- التجاوب على الإيميل
  grading_time    smallint check (grading_time   between 1 and 5),  -- رصد الدرجات بوقت مناسب
  fairness        smallint check (fairness       between 1 and 5),  -- عدالة التصحيح
  overall         smallint not null check (overall between 1 and 5),-- التجربة العامة
  mode            text check (mode in ('حضوري', 'أونلاين')),
  comment         text check (char_length(comment) <= 600),
  status          text not null default 'pending'
                  check (status in ('pending', 'approved', 'rejected')),
  source          text not null default 'site',   -- site أو form (البيانات القديمة)
  created_at      timestamptz not null default now()
);
create index if not exists reviews_prof_idx   on reviews (professor_id, status);
create index if not exists reviews_course_idx on reviews (course_code, status);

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

-- الكل يشوف التقييمات المعتمدة بس، والأدمن يشوف الكل ويعتمد ويحذف
-- (إضافة تقييم جديد تصير من خلال /api/submit فقط، مو مباشرة)
create policy "public read approved" on reviews for select using (status = 'approved' or is_admin());
create policy "admin update reviews" on reviews for update using (is_admin()) with check (is_admin());
create policy "admin delete reviews" on reviews for delete using (is_admin());

-- أي أحد يقدر يبلّغ، والأدمن بس يشوف البلاغات
create policy "anyone can report" on reports for insert with check (true);
create policy "admin read reports" on reports for select using (is_admin());
create policy "admin delete reports" on reports for delete using (is_admin());

create policy "admin read admins" on admins for select using (is_admin());
-- submissions: بدون أي policy = محد يوصل لها إلا السيرفر

-- ---------------------------------------------------------------------
-- إحصائيات كل دكتور في كل مقرر (من التقييمات المعتمدة فقط)
-- ---------------------------------------------------------------------
create or replace view professor_course_stats with (security_invoker = true) as
select
  r.professor_id,
  p.name                          as professor_name,
  r.course_code,
  c.name                          as course_name,
  count(*)::int                   as review_count,
  round(avg(r.overall), 1)        as avg_overall,
  round(avg(r.clarity), 1)        as avg_clarity,
  round(avg(r.responsiveness), 1) as avg_responsiveness,
  round(avg(r.grading_time), 1)   as avg_grading_time,
  round(avg(r.fairness), 1)       as avg_fairness
from reviews r
join professors p on p.id = r.professor_id
join courses    c on c.code = r.course_code
where r.status = 'approved'
group by r.professor_id, p.name, r.course_code, c.name;

-- ---------------------------------------------------------------------
-- الصلاحيات
-- ---------------------------------------------------------------------
grant select on professors, courses, professor_courses, reviews, professor_course_stats to anon, authenticated;
grant insert on reports to anon, authenticated;
grant insert, update, delete on professors, courses, professor_courses to authenticated;
grant update, delete on reviews to authenticated;
grant select, delete on reports to authenticated;
grant select on admins to authenticated;
