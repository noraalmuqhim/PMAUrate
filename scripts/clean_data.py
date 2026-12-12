"""
تنظيف ردود Google Form وتحويلها لملف SQL جاهز للرفع على Supabase.

الاستخدام:
    python3 scripts/clean_data.py path/to/responses.xlsx out_dir/

يطلع:
    out_dir/seed.sql            البيانات (لا ترفعينه على GitHub: فيه تعليقات ما انراجعت)
    out_dir/names_review.csv    الأسماء اللي انضمت لبعض أو انحذفت، عشان تراجعينها
    out_dir/skipped_rows.csv    الردود اللي ما قدرنا نحدد مقررها أو دكتورها
"""

import csv
import difflib
import os
import re
import sys
from collections import Counter, defaultdict

import pandas as pd

AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")

CLARITY = {"اتفق": 1, "لا اتفق": 0}
RESP = {"دائمًا": 2, "احيانًا": 1, "لم يتم الرد أبدًا": 0}
GRADING = {"نعم": 2, "احيانًا": 1, "كان متأخر جدًا": 0}
FAIR = {"اتفق": 1, "لا اتفق": 0}
MODE = {"اونلاين (عن بُعد)": "أونلاين", "حضوري في الفرع": "حضوري"}
OVERALL = {"ايجابية": 1, "سلبية": 0}

PREFIX_MAP = {
    "IT": "IT", "CS": "CS", "DS": "DS", "MATH": "MATH", "SCI": "SCI", "ENG": "ENG",
    "ENGLISH": "ENG", "STAT": "STAT", "PHC": "PHC", "BIOL": "BIOL", "HCM": "HCM",
    "ECOM": "ECOM", "ISLM": "ISLM", "ISLAM": "ISLM", "SLM": "ISLM", "ISL": "ISLM",
}


# خطط التخصصات (scripts/plans/*.json): أسماء المقررات الرسمية والتخصصات
PLANS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "plans")
COURSE_NAMES, COURSE_MAJORS = {}, defaultdict(set)
for _f in sorted(os.listdir(PLANS_DIR)):
    if _f.endswith(".json"):
        import json
        _plan = json.load(open(os.path.join(PLANS_DIR, _f), encoding="utf-8"))
        for _code, _name in _plan["courses"].items():
            COURSE_NAMES.setdefault(_code, _name)
            COURSE_MAJORS[_code].add(_plan["major"])
VALID = set(COURSE_NAMES)

# إذا الطالب كتب اسم المادة بدل رمزها: المقررات المحتملة (من الخطط)
KEYWORDS = [
    (r"network\s*man", ["IT363"]), (r"network\s*sec", ["IT478"]), (r"security\s*(&|and)\s*polic", ["IT476"]),
    (r"data\s*struct", ["IT245", "CS240", "DS240"]),
    (r"operating|اوبريتنق", ["IT241", "CS351", "DS351"]),
    (r"data\s*base|داتابيس", ["IT244", "CS350", "DS350"]), (r"curation|كيوريشن", ["DS364"]),
    (r"network", ["IT351", "CS360", "DS360"]),
    (r"project\s*man|بروجكت\s*مانجمنت", ["IT362", "CS480", "DS353"]),
    (r"system\s*analysis", ["IT353", "CS352", "DS361"]), (r"human|\bhci\b", ["IT352", "CS470"]),
    (r"\bweb\b", ["IT361", "CS361", "DS362"]), (r"\bai\b|artificial", ["CS362", "DS363"]),
    (r"architecture|organi[sz]ation", ["IT233", "CS241", "DS243"]), (r"theory of comp", ["CS242"]),
    (r"digital\s*logic|\bdld\b", ["CS231"]), (r"\boop\b|object\s*orient|جافا|java", ["IT232", "CS230", "DS230"]),
    (r"compiler", ["CS477"]), (r"linear\s*algebra", ["MATH251", "MATH151"]),
    (r"technical\s*writ", ["ENG103"]),
    (r"physics\s*2|sci\s*2\b|فيزياء\s*(2|٢)", ["SCI201"]), (r"physics\s*1|sci\s*1\b|فيزياء\s*(1|١)", ["SCI101"]),
]


def keyword_codes(raw):
    s = str(raw or "").lower()
    for pat, codes in KEYWORDS:
        if re.search(pat, s):
            return codes
    return []


# ---------------------------------------------------------------- المقررات
def find_codes(raw):
    s = str(raw or "").translate(AR_DIGITS)
    s = (s.replace("اي تي", "IT ").replace("آي تي", "IT ")
          .replace("سي اس", "CS ").replace("داتا", "DS "))
    codes = []
    for m in re.finditer(r"(?<!\d)(\d{3})\s*(IT|CS|DS)\b", s, re.I):  # 364IT
        codes.append(m.group(2).upper() + m.group(1))
    for m in re.finditer(r"([A-Za-z]{2,7})\s*[-_.:]?\s*(\d{3})(?!\d)", s):
        p = PREFIX_MAP.get(m.group(1).upper())
        if p:
            codes.append(f"{p}{m.group(2)}")
    # اسلام ١ / اسلام 3
    m = re.search(r"(?:اسلام|سلم)\s*(\d)\b", s)
    if m:
        codes.append(f"ISLM10{m.group(1)}")
    if re.search(r"فيزياء\s*(2|٢)", str(raw)) or re.search(r"فيزياء2", s):
        codes.append("SCI201")
    elif re.search(r"فيزياء\s*(1)?\b", s):
        codes.append("SCI101")
    seen = []
    for c in codes:
        if c in VALID and c not in seen:  # نتجاهل الرموز اللي مو موجودة في الخطط
            seen.append(c)
    return seen


def bare_numbers(raw):
    s = str(raw or "").translate(AR_DIGITS)
    if re.search(r"[A-Za-z]{2,}\s*[-_.:]?\s*\d{3}", s):
        return []
    return re.findall(r"(?<!\d)(\d{3})(?!\d)", s)


def course_name_hint(raw, code):
    """النص اللي بعد الرمز، مثل 'IT351 Computer Network' ← 'Computer Network'."""
    s = str(raw or "")
    num = code[-3:]
    m = re.search(num + r"\s*[-:/|)]*\s*([A-Za-z][A-Za-z &()]{3,})", s)
    if not m:
        return None
    name = re.split(r"[,+/]| - ", m.group(1))[0].strip(" -()")
    if re.search(r"\b(and|و)\b\s*$", name) or len(name) < 4:
        return None
    return name.title() if name.islower() or name.isupper() else name


# ---------------------------------------------------------------- الأسماء
TITLES = r"^(?:د\s*\.|د\s+|الدكتور[هة]?|الدكتوره|دكتور[هة]?|دكتوره|Dr\.?)\s*"


def clean_name(raw):
    s = re.sub(r"\s+", " ", str(raw or "")).strip()
    s = re.sub(r"\(.*?\)", "", s).strip()
    s = re.sub(r"او العكس.*$", "", s).strip()
    parts = re.split(r"\s*[-|،,]\s*", s)
    arabic = [p for p in parts if re.search(r"[؀-ۿ]", p)]
    latin = [p for p in parts if re.search(r"[A-Za-z]", p) and not re.search(r"[؀-ۿ]", p)]
    if arabic:
        s = max(arabic, key=len)
        s = re.sub(r"[A-Za-z]+", "", s)
    elif len(latin) == 2 and "," in str(raw):
        s = f"{latin[1]} {latin[0]}"  # "Last, First" ← "First Last"
    s = re.sub(TITLES, "", s).strip(" .،,")
    s = re.sub(r"\s+", " ", s)
    if re.fullmatch(r"[A-Za-z .'-]+", s):
        s = " ".join(w.capitalize() for w in s.lower().split())
    return s


# كتابات مختلفة لنفس الدكتور (تحققت منها يدويًا)
ALIASES = {
    "Abo-Ain Tarik": "طارق ابو عين", "Tarik Abo Ain": "طارق ابو عين", "Tarik Abo-ain": "طارق ابو عين",
    "طارق بو عين": "طارق ابو عين", "Afnan Alkharashi": "افنان الخراشي", "Afnan Fattany": "افنان فطاني",
    "Ahlam Abid": "احلام عابد", "Ahmed Algogandi": "احمد القوقندي", "احمد الغوغندي": "احمد القوقندي",
    "Alaa Almagrabi": "علاء المغربي", "علا المغربي": "علاء المغربي", "علاء عمران": "علاء المغربي",
    "علاء عمران المغربي": "علاء المغربي",
    "Alaa Tolah": "آلاء طوله", "الاء توله": "آلاء طوله", "الاء طوله": "آلاء طوله",
    "Amira Ben Rabeh": "أميرة بن رابح", "اميرة رباح": "أميرة بن رابح", "اميره رابح": "أميرة بن رابح",
    "Aoesha Alsobha": "عويشة الصبحي", "Aoesha Alsohba": "عويشة الصبحي", "عويشة الصبحة": "عويشة الصبحي",
    "عويشه": "عويشة الصبحي", "عويشة": "عويشة الصبحي",
    "Ashwak Aldosari": "أشواق الدوسري", "Bader Bin Jaddoa": "بدر بن جدوع", "Basimah Aljhne": "باسمة الجهني",
    "Basmah Almekhled": "بسمة المخلد", "بسمه فهد علي آل مخلد": "بسمة المخلد",
    "Deemah Al Arabiat": "ديمة العربيات", "Deemah Alarabiat": "ديمة العربيات", "ديما العربيات": "ديمة العربيات",
    "ديمة الربيعات": "ديمة العربيات", "Dowlath Fathima": "فاطمة دولاث", "Fathima Dowlath": "فاطمة دولاث",
    "Eman Albader": "ايمان البدر", "Eman Alyahya": "ايمان اليحيى", "Ezaz Md": "Md Ezaz",
    "Fahad Sikander": "فهد سكندر", "Hadab Alotaibi": "هدب العتيبي", "Hamzah Arishi": "حمزة عريشي",
    "عريشة": "حمزة عريشي", "Hanan Alhajiyu": "حنان الحجي", "Haya Alhussin": "هيا الحسين",
    "Hkawaja Tanseem": "تسنيم خواجه", "Khawaja Tasneem": "تسنيم خواجه", "تسنيم خواجا": "تسنيم خواجه",
    "خواجا تسنيم": "تسنيم خواجه", "خواجه تسنيم": "تسنيم خواجه", "علي جافيد": "Javed Ali",
    "Lamxi Upadhyay": "Laxmi Upadhyay", "لاكشمي": "Laxmi Upadhyay", "لاتشمي": "Laxmi Upadhyay",
    "Marahab Alsuliman": "مراحب السليمان", "Mohamed Alotaibi": "محمد العتيبي", "Mohammed Alotaibi": "محمد العتيبي",
    "محم. الرويلي": "محمد الرويلي", "Moner Alsader": "منير الصدر", "Muhammad Ramzan": "محمد رمضان",
    "Muhammed Ramzan": "محمد رمضان", "محمد رمزان": "محمد رمضان", "Nahla Abid": "نهلة عابد",
    "نهلاء عبيد": "نهلة عابد", "نهله عبيد": "نهلة عابد", "Naseem Alrobah": "نسيم الرباح",
    "Nouf Alnajran": "نوف النجران", "Ohud Al Asmari": "عهود الاسمري", "Omar Alaqeeli": "عمر العقيلي",
    "Raed Alsaqor": "رائد الصقور", "رائد الصقوري": "رائد الصقور", "Raniyah Wazirali": "رانيا وزير علي",
    "Ranyah Waziral": "رانيا وزير علي", "رانيا وزير": "رانيا وزير علي", "رانيا وزيرعلي": "رانيا وزير علي",
    "Ravi Shukla": "رافي شوكلا", "Reem Almarashi": "ريم المرعشي", "ريم المراشي": "ريم المرعشي",
    "Saeed Alqarni": "سعيد القرني", "Shayma Nagro": "شيماء ناقرو", "Somayah Hebah": "سمية هبة",
    "Wafa Eid": "وفاء عيد", "Wesam A. Shishah": "وسام شيشة", "Yahya Alhassan": "يحيى الحسن",
    "Zainab Alkudairy": "زينب الخضيري", "Hossam Mobarki": "حسام المباركي",
    "ميرفن الهنديه": "ميرفن ماري", "مرفين ماري": "ميرفن ماري", "ماري ميرفن": "ميرفن ماري", "ميرفين": "ميرفن ماري",
    "لوني شوكت": "شوكت لون", "صايمه لشعري": "صايمة لاشاري", "حسنا القحطاني": "حسناء القحطاني",
    "علاء متولي": "علا متولي", "ثرياء القاسم": "ثريا القاسم", "حمد السفياني": "حامد السفياني",
    "حمزه العبول": "حمزة البعول", "خلود الدعجاني": "خلود الجدعاني", "رائد الحمد /": "رائد الحمد",
    "رابد الحمد": "رائد الحمد", "سعود العصيني": "سعود العصيمي", "عبير الراجخي": "عبير الراجحي",
    "علي ابو عابد حسبي الله": "علي ابو عابد", "حسين الطيار محور الكون": "حسين الطيار",
    "عمر موسئ": "عمر موسى", "فاطمه الخزغل": "فاطمة الخزعل", "فاطمة الخزل": "فاطمة الخزعل",
    "ك سارة التويجري": "سارة التويجري", "مروه المصري": "مروة المصري", "مروى المصري": "مروة المصري",
    "مونا الصالح": "منى الصالح", "نواف حمدانيه": "نواف حمادنة", "هشام العطاش": "هشام العطاس",
    "ابها سينجغ": "ابها سينغ", "أبها سنقه": "ابها سينغ", "Abha Singh": "ابها سينغ",
    "سعيدالشهراني": "سعيد الشهراني", "Abo-ain, Tarik": "طارق ابو عين", "Abo-Ain, Tarik": "طارق ابو عين",
    "Abdulrahman Aldawish": "عبدالرحمن الدويش", "Abdulwahab Alkharashi": "عبدالوهاب الخراشي",
    "Abdulelah Talea": "عبدالاله طالع", "Abdulaziz Al-fayz": "عبدالعزيز الفايز",
    "عبد العزيز الفايز": "عبدالعزيز الفايز", "Abdul Wahab Muzfar": "عبدالوهاب مظفر",
    "بشائر العتيبي": "بشاير العتيبي", "الاء طوله /": "آلاء طوله",
}
# أسماء ما نقدر نحدد صاحبها
DROP = {"خالد ال رده او الرداح", "عٌلا", "أفنان", "افنان", "Math", "عبير", "ايمان", "بشاير", "ابرار",
        "خالد", "بدر", "هيا", "علاء", "الاء", "آلاء", "حجيه", "عيناء", "كاثريك"}


def norm(s):
    s = re.sub(r"[ً-ْـ]", "", s)
    s = re.sub(r"[أإآ]", "ا", s).replace("ة", "ه").replace("ى", "ي").replace("ؤ", "و")
    s = re.sub(r"\bآل\b|\bال\s", "ال", s)
    s = re.sub(r"عبد\s+ال", "عبدال", s)
    s = re.sub(r"\bابو\s+", "ابو", s)
    return s.lower().strip()


def tokens(s):
    t = norm(s).replace("ء", "").split()
    return [re.sub(r"[اه]$", "", re.sub(r"^ال(?=..)", "", w)) for w in t]


def build_name_groups(names):
    """يجمع كتابات الاسم المختلفة لنفس الشخص."""
    counts = Counter(n for n in names if n and n not in DROP)
    canon = set(ALIASES.values())
    groups = {}  # key -> list of originals
    single = []
    for n in counts:
        t = tokens(n)
        if not t:
            continue
        if len(t) == 1:
            single.append(n)
            continue
        key = (t[0], t[-1])
        groups.setdefault(key, []).append(n)

    # دمج الأخطاء الإملائية البسيطة: نفس الاسم الأول والعائلة قريبة جدًا
    keys = sorted(groups, key=lambda k: -sum(counts[n] for n in groups[k]))
    merged = {}
    for k in keys:
        target = None
        for m in merged:
            if m[0] == k[0] and len(k[1]) >= 4 and difflib.SequenceMatcher(None, m[1], k[1]).ratio() >= 0.85:
                target = m
                break
        if target:
            merged[target] += groups[k]
        else:
            merged[k] = list(groups[k])

    # الاسم الأول بروحه: ينضم بس إذا فيه دكتور واحد بهالاسم
    dropped = []
    for n in single:
        t = tokens(n)[0]
        cands = [k for k in merged if k[0] == t]
        if len(cands) == 1:
            merged[cands[0]].append(n)
        else:
            dropped.append(n)

    mapping, display = {}, {}
    for k, members in merged.items():
        best = max(members, key=lambda n: (counts[n], bool(re.search(r"[؀-ۿ]", n)), len(n)))
        display[k] = best
        for n in members:
            mapping[n] = k
    return mapping, display, merged, dropped, counts


def sql(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int,)):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def main(xlsx, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    sys.path.insert(0, os.path.dirname(__file__))
    from text_filter import check_text  # noqa: E402

    df = pd.read_excel(xlsx)
    df.columns = ["ts", "prof", "course", "clar", "resp", "grade", "fair", "mode", "overall", "note"]
    df["prof_clean"] = df["prof"].map(clean_name).map(lambda n: ALIASES.get(n, n))
    df.loc[df["prof"].astype(str).str.strip().isin(DROP), "prof_clean"] = ""
    mapping, display, merged, dropped, counts = build_name_groups(df["prof_clean"].tolist())

    # أول جولة: المقررات الواضحة
    prof_courses = defaultdict(set)
    rows = []
    for _, r in df.iterrows():
        key = mapping.get(r["prof_clean"])
        codes = find_codes(r["course"])
        rows.append((r, key, codes))
        if key:
            prof_courses[key].update(codes)

    # الجولة الثانية: نحاول نحدد المقرر من رقم بس أو من مقررات الدكتور
    reviews, skipped = [], []
    name_hints = defaultdict(Counter)
    for r, key, codes in rows:
        if not key:
            skipped.append((r, "اسم الدكتور غير واضح"))
            continue
        if not codes:
            known = sorted(prof_courses[key])
            nums = bare_numbers(r["course"])
            guess = [c for c in known if nums and c[-3:] == nums[0]]
            kw = keyword_codes(r["course"])
            kw_known = [c for c in kw if c in known]
            if len(guess) == 1:
                codes = guess
            elif len(kw_known) == 1:
                codes = kw_known
            elif len(kw) == 1:
                codes = kw
            elif len(known) == 1 and not nums:
                codes = known
        if not codes:
            skipped.append((r, "المقرر غير واضح"))
            continue
        for c in codes:
            prof_courses[key].add(c)
            h = course_name_hint(r["course"], c)
            if h:
                name_hints[c][h] += 1

        def pick(m, v):
            return m.get(str(v).strip()) if pd.notna(v) else None

        comment = str(r["note"]).strip() if pd.notna(r["note"]) else None
        if comment and len(comment) > 600:
            comment = comment[:597] + "..."
        if comment and len(re.sub(r"[\W_]", "", comment)) < 3:
            comment = None
        reviews.append({
            "prof": key,
            "course": codes[0],
            "clarity": pick(CLARITY, r["clar"]),
            "responsiveness": pick(RESP, r["resp"]),
            "grading_time": pick(GRADING, r["grade"]),
            "fairness": pick(FAIR, r["fair"]),
            "overall": pick(OVERALL, r["overall"]),
            "mode": pick(MODE, r["mode"]),
            "comment": comment,
            "flagged": bool(comment and check_text(comment)),
            "month": pd.Timestamp(r["ts"]).strftime("%Y-%m-01"),
        })

    reviews = [x for x in reviews if x["overall"] is not None]
    used_profs = sorted({x["prof"] for x in reviews} | {k for k in prof_courses if prof_courses[k]},
                        key=lambda k: display[k])
    all_courses = sorted({c for k in used_profs for c in prof_courses[k]})

    lines = [
        "-- PMAUrate: البيانات الأولية من ردود Google Form",
        "-- الصقيه في Supabase ← SQL Editor بعد schema.sql واضغطي Run",
        "begin;",
        "",
    ]
    # المقررات
    vals = []
    for c in all_courses:
        majors = "array[" + ", ".join(sql(m) for m in sorted(COURSE_MAJORS[c])) + "]::text[]"
        vals.append(f"({sql(c)}, {sql(COURSE_NAMES.get(c))}, {majors})")
    lines.append("insert into courses (code, name, majors) values\n" + ",\n".join(vals)
                 + "\non conflict (code) do update set name = excluded.name, majors = excluded.majors;")

    # الدكاترة بأرقام ثابتة عشان الملف يصير أصغر
    pid = {k: i + 1 for i, k in enumerate(used_profs)}
    lines.append("insert into professors (id, name) overriding system value values\n"
                 + ",\n".join(f"({pid[k]}, {sql(display[k])})" for k in used_profs) + ";")
    lines.append("select setval(pg_get_serial_sequence('professors', 'id'), (select max(id) from professors));")

    lines.append("insert into professor_courses (professor_id, course_code) values\n"
                 + ",\n".join(f"({pid[k]}, {sql(c)})" for k in used_profs for c in sorted(prof_courses[k])) + ";")

    cols = ("clarity", "responsiveness", "grading_time", "fairness", "overall", "mode")
    rows_sql = []
    for x in reviews:
        v = ", ".join(sql(x[c]) for c in cols)
        rows_sql.append(f"({pid[x['prof']]}, {sql(x['course'])}, {v}, {sql(x['comment'])}, {sql(x['flagged'])}, "
                        f"{sql(x['month'])})")
    lines.append("insert into reviews (professor_id, course_code, clarity, responsiveness, grading_time, fairness, "
                 "overall, mode, comment, flagged, created_at, status, source)\n"
                 "select professor_id, course_code, clarity::smallint, responsiveness::smallint, grading_time::smallint, "
                 "fairness::smallint, overall::smallint, mode, comment, flagged::boolean, created_at::timestamptz, "
                 "'approved', 'form' from (values\n" + ",\n".join(rows_sql)
                 + "\n) v(professor_id, course_code, clarity, responsiveness, grading_time, fairness, overall, mode, "
                 "comment, flagged, created_at);")
    lines += ["", "commit;", ""]
    with open(os.path.join(out_dir, "seed.sql"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    with open(os.path.join(out_dir, "names_review.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["الاسم المعتمد", "الكتابات اللي انضمت له", "عدد الردود"])
        for k in sorted(merged, key=lambda k: display[k]):
            members = merged[k]
            w.writerow([display[k], " | ".join(sorted(set(members))), sum(counts[n] for n in members)])
        for n in dropped:
            w.writerow(["(انحذف: اسم أول بس ويحتمل أكثر من دكتور)", n, counts[n]])

    with open(os.path.join(out_dir, "skipped_rows.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["السبب", "الدكتور كما كُتب", "المقرر كما كُتب"])
        for r, why in skipped:
            w.writerow([why, r["prof"], r["course"]])

    print(f"reviews={len(reviews)} skipped={len(skipped)} professors={len(used_profs)} courses={len(all_courses)}")
    print(f"comments={sum(1 for x in reviews if x['comment'])} flagged={sum(1 for x in reviews if x['flagged'])}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
