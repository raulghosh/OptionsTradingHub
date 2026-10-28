// CLAUDE.md, "Service naming and display names": split before a capital that follows a
// lowercase letter or digit, and before the last capital of an acronym run that starts a new
// word, so SPXTermStructure reads "SPX Term Structure". The one copy of this rule in the web UI.
const SPLIT = /(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])/g;

/** PascalCase service id -> spaced display name. */
export function displayName(serviceId: string): string {
  return serviceId.replace(SPLIT, " ");
}
