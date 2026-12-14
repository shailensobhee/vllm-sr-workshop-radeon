#!/usr/bin/env bash
# Build amd_native.pptx from the AMD corporate .potx: switch ONLY the main content type.
# Zip EVERY top-level entry (including customXml/): leaving one out leaves dangling
# relationships and PowerPoint refuses to open the file.
set -euo pipefail
POTX="${1:-$HOME/Documents/AMD/AMD-Corp-Black-Template.potx}"
HERE="$(cd "$(dirname "$0")" && pwd)"; T="$(mktemp -d)"
unzip -q "$POTX" -d "$T/x"
sed -i 's#presentationml.template.main+xml#presentationml.presentation.main+xml#' "$T/x/[Content_Types].xml"
(cd "$T/x" && zip -q -r -X "$T/amd_native.pptx" '[Content_Types].xml' $(ls -A | grep -v Content_Types))
mv "$T/amd_native.pptx" "$HERE/amd_native.pptx"; rm -rf "$T"
echo "wrote $HERE/amd_native.pptx"
