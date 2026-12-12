$ErrorActionPreference = "Stop"

$root = [System.IO.Path]::GetFullPath($PSScriptRoot).TrimEnd([System.IO.Path]::DirectorySeparatorChar)
$rootPrefix = $root + [System.IO.Path]::DirectorySeparatorChar
$listener = [System.Net.HttpListener]::new()
$listener.Prefixes.Add("http://localhost:5500/")

$mimeTypes = @{
  ".html" = "text/html; charset=utf-8"
  ".css"  = "text/css; charset=utf-8"
  ".js"   = "application/javascript; charset=utf-8"
  ".json" = "application/json; charset=utf-8"
  ".svg"  = "image/svg+xml"
  ".ico"  = "image/x-icon"
}

try {
  $listener.Start()
  Write-Host "KiranaMind frontend: http://localhost:5500"
  Write-Host "Press Ctrl+C to stop the local server."

  while ($listener.IsListening) {
    $context = $listener.GetContext()
    $response = $context.Response
    try {
      if ($context.Request.HttpMethod -notin @("GET", "HEAD")) {
        $response.StatusCode = 405
        $bytes = [System.Text.Encoding]::UTF8.GetBytes("Method not allowed")
      } else {
        $relativePath = [System.Uri]::UnescapeDataString($context.Request.Url.AbsolutePath.TrimStart("/"))
        if ([string]::IsNullOrWhiteSpace($relativePath)) { $relativePath = "index.html" }
        $relativePath = $relativePath.Replace("/", [string][System.IO.Path]::DirectorySeparatorChar)
        $filePath = [System.IO.Path]::GetFullPath((Join-Path $root $relativePath))

        if (-not $filePath.StartsWith($rootPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
          $response.StatusCode = 403
          $bytes = [System.Text.Encoding]::UTF8.GetBytes("Forbidden")
        } elseif (-not (Test-Path -LiteralPath $filePath -PathType Leaf)) {
          $response.StatusCode = 404
          $bytes = [System.Text.Encoding]::UTF8.GetBytes("Not found")
        } else {
          $extension = [System.IO.Path]::GetExtension($filePath).ToLowerInvariant()
          $response.ContentType = $mimeTypes[$extension]
          if (-not $response.ContentType) { $response.ContentType = "application/octet-stream" }
          $response.StatusCode = 200
          $bytes = [System.IO.File]::ReadAllBytes($filePath)
        }
      }

      $response.Headers["X-Content-Type-Options"] = "nosniff"
      $response.Headers["Cache-Control"] = "no-store"
      $response.ContentLength64 = $bytes.Length
      if ($context.Request.HttpMethod -ne "HEAD") {
        $response.OutputStream.Write($bytes, 0, $bytes.Length)
      }
    } finally {
      $response.Close()
    }
  }
} finally {
  if ($listener.IsListening) { $listener.Stop() }
  $listener.Close()
}
