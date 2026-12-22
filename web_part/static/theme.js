// Loaded in <head> without "defer", so the theme is set before the page is drawn
const THEME_KEY = "theme";

function readSavedTheme() {
  try {
    return localStorage.getItem(THEME_KEY);
  } catch (error) {
    // Browsers that block storage throw here
    console.warn("Could not read the saved theme:", error);
    return null;
  }
}

function saveTheme(theme) {
  try {
    localStorage.setItem(THEME_KEY, theme);
  } catch (error) {
    console.warn("Could not save the theme:", error);
  }
}

function chooseStartTheme() {
  const savedTheme = readSavedTheme();
  if (savedTheme === "dark") {
    return "dark";
  }
  return "light";
}

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;

  const button = document.getElementById("theme-toggle");
  if (button === null) {
    return;
  }
  // Screen readers announce this as on or off, and the CSS moves the knob with it
  button.setAttribute("aria-checked", String(theme === "dark"));
}

function switchTheme() {
  let nextTheme = "dark";
  if (document.documentElement.dataset.theme === "dark") {
    nextTheme = "light";
  }
  saveTheme(nextTheme);
  applyTheme(nextTheme);
}

function setUpToggle() {
  const button = document.getElementById("theme-toggle");
  if (button === null) {
    return;
  }
  button.addEventListener("click", switchTheme);
  applyTheme(document.documentElement.dataset.theme);
}

applyTheme(chooseStartTheme());
document.addEventListener("DOMContentLoaded", setUpToggle);

// The Back button can restore an old copy of a page, with the theme it had then
window.addEventListener("pageshow", () => applyTheme(chooseStartTheme()));
