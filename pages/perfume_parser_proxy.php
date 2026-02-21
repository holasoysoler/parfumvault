<?php
// Receives uploaded file, forwards it to the FastAPI parser at 127.0.0.1:8001/api/parse
// and renders a simple HTML table of results.

if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
    header('Location: perfume_parser.php');
    exit;
}

if (!isset($_FILES['formula_file']) || $_FILES['formula_file']['error'] !== UPLOAD_ERR_OK) {
    echo "Upload failed.";
    exit;
}

$tmpPath = $_FILES['formula_file']['tmp_name'];
$fileName = $_FILES['formula_file']['name'];

// Try the parser service by Docker hostname first, then fall back to localhost.
$ch = curl_init();
$candidates = [
  'http://parser:8001/api/parse',
  'http://127.0.0.1:8001/api/parse'
];
$url = getenv('PARSER_URL');
if (!$url) {
  $url = $candidates[0];
}

$cfile = new CURLFile($tmpPath, mime_content_type($tmpPath), $fileName);
$post = array('file' => $cfile);

// Try each candidate URL until one succeeds
$response = false;
$httpCode = 0;
foreach ($candidates as $candidate) {
  curl_setopt($ch, CURLOPT_URL, $candidate);
  curl_setopt($ch, CURLOPT_POST, 1);
  curl_setopt($ch, CURLOPT_POSTFIELDS, $post);
  curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
  curl_setopt($ch, CURLOPT_TIMEOUT, 10);

  $resp = curl_exec($ch);
  $err = curl_error($ch);
  $code = curl_getinfo($ch, CURLINFO_HTTP_CODE);
  if ($err) {
    // try next candidate
    continue;
  }
  if ($code === 200 && $resp !== false) {
    $response = $resp;
    $httpCode = $code;
    break;
  }
}
curl_close($ch);

if ($response === false) {
  echo "Error contacting parser service: Could not reach parser on any candidate hosts.";
  exit;
}

if ($httpCode !== 200) {
    echo "Parser service returned HTTP " . intval($httpCode) . ". Response: " . htmlspecialchars($response);
    exit;
}

$data = json_decode($response, true);
if ($data === null) {
    echo "Failed to decode parser response.";
    exit;
}

// Render results
?>
<!doctype html>
<html>
  <head>
    <meta charset="utf-8">
    <title>Parse Results</title>
    <style>table{border-collapse:collapse;width:100%}th,td{border:1px solid #ccc;padding:6px;text-align:left}</style>
  </head>
  <body>
    <h2>Parse Results for <?php echo htmlspecialchars($fileName); ?></h2>
    <p><a href="perfume_parser.php">Upload another file</a></p>
    <table>
      <thead><tr><th>Ingredient</th><th>Status</th><th>Matched</th><th>Confidence</th><th>Substitutes</th><th>Provenance</th></tr></thead>
      <tbody>
        <?php foreach ($data as $row): ?>
          <tr>
            <td><?php echo htmlspecialchars($row['ingredient'] ?? ''); ?></td>
            <td><?php echo htmlspecialchars($row['status'] ?? ''); ?></td>
            <td><?php echo htmlspecialchars($row['match'] ?? ''); ?></td>
            <td><?php echo intval($row['confidence'] ?? 0); ?></td>
            <td><?php echo htmlspecialchars(is_array($row['substitutes']) ? implode(', ', $row['substitutes']) : $row['substitutes']); ?></td>
            <td><?php echo htmlspecialchars($row['provenance'] ?? '') . ' / ' . htmlspecialchars($row['source'] ?? ''); ?></td>
          </tr>
        <?php endforeach; ?>
      </tbody>
    </table>
  </body>
</html>
