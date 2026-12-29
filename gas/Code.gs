const PROP_FOLDER = "ARCHIVE_FOLDER_ID";
const PROP_TOKEN = "UPLOAD_TOKEN";
const MAX_ARCHIVE_BYTES = 30 * 1024 * 1024;

function doGet() {
  const folderId = PropertiesService.getScriptProperties().getProperty(PROP_FOLDER);
  if (!folderId) return HtmlService.createHtmlOutput("Archiwum nie jest jeszcze skonfigurowane.");
  const template = HtmlService.createTemplateFromFile("Index");
  template.archives = listArchives_();
  return template.evaluate().setTitle("Prywatne archiwum stron")
    .addMetaTag("viewport", "width=device-width, initial-scale=1");
}

function doPost(e) {
  try {
    const props = PropertiesService.getScriptProperties();
    const expected = props.getProperty(PROP_TOKEN) || "";
    if (!expected) return json_({ok:false, error:"UPLOAD_TOKEN is not configured"});
    const body = JSON.parse((e && e.postData && e.postData.contents) || "{}");
    if (!constantTimeEqual_(String(body.token || ""), expected))
      return json_({ok:false, error:"Unauthorized"});
    const filename = String(body.filename || "");
    if (!/^taniecerotycznygdansk-\d{4}-\d{2}-\d{2}\.wacz$/.test(filename))
      return json_({ok:false, error:"Invalid archive filename"});
    const encoded = String(body.base64 || "");
    if (!encoded) return json_({ok:false, error:"Missing archive payload"});
    const estimatedBytes = Math.floor(encoded.length * 3 / 4);
    if (estimatedBytes > MAX_ARCHIVE_BYTES)
      return json_({ok:false, error:"Archive exceeds the configured 30 MB upload safety limit"});
    const bytes = Utilities.base64Decode(encoded);
    if (!bytes.length) return json_({ok:false, error:"Empty archive"});
    const folder = DriveApp.getFolderById(props.getProperty(PROP_FOLDER));
    // Idempotent retry: replace only an existing file for the same snapshot date.
    const existing = folder.getFilesByName(filename);
    while (existing.hasNext()) existing.next().setTrashed(true);
    const blob = Utilities.newBlob(bytes, "application/wacz", filename);
    const file = folder.createFile(blob);
    file.setDescription("Weekly website snapshot. Verify the associated GitHub Actions run and replay before treating it as complete.");
    return json_({ok:true, fileId:file.getId(), name:file.getName(), size:file.getSize(), url:file.getUrl()});
  } catch (err) {
    return json_({ok:false, error:String(err && err.message || err)});
  }
}

function listArchives_() {
  const folderId = PropertiesService.getScriptProperties().getProperty(PROP_FOLDER);
  const files = DriveApp.getFolderById(folderId).getFiles();
  const items = [];
  while (files.hasNext()) {
    const file = files.next();
    if (/^taniecerotycznygdansk-\d{4}-\d{2}-\d{2}\.wacz$/.test(file.getName())) {
      const match = file.getName().match(/(\d{4}-\d{2}-\d{2})/);
      items.push({name:file.getName(), date:match ? match[1] : "", url:file.getUrl(), size:file.getSize()});
    }
  }
  items.sort((a,b) => b.date.localeCompare(a.date));
  return items;
}

function constantTimeEqual_(a, b) {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

function json_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}
