// This package is the type-generation tooling, not a consumed library.
// `make types` exports the FastAPI OpenAPI schema and generates TypeScript into
// apps/mobile/src/types/api.ts (the mobile app is the sole TS consumer, and there
// is no monorepo workspace / Metro symlink to bridge a separate package).

export {};
