/** The app's own window to choose a folder. Nothing comes back when it is closed. In a browser the server opens one instead. */
export function chosenInApp(): Promise<string | null> {
  return new Promise((done) => {
    window.addEventListener("open-maker-folder", (event) => done((event as CustomEvent<string | null>).detail), { once: true });
    window.open("open-maker:folder"); // `desktop/src/main.ts` hears it, and opens no page
  });
}
