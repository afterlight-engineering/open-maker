/**
 * The page may stand below another address, such as `/design`. Then `open_maker/hosted.py` writes that into `index.html`, and here it
 * is read. Every address of our own that the browser asks for goes through this. What the page loads of itself needs no such care: its
 * files know each other by where they lie (`vite.config.ts`).
 */
export const below = (address: string) => (document.documentElement.dataset.below ?? "") + address;
