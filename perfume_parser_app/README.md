# Perfume Formula Parser (minimal)

This small FastAPI app accepts an uploaded `.xlsx` file containing an ingredient list, detects non-natural ingredients and suggests natural substitutes from a seed CSV.

Quick start (from the `perfume_parser_app` folder):

```bash
python -m pip install -r requirements.txt
uvicorn app:app --reload --host 0.0.0.0 --port 8000
```

Open http://localhost:8000 and upload an Excel file. The app expects an ingredient column (common names: `Ingredient`, `Name`) or will use the first column.

Update `data/ingredients_db.csv` to improve matches and substitutes.

Run tests:

```bash
python -m pip install -r requirements.txt
pytest -q
```

DB curation
----------

Use the included DB management helper to validate and add entries:

```bash
python -m perfume_parser_app.tools.manage_db validate
python -m perfume_parser_app.tools.manage_db add --name "New Ingredient" --natural True --substitutes "sub1;sub2" --synonyms "syn1;syn2"
```

Guidelines for entries:
- `name`: common ingredient name
- `is_natural`: `True` or `False`
- `substitutes`: semicolon-separated natural substitute names
- `synonyms`: semicolon-separated synonyms used for matching

Run validation after edits to detect duplicate normalized names or synonym collisions.

Admin UI
--------

An admin UI is available at `/admin` when the server is running. It provides a simple list and edit form for DB entries. Use the DB manager to bulk-import external CSVs and then validate.

Bulk import
-----------

To bulk import a CSV (must include a `name` column), run:

```bash
python -m perfume_parser_app.tools.manage_db import_csv path/to/list.csv --source IFRA
```

The importer will append rows and set `provenance`/`source` fields so you can filter and curate entries in the admin UI.

