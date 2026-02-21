"""Simple DB management and validation tool for ingredients_db.csv

Usage:
  python manage_db.py validate
  python manage_db.py add --name "Ingredient" --natural True --substitutes "a;b" --synonyms "s1;s2"
"""
import argparse
import os
import pandas as pd
from ..app import normalize_name


BASE = os.path.dirname(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE, "data", "ingredients_db.csv")


def load_db():
    if not os.path.exists(DB_PATH):
        return pd.DataFrame(columns=["name", "is_natural", "substitutes", "synonyms", "provenance", "source"])
    return pd.read_csv(DB_PATH)


def validate_db(df: pd.DataFrame) -> bool:
    ok = True
    # check required columns
    req = {"name", "is_natural", "substitutes", "synonyms", "provenance", "source"}
    if not req.issubset(set(df.columns)):
        print("Missing required columns:", req - set(df.columns))
        ok = False

    # check duplicate normalized names
    df = df.fillna("")
    df["name_norm"] = df["name"].apply(normalize_name)
    if df["name_norm"].duplicated().any():
        print("Duplicate normalized names found:")
        print(df[df["name_norm"].duplicated(keep=False)][["name","name_norm"]].to_string(index=False))
        ok = False

    # check synonyms normalization collisions
    def syns_norm(s):
        return [normalize_name(x) for x in str(s).split(";") if x.strip()]

    all_syns = []
    for _, row in df.iterrows():
        all_syns.extend(syns_norm(row.get("synonyms", "")))
    if len(all_syns) != len(set(all_syns)):
        print("Duplicate synonyms across entries detected.")
        ok = False

    # warn about missing provenance
    if df["provenance"].isnull().any() or (df["provenance"].astype(str).str.strip() == "").any():
        print("Warning: some entries have empty provenance fields.")

    return ok


def add_entry(name, is_natural, substitutes, synonyms):
    df = load_db()
    entry = {"name": name, "is_natural": is_natural, "substitutes": substitutes, "synonyms": synonyms, "provenance": "manual", "source": "user"}
    df = pd.concat([df, pd.DataFrame([entry])], ignore_index=True)
    df.to_csv(DB_PATH, index=False)
    print("Added entry and saved to", DB_PATH)


def append_curation_log(name, promoted_by='curator', note=''):
    log_path = os.path.join(os.path.dirname(DB_PATH), 'curation_log.csv')
    exists = os.path.exists(log_path)
    row = {"name": name, "promoted_by": promoted_by, "note": note}
    df = pd.DataFrame([row])
    df.to_csv(log_path, mode='a', header=not exists, index=False)
    print('Appended curation log:', log_path)


def import_csv(file_path: str, source: str = "external"):
    if not os.path.exists(file_path):
        print("File not found:", file_path)
        return
    df_existing = load_db()
    df_new = pd.read_csv(file_path)
    # ensure columns exist
    for c in ["name"]:
        if c not in df_new.columns:
            print("Imported file must have a 'name' column")
            return
    # normalize columns
    df_new = df_new.rename(columns={c: c for c in df_new.columns})
    df_new["is_natural"] = df_new.get("is_natural", False)
    df_new["substitutes"] = df_new.get("substitutes", "")
    df_new["synonyms"] = df_new.get("synonyms", "")
    df_new["provenance"] = df_new.get("provenance", "imported")
    df_new["source"] = source
    df_combined = pd.concat([df_existing, df_new[["name","is_natural","substitutes","synonyms","provenance","source"]]], ignore_index=True)
    df_combined.to_csv(DB_PATH, index=False)
    print(f"Imported {len(df_new)} rows from {file_path} into {DB_PATH}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["validate", "add"])    
    p.add_argument("--name", help="Ingredient name")
    p.add_argument("--natural", help="Is natural? True/False", default="False")
    p.add_argument("--substitutes", help="Suggested substitutes separated by ;", default="")
    p.add_argument("--synonyms", help="Synonyms separated by ;", default="")
    args = p.parse_args()

    if args.command == "validate":
        df = load_db()
        ok = validate_db(df)
        print("Validation result:", ok)
        return 0 if ok else 2

    if args.command == "add":
        add_entry(args.name, args.natural, args.substitutes, args.synonyms)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
