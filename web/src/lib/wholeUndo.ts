/**
 * For a textarea whose words React keeps: `ref={wholeUndo}`. React writes them into its default value, too, at every letter. Chromium takes
 * that for a change from elsewhere, and then one ⌘Z brings back one letter instead of what was typed. Nobody here reads the default value.
 */
export const wholeUndo = (field: HTMLTextAreaElement | null) => {
  if (field) Object.defineProperty(field, "defaultValue", { value: "", writable: true, configurable: true });
};
