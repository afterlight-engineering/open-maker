import { forgetTyped } from "../lib/typed";
import "@testing-library/jest-dom/vitest";

// jsdom has no matchMedia, which the page asks about reduced motion.
if (!window.matchMedia) {
  Object.defineProperty(window, "matchMedia", {
    value: (query: string) => ({ matches: false, media: query, addEventListener: () => undefined, removeEventListener: () => undefined }),
  });
}

// Words that a test leaves in a field would come back in the next one, as they should for a person.
afterEach(forgetTyped);
