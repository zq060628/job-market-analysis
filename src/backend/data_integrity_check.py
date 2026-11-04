#!/usr/bin/env python3
"""
Comprehensive Data Integrity Check for db_spark_job_b.employment table
Connects to MySQL at 127.0.0.1:3306, user=root, password=''
"""

import os
import pymysql
import json
import sys
from collections import Counter

# --- Database connection (from environment variables) ---
try:
    conn = pymysql.connect(
        host=os.environ.get('DB_HOST', '127.0.0.1'),
        port=int(os.environ.get('DB_PORT', '3306')),
        user=os.environ.get('DB_USER', 'root'),
        password=os.environ.get('DB_PASSWORD', ''),
        database=os.environ.get('DB_NAME', 'db_spark_job_b'),
        charset='utf8mb4',
        connect_timeout=10
    )
    cursor = conn.cursor()
    print("Connected to MySQL successfully.\n")
except Exception as e:
    print(f"FATAL: Could not connect to MySQL: {e}")
    sys.exit(1)

# --- Helper: run a query and return single-value result ---
def query_one(sql, *params):
    cursor.execute(sql, params)
    row = cursor.fetchone()
    return row[0] if row else None

# --- Helper: run a query and return all rows ---
def query_all(sql, *params):
    cursor.execute(sql, params)
    return cursor.fetchall()

# ============================================================
# 1. Count total active jobs, total cities, total companies
# ============================================================
print("=" * 60)
print("1. BASIC COUNTS")
print("=" * 60)

total_jobs = query_one("SELECT COUNT(*) FROM employment")
total_cities = query_one("SELECT COUNT(DISTINCT city) FROM employment")
total_companies = query_one("SELECT COUNT(DISTINCT company) FROM employment")

print(f"  Total jobs:      {total_jobs}")
print(f"  Total cities:    {total_cities}")
print(f"  Total companies: {total_companies}")

# ============================================================
# 2. Check for NULL in ANY field
# ============================================================
print("\n" + "=" * 60)
print("2. NULL VALUE CHECKS")
print("=" * 60)

null_fields = {
    'min_salary':    "SELECT COUNT(*) FROM employment WHERE min_salary IS NULL",
    'max_salary':    "SELECT COUNT(*) FROM employment WHERE max_salary IS NULL",
    'avg_salary':    "SELECT COUNT(*) FROM employment WHERE avg_salary IS NULL",
    'name':          "SELECT COUNT(*) FROM employment WHERE name IS NULL",
    'company':       "SELECT COUNT(*) FROM employment WHERE company IS NULL",
    'city':          "SELECT COUNT(*) FROM employment WHERE city IS NULL",
    'education':     "SELECT COUNT(*) FROM employment WHERE education IS NULL",
    'experience':    "SELECT COUNT(*) FROM employment WHERE experience IS NULL",
    'industry_category': "SELECT COUNT(*) FROM employment WHERE industry_category IS NULL",
}

null_results = {}
for field, sql in null_fields.items():
    cnt = query_one(sql)
    null_results[field] = cnt
    status = "OK" if cnt == 0 else f"*** PROBLEM: {cnt} NULLs ***"
    print(f"  {field:25s}: {cnt:6d} NULLs  {status}")

# ============================================================
# 3. Check for empty strings in critical fields
# ============================================================
print("\n" + "=" * 60)
print("3. EMPTY STRING CHECKS (name, company, city)")
print("=" * 60)

empty_fields = {
    'name':    "SELECT COUNT(*) FROM employment WHERE name = ''",
    'company': "SELECT COUNT(*) FROM employment WHERE company = ''",
    'city':    "SELECT COUNT(*) FROM employment WHERE city = ''",
}

empty_results = {}
for field, sql in empty_fields.items():
    cnt = query_one(sql)
    empty_results[field] = cnt
    status = "OK" if cnt == 0 else f"*** PROBLEM: {cnt} empty ***"
    print(f"  {field:25s}: {cnt:6d} empty  {status}")

# ============================================================
# 4. Check min_salary < 2000 (below minimum wage threshold)
# ============================================================
print("\n" + "=" * 60)
print("4. MIN_SALARY BELOW 2000")
print("=" * 60)

cnt_min_below_2000 = query_one("SELECT COUNT(*) FROM employment WHERE min_salary IS NOT NULL AND min_salary < 2000")
print(f"  Jobs with min_salary < 2000: {cnt_min_below_2000}")

if cnt_min_below_2000 > 0:
    rows = query_all("SELECT name, company, min_salary FROM employment WHERE min_salary IS NOT NULL AND min_salary < 2000 LIMIT 10")
    print("  Sample (name, company, min_salary):")
    for r in rows:
        print(f"    {r[0][:40]:40s} | {r[1][:30]:30s} | {r[2]}")

# ============================================================
# 5. Check max_salary < min_salary
# ============================================================
print("\n" + "=" * 60)
print("5. MAX_SALARY < MIN_SALARY")
print("=" * 60)

cnt_max_lt_min = query_one(
    "SELECT COUNT(*) FROM employment "
    "WHERE min_salary IS NOT NULL AND max_salary IS NOT NULL "
    "AND max_salary < min_salary"
)
print(f"  Jobs with max_salary < min_salary: {cnt_max_lt_min}")

if cnt_max_lt_min > 0:
    rows = query_all(
        "SELECT name, company, min_salary, max_salary FROM employment "
        "WHERE min_salary IS NOT NULL AND max_salary IS NOT NULL "
        "AND max_salary < min_salary LIMIT 10"
    )
    print("  Sample (name, company, min, max):")
    for r in rows:
        print(f"    {r[0][:40]:40s} | {r[1][:30]:30s} | min={r[2]} max={r[3]}")

# ============================================================
# 6. Check avg_salary NOT approximately (min+max)/2 (allow 1%)
# ============================================================
print("\n" + "=" * 60)
print("6. AVG_SALARY NOT MIDPOINT (1% tolerance)")
print("=" * 60)

cnt_avg_not_midpoint = query_one(
    "SELECT COUNT(*) FROM employment "
    "WHERE min_salary IS NOT NULL AND max_salary IS NOT NULL AND avg_salary IS NOT NULL "
    "AND min_salary > 0 AND max_salary > 0 "
    "AND ABS(avg_salary - (min_salary + max_salary) / 2.0) > (min_salary + max_salary) / 200.0"
)
print(f"  Jobs with avg_salary deviating >1% from midpoint: {cnt_avg_not_midpoint}")

if cnt_avg_not_midpoint > 0:
    rows = query_all(
        "SELECT name, company, min_salary, max_salary, avg_salary, "
        "ROUND(ABS(avg_salary - (min_salary + max_salary) / 2.0) / ((min_salary + max_salary) / 2.0) * 100, 2) AS pct_dev "
        "FROM employment "
        "WHERE min_salary IS NOT NULL AND max_salary IS NOT NULL AND avg_salary IS NOT NULL "
        "AND min_salary > 0 AND max_salary > 0 "
        "AND ABS(avg_salary - (min_salary + max_salary) / 2.0) > (min_salary + max_salary) / 200.0 "
        "ORDER BY pct_dev DESC LIMIT 10"
    )
    print("  Top 10 deviations (name, company, min, max, avg, pct_dev):")
    for r in rows:
        print(f"    {r[0][:35]:35s} | {r[1][:25]:25s} | min={r[2]:>6} max={r[3]:>6} avg={r[4]:>6} dev={r[5]:.2f}%")

# ============================================================
# 7. Check excluded keywords
# ============================================================
print("\n" + "=" * 60)
print("7. EXCLUDED KEYWORDS IN NAME")
print("=" * 60)

excluded_keywords = ['实习', '实习生', 'intern', '兼职', '临时', '短期', '小时工', '暑假', '寒假']
excluded_counts = {}

for kw in excluded_keywords:
    cnt = query_one("SELECT COUNT(*) FROM employment WHERE name LIKE %s", f"%{kw}%")
    excluded_counts[kw] = cnt
    status = "OK" if cnt == 0 else f"*** PROBLEM: {cnt} found ***"
    print(f"  '{kw:12s}': {cnt:6d}  {status}")

# Aggregate counts
cnt_intern_total = excluded_counts['实习'] + excluded_counts['实习生'] + excluded_counts['intern']
cnt_parttime_total = excluded_counts['兼职'] + excluded_counts['临时'] + excluded_counts['短期'] + excluded_counts['小时工']
cnt_other_total = excluded_counts['暑假'] + excluded_counts['寒假']

# Get sample names for any keyword with hits
sample_names = []
for kw in excluded_keywords:
    if excluded_counts[kw] > 0:
        rows = query_all(
            "SELECT DISTINCT name FROM employment WHERE name LIKE %s LIMIT 5",
            f"%{kw}%"
        )
        for r in rows:
            if r[0] not in sample_names:
                sample_names.append(r[0])
                if len(sample_names) >= 20:
                    break
    if len(sample_names) >= 20:
        break

print(f"\n  Summary: intern-related={cnt_intern_total}, part-time-related={cnt_parttime_total}, other={cnt_other_total}")
if sample_names:
    print(f"  Sample job names containing excluded keywords:")
    for n in sample_names:
        print(f"    - {n}")

# ============================================================
# 8. Check duplicate (name, company, city) combinations
# ============================================================
print("\n" + "=" * 60)
print("8. DUPLICATE (name, company, city) COMBINATIONS")
print("=" * 60)

# Count exact duplicates
cnt_exact_dupes = query_one(
    "SELECT COUNT(*) FROM ("
    "  SELECT name, company, city, COUNT(*) AS cnt "
    "  FROM employment "
    "  WHERE name IS NOT NULL AND company IS NOT NULL AND city IS NOT NULL "
    "  AND name != '' AND company != '' AND city != '' "
    "  GROUP BY name, company, city HAVING cnt > 1"
    ") AS dupes"
)

# Total duplicate rows (extra rows beyond the first)
total_dupe_rows = query_one(
    "SELECT COALESCE(SUM(cnt - 1), 0) FROM ("
    "  SELECT name, company, city, COUNT(*) AS cnt "
    "  FROM employment "
    "  WHERE name IS NOT NULL AND company IS NOT NULL AND city IS NOT NULL "
    "  AND name != '' AND company != '' AND city != '' "
    "  GROUP BY name, company, city HAVING cnt > 1"
    ") AS dupes"
)

print(f"  Distinct duplicate (name, company, city) groups: {cnt_exact_dupes}")
print(f"  Total extra duplicate rows: {total_dupe_rows}")

if cnt_exact_dupes > 0:
    rows = query_all(
        "SELECT name, company, city, COUNT(*) AS cnt "
        "FROM employment "
        "WHERE name IS NOT NULL AND company IS NOT NULL AND city IS NOT NULL "
        "AND name != '' AND company != '' AND city != '' "
        "GROUP BY name, company, city HAVING cnt > 1 "
        "ORDER BY cnt DESC LIMIT 15"
    )
    print("  Top duplicate groups (name, company, city, count):")
    sample_dupes = []
    for r in rows:
        sample_dupes.append(f"{r[0][:30]} | {r[1][:25]} | {r[2][:15]} | x{r[3]}")
        print(f"    {r[0][:30]:30s} | {r[1][:25]:25s} | {r[2]:15s} | x{r[3]}")
else:
    sample_dupes = []

# ============================================================
# 9. Check data_source field values and counts
# ============================================================
print("\n" + "=" * 60)
print("9. DATA_SOURCE FIELD ANALYSIS")
print("=" * 60)

data_sources = query_all(
    "SELECT data_source, COUNT(*) AS cnt FROM employment GROUP BY data_source ORDER BY cnt DESC"
)
data_source_dict = {}
for row in data_sources:
    src = row[0] if row[0] is not None else "NULL"
    data_source_dict[src] = row[1]
    print(f"  {str(src):30s}: {row[1]:6d}")

null_data_source = query_one("SELECT COUNT(*) FROM employment WHERE data_source IS NULL")
if null_data_source > 0:
    data_source_dict["NULL"] = null_data_source

# ============================================================
# 10. Check education field has ONLY valid values
# ============================================================
print("\n" + "=" * 60)
print("10. EDUCATION FIELD VALIDATION")
print("=" * 60)

valid_education_values = [
    '学历不限', '初中及以下', '中专/中技', '高中', '大专', '本科', '硕士', '博士'
]

# Get all distinct education values
edu_values = query_all("SELECT DISTINCT education FROM employment")
all_edu = [r[0] for r in edu_values]

print(f"  Valid education values: {valid_education_values}")
print(f"  Found in database:")
valid_count = 0
invalid_values = []
for v in all_edu:
    if v is None:
        invalid_values.append(("NULL", null_results.get('education', 0)))
        print(f"    NULL")
    elif v == '':
        invalid_values.append(("'' (empty)", query_one("SELECT COUNT(*) FROM employment WHERE education = ''")))
        print(f"    '' (empty string)")
    elif v in valid_education_values:
        valid_count += 1
        cnt = query_one("SELECT COUNT(*) FROM employment WHERE education = %s", v)
        print(f"    {v}: {cnt} rows [VALID]")
    else:
        cnt = query_one("SELECT COUNT(*) FROM employment WHERE education = %s", v)
        invalid_values.append((v, cnt))
        print(f"    {v}: {cnt} rows [INVALID]")

education_total_valid = sum(
    query_one("SELECT COUNT(*) FROM employment WHERE education = %s", v) or 0
    for v in valid_education_values
)
print(f"\n  Total rows with valid education: {education_total_valid}")
print(f"  Invalid education values found: {len(invalid_values)}")
if invalid_values:
    print(f"  Invalid list: {invalid_values}")

# ============================================================
# SUMMARY
# ============================================================
print("\n" + "=" * 60)
print("SUMMARY OF ALL ISSUES FOUND")
print("=" * 60)

issues = []

if any(v > 0 for v in null_results.values()):
    bad_nulls = {k: v for k, v in null_results.items() if v > 0}
    issues.append(f"NULL values in fields: {bad_nulls}")

if any(v > 0 for v in empty_results.values()):
    bad_empty = {k: v for k, v in empty_results.items() if v > 0}
    issues.append(f"Empty strings in fields: {bad_empty}")

if cnt_min_below_2000 > 0:
    issues.append(f"{cnt_min_below_2000} jobs with min_salary < 2000")

if cnt_max_lt_min > 0:
    issues.append(f"{cnt_max_lt_min} jobs with max_salary < min_salary")

if cnt_avg_not_midpoint > 0:
    issues.append(f"{cnt_avg_not_midpoint} jobs with avg_salary not the midpoint of min/max (1% tolerance)")

excluded_total = sum(excluded_counts.values())
if excluded_total > 0:
    issues.append(f"{excluded_total} jobs contain excluded keywords (intern, part-time, seasonal)")

if cnt_exact_dupes > 0:
    issues.append(f"{cnt_exact_dupes} duplicate (name, company, city) groups ({total_dupe_rows} extra rows)")

if invalid_values:
    issues.append(f"{len(invalid_values)} invalid education values: {invalid_values}")

if not issues:
    issues.append("No data integrity issues found!")
else:
    pass  # issues already populated

for i, issue in enumerate(issues, 1):
    print(f"  {i}. {issue}")

# ============================================================
# Build structured output for the caller
# ============================================================
result = {
    "total_jobs": total_jobs,
    "total_cities": total_cities,
    "total_companies": total_companies,
    "null_checks": {
        "null_min_salary":    null_results['min_salary'],
        "null_max_salary":    null_results['max_salary'],
        "null_avg_salary":    null_results['avg_salary'],
        "null_name":          null_results['name'],
        "null_company":       null_results['company'],
        "null_city":          null_results['city'],
        "null_education":     null_results['education'],
        "null_experience":    null_results['experience'],
        "null_industry":      null_results['industry_category'],
    },
    "empty_checks": {
        "empty_name":    empty_results['name'],
        "empty_company": empty_results['company'],
        "empty_city":    empty_results['city'],
    },
    "salary_issues": {
        "min_below_2000":    cnt_min_below_2000,
        "max_less_than_min": cnt_max_lt_min,
        "avg_not_midpoint":  cnt_avg_not_midpoint,
    },
    "excluded_keywords_found": {
        "count_intern":   cnt_intern_total,
        "count_parttime": cnt_parttime_total,
        "count_other":    cnt_other_total,
        "sample_names":   sample_names,
    },
    "duplicates": {
        "exact_duplicates": cnt_exact_dupes,
        "sample_duplicates": sample_dupes,
    },
    "data_sources": data_source_dict,
    "education_valid": education_total_valid,
    "data_issues_summary": "; ".join(issues) if issues else "No issues found",
}

print("\n" + "=" * 60)
print("STRUCTURED RESULT (JSON):")
print("=" * 60)
print(json.dumps(result, ensure_ascii=False, indent=2, default=str))

# Clean up
cursor.close()
conn.close()
print("\nDone. Database connection closed.")
