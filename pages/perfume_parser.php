<?php
// Simple upload form that posts to perfume_parser_proxy.php
?>
<!doctype html>
<html>
  <head>
    <meta charset="utf-8">
    <title>Perfume Parser (Integrated)</title>
  </head>
  <body>
    <h2>Perfume Formula Parser (Integrated)</h2>
    <p>This page forwards uploaded Excel files to the local Python parser service and shows results.</p>
    <form action="perfume_parser_proxy.php" method="post" enctype="multipart/form-data">
      <label>Select .xlsx file:</label>
      <input type="file" name="formula_file" accept=".xlsx,.xls,.csv" required />
      <button type="submit">Upload & Parse</button>
    </form>
    <hr />
    <h3>Or upload directly from your browser</h3>
    <input type="file" id="direct_file" accept=".xlsx,.xls,.csv" />
    <button id="direct_upload">Upload Direct</button>
    <div id="direct_result"></div>
    <script>
      const parserApi = 'http://localhost:8001/api/parse';
      document.getElementById('direct_upload').addEventListener('click', async () => {
        const f = document.getElementById('direct_file').files[0];
        if (!f) { alert('Select a file first'); return; }
        const fd = new FormData(); fd.append('file', f);
        try {
          const res = await fetch(parserApi, { method: 'POST', body: fd });
          if (!res.ok) { const t = await res.text(); document.getElementById('direct_result').innerText = 'Error: '+t; return; }
          const data = await res.json();
          let html = '<table><thead><tr><th>Ingredient</th><th>Status</th><th>Match</th><th>Confidence</th><th>Substitutes</th></tr></thead><tbody>';
          for (const row of data) {
            html += `<tr><td>${row.ingredient||''}</td><td>${row.status||''}</td><td>${row.match||''}</td><td>${row.confidence||0}</td><td>${Array.isArray(row.substitutes)?row.substitutes.join(', '):row.substitutes||''}</td></tr>`;
          }
          html += '</tbody></table>';
          document.getElementById('direct_result').innerHTML = html;
        } catch (e) { document.getElementById('direct_result').innerText = 'Upload failed: '+e; }
      });
    </script>
  </body>
</html>
