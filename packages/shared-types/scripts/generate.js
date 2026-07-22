#!/usr/bin/env node
// Type generation pipeline for CarIQ.
// Exports the FastAPI OpenAPI schema, then generates TypeScript types from it
// with openapi-typescript. Output lands in the mobile app's src tree so it can
// be imported via the existing `@/` alias — the mobile app is the sole TS
// consumer and there is no monorepo workspace / Metro symlink to bridge a
// separate package.
//
// Usage: npm run generate (from packages/shared-types) or `make types` from repo root.

import { execSync } from 'child_process';
import { mkdirSync } from 'fs';
import { join, dirname } from 'path';
import { fileURLToPath } from 'url';

const __dirname = dirname(fileURLToPath(import.meta.url));
const repoRoot = join(__dirname, '..', '..', '..');
const apiDir = join(repoRoot, 'apps', 'api');
const mobileTypesDir = join(repoRoot, 'apps', 'mobile', 'src', 'types');
const schemaOut = join(__dirname, '..', 'openapi.json');
const outFile = join(mobileTypesDir, 'api.ts');

mkdirSync(mobileTypesDir, { recursive: true });

console.log('Exporting OpenAPI schema from FastAPI…');
// Two-step approach (export schema, then generate) avoids needing a running server.
execSync(
  `cd ${apiDir} && uv run python -c "import json; from app.main import app; print(json.dumps(app.openapi()))" > ${schemaOut}`,
  { stdio: 'inherit' },
);

console.log('Generating TypeScript types with openapi-typescript…');
execSync(`npx openapi-typescript ${schemaOut} --output ${outFile}`, {
  stdio: 'inherit',
  cwd: join(__dirname, '..'),
});

console.log(`Types written to ${outFile}`);
