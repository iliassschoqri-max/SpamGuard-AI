/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        // Theme-aware slate scale: values come from CSS variables in index.css
        // so every existing bg-/text-/border-slate-* utility adapts to the
        // active theme (dark by default, light via html.light).
        slate: {
          50: "rgb(var(--sg-slate-50) / <alpha-value>)",
          100: "rgb(var(--sg-slate-100) / <alpha-value>)",
          200: "rgb(var(--sg-slate-200) / <alpha-value>)",
          300: "rgb(var(--sg-slate-300) / <alpha-value>)",
          400: "rgb(var(--sg-slate-400) / <alpha-value>)",
          500: "rgb(var(--sg-slate-500) / <alpha-value>)",
          600: "rgb(var(--sg-slate-600) / <alpha-value>)",
          700: "rgb(var(--sg-slate-700) / <alpha-value>)",
          800: "rgb(var(--sg-slate-800) / <alpha-value>)",
          900: "rgb(var(--sg-slate-900) / <alpha-value>)",
          950: "rgb(var(--sg-slate-950) / <alpha-value>)",
        },
        brand: {
          50: "#eef2ff",
          100: "#e0e7ff",
          200: "#c7d2fe",
          300: "#a5b4fc",
          400: "#818cf8",
          500: "#6366f1",
          600: "#4f46e5",
          700: "#4338ca",
          800: "#3730a3",
          900: "#312e81",
        },
      },
      fontFamily: {
        sans: ["Inter", "Segoe UI", "system-ui", "sans-serif"],
      },
      boxShadow: {
        glow: "0 0 0 1px rgba(99,102,241,0.15), 0 18px 40px -20px rgba(79,70,229,0.55)",
      },
    },
  },
  plugins: [],
};
