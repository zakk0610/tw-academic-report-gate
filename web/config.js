/* Site settings. Edit after deploying the Google Apps Script receiver
 * (see apps-script/README.md). Leave feedbackEndpoint empty to turn off
 * all feedback sending; the checker itself still works.
 */
window.APP_CONFIG = {
  feedbackEndpoint: "",
  repoUrl: "https://github.com/zakk0610/tw-academic-report-gate",
  // Where to load Pyodide from (must end with "/"). Empty = public jsDelivr CDN.
  pyodideBase: "",
};
