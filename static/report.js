async function refreshReport() {
  const status = document.querySelector("#sync");
  try {
    if (document.hidden) return;
    const response = await fetch(location.href, {cache: "no-store"});
    if (!response.ok) throw new Error();
    const next = new DOMParser().parseFromString(await response.text(), "text/html");
    const panels = [...document.querySelectorAll("main > section")];
    const fresh = [...next.querySelectorAll("main > section")];
    if (fresh.length !== panels.length) throw new Error();
    panels.forEach((panel, index) => {
      const replacement = fresh[index];
      const form = panel.querySelector("form");
      if (form) {
        // Keep date inputs and keyboard focus in the original form.
        let old = form.nextElementSibling;
        while (old) {
          const sibling = old.nextElementSibling;
          old.remove();
          old = sibling;
        }
        panel.append(...replacement.querySelectorAll("form ~ *"));
      } else {
        panel.replaceChildren(...replacement.childNodes);
      }
    });
    status.textContent = "Обновлено в " + new Date().toLocaleTimeString("ru-RU");
  } catch {
    status.textContent = "Нет связи с сервером. Повторяем подключение…";
  } finally {
    setTimeout(refreshReport, 3000);
  }
}
setTimeout(refreshReport, 3000);
