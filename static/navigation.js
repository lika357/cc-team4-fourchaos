// Replace only the route content so the masthead keeps its animation.
let pending;
async function openRoute(url, push) {
  pending?.abort();
  const task = new AbortController();
  pending = task;
  try {
    const response = await fetch(url, {signal: task.signal});
    if (!response.ok) throw new Error("Route unavailable");
    const documentNext = new DOMParser().parseFromString(await response.text(), "text/html");
    const next = documentNext.querySelector("main > section");
    if (!next) throw new Error("Route missing");
    if (task.signal.aborted) return;
    document.querySelector("main > section").replaceWith(next);
    if (push) history.pushState(null, "", url);
    next.querySelector("h1")?.focus({preventScroll: true});
    scrollTo(0, 0);
  } catch {
    if (!task.signal.aborted) location.assign(url);
  }
}

document.addEventListener("click", event => {
  if (event.defaultPrevented || event.button || event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return;
  const link = event.target.closest("main > section a");
  if (!link || link.target || link.hasAttribute("download")) return;
  const url = new URL(link.href);
  if (url.origin !== location.origin || url.pathname !== location.pathname || !url.searchParams.has("page")) return;
  event.preventDefault();
  void openRoute(url, true);
});
window.addEventListener("popstate", () => void openRoute(location.href, false));
