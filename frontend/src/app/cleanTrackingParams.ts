const UNWANTED_UTM_SOURCE = "chatgpt.com";

/**
 * Returns a same-document path with `utm_source=chatgpt.com` removed.
 * Other query parameters and the hash are preserved. Returns null when
 * the current URL does not carry that tracking value.
 */
export function pathWithoutChatgptUtm(href: string): string | null {
  const url = new URL(href);
  const values = url.searchParams.getAll("utm_source");
  if (!values.includes(UNWANTED_UTM_SOURCE)) return null;

  url.searchParams.delete("utm_source");
  for (const value of values) {
    if (value !== UNWANTED_UTM_SOURCE) url.searchParams.append("utm_source", value);
  }

  const search = url.searchParams.toString();
  return `${url.pathname}${search ? `?${search}` : ""}${url.hash}`;
}

export function cleanUnwantedTrackingParams(): void {
  if (typeof window === "undefined") return;
  const next = pathWithoutChatgptUtm(window.location.href);
  if (next === null || next === `${window.location.pathname}${window.location.search}${window.location.hash}`) return;
  window.history.replaceState(window.history.state, "", next);
}
