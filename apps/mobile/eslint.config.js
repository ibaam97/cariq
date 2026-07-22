// ESLint flat config for CarIQ mobile app.
import { defineConfig } from "eslint/config";
import expoConfig from "eslint-config-expo/flat.js";

export default defineConfig([
  ...expoConfig,
  {
    // Pin React version explicitly — 'detect' breaks with ESLint 10 + eslint-plugin-react 7.x.
    settings: {
      react: { version: "19.2" },
    },
    rules: {
      "no-console": ["warn", { allow: ["warn", "error"] }],
    },
  },
  {
    ignores: ["node_modules/", ".expo/", "dist/", "babel.config.js", "src/types/api.ts"],
  },
]);
