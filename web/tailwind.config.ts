import type { Config } from "tailwindcss";

// 午夜片场设计令牌：与 lib/theme 及 CSS 变量同源
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        base: "#0B0E14",
        surface: "#141925",
        border: "#232A3B",
        gold: "#E8B670",
        cyan: "#5BD6D0",
        amber: "#F2A65A",
        rose: "#E5688A",
        jade: "#7BD88F",
        "text-hi": "#ECF0F8",
        "text-mid": "#9AA4BC",
        "text-low": "#5C6480",
      },
      fontFamily: {
        display: ["Space Grotesk", "Sora", "HarmonyOS Sans", "sans-serif"],
        body: ["Inter", "HarmonyOS Sans", "sans-serif"],
      },
      boxShadow: {
        glow: "0 0 24px -4px rgba(91,214,208,0.45)",
        "glow-gold": "0 0 24px -4px rgba(232,182,112,0.5)",
      },
      transitionTimingFunction: {
        stage: "cubic-bezier(0.65,0,0.35,1)",
        enter: "cubic-bezier(0.22,1,0.36,1)",
      },
    },
  },
  plugins: [],
} satisfies Config;
