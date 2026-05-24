#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

API_URL="${CLIPBOARD_API_URL:-}"
cat > "$ROOT/frontend/config.js" <<EOF
window.__CLIPBOARD_API__ = "${API_URL}";
EOF

# Vercel serves static files from public/
rm -rf "$ROOT/public"
mkdir -p "$ROOT/public"
cp -r "$ROOT/frontend/"* "$ROOT/public/"
