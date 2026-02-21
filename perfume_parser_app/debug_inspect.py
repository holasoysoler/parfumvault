from perfume_parser_app.app import load_db, normalize_name

db = load_db()
print(db[['name','name_norm']].to_string(index=False))
print('\nSynonyms list example:')
print(db[['name','synonyms','synonyms_list']].head().to_string(index=False))
print('\nNormalized input examples:')
for s in ['Linalool', 'iso-e-super', 'linolool']:
    print(s, '->', normalize_name(s))
