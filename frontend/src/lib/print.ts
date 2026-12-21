/** Print a single portal sheet (see the print rules in index.css). */
export function printSheet(id: string) {
  const el = document.getElementById(id);
  if (!el) return;
  el.classList.add("print-active");
  const done = () => { el.classList.remove("print-active"); window.removeEventListener("afterprint", done); };
  window.addEventListener("afterprint", done);
  window.print();
  setTimeout(done, 1000);
}
