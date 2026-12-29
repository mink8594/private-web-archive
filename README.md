# Public Web Archive

Cotygodniowe archiwum publicznej witryny https://taniecerotycznygdansk.pl/.

## Założenia

- Archiwum jest niezależne od hostingu i infrastruktury strony.
- Nie korzystamy z Google Drive, Cloudflare R2, FTP ani SFTP.
- Nie są wymagane dane płatnicze.
- WACZ jest przechowywany jako zasób GitHub Release.
- Odtwarzanie ma odbywać się bez ręcznego pobierania pliku na komputer.
- Sama witryna jest publiczna, więc publiczne są również jej migawki.

## Automatyzacja

Workflow `.github/workflows/weekly-archive.yml`:
1. Uruchamia Browsertrix Crawler w GitHub Actions.
2. Archiwizuje host `taniecerotycznygdansk.pl`.
3. Tworzy plik `taniecerotycznygdansk-YYYY-MM-DD.wacz`.
4. Publikuje plik jako zasób wydania GitHub Release z tagiem `archive-YYYY-MM-DD`.

Harmonogram: sobota 01:00 UTC (02:00 w Polsce zimą, 03:00 latem). Można też uruchomić workflow ręcznie przez zakładkę Actions.

## Publiczny dostęp

Repozytorium musi mieć widoczność **Public**, aby pliki Release były dostępne bez logowania. Zmiana widoczności dotyczy całego repozytorium, ale nie ujawnia wartości GitHub Secrets. W repozytorium nie wolno umieszczać haseł, tokenów ani danych logowania.

Po pierwszym udanym uruchomieniu plik będzie dostępny pod adresem:
`https://github.com/mink8594/private-web-archive/releases/download/archive-YYYY-MM-DD/taniecerotycznygdansk-YYYY-MM-DD.wacz`

## Odtwarzanie

Adres pliku WACZ można przekazać do ReplayWeb.page jako źródło HTTPS. Trzeba wykonać test w przeglądarce: GitHub/CDN musi zezwolić na odczyt między domenami (CORS) i obsłużyć pobieranie zakresowe, jeśli wymaga go odtwarzacz. Jeśli GitHub Release nie przejdzie testu CORS, pozostanie alternatywa z osobnym publicznym magazynem plików, ale nie będziemy aktywować usług wymagających karty bez wyraźnej zgody.

## Ograniczenia

- Repozytorium jest obecnie prywatne. Dopóki jego widoczność nie zostanie zmieniona na Public, zasoby wydań nie będą publicznie dostępne dla ReplayWeb.page.
- Automatyzacja nie jest jeszcze potwierdzona end-to-end. Należy uruchomić workflow i sprawdzić, czy crawler kończy pracę oraz czy release zawiera poprawny WACZ.
- WACZ może przekroczyć limity czasu lub rozmiaru; workflow kończy się błędem zamiast publikować pusty plik.

## Prywatność i sekrety

Nie zapisuj w repozytorium tokenów ani haseł. Do publikowania wydań workflow korzysta z wbudowanego `GITHUB_TOKEN` i uprawnienia `contents: write`. Nie wymaga to dodatkowych sekretów ani kont zewnętrznych.
