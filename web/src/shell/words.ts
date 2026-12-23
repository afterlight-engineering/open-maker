/** The app says so in its user agent. In a browser this is undefined. */
export const APP = !/OpenMakerApp/.test(navigator.userAgent) ? undefined : /Mac/i.test(navigator.userAgent) ? "mac" : "windows";

/** The key that goes with a letter. */
export const WITH = /Mac/i.test(navigator.userAgent) ? "⌘" : "Ctrl";

/** What the program that shows files is called here. */
export const FILES = /Mac/i.test(navigator.userAgent) ? "Finder" : /Windows/i.test(navigator.userAgent) ? "Explorer" : "your files";
