// Where this page stands: in the side bar, in mentat's own editor tab, or as the Details tab beside that one (tab.js).
const has = (cls: string): boolean => document.body.classList.contains(cls);
export const inTab = has("in-tab");
export const isDetails = has("details");
