# Private Web Archive

Prywatne, bezpłatne archiwum tygodniowych migawek witryny https://taniecerotycznygdansk.pl/.

## Założenia
- Archiwizacja w każdą sobotę przez GitHub Actions (01:00 UTC; 02:00 w Polsce zimą / 03:00 latem).
- Browsertrix Crawler tworzy standardowy plik WACZ.
- Google Apps Script na technicznym koncie Google odbiera WACZ i zapisuje go w prywatnym folderze Google Drive.
- Panel Apps Script pokazuje daty kopii i umożliwia otwieranie archiwum w ReplayWeb.page.
- Repozytorium pozostaje prywatne. Nie umieszczaj tutaj haseł, tokenów ani plików OAuth.

## Stan wdrożenia
Starter został zapisany w repozytorium. Backup NIE uruchomi się poprawnie, dopóki nie wdrożysz Apps Script i nie dodasz wymaganych sekretów GitHub.

## Konfiguracja Google Drive
1. Na koncie technicznym utwórz folder WebsiteArchive. Udostępnij go głównemu kontu Google jako Czytelnik.
2. Z konta technicznego otwórz https://script.google.com/ i utwórz projekt Apps Script.
3. Skopiuj gas/Code.gs do pliku Code.gs oraz gas/Index.html do pliku HTML o nazwie Index.
4. W Ustawienia projektu → Właściwości skryptu dodaj:
   - ARCHIVE_FOLDER_ID = identyfikator folderu Drive
   - UPLOAD_TOKEN = długi losowy sekret (minimum 32 znaki)
5. Wdróż jako aplikację internetową: wykonuj jako Ja (konto techniczne); dostęp: Każdy. Endpoint POST jest chroniony sekretem.
6. Skopiuj URL wdrożenia kończący się na /exec.

## Konfiguracja GitHub
W repozytorium Settings → Secrets and variables → Actions dodaj:
- ARCHIVE_UPLOAD_URL = URL Apps Script /exec
- ARCHIVE_UPLOAD_TOKEN = ten sam sekret co UPLOAD_TOKEN

## Pierwsze uruchomienie
Actions → Weekly website archive → Run workflow.

## Ograniczenia
- GitHub Actions cron używa UTC: godzina lokalna zmienia się wraz z czasem letnim.
- Darmowe limity GitHub i Google mogą się zmienić. Ustaw limit wydatków GitHub Actions na 0 USD, aby nie dopuścić do płatnego użycia.
- Apps Script ma limity czasu i rozmiaru żądań. Jeśli WACZ będzie zbyt duży, przesyłanie przez Apps Script może wymagać innej metody.
- Pierwszy crawl wymaga ręcznej kontroli odtwarzania i pokrycia podstron. Sam sukces crawlera nie jest dowodem kompletności.
- Crawler obejmuje linki w zakresie hosta. Nie omija logowania, CAPTCHA ani zabezpieczeń i nie wykonuje działań zmieniających dane.
- Archiwizuj tylko treści, do których przechowywania masz prawo.
