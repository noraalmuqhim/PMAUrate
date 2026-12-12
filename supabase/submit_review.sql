-- =====================================================================
-- استقبال التقييمات الجديدة من الموقع مباشرة (بدون سيرفر)
-- الدالة تتحقق من المدخلات، وتفلتر التعليق، وتحد عدد التقييمات، وتحفظه pending
-- =====================================================================

-- الكلمات الممنوعة (تقدرين تضيفين عليها من Table Editor)
create table if not exists bad_words (word text primary key);
alter table bad_words enable row level security;
revoke all on bad_words from anon, authenticated;

create or replace function normalize_ar(t text) returns text
language sql immutable as $$
  select regexp_replace(
           translate(
             regexp_replace(lower(coalesce(t, '')), '[ًٌٍَُِّْـ]', '', 'g'),
             'أإآةى٠١٢٣٤٥٦٧٨٩', 'اااهي0123456789'),
           '(.)\1{2,}', '\1', 'g');
$$;

insert into bad_words (word)
select normalize_ar(w) from unnest(array[
  'غبي','غبيه','حمار','حماره','كلب','كلبه','تافه','تافهه','حقير','حقيره','وسخ','وسخه','زباله',
  'حيوان','حيوانه','منحط','منحطه','قذر','قذره','يلعن','ملعون','ملعونه','خرا','خرى','سافل','سافله',
  'واطي','واطيه','معفن','معفنه','متخلف','متخلفه','اهبل','هبله','نذل','نذله','كذاب','كذابه',
  'stupid','idiot','dumb','fuck','fucking','shit','bitch','moron','trash','loser'
]) w
on conflict do nothing;

create or replace function check_comment(c text) returns text
language plpgsql stable security definer set search_path = public as $$
declare
  n text := normalize_ar(c);
  tok text;
  p text;
begin
  if c is null or btrim(c) = '' then return null; end if;
  foreach tok in array regexp_split_to_array(n, '[^a-zء-ي]+') loop
    continue when tok = '';
    if exists (select 1 from bad_words where word = tok) then
      return 'التعليق فيه كلمات غير لائقة، عدّله لو سمحت.';
    end if;
    foreach p in array array['وال','بال','فال','لل','ال','يا','و','ف','ب'] loop
      if left(tok, length(p)) = p and exists (select 1 from bad_words where word = substr(tok, length(p) + 1)) then
        return 'التعليق فيه كلمات غير لائقة، عدّله لو سمحت.';
      end if;
    end loop;
  end loop;
  if n ~ '\d[\d\s-]{6,}\d' or n ~ '[^\s@]+@[^\s@]+\.[^\s@]+' or n ~ '(^|\s)@\w{3,}'
     or n ~ '(https?://|www\.|t\.me|wa\.me)' or n ~ '(سناب|واتس|تيليجرام|تلقرام|تليقرام|انستا)' then
    return 'لا تكتب أرقام أو إيميلات أو حسابات أو روابط في التعليق.';
  end if;
  return null;
end $$;

create or replace function submit_review(
  p_professor_id bigint, p_course_code text, p_overall int,
  p_clarity int default null, p_responsiveness int default null,
  p_grading_time int default null, p_fairness int default null,
  p_mode text default null, p_comment text default null
) returns json
language plpgsql volatile security definer set search_path = public as $$
declare
  hdr json := coalesce(nullif(current_setting('request.headers', true), '')::json, '{}'::json);
  ip text := coalesce(hdr->>'cf-connecting-ip', hdr->>'x-real-ip',
                      btrim(split_part(coalesce(hdr->>'x-forwarded-for', ''), ',', 1)));
  v_hash text;
  recent int;
  err text;
  code text := upper(regexp_replace(coalesce(p_course_code, ''), '\s', '', 'g'));
  cmt text := nullif(btrim(coalesce(p_comment, '')), '');
begin
  if p_overall is null or p_overall not in (0, 1) then
    return json_build_object('error', 'جاوب على سؤال التجربة بشكل عام على الأقل.');
  end if;
  if (p_clarity is not null and p_clarity not in (0, 1))
     or (p_fairness is not null and p_fairness not in (0, 1))
     or (p_responsiveness is not null and p_responsiveness not between 0 and 2)
     or (p_grading_time is not null and p_grading_time not between 0 and 2)
     or (p_mode is not null and p_mode not in ('حضوري', 'أونلاين')) then
    return json_build_object('error', 'فيه إجابة غير صحيحة.');
  end if;
  if not exists (select 1 from professor_courses where professor_id = p_professor_id and course_code = code) then
    return json_build_object('error', 'هذا الدكتور غير مرتبط بهذا المقرر.');
  end if;
  if char_length(cmt) > 600 then
    return json_build_object('error', 'التعليق أطول من ٦٠٠ حرف.');
  end if;
  err := check_comment(cmt);
  if err is not null then
    return json_build_object('error', err);
  end if;

  -- حد عدد التقييمات: ٥ بالساعة لنفس الشبكة، و٢٠٠ بالساعة للموقع كامل
  if coalesce(ip, '') <> '' then
    v_hash := encode(extensions.digest(ip || 'pmaurate-salt', 'sha256'), 'hex');
    select count(*) into recent from submissions where ip_hash = v_hash
      and created_at > now() - interval '1 hour';
    if recent >= 5 then
      return json_build_object('error', 'وصلت الحد المسموح من التقييمات، جرّب بعد ساعة.');
    end if;
  end if;
  select count(*) into recent from submissions where created_at > now() - interval '1 hour';
  if recent >= 200 then
    return json_build_object('error', 'الموقع عليه ضغط، جرّب بعد شوي.');
  end if;

  insert into reviews (professor_id, course_code, clarity, responsiveness, grading_time, fairness,
                       overall, mode, comment, status, comment_status, source)
  values (p_professor_id, code, p_clarity, p_responsiveness, p_grading_time, p_fairness,
          p_overall, p_mode, cmt, 'pending', 'pending', 'site');
  insert into submissions (ip_hash) values (coalesce(v_hash, 'unknown'));
  return json_build_object('ok', true);
end $$;

revoke all on function submit_review(bigint, text, int, int, int, int, int, text, text) from public;
grant execute on function submit_review(bigint, text, int, int, int, int, int, text, text) to anon, authenticated;
revoke all on function check_comment(text) from public, anon, authenticated;
