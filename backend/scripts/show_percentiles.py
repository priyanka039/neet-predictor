"""Report percentile backfill coverage + sample rows."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pipeline.db import get_connection

c = get_connection()

total = c.execute("SELECT COUNT(*) FROM cutoffs").fetchone()[0]
both = c.execute(
    "SELECT COUNT(*) FROM cutoffs "
    "WHERE normalized_percentile IS NOT NULL AND category_percentile IS NOT NULL"
).fetchone()[0]
norm_only = c.execute(
    "SELECT COUNT(*) FROM cutoffs "
    "WHERE normalized_percentile IS NOT NULL AND category_percentile IS NULL"
).fetchone()[0]
norm_null = c.execute(
    "SELECT COUNT(*) FROM cutoffs WHERE normalized_percentile IS NULL"
).fetchone()[0]

print("=== ROW COUNTS ===")
print(f"total cutoffs:              {total}")
print(f"both percentiles:           {both}")
print(f"normalized only (cat NULL): {norm_only}")
print(f"normalized NULL:            {norm_null}")

if norm_null:
    print("\n=== normalized_percentile NULL breakdown ===")
    for r in c.execute("""
        SELECT year, category, COUNT(*) n,
               MIN(closing_rank) min_r, MAX(closing_rank) max_r
        FROM cutoffs WHERE normalized_percentile IS NULL
        GROUP BY year, category ORDER BY n DESC
    """).fetchall():
        print(f"  y{r['year']} {r['category']:8s} n={r['n']}  "
              f"closing_rank {r['min_r']}-{r['max_r']}")

print("\n=== category_percentile NULL (normalized IS set) by category ===")
for r in c.execute("""
    SELECT category, COUNT(*) n FROM cutoffs
    WHERE normalized_percentile IS NOT NULL AND category_percentile IS NULL
    GROUP BY category ORDER BY n DESC
""").fetchall():
    print(f"  {r['category']:8s}  {r['n']}")

print("\n=== SAMPLE: AIIMS Delhi MBBS UR Open Seat ===")
for r in c.execute("""
    SELECT year, category, closing_rank, normalized_percentile, category_percentile
    FROM cutoffs WHERE college_name LIKE '%AIIMS, New Delhi%'
      AND course='MBBS' AND category='UR' AND quota_type LIKE '%Open%'
    ORDER BY year
""").fetchall():
    cat = r["category_percentile"]
    cat_s = f"{cat:.4f}" if cat is not None else "NULL"
    print(f"  y{r['year']} close={r['closing_rank']:>6}  "
          f"norm={r['normalized_percentile']:.4f}  cat={cat_s}")

print("\n=== SAMPLE: top normalized_percentile (competitive MBBS) ===")
for r in c.execute("""
    SELECT substr(college_name,1,42) col, year, category, closing_rank,
           normalized_percentile, category_percentile
    FROM cutoffs
    WHERE normalized_percentile IS NOT NULL AND category_percentile IS NOT NULL
      AND course='MBBS'
    ORDER BY normalized_percentile DESC
    LIMIT 8
""").fetchall():
    print(f"  {r['col']:42s} y{r['year']} {r['category']:6s} "
          f"close={r['closing_rank']:>7}  norm={r['normalized_percentile']:8.4f}  "
          f"cat={r['category_percentile']:8.4f}")

print("\n=== SAMPLE: mid-tier (norm ~90%) ===")
for r in c.execute("""
    SELECT substr(college_name,1,42) col, year, category, closing_rank,
           normalized_percentile, category_percentile
    FROM cutoffs
    WHERE normalized_percentile BETWEEN 88 AND 92 AND course='MBBS'
    ORDER BY normalized_percentile
    LIMIT 6
""").fetchall():
    cat = r["category_percentile"]
    cat_s = f"{cat:.4f}" if cat else "NULL"
    print(f"  {r['col']:42s} y{r['year']} {r['category']:6s} "
          f"close={r['closing_rank']:>7}  norm={r['normalized_percentile']:8.4f}  cat={cat_s}")

print("\n=== SAMPLE: normalized only (PwD — category percentile still computed?) ===")
for r in c.execute("""
    SELECT substr(college_name,1,38) col, year, category, closing_rank,
           normalized_percentile, category_percentile
    FROM cutoffs
    WHERE normalized_percentile IS NOT NULL AND category_percentile IS NULL
    LIMIT 8
""").fetchall():
    print(f"  {r['col']:38s} y{r['year']} {r['category']:8s} "
          f"close={r['closing_rank']:>7}  norm={r['normalized_percentile']:8.4f}  cat=NULL")

if norm_null:
    print("\n=== SAMPLE: normalized_percentile NULL ===")
    for r in c.execute("""
        SELECT substr(college_name,1,38) col, year, category, closing_rank
        FROM cutoffs WHERE normalized_percentile IS NULL LIMIT 10
    """).fetchall():
        print(f"  {r['col']:38s} y{r['year']} {r['category']:8s} close={r['closing_rank']}")

print("\n=== WHY category_percentile NULL (rank vs qualifier pool) ===")
for r in c.execute("""
    SELECT cu.category, cu.year, COUNT(*) n,
           MIN(cu.closing_rank) min_rank,
           q.total_qualified pool
    FROM cutoffs cu
    JOIN qualifiers q ON q.year = cu.year
      AND q.category = CASE cu.category
        WHEN 'UR' THEN 'General' WHEN 'OBC' THEN 'OBC' WHEN 'SC' THEN 'SC'
        WHEN 'ST' THEN 'ST' WHEN 'EWS' THEN 'EWS'
        WHEN 'UR-PwD' THEN 'UR/EWS-PH' WHEN 'OBC-PwD' THEN 'OBC-PH'
        WHEN 'SC-PwD' THEN 'SC-PH' WHEN 'ST-PwD' THEN 'ST-PH'
      END
    WHERE cu.category_percentile IS NULL AND cu.normalized_percentile IS NOT NULL
    GROUP BY cu.category, cu.year, q.total_qualified
    ORDER BY n DESC LIMIT 12
""").fetchall():
    print(f"  {r['category']:8s} y{r['year']}  n={r['n']:4d}  "
          f"closing_rank min={r['min_rank']:>7}  qualifier_pool={r['pool']}  "
          f"(rank > pool -> NULL)")

c.close()
