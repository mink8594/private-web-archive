const PROP_FOLDER = "ARCHIVE_FOLDER_ID";
const PROP_R2_PUBLIC_BASE = "R2_PUBLIC_BASE_URL";
const SITE_URL = "https://taniecerotycznygdansk.pl/";

function doGet() {
  const props = PropertiesService.getScriptProperties();
  const folderId = props.getProperty(PROP_FOLDER);
  const r2BaseUrl = (props.getProperty(PROP_R2_PUBLIC_BASE) || "").replace(/\/+$/, "");

  if (!folderId) {
    return HtmlService.createHtmlOutput("Brak właściwości ARCHIVE_FOLDER_ID. Skonfiguruj panel.");
  }

  try {
    const archives = listArchives_(folderId, r2BaseUrl);
    const template = HtmlService.createTemplateFromFile("Index");
    template.archivesJson = JSON.stringify(archives).replace(/</g, "\\u003c");
    template.siteUrl = SITE_URL;
    template.r2Configured = Boolean(r2BaseUrl);
    return template.evaluate()
      .setTitle("Archiwum – taniecerotycznygdansk.pl")
      .addMetaTag("viewport", "width=device-width, initial-scale=1");
  } catch (err) {
    return HtmlService.createHtmlOutput(
      "Nie można odczytać folderu archiwum. Sprawdź dostęp do folderu. Szczegóły: " +
      escapeHtml_(String(err && err.message || err))
    );
  }
}

function listArchives_(folderId, r2BaseUrl) {
  const folder = DriveApp.getFolderById(folderId);
  const files = folder.getFiles();
  const items = [];

  while (files.hasNext()) {
    const file = files.next();
    const match = file.getName().match(/^taniecerotycznygdansk-(\d{4}-\d{2}-\d{2})\.wacz$/);
    if (!match || file.isTrashed()) continue;
    items.push({
      id: file.getId(),
      name: file.getName(),
      date: match[1],
      size: file.getSize(),
      publicUrl: r2BaseUrl ? r2BaseUrl + "/" + encodeURIComponent(file.getName()) : ""
    });
  }

  items.sort((a, b) => b.date.localeCompare(a.date));
  return items;
}

function escapeHtml_(value) {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}
