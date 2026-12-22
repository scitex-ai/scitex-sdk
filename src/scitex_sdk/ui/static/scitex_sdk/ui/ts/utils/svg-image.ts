/** Draw a finished SVG as an image: it looks the same, and nothing in it can run or load. */
export function appendSvgImage(wrapper: HTMLElement, svg: string, alt: string): void {
  const url = URL.createObjectURL(new Blob([svg], { type: "image/svg+xml;charset=utf-8" }));
  const image = document.createElement("img");
  image.src = url;
  image.alt = alt;
  image.style.maxWidth = "100%";
  image.style.height = "auto";
  const revoke = () => URL.revokeObjectURL(url);
  image.addEventListener("load", revoke, { once: true });
  image.addEventListener("error", revoke, { once: true });
  wrapper.replaceChildren(image);
}
