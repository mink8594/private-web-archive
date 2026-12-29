# Private Web Archive

Prywatne archiwum tygodniowych migawek witryny https://taniecerotycznygdansk.pl/.

## Architektura

- GitHub Actions uruchamia Browsertrix Crawler w każdą sobotę.
- Browsertrix zapisuje migawkę WACZ.
- GitHub Actions wysyła WACZ do Google Apps Script na koncie technicznym.
- Apps Script zapisuje plik na Google Drive konta technicznego.
- Drugi deployment Apps Script pokazuje prywatny panel kalendarza użytkownikowi zalogowanemu na główne konto Google.

## Ważne: stan projektu

Pliki startowe są już w repozytorium. **Automatyzacja nie jest jeszcze aktywna**: wymaga wdrożenia dwóch wersji web app Apps Script, ustawienia sekretów GitHub i pierwszego testowego przebiegu. Nie wpisuj haseł, tokenów ani danych OAuth do repozytorium.

## 1. Przygotowanie folderu Google Drive

Na koncie technicznym utwórz folder `WebsiteArchive`. Udostępnij go głównemu kontu Google jako **Czytelnik**. Skopiuj identyfikator folderu z adresu Drive.

## 2. Przygotowanie Apps Script

Zaloguj się na konto techniczne i utwórz projekt na https://script.google.com/.

Skopiuj:
- `gas/Code.gs` do pliku `Code.gs`
- `gas/Index.html` do pliku HTML o nazwie `Index`

W Ustawienia projektu → Właściwości skryptu dodaj:
- `ARCHIVE_FOLDER_ID` = identyfikator folderu `WebsiteArchive`
- `UPLOAD_TOKEN` = długi losowy sekret (minimum 32 znaki)

### Deployment A – odbiornik uploadu

Utwórz wdrożenie typu Aplikacja internetowa:
- wykonuj jako: **Ja** (konto techniczne)
- kto ma dostęp: **Każdy**

Ten endpoint jest publicznie osiągalny, ale operacja zapisu wymaga tajnego `UPLOAD_TOKEN`. Nie udostępnia listy plików przez POST. Zachowaj URL wdrożenia kończący się na `/exec` jako URL uploadu.

### Deployment B – prywatny panel

Utwórz drugie wdrożenie tej samej wersji kodu jako Aplikacja internetowa:
- wykonuj jako: **Użytkownik uzyskujący dostęp do aplikacji internetowej**
- kto ma dostęp: **Każdy użytkownik z kontem Google**

Otwieraj ten panel po zalogowaniu na główne konto Google, któremu udostępniono folder jako Czytelnik. Ten deployment wykonuje odczyt Drive z uprawnieniami zalogowanego użytkownika. Nie używaj URL uploadu jako panelu.

Jeśli Google nie oferuje jednego z powyższych poziomów dostępu w Twoim typie konta, zatrzymaj konfigurację i prześlij zrzut – nie wybieraj szerszych uprawnień na chybił trafił.

## 3. Sekrety GitHub

W repozytorium przejdź do Settings → Secrets and variables → Actions → New repository secret i dodaj:
- `ARCHIVE_UPLOAD_URL` = URL Deployment A (/exec)
- `ARCHIVE_UPLOAD_TOKEN` = ten sam sekret co `UPLOAD_TOKEN`

Nie zapisuj tych wartości w plikach repozytorium ani w zgłoszeniach.

## 4. Pierwszy test

Actions → Weekly website archive → Run workflow.

Workflow ma limit 25 minut, a crawler ma limit 20 minut. Po zakończeniu:
1. Sprawdź logi crawlowania i liczbę zapisanych stron.
2. Sprawdź, czy plik WACZ pojawił się w folderze Drive.
3. Pobierz WACZ i otwórz go w https://replayweb.page/.
4. Sprawdź stronę główną, menu, podstrony, obrazy i pliki.
5. Dopiero po ręcznym potwierdzeniu poprawności uznaj pierwszą migawkę za bazową.

## 5. Darmowe limity i ograniczenia

- Harmonogram GitHub Actions używa UTC: sobota 01:00 UTC odpowiada 02:00 w Polsce zimą i 03:00 latem.
- Ustaw limit wydatków GitHub Actions na 0 USD, aby odrzucać płatne użycie. Darmowy limit minut nadal obowiązuje.
- Google Drive musi zmieścić się w obecnej przestrzeni konta technicznego.
- Apps Script ma limity czasu i rozmiaru żądań. Odbiornik ma dodatkowy limit bezpieczeństwa 30 MB na pojedynczy WACZ. Jeśli plik będzie większy, upload zostanie jawnie odrzucony – nie będzie dzielony ani po cichu pomijany.
- Browsertrix ma limit 20 minut w jednym przebiegu. Jeśli strona będzie większa lub wolniejsza, należy zwiększyć zakres w ramach dostępnego darmowego limitu, a nie obiecywać pełnej kopii bez testu.
- Zakres crawla jest ograniczony do hosta `taniecerotycznygdansk.pl`. Nie omija logowania, CAPTCHA ani zabezpieczeń i nie wykonuje działań zmieniających dane.
- Prywatny plik Drive nie może być bezpośrednio odczytany przez publiczny odtwarzacz ReplayWeb.page. Z panelu otwórz plik w Drive, pobierz WACZ i wczytaj go w ReplayWeb.page. Dostęp do pliku nadal kontroluje Google Drive.
- Archiwizuj wyłącznie materiały, do których przechowywania masz prawo.

## Struktura

- `.github/workflows/weekly-archive.yml` – cotygodniowy workflow.
- `scripts/upload_to_gas.py` – przesyłanie WACZ.
- `gas/Code.gs` i `gas/Index.html` – odbiornik Drive i panel.
- `config/site.json` – ustawienia witryny.
