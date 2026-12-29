# Private Web Archive

Cotygodniowe archiwum witryny https://taniecerotycznygdansk.pl/.

## Ustalenia

- Nie korzystamy z Cloudflare R2 — aktywacja wymaga podania metody płatności.
- Nie chcemy pobierać WACZ na komputer użytkownika.
- Google Drive konta technicznego pozostaje magazynem kopii.
- Docelowo odtwarzanie ma działać bez logowania Google i bez lokalnego pobierania.
- Ponieważ strona jest publiczna, same archiwa mogą być publicznie dostępne.

## Obecny przepływ

1. GitHub Actions uruchamia Browsertrix Crawler w soboty o 01:00 UTC.
2. Crawler tworzy plik WACZ.
3. `scripts/upload_to_gas.py` wysyła WACZ do Google Apps Script.
4. `gas/Code.gs` zapisuje plik w folderze Google Drive konta technicznego.
5. Panel `gas/panel/Code.gs` + `gas/Index.html` wyświetla kalendarz archiwów i przekazuje wybrany plik do ReplayWeb.page przez `googledrive://FILE_ID`.

## Ważne ograniczenie ReplayWeb.page

ReplayWeb.page wymaga autoryzacji Google przy dostępie do archiwów z Drive. Dokumentacja wskazuje, że publiczne pliki Drive mogą czasem działać bez autoryzacji, ale jest to obsługiwane tylko dla małych plików. Nie zakładamy więc, że samo ustawienie „Każdy, kto ma link” rozwiąże problem dla większych WACZ.

ReplayWeb.page może odtwarzać pliki WACZ z publicznego adresu HTTPS, ale serwer musi zapewniać CORS i najlepiej obsługiwać HTTP Range. Docelową bezpłatną opcją do sprawdzenia jest istniejący hosting witryny — umieszczenie plików WACZ w publicznym katalogu tej samej domeny i dodanie nagłówków CORS. To nie wymaga nowej usługi ani danych karty, ale wymaga ustalenia sposobu przesyłania plików na obecny hosting (np. FTP/SFTP).

## Google Drive i Apps Script

### Aplikacja A — odbiornik uploadu

Plik: `gas/Code.gs`.

Właściwości skryptu:
- `ARCHIVE_FOLDER_ID` — ID folderu z archiwami;
- `UPLOAD_TOKEN` — tajny token.

Wdrożenie jako aplikacja internetowa:
- wykonuj jako konto techniczne;
- dostęp: każdy;
- URL /exec zapisany jako GitHub Secret `ARCHIVE_UPLOAD_URL`;
- token zapisany jako GitHub Secret `ARCHIVE_UPLOAD_TOKEN`.

### Aplikacja B — panel

Pliki:
- `gas/panel/Code.gs`
- `gas/Index.html`

Właściwość:
- `ARCHIVE_FOLDER_ID` — ten sam folder Drive.

Panel należy wdrożyć jako osobną aplikację internetową. Konto otwierające panel musi mieć dostęp do folderu. Po zmianie kodu trzeba utworzyć nową wersję istniejącego wdrożenia Apps Script.

### ReplayWeb.page

Dokumentacja:
- https://replayweb.page/docs/user-guide/locations/
- https://replayweb.page/docs/user-guide/sharing/
- https://replayweb.page/docs/cors-settings/

## GitHub Actions

Workflow: `.github/workflows/weekly-archive.yml`.

- Harmonogram: sobota 01:00 UTC (02:00 w Polsce zimą, 03:00 latem).
- Crawler: limit 20 minut.
- Job: limit 25 minut.
- Zakres: host `taniecerotycznygdansk.pl`.
- Google Apps Script odbiornik ma limit bezpieczeństwa 30 MB na plik.

## Następny etap

Ustalić dostawcę i sposób dostępu do obecnego hostingu strony. Następnie przygotować upload WACZ przez SFTP/FTP do publicznego katalogu, dodać nagłówki CORS i zmienić panel na adres HTTPS archiwum. Test odtwarzania ma potwierdzić, że przeglądarka pobiera tylko wymagane fragmenty WACZ, bez ręcznego zapisywania pliku na komputerze.

## Bezpieczeństwo

Nie umieszczaj haseł, tokenów ani kluczy w repozytorium. Dane dostępowe do hostingu będą przechowywane wyłącznie w GitHub Secrets.
