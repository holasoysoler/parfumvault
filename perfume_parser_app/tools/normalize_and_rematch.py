"""Normalize low-confidence ingredient names (strip amounts) and rematch.
Generates `low_confidence_improved.csv` and `candidates_to_promote.csv` in `Formula_reports`.
"""
import os
import pandas as pd
from perfume_parser_app.app import load_db, match_with_score, strip_amounts


ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
REPORT_DIR = os.path.normpath(os.path.join(ROOT, 'Formula_reports'))
os.makedirs(REPORT_DIR, exist_ok=True)

LOW_IN = os.path.join(REPORT_DIR, 'low_confidence.csv')
OUT_IMPROVED = os.path.join(REPORT_DIR, 'low_confidence_improved.csv')
OUT_CANDIDATES = os.path.join(REPORT_DIR, 'candidates_to_promote.csv')
THRESHOLD = 85

if not os.path.exists(LOW_IN):
    print('Low-confidence report not found at', LOW_IN)
    raise SystemExit(1)

df = pd.read_csv(LOW_IN)
db = load_db()
rows = []
candidates = []
for _, r in df.iterrows():
    ing = r['ingredient']
    cleaned = strip_amounts(ing)
    entry, conf = match_with_score(cleaned, db)
    rows.append({
        'ingredient': ing,
        'cleaned': cleaned,
        'original_matched': r.get('matched_name'),
        'original_confidence': int(r.get('confidence', 0) or 0),
        'new_matched': entry.get('name') if entry else None,
        'new_confidence': int(conf or 0),
        'status': 'improved' if (conf or 0) > int(r.get('confidence', 0) or 0) else 'no_change'
    })
    if (conf or 0) >= THRESHOLD and (int(r.get('confidence', 0) or 0) < THRESHOLD):
        candidates.append({
            'ingredient': ing,
            'cleaned': cleaned,
            'new_matched': entry.get('name') if entry else None,
            'new_confidence': int(conf or 0)
        })

pd.DataFrame(rows).to_csv(OUT_IMPROVED, index=False)
pd.DataFrame(candidates).to_csv(OUT_CANDIDATES, index=False)
print('Wrote', OUT_IMPROVED)
print('Wrote', OUT_CANDIDATES)