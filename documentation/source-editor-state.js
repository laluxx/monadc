/* Small, DOM-independent invariants shared by Source Desk's edit lifecycle.
 * The textarea value normalizes line breaks to LF. The server is responsible
 * for reconstructing the file's exact physical line endings on disk.
 */
(function (root) {
  "use strict";

  function normalizeEditorText(value) {
    return String(value ?? "").replace(/\r\n?/g, "\n");
  }

  function isCurrentSave(source, expectedRevision, currentPath, currentRevision) {
    return Boolean(source && source === currentPath && expectedRevision === currentRevision);
  }

  function exportName(path) {
    const filename = String(path || "untitled.txt").split(/[\\/]/u).pop() || "untitled.txt";
    const safe = filename.replace(/[\u0000-\u001f\u007f<>:"|?*]/gu, "_");
    const extension = safe.lastIndexOf(".");
    return extension > 0
      ? `${safe.slice(0, extension)}.unsaved${safe.slice(extension)}`
      : `${safe}.unsaved.txt`;
  }

  const api = Object.freeze({ normalizeEditorText, isCurrentSave, exportName });
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (root) root.MonadSourceState = api;
})(typeof window !== "undefined" ? window : null);
