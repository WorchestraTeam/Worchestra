#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

GENERATOR=".venv/bin/datamodel-codegen"
SPEC="docs/api/Worchestra-API.yaml"
OUTPUT="src/common/generated/models.py"

if [[ ! -f "$SPEC" ]]; then
    echo "OpenAPI specification not found: $SPEC" >&2
    exit 1
fi

if [[ ! -x "$GENERATOR" ]]; then
    echo "datamodel-code-generator is not installed" >&2
    exit 1
fi

mkdir -p "$(dirname "$OUTPUT")"

# Keep the SDK's enum usable in job environments without Pydantic.
.venv/bin/python -c '
import json, sys, yaml
with open(sys.argv[1], encoding="utf-8") as file:
    spec = yaml.safe_load(file)
print(json.dumps(spec["components"]["schemas"]["Artifact"]["properties"]["kind"]))
' "$SPEC" | "$GENERATOR" \
    --input-file-type jsonschema \
    --class-name ArtifactKind \
    --output "$(dirname "$OUTPUT")/artifact_kind.py" \
    --target-python-version 3.11 \
    --formatters builtin \
    --disable-timestamp \
    "$@"

"$GENERATOR" \
    --input "$SPEC" \
    --input-file-type openapi \
    --output "$OUTPUT" \
    --output-model-type pydantic_v2.BaseModel \
    --type-overrides '{"ArtifactKind":"src.common.generated.artifact_kind.ArtifactKind"}' \
    --target-python-version 3.11 \
    --target-pydantic-version 2.14 \
    --snake-case-field \
    --allow-population-by-field-name \
    --naming-strategy parent-prefixed \
    --strict-nullable \
    --use-missing-sentinel \
    --formatters builtin \
    --disable-timestamp \
    "$@"

echo "Model generation check or update completed"
