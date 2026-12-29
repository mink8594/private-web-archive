const PROP_FOLDER = "ARCHIVE_FOLDER_ID";
const SITE_URL = "https://taniecerotycznygdansk.pl/";

function doGet() {
  const folderId = PropertiesService.getScriptProperties().getProperty(PROP_FOLDER);
  if (!folderId) {
    return HtmlService.createHtmlOutput("Brak właściwości ARCHIVE_FOLDER_ID. Skonfiguruj panel.");
  }

  try {
    const archives = listArchives_(folderId);
    const template = HtmlService.createTemplateFromFile("Index");
    template.archivesJson = JSON.stringify(archives).replace(/</g, "\\u003c");
    template.siteUrl = SITE_URL;
    return template.evaluate()
      .setTitle("Prywatne archiwum – taniecerotycznygdansk.pl")
      .addMetaTag("viewport", "width=device-width, initial-scale=1");
  } catch (err) {
    return HtmlService.createHtmlOutput(
      "Nie można odczytać folderu archiwum. Sprawdź, czy konto otwierające panel ma dostęp do folderu. Szczegóły: " +
      String(err && err.message || err)
    );
  }
}

function listArchives_(folderId) {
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
      size: file.getSize()
    });
  }

  items.sort((a, b) => b.date.localeCompare(a.date));
  return items;
}
