from fastapi import FastAPI, Request, UploadFile, File
from fastapi.responses import HTMLResponse
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi import Form
from fastapi.templating import Jinja2Templates
import pandas as pd
import io
import os
import re
from typing import Optional
import csv
import logging
import traceback
from fastapi.middleware.cors import CORSMiddleware

try:
    from rapidfuzz import process, fuzz
except Exception:
    process = None

app = FastAPI()
# Allow the ParfumVault web UI to POST directly from browser during local development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8080"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
BASE_DIR = os.path.dirname(__file__)
templates = Jinja2Templates(directory=os.path.join(BASE_DIR, "templates"))
DATA_PATH = os.path.join(BASE_DIR, "data", "ingredients_db.csv")


def load_db():
    if not os.path.exists(DATA_PATH):
        return pd.DataFrame(columns=["name", "is_natural", "substitutes", "synonyms", "provenance", "source"])
    df = pd.read_csv(DATA_PATH)
    df["name_norm"] = df["name"].astype(str).apply(normalize_name)
    # also create synonyms normalized list for matching
    if "synonyms" not in df.columns:
        df["synonyms"] = ""
    df["synonyms_list"] = df["synonyms"].fillna("").apply(lambda s: [normalize_name(x) for x in str(s).split(";") if x.strip()])
    # ensure provenance/source columns exist
    if "provenance" not in df.columns:
        df["provenance"] = ""
    if "source" not in df.columns:
        df["source"] = ""
    return df


def normalize_name(name: Optional[str]) -> str:
    if name is None:
        return ""
    s = str(name)
    # remove CAS numbers but keep contents in parentheses (as words)
    s = re.sub(r"CAS\s*[:#]*\s*[0-9\-]+", "", s, flags=re.IGNORECASE)
    s = re.sub(r"[()]", " ", s)
    # remove non-alphanumeric characters except spaces
    s = re.sub(r"[^0-9a-zA-Z\s]", " ", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip().lower()


def strip_amounts(name: Optional[str]) -> str:
    if name is None:
        return ""
    s = str(name)
    # remove percentages, units, ratios, concentrations, leading/trailing numbers
    s = re.sub(r"\b\d+(?:[\.,]\d+)?\s*(%|percent|mg|g|kg|ml|l|µl|mcg)\b", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\b\d+(?:[\.,]\d+)?\s*(?:ppm|ppb)\b", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\b\d+[\s]*[:/\\][\s]*\d+\b", "", s)
    s = re.sub(r"\b\d+(?:[\.,]\d+)?\b", "", s)
    s = re.sub(r"\bperc\b", "", s, flags=re.IGNORECASE)
    s = re.sub(r"[\(\)\[\]]", " ", s)
    # remove common descriptive tokens that cause noise
    s = re.sub(r"\b(natural|natural\s*oil|natural\s*absolute|cold-pressed|steam-distilled|distilled|synthetic|isoform|grade)\b", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\b(conc|conc\.|diluted|reduced|aroma|aromatic|fragrance|perfume|type|accord)\b", "", s, flags=re.IGNORECASE)
    # remove CAS numbers
    s = re.sub(r"CAS\s*[:#]*\s*[0-9\-]+", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s+", " ", s)
    return s.strip().lower()


def match_ingredient(name: str, db: pd.DataFrame, fuzzy_threshold: int = 80):
    name_norm = normalize_name(name)
    # exact match against name_norm
    matched = db[db["name_norm"] == name_norm]
    if not matched.empty:
        return matched.iloc[0].to_dict()
    # exact match against synonyms
    matched = db[db["synonyms_list"].apply(lambda syns: name_norm in syns)]
    if not matched.empty:
        return matched.iloc[0].to_dict()
    # substring match
    matched = db[db["name_norm"].apply(lambda x: x in name_norm or name_norm in x)]
    if not matched.empty:
        return matched.iloc[0].to_dict()

    # enhanced matching: use synonyms and fuzzy partial/token scorers
    if process is not None and not db.empty:
        # build choice list mapping back to db indices (include synonyms)
        choices = []
        idx_map = []
        for i, row in db.iterrows():
            choices.append(row["name_norm"])
            idx_map.append(i)
            for syn in row.get("synonyms_list", []):
                choices.append(syn)
                idx_map.append(i)

        # try token_set_ratio first
        best = process.extractOne(name_norm, choices, scorer=fuzz.token_set_ratio)
        if best and best[1] >= fuzzy_threshold:
            best_choice = best[0]
            choice_idx = choices.index(best_choice)
            return db.iloc[idx_map[choice_idx]].to_dict()

        # try partial ratio (handles truncated names)
        best = process.extractOne(name_norm, choices, scorer=fuzz.partial_ratio)
        if best and best[1] >= (fuzzy_threshold - 10):
            choice_idx = choices.index(best[0])
            return db.iloc[idx_map[choice_idx]].to_dict()

    # token overlap (Jaccard) fallback
    def token_jaccard(a: str, b: str) -> float:
        a_tokens = set(a.split())
        b_tokens = set(b.split())
        if not a_tokens or not b_tokens:
            return 0.0
        return len(a_tokens & b_tokens) / len(a_tokens | b_tokens)

    best_score = 0.0
    best_idx = None
    for i, row in db.iterrows():
        score = token_jaccard(name_norm, row["name_norm"])
        # also check synonyms
        for syn in row.get("synonyms_list", []):
            score = max(score, token_jaccard(name_norm, syn))
        if score > best_score:
            best_score = score
            best_idx = i

    if best_score >= 0.5 and best_idx is not None:
        return db.loc[best_idx].to_dict()

    return None


def match_with_score(name: str, db: pd.DataFrame):
    """Return (entry_dict or None, confidence_score 0..100)"""
    name_norm = normalize_name(name)
    # exact match
    matched = db[db["name_norm"] == name_norm]
    if not matched.empty:
        return matched.iloc[0].to_dict(), 100

    # synonyms exact
    matched = db[db["synonyms_list"].apply(lambda syns: name_norm in syns)]
    if not matched.empty:
        return matched.iloc[0].to_dict(), 95

    # fuzzy search over names+synonyms
    if process is not None and not db.empty:
        choices = []
        idx_map = []
        for i, row in db.iterrows():
            choices.append(row["name_norm"])
            idx_map.append(i)
            for syn in row.get("synonyms_list", []):
                choices.append(syn)
                idx_map.append(i)
        best = process.extractOne(name_norm, choices, scorer=fuzz.token_set_ratio)
        if best:
            score = int(best[1])
            choice_idx = choices.index(best[0])
            return db.iloc[idx_map[choice_idx]].to_dict(), score

    # token jaccard fallback
    def token_jaccard(a: str, b: str) -> float:
        a_tokens = set(a.split())
        b_tokens = set(b.split())
        if not a_tokens or not b_tokens:
            return 0.0
        return len(a_tokens & b_tokens) / len(a_tokens | b_tokens)

    best_score = 0.0
    best_idx = None
    for i, row in db.iterrows():
        score = token_jaccard(name_norm, row["name_norm"])
        for syn in row.get("synonyms_list", []):
            score = max(score, token_jaccard(name_norm, syn))
        if score > best_score:
            best_score = score
            best_idx = i
    if best_idx is not None and best_score > 0:
        return db.loc[best_idx].to_dict(), int(best_score * 100)

    return None, 0


def sanitize_for_json(obj):
    """Recursively replace pandas/NumPy NA values with None and convert numpy scalars."""
    try:
        if pd.isna(obj):
            return None
    except Exception:
        pass
    # numpy/pandas scalar
    if hasattr(obj, 'item') and not isinstance(obj, (str, bytes, bytearray, list, dict, tuple)):
        try:
            return sanitize_for_json(obj.item())
        except Exception:
            pass
    if isinstance(obj, dict):
        return {k: sanitize_for_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize_for_json(v) for v in obj]
    return obj


@app.get("/", response_class=HTMLResponse)
async def form(request: Request):
    return templates.TemplateResponse("index.html", {"request": request, "results": None})


@app.post("/upload", response_class=HTMLResponse)
async def upload(request: Request, file: UploadFile = File(...)):
    content = await file.read()
    try:
        df = pd.read_excel(io.BytesIO(content))
    except Exception as e:
        return templates.TemplateResponse(
            "index.html",
            {"request": request, "error": f"Failed to read Excel: {e}", "results": None},
        )

    # detect ingredient column
    cols = [c for c in df.columns]
    possible = [c for c in cols if str(c).lower() in ("ingredient", "name", "ingredient name", "ing")]
    col = possible[0] if possible else cols[0]

    ingredients = df[col].dropna().astype(str).tolist()
    db = load_db()
    results = []
    for ing in ingredients:
        m = match_ingredient(ing, db)
        if m:
            raw = m.get("is_natural", "")
            is_natural = str(raw).strip().lower() in ("1", "true", "yes", "y", "natural")
            substitutes = [s.strip() for s in str(m.get("substitutes", "")).split(";") if s.strip()]
            status = "Natural" if is_natural else "Non-natural"
            results.append({"ingredient": ing, "status": status, "substitutes": substitutes})
        else:
            results.append({"ingredient": ing, "status": "Unknown", "substitutes": []})

    return templates.TemplateResponse("index.html", {"request": request, "results": results})


@app.post("/api/parse")
async def api_parse(file: UploadFile = File(...)):
    content = await file.read()
    try:
        df = pd.read_excel(io.BytesIO(content))
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    # wrap processing in try/except to log unexpected errors for debugging
    try:
        cols = [c for c in df.columns]
        possible = [c for c in cols if str(c).lower() in ("ingredient", "name", "ingredient name", "ing")]
        col = possible[0] if possible else cols[0]
        ingredients = df[col].dropna().astype(str).tolist()
        db = load_db()
        out = []
        for ing in ingredients:
            entry, conf = match_with_score(ing, db)
            if entry:
                raw = entry.get("is_natural", "")
                is_natural = str(raw).strip().lower() in ("1", "true", "yes", "y", "natural")
                substitutes = [s.strip() for s in str(entry.get("substitutes", "")).split(";") if s.strip()]
                status = "Natural" if is_natural else "Non-natural"
                item = {"ingredient": ing, "status": status, "substitutes": substitutes, "match": entry.get("name"), "confidence": conf, "provenance": entry.get("provenance"), "source": entry.get("source")}
            else:
                item = {"ingredient": ing, "status": "Unknown", "substitutes": [], "match": None, "confidence": 0}
            # sanitize any NaN / pandas NA values to None for JSON serialization
            safe_item = sanitize_for_json(item)
            out.append(safe_item)
        return JSONResponse(out)
    except Exception as e:
        tb = traceback.format_exc()
        logging.exception("Unhandled exception in /api/parse")
        return JSONResponse({"error": str(e), "traceback": tb}, status_code=500)


@app.get('/admin', response_class=HTMLResponse)
async def admin_list(request: Request):
    df = load_db()
    rows = df.to_dict(orient='records')
    return templates.TemplateResponse('admin_list.html', {'request': request, 'rows': rows})


@app.get('/admin/edit/{idx}', response_class=HTMLResponse)
async def admin_edit(request: Request, idx: str):
    df = load_db()
    if idx == 'new':
        row = None
    else:
        idx_i = int(idx)
        row = df.iloc[idx_i].to_dict()
    return templates.TemplateResponse('admin_edit.html', {'request': request, 'idx': idx, 'row': row})


@app.post('/admin/save')
async def admin_save(request: Request, idx: str = Form(...), name: str = Form(...), is_natural: str = Form('False'), substitutes: str = Form(''), synonyms: str = Form(''), provenance: str = Form('manual'), source: str = Form('user')):
    from perfume_parser_app.tools import manage_db as dbm
    # if idx is 'new', add; otherwise update existing row
    try:
        if idx == 'new':
            dbm.add_entry(name, is_natural, substitutes, synonyms)
        else:
            df = load_db()
            idx_i = int(idx)
            if 0 <= idx_i < len(df):
                df.at[idx_i, 'name'] = name
                df.at[idx_i, 'is_natural'] = is_natural
                df.at[idx_i, 'substitutes'] = substitutes
                df.at[idx_i, 'synonyms'] = synonyms
                df.at[idx_i, 'provenance'] = provenance
                df.at[idx_i, 'source'] = source
                df.to_csv(DATA_PATH, index=False)
        return RedirectResponse('/admin', status_code=303)
    except Exception:
        logging.exception('Failed to save admin record')
        return RedirectResponse('/admin', status_code=303)


@app.post('/admin/bulk_promote')
async def admin_bulk_promote(request: Request, idx: list = Form(...), is_natural: str = Form('False')):
    # idx will be indices into the low_confidence CSV
    import pandas as _pd
    rpt = os.path.join(os.path.dirname(__file__), '..', 'Formula_reports', 'low_confidence.csv')
    rpt = os.path.normpath(rpt)
    if not os.path.exists(rpt):
        return RedirectResponse('/admin/lowconf')
    df = _pd.read_csv(rpt)
    from perfume_parser_app.tools import manage_db as dbm
    # idx may be a single value or list
    if isinstance(idx, str):
        indices = [int(idx)]
    else:
        indices = [int(i) for i in idx]
    form = await request.form()
    for i in indices:
        row = df.iloc[i]
        promote_name = form.get(f'promote_name_{i}', row.get('matched_name') or row.get('ingredient'))
        # call add_entry and log
        dbm.add_entry(promote_name, is_natural, '', '')
        dbm.append_curation_log(promote_name, promoted_by='web_admin', note=f'promoted from low_confidence index {i}')
    return RedirectResponse('/admin', status_code=303)


@app.get('/admin/candidates', response_class=HTMLResponse)
async def admin_candidates(request: Request):
    rpt = os.path.join(os.path.dirname(__file__), '..', 'Formula_reports', 'candidates_to_promote.csv')
    rpt = os.path.normpath(rpt)
    rows = []
    if os.path.exists(rpt):
        import pandas as _pd
        rows = _pd.read_csv(rpt).to_dict(orient='records')
    return templates.TemplateResponse('admin_candidates.html', {'request': request, 'rows': rows})


@app.post('/admin/candidates/act')
async def admin_candidates_act(request: Request, idx: list = Form(...), is_natural: str = Form('False')):
    import pandas as _pd
    rpt = os.path.join(os.path.dirname(__file__), '..', 'Formula_reports', 'candidates_to_promote.csv')
    rpt = os.path.normpath(rpt)
    if not os.path.exists(rpt):
        return RedirectResponse('/admin/candidates')
    df = _pd.read_csv(rpt)
    form = await request.form()
    from perfume_parser_app.tools import manage_db as dbm
    if isinstance(idx, str):
        indices = [int(idx)]
    else:
        indices = [int(i) for i in idx]
    for i in indices:
        promote_name = form.get(f'promote_name_{i}', df.iloc[i].get('new_matched') or df.iloc[i].get('cleaned'))
        dbm.add_entry(promote_name, is_natural, '', '')
        dbm.append_curation_log(promote_name, promoted_by='web_admin', note=f'promoted from candidates index {i}')
    return RedirectResponse('/admin', status_code=303)
