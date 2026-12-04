import test from "node:test";
import assert from "node:assert/strict";
import { normalizeDownloadProgress } from "./download-progress.mjs";

test("unknown or non-finite progress remains indeterminate", () => {
  for (const value of [null, undefined, Number.NaN, Number.POSITIVE_INFINITY, -1, "34"]) {
    assert.equal(normalizeDownloadProgress(value), null);
  }
});

test("finite progress stays within the supported percentage range", () => {
  assert.equal(normalizeDownloadProgress(0), 0);
  assert.equal(normalizeDownloadProgress(43.2), 43.2);
  assert.equal(normalizeDownloadProgress(123), 100);
});
