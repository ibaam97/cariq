#!/usr/bin/env node
// Type generation pipeline for CarIQ.
// Uses datamodel-code-generator (Python) to convert Pydantic schemas → TypeScript.
//
// Prerequisites (run once in apps/api venv):
//   uv pip install datamodel-code-generator
//
// Usage: npm run generate (from packages/shared-types) or `make types` from repo root.

import { execSync } from 'child_process';
import { mkdirSync } from 'fs';
import { join, dirname } from 'path';
import { fileURLToPath } from 'url';

const __dirname = dirname(fileURLToPath(import.meta.url));
const repoRoot = join(__dirname, '..', '..', '..');
const apiDir = join(repoRoot, 'apps', 'api');
const outFile = join(__dirname, '..', 'src', 'index.ts');

mkdirSync(join(__dirname, '..', 'src'), { recursive: true });

console.log('Generating TypeScript types from Pydantic schemas…');

// Export OpenAPI schema from FastAPI, then generate TS types from it.
// The two-step approach avoids needing a running server.
const schemaOut = join(__dirname, '..', 'openapi.json');

execSync(
  `cd ${apiDir} && uv run python -c "
import json, sys
from app.main import app
print(json.dumps(app.openapi()))
" > ${schemaOut}`,
  { stdio: 'inherit' },
);

execSync(
  `cd ${apiDir} && uv run datamodel-codegen \
    --input ${schemaOut} \
    --input-file-type openapi \
    --output ${outFile} \
    --output-model-type typescript \
    --target-python-version 3.12`,
  { stdio: 'inherit' },
);

console.log(`Types written to ${outFile}`);
