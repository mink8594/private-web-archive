/**
 * Publiczny panel archiwum.
 * Lista migawek pochodzi bezpośrednio z publicznych GitHub Releases.
 * Google Drive nie jest już wykorzystywany przez panel.
 */
const SITE_URL = "https://taniecerotycznygdansk.pl/";
const RELEASES_API = "https://api.github.com/repos/mink8594/private-web-archive/releases?per_page=100";

function doGet() {
  const template = HtmlService.createTemplateFromFile("Index");
  template.siteUrl = SITE_URL;
  template.releasesApi = RELEASES_API;
  return template.evaluate()
    .setTitle("Archiwum strony – taniecerotycznygdansk.pl")
    .addMetaTag("viewport", "width=device-width, initial-scale=1");
}
