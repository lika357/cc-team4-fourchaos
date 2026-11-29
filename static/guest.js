async function record(csrf, kind, goal = "", card = "") {
  if (!csrf) return;
  return fetch("/interaction", {
    method: "POST",
    body: new URLSearchParams({ csrf, kind, goal, card }),
    keepalive: true
  }).catch(() => {});
}

const share = document.querySelector("#share");
share?.addEventListener("click", async () => {
  const { url, csrf } = share.dataset;
  const status = document.querySelector("#share-status");
  const address = document.querySelector("#share-url");
  void record(csrf, "share");
  status.textContent = "";
  if (navigator.share) {
    try {
      await navigator.share({ text: "Встретимся у кафе «Остановка» в ГЭС-2. Вот точка встречи", url });
      return;
    } catch (error) {
      if (error.name === "AbortError") return;
    }
  }
  try {
    await navigator.clipboard.writeText(url);
    address.hidden = true;
    status.textContent = "Ссылка скопирована";
    void record(csrf, "copy");
  } catch {
    address.hidden = false;
    address.focus();
    address.select();
    status.textContent = "Скопируйте ссылку";
  }
});

document.querySelector("[data-skip]")?.addEventListener("click", () => {
  document.querySelector("#detail").value = "";
});

const recommendation = document.querySelector(".recommendation");
if (recommendation && "IntersectionObserver" in window) {
  const { csrf, goal, card } = recommendation.dataset;
  let shown;
  const observer = new IntersectionObserver(entries => {
    if (entries.some(entry => entry.isIntersecting && entry.intersectionRatio >= 0.25)) {
      shown = record(csrf, "show", goal, card);
      observer.disconnect();
    }
  }, { threshold: 0.25 });
  observer.observe(recommendation);
  recommendation.querySelector("a").addEventListener("click", async () => {
    if (!shown) return;
    const response = await shown;
    if (response?.ok) void record(csrf, "open", goal, card);
  });
}
