/** Fade out the branded launch screen in index.html once the app is ready. */
export function hideSplash() {
  const el = document.getElementById("splash");
  if (!el || el.dataset.hiding) return;
  el.dataset.hiding = "1";
  el.style.opacity = "0";
  setTimeout(() => el.remove(), 450);
}
