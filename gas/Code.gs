const PROP_FOLDER = "ARCHIVE_FOLDER_ID";
const PROP_TOKEN = "UPLOAD_TOKEN";
const MAX_ARCHIVE_BYTES = 30 * 1024 * 1024;

/**
 * APLIKACJA A – publiczny odbiornik archiwów.
 * Nie udostępnia listy ani zawartości archiwum.
 */
function doGet() {
  return HtmlService.createHtmlOutput(
    "Private Web Archive – endpoint odbioru archiwów."
  );
}

/**
 * Odbiera archiwum WACZ przesłane przez GitHub Actions.
 * Dostęp do zapisu zabezpiecza tajny token.
 */
function doPost(e) {
  try {
    const props = PropertiesService.getScriptProperties();
    const expectedToken = props.getProperty(PROP_TOKEN) || "";
    const folderId = props.getProperty(PROP_FOLDER) || "";

    if (!expectedToken) {
      return json_({ok:false, error:"UPLOAD_TOKEN is not configured"});
    }
    if (!folderId) {
      return json_({ok:false, error:"ARCHIVE_FOLDER_ID is not configured"});
    }
    if (!e || !e.postData || !e.postData.contents) {
      return json_({ok:false, error:"Missing POST data"});
    }

    const body = JSON.parse(e.postData.contents);
    if (!constantTimeEqual_(String(body.token || ""), expectedToken)) {
      return json_({ok:false, error:"Unauthorized"});
    }

    const filename = String(body.filename || "");
    if (!/^taniecerotycznygdansk-\d{4}-\d{2}-\d{2}\.wacz$/.test(filename)) {
      return json_({ok:false, error:"Invalid archive filename"});
    }

    const encoded = String(body.base64 || "");
    if (!encoded) return json_({ok:false, error:"Missing archive payload"});

    const estimatedBytes = Math.floor(encoded.length * 3 / 4);
    if (estimatedBytes > MAX_ARCHIVE_BYTES) {
      return json_({ok:false, error:"Archive exceeds the configured 30 MB upload safety limit"});
    }

    const bytes = Utilities.base64Decode(encoded);
    if (!bytes.length) return json_({ok:false, error:"Empty archive"});
    if (bytes.length > MAX_ARCHIVE_BYTES) {
      return json_({ok:false, error:"Archive exceeds the configured 30 MB upload safety limit"});
    }

    const folder = DriveApp.getFolderById(folderId);
    const blob = Utilities.newBlob(bytes, "application/wacz", filename);
    const file = folder.createFile(blob);
    file.setDescription(
      "Weekly public website snapshot. Verify the associated GitHub Actions run and replay before treating it as complete."
    );

    // Strona źródłowa jest publiczna, więc archiwum również może być publiczne.
    // Pozwala to otwierać link do pliku bez zapraszania konkretnych kont.
    file.setSharing(DriveApp.Access.ANYONE_WITH_LINK, DriveApp.Permission.VIEW);

    // Po udanym zapisie usuń starsze pliki o tej samej nazwie.
    const existing = folder.getFilesByName(filename);
    while (existing.hasNext()) {
      const oldFile = existing.next();
      if (oldFile.getId() !== file.getId()) oldFile.setTrashed(true);
    }

    return json_({
      ok:true,
      fileId:file.getId(),
      name:file.getName(),
      size:file.getSize(),
      url:file.getUrl()
    });
  } catch (err) {
    return json_({ok:false, error:String(err && err.message || err)});
  }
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
