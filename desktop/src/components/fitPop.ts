/** Ref for a drop-down that opens to the right of its button: moves it left when it would run off the window. */
export const fitPop = (e: HTMLElement | null) => {
  if (!e) return;
  const over = e.getBoundingClientRect().right - (window.innerWidth - 12);
  if (over > 0) e.style.left = `${-over}px`;
};
