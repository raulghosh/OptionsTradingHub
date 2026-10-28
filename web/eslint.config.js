import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import globals from "globals";
import tseslint from "typescript-eslint";

// Services own their UI: a service's folder may import from platform/ and from itself, never
// from another service; platform/ never imports a service. App.tsx is the one place that wires
// services into routes. (CLAUDE.md, "Modularity".)
const SERVICES = ["CalendarSpreadsTrading", "VolatilityArbitrage"];

export default tseslint.config(
  { ignores: ["dist", "node_modules", "playwright-report", "test-results"] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    files: ["**/*.{ts,tsx}"],
    languageOptions: { globals: globals.browser },
    plugins: { "react-hooks": reactHooks },
    rules: reactHooks.configs.recommended.rules,
  },
  ...SERVICES.map((service) => ({
    files: [`src/services/${service}/**`],
    rules: {
      "no-restricted-imports": [
        "error",
        {
          patterns: SERVICES.filter((s) => s !== service).map((other) => ({
            // A regex, not a glob: globs miss relative paths such as "../Other/x".
            regex: `(^|/)${other}(/|$)`,
            message: "Services may not import from each other; share through src/platform/.",
          })),
        },
      ],
    },
  })),
  {
    files: ["src/platform/**"],
    rules: {
      "no-restricted-imports": [
        "error",
        {
          patterns: [
            // "services/<Id>/…", not platform's own ./services registry module.
            { regex: "(^|/)services/", message: "platform/ must not depend on a service." },
          ],
        },
      ],
    },
  },
);
