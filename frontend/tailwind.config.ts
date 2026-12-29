import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}",
    "./hooks/**/*.{ts,tsx}",
    "./services/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        background: "#FCFCF6",
        card: "#FFFFFF",
        surface: "#F0F2E9",
        "surface-hover": "#E8EEE5",
        border: "#D5DAD3",
        accent: {
          DEFAULT: "#00684A",
          hover: "#00533B",
        },
        highlight: "#00ED64",
        foreground: "#001E2B",
        muted: "#5C6C75",
        critical: "#B42318",
        high: "#C2410C",
        medium: "#A16207",
        verified: "#00684A",
        info: "#1D4ED8",
      },
      fontFamily: {
        display: ["var(--font-anton)", "Impact", "sans-serif"],
        sans: ["var(--font-jakarta)", "system-ui", "sans-serif"],
        mono: ["var(--font-jetbrains-mono)", "monospace"],
      },
    },
  },
  plugins: [],
};

export default config;
