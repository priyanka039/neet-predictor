import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: ["class"],
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["var(--font-sans)", "Plus Jakarta Sans", "system-ui", "sans-serif"],
      },
      colors: {
        border: "hsl(var(--border))",
        input: "hsl(var(--input))",
        ring: "hsl(var(--ring))",
        background: "hsl(var(--background))",
        foreground: "hsl(var(--foreground))",
        primary: {
          DEFAULT: "hsl(var(--primary))",
          foreground: "hsl(var(--primary-foreground))",
        },
        secondary: {
          DEFAULT: "hsl(var(--secondary))",
          foreground: "hsl(var(--secondary-foreground))",
        },
        muted: {
          DEFAULT: "hsl(var(--muted))",
          foreground: "hsl(var(--muted-foreground))",
        },
        accent: {
          DEFAULT: "hsl(var(--accent))",
          foreground: "hsl(var(--accent-foreground))",
        },
        destructive: {
          DEFAULT: "hsl(var(--destructive))",
          foreground: "hsl(var(--destructive-foreground))",
        },
        brand: {
          50: "#EBC9FF",
          100: "#E6BBFF",
          200: "#E0AAFF",
          500: "#9D4EDD",
          600: "#7B2CBF",
          700: "#5A189A",
          900: "#240046",
          950: "#10002B",
        },
        tier: {
          good: { DEFAULT: "#16a34a", light: "#dcfce7" },
          possible: { DEFAULT: "#d97706", light: "#fef3c7" },
          unlikely: { DEFAULT: "#dc2626", light: "#fee2e2" },
        },
      },
      borderRadius: {
        lg: "var(--radius)",
        md: "calc(var(--radius) - 2px)",
        sm: "calc(var(--radius) - 4px)",
        xl: "1rem",
        "2xl": "1.25rem",
        "3xl": "1.5rem",
      },
      boxShadow: {
        card: "0 1px 3px 0 rgb(123 44 191 / 0.08), 0 1px 2px -1px rgb(123 44 191 / 0.06)",
        "card-hover": "0 8px 24px 0 rgb(123 44 191 / 0.14)",
        glow: "0 0 40px rgb(157 78 221 / 0.25)",
      },
    },
  },
  plugins: [require("tailwindcss-animate")],
};

export default config;
