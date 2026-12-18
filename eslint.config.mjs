import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const config = [
  ...nextVitals,
  ...nextTs,
  {
    rules: {
      // Advisory perf rule. Our effects reset loading state before a fetch or read browser-only state
      // (localStorage, speech support) after mount to avoid hydration mismatches, which is intended.
      "react-hooks/set-state-in-effect": "warn",
    },
  },
  { ignores: [".next/**", "node_modules/**", ".venv/**", "playwright-report/**", "src/lib/api-types.generated.ts", "next-env.d.ts"] },
];
export default config;
