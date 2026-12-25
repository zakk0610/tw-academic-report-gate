/* Site settings. Edit after deploying the Google Apps Script receiver
 * (see apps-script/README.md). Leave feedbackEndpoint empty to turn off
 * all feedback sending; the checker itself still works.
 */
window.APP_CONFIG = {
  feedbackEndpoint: "https://script.google.com/macros/s/AKfycbx_EBdhpaCJ4LBuDooaRMYkgvsgFI5TBC886ZjUOpiv923OU7HXahK5Xv7L8fUeuq_owg/exec",
  repoUrl: "https://github.com/zakk0610/tw-academic-report-gate",
  // Where to load Pyodide from (must end with "/"). Empty = public jsDelivr CDN.
  pyodideBase: "",
};
