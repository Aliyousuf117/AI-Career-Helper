/** Tailwind build for app/static/css/tailwind.css (run: npm run build:css). */
module.exports = {
  darkMode: "class",
  content: [
    "./app/templates/**/*.html",
    "./app/static/js/**/*.js",
    "./app/**/*.py",
  ],
  theme: { extend: {} },
  plugins: [],
};
