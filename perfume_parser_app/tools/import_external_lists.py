"""Import any CSVs placed into `perfume_parser_app/external_lists/` using manage_db.import_csv."""
import os
from perfume_parser_app.tools import manage_db

ROOT = os.path.dirname(os.path.dirname(__file__))
EXT_DIR = os.path.join(ROOT, 'external_lists')
os.makedirs(EXT_DIR, exist_ok=True)

files = [f for f in os.listdir(EXT_DIR) if f.lower().endswith('.csv')]
if not files:
    print('No CSV files found in', EXT_DIR)
else:
    for f in files:
        path = os.path.join(EXT_DIR, f)
        print('Importing', path)
        manage_db.import_csv(path, source=os.path.splitext(f)[0])
    print('Import complete')
