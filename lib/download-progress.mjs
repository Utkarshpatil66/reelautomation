/** @param {unknown} value @returns {number | null} */
export function normalizeDownloadProgress(value) {
  if (typeof value !== "number" || !Number.isFinite(value) || value < 0) return null;
  return Math.min(100, value);
}
