/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        obsidian: "#0a0e17",
        panel: "#111827",
        borderc: "#1f2937",
      },
    },
  },
  plugins: [],
};
