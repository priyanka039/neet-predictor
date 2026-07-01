"""Offline preview: re-normalize every stored raw_name with the CURRENT normalizer
and predict the cross-year merge outcome WITHOUT re-parsing the PDFs.

Reads the distinct raw spellings already captured in college_aliases (both years),
regroups them under the new normalize_college_name, and re-runs the token-subset
fragmentation detector on the predicted keys.
"""
from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipeline.db import get_connection  # noqa: E402
from pipeline.textutil import normalize_college_name  # noqa: E402


def main() -> None:
    conn = get_connection()
    rows = conn.execute(
        "SELECT raw_name, first_seen_year FROM college_aliases"
    ).fetchall()
    conn.close()

    key_to_raws: dict[str, list[str]] = defaultdict(list)
    for r in rows:
        key_to_raws[normalize_college_name(r["raw_name"])].append(r["raw_name"])

    keys = sorted(key_to_raws)
    print(f"distinct raw spellings : {len(rows)}")
    print(f"predicted distinct keys: {len(keys)}  "
          f"(was 569 with previous normalizer)")

    # Subset fragmentation: distinct keys where one token-set is contained in another.
    toks = {k: set(k.split()) for k in keys}
    buckets: dict[str, list[str]] = defaultdict(list)
    for k in keys:
        buckets[" ".join(k.split()[:2])].append(k)

    pairs = []
    for group in buckets.values():
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                a, b = group[i], group[j]
                if toks[a] <= toks[b] or toks[b] <= toks[a]:
                    pairs.append((a, b))

    print(f"\nremaining token-SUBSET pairs: {len(pairs)}")
    for a, b in pairs:
        extra = toks[b] ^ toks[a]
        print(f"  extra={sorted(extra)}")
        print(f"    {a!r}")
        print(f"    {b!r}")

    # Spot checks
    print("\nspot checks:")
    for label, raw in [
        ("KMC Manipal", "Kasturba Medical College, Manipal Univ., Manipal,Madhav Nagar, Manipal, Karnataka, 576104"),
        ("KMC Mangalore", "Kasturba Medical College, Manipal Univ., Mangalore,Light house Hill Road, Mangalore, Karnataka, 575001"),
        ("SCB Medical", "S.C.B. MEDICAL COLLEGE, CUTTACK,Mangalabag, Cuttack, Odisha, 753007"),
        ("SCB Dental", "S.C.B. MEDICAL COLL(DENTAL),CUTTACK,S.C.B. Dental College and Hospital, Mangalabag, Cuttack, Odisha, 753007"),
    ]:
        print(f"  {label:14s}: {normalize_college_name(raw)!r}")


if __name__ == "__main__":
    main()
