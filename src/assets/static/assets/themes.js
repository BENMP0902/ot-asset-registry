// Aplicar el tema antes del primer renderizado. La preferencia pertenece al navegador.
(() => {
  const root = document.documentElement;
  const storageKey = "ot-asset-registry.theme";
  const themes = ["industrial", "cyber", "contrast"];
  let theme = themes[0];
  try {
    const saved = localStorage.getItem(storageKey);
    if (themes.includes(saved)) theme = saved;
  } catch {
    // El almacenamiento puede estar bloqueado en un equipo compartido.
  }
  root.dataset.theme = theme;
  document.addEventListener("DOMContentLoaded", () => {
    const picker = document.querySelector("[data-theme-picker]");
    const options = picker.querySelectorAll("[data-theme-choice]");
    function select(value) {
      root.dataset.theme = value;
      for (const option of options) {
        option.setAttribute("aria-pressed", String(option.dataset.themeChoice === value));
      }
    }
    select(theme);
    picker.hidden = false;
    for (const option of options) {
      option.addEventListener("click", () => {
        select(option.dataset.themeChoice);
        try {
          localStorage.setItem(storageKey, root.dataset.theme);
        } catch {
          // El tema sigue activo en la página aunque no se pueda guardar.
        }
      });
    }
  });
})();
