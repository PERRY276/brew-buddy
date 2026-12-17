/**
 * Wraps a rendered <table> in a strictly bounded horizontal scroll viewport
 * so wide tables stay inside the card and never overflow mobile viewports.
 */
function createTableSlider(tableEl) {
  const shell = document.createElement("div");
  shell.className = "table-slider-box";

  const viewport = document.createElement("div");
  viewport.className = "table-scroll-viewport";
  viewport.appendChild(tableEl);

  shell.appendChild(viewport);
  return shell;
}
