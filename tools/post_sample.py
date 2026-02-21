import requests, sys
path = 's:/Formulas/parfumvault-main/perfume_parser_app/sample_formula.xlsx'
url = 'http://127.0.0.1:8001/api/parse'
try:
    with open(path, 'rb') as f:
        files = {'file': ('sample_formula.xlsx', f, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
        r = requests.post(url, files=files, timeout=60)
        print(r.status_code)
        text = r.text
        if len(text) > 10000:
            print(text[:10000])
        else:
            print(text)
except Exception as e:
    print('ERROR', e)
    sys.exit(1)
