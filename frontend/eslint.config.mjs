import next from "eslint-config-next/core-web-vitals";
import typescript from "eslint-config-next/typescript";

const config = [
    { ignores: [".next/**", "out/**", "node_modules/**", "next-env.d.ts"] },
    ...next,
    ...typescript,
    {
        files: ["*.config.js"],
        rules: { "@typescript-eslint/no-require-imports": "off" },
    },
];

export default config;
