# Private Web Archive

Prywatne archiwum tygodniowych migawek witryny https://taniecerotycznygdansk.pl/.

## Architektura

- GitHub Actions uruchamia Browsertrix Crawler w każdą sobotę.
- Browsertrix zapisuje migawkę WACZ.
- GitHub Actions wysyła WACZ do Google Apps Script na koncie technicznym.
- Aplikacja A zapisuje plik na prywatnym Google Drive konta technicznego.
- Oddzielna Aplikacja B pokazuje kalendarz i uruchamia ReplayWeb.page dla wybranej migawki — bez ręcznego pobierania pliku.

## Aktualny stan

- Aplikacja A (odbiornik): wdrożona i przetestowana.
- GitHub Actions: test zakończony powodzeniem; pierwsze archiwum WACZ zostało przesłane.
- Pierwsze archiwum: pobrane i poprawnie odtworzone w ReplayWeb.page.
- Panel kalendarza: kod przygotowany w `gas/Index.html` i `gas/panel/Code.gs`; wymaga utworzenia osobnego projektu Apps Script i wdrożenia.

Nie zapisuj haseł, tokenów ani danych OAuth w repozytorium.

## 1. Google Drive

Folder z archiwami należy do konta technicznego. Konto główne ma do niego dostęp jako Edytor (zgodnie z wybraną konfiguracją użytkownika). Panel wykonuje odczyt jako zalogowany użytkownik, dlatego konto otwierające panel musi mieć dostęp do folderu.

## 2. Aplikacja A — odbiornik uploadu

Plik źródłowy: `gas/Code.gs`.

W osobnym projekcie Apps Script na koncie technicznym ustaw właściwości:
- `ARCHIVE_FOLDER_ID` = identyfikator folderu z archiwami;
- `UPLOAD_TOKEN` = tajny losowy token.

Wdróż jako Aplikacja internetowa:
- wykonuj jako: Ja (konto techniczne);
- dostęp: Każdy.

URL kończący się na `/exec` jest wartością sekretu GitHub `ARCHIVE_UPLOAD_URL`. Token musi być identyczny z sekretem GitHub `ARCHIVE_UPLOAD_TOKEN`.

Aplikacja A ma prostą odpowiedź GET i przyjmuje pliki WACZ przez POST z tokenem. Nie pokazuje listy plików.

## 3. Aplikacja B — panel kalendarza i odtwarzacz

Utwórz **nowy, oddzielny projekt Apps Script** na koncie technicznym (nie zmieniaj projektu A).

Skopiuj:
- zawartość `gas/panel/Code.gs` do pliku `Code.gs`;
- zawartość `gas/Index.html` do pliku HTML o nazwie `Index`.

Właściwości projektu B:
- `ARCHIVE_FOLDER_ID` = ten sam identyfikator folderu Google Drive.

Wdróż projekt B jako Aplikacja internetowa:
- wykonuj jako: **Użytkownik uzyskujący dostęp do aplikacji internetowej**;
- kto ma dostęp: **Każdy użytkownik z kontem Google** (lub równoważna opcja dostępna w interfejsie).

Otwieraj panel po zalogowaniu na konto główne, któremu udostępniono folder archiwum. Nie ustawiaj panelu jako publicznego bez logowania.

### Odtwarzanie bez pobierania

Panel pobiera z Drive identyfikatory, daty i rozmiary plików WACZ. Kliknięcie zielonego dnia otwiera odtwarzacz ReplayWeb.page z adresem źródłowym `googledrive://FILE_ID`. ReplayWeb.page obsługuje archiwa z Google Drive i może poprosić o autoryzację Google.

Zainstaluj integrację ReplayWeb.page z Google Drive:
https://workspace.google.com/marketplace/app/replaywebpage/160798412227

Panel osadza ReplayWeb.page w ramce i równolegle udostępnia przycisk otwarcia odtwarzacza w nowej karcie. Jeśli przeglądarka lub przepływ autoryzacji Google zablokuje odtwarzanie w ramce, użyj przycisku nowej karty — plik nadal jest odtwarzany bez ręcznego pobierania.

## 4. GitHub Actions

W repozytorium: Settings → Secrets and variables → Actions:
- `ARCHIVE_UPLOAD_URL` = URL wdrożenia A (/exec);
- `ARCHIVE_UPLOAD_TOKEN` = ten sam sekret co `UPLOAD_TOKEN` w Aplikacji A.

## 5. Harmonogram i limity

- Harmonogram: sobota 01:00 UTC, czyli 02:00 w Polsce zimą i 03:00 latem.
- Crawler: limit 20 minut; job: limit 25 minut.
- Odbiornik ma limit bezpieczeństwa 30 MB na jeden WACZ. Apps Script ma także własne limity czasu i rozmiaru żądań, więc rzeczywisty upload należy testować.
- Folder Drive musi mieć wystarczającą przestrzeń.
- Zakres crawla jest ograniczony do hosta `taniecerotycznygdansk.pl`; crawler nie omija logowania ani CAPTCHA.
- Po każdym przebiegu należy sprawdzić wynik GitHub Actions i obecność pliku w Drive. Pełność archiwum potwierdza test odtworzenia.

## Struktura

- `.github/workflows/weekly-archive.yml` — cotygodniowy workflow.
- `scripts/upload_to_gas.py` — przesyłanie WACZ.
- `gas/Code.gs` — odbiornik Aplikacji A.
- `gas/panel/Code.gs` — logika panelu B.
- `gas/Index.html` — kalendarz i osadzony odtwarzacz.
- `config/site.json` — ustawienia witryny.
