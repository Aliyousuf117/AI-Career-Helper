/** Tailwind build for app/static/css/tailwind.css (run: npm run build:css).
 *
 * The templates keep their class names; the brand changes what the names mean:
 *   slate   = ink and neutral surfaces          indigo = Path Blue: actions, links, what you have
 *   emerald = finished or met (blue, not green)  sky   = neutral information
 *   amber   = partial, or waiting for attention  rose  = errors and deletion only
 * Yellow (`step`) is the one next step on a screen and orange (`goal`) is the job.
 * Dark-mode twins live in scripts/build_dark_css.py. The guide is docs/brand.md. */
module.exports = {
  darkMode: "class",
  content: [
    "./app/templates/**/*.html",
    "./app/static/js/**/*.js",
    "./app/**/*.py",
  ],
  theme: {
    extend: {
      colors: {
        slate: { 50: "#f6f7fb", 100: "#e9eefa", 200: "#d3dbec", 300: "#a9b8da", 400: "#6b83bb", 500: "#4b5777", 600: "#4b5777", 700: "#33405f", 800: "#1c2a4c", 900: "#101c38", 950: "#0b1326" },
        indigo: { 50: "#f0f4fd", 100: "#e6edfc", 200: "#c3d3f7", 300: "#9dbaff", 400: "#2f67ec", 500: "#1757ea", 600: "#0c3696", 700: "#0a2c7b", 800: "#0a2462", 900: "#101c38" },
        emerald: { 50: "#e6edfc", 100: "#d5e1fa", 200: "#c3d3f7", 300: "#9dbaff", 500: "#0c3696", 600: "#0c3696", 700: "#0c3696", 800: "#0a2c7b" },
        sky: { 50: "#e9eefa", 100: "#dbe4f7", 500: "#6b83bb", 700: "#33405f" },
        amber: { 50: "#fff6cc", 100: "#ffefa6", 200: "#ecd98a", 500: "#ffd300", 700: "#5f5213", 800: "#544911" },
        rose: { 50: "#fdecee", 100: "#fad6da", 200: "#f2b3bb", 500: "#cf2b41", 600: "#b3152a", 700: "#9b1023" },
        step: { DEFAULT: "#ffd300", hover: "#ffe04d" },
        goal: { DEFAULT: "#ff7400", strong: "#e06500" },
        ink: "#101c38",
      },
      fontFamily: {
        display: ['"Readex Pro"', '"Segoe UI"', "Tahoma", "system-ui", "sans-serif"],
        sans: ['"IBM Plex Sans"', '"IBM Plex Sans Arabic"', '"Segoe UI"', "Tahoma", "system-ui", "sans-serif"],
      },
      // SemiBold is the heaviest weight in the brand, so only three weights are loaded.
      fontWeight: { bold: "600", extrabold: "600" },
      borderRadius: { "2xl": "12px", xl: "12px", lg: "6px" },
    },
  },
  plugins: [],
};
