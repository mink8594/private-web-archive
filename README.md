# Public Web Archive

Cotygodniowe archiwum publicznej witryny https://taniecerotycznygdansk.pl/.

## Założenia

- Archiwum jest niezależne od hostingu źródłowej witryny.
- Nie korzystamy z Google Drive, Cloudflare R2, FTP ani SFTP.
- Nie są wymagane dane płatnicze ani dodatkowe sekrety.
- Migawki WACZ są publikowane w repozytorium i jako GitHub Releases.
- Odtwarzanie odbywa się w przeglądarce, bez ręcznego pobierania pliku na komputer.
- Witryna źródłowa jest publiczna; publiczne są również jej migawki.

## Automatyzacja

Workflow: `.github/workflows/weekly-archive.yml`.

1. Uruchamia Browsertrix Crawler w GitHub Actions.
2. Archiwizuje host `taniecerotycznygdansk.pl`, zaczynając od `/stronaglowna.htm` (adresu docelowego przycisku „WCHODZĘ”) oraz `/grafik.htm`. Strona ostrzegawcza z bramką wejściową nie jest archiwizowana jako początek przeglądania. Odtwarzacz otwiera najpierw `/grafik.htm`, a kolejne podstrony są odkrywane z linków w obszarze strony po wejściu.
3. Tworzy plik `taniecerotycznygdansk-YYYY-MM-DD.wacz`.
4. Sprawdza, czy plik jest poprawnym archiwum ZIP, czy zawartość przechodzi test CRC i czy zawiera `datapackage.json`.
5. Publikuje WACZ w katalogu `archives/`, aktualizuje `archives/index.json` i tworzy GitHub Release.

Harmonogram: sobota 01:00 UTC (02:00 w Polsce zimą, 03:00 latem). Workflow można uruchomić ręcznie w zakładce Actions.

## Publiczny panel

GitHub Pages:
https://mink8594.github.io/private-web-archive/

Panel pobiera listę z `archives/index.json`. Kalendarz pokazuje dni, dla których istnieje migawka.

## Odtwarzanie

Plik jest otwierany przez lokalny `replay.html`, który osadza ReplayWeb.page. Źródło WACZ jest pobierane ze ścieżki względnej `./archives/nazwa-pliku.wacz`, czyli z tej samej domeny GitHub Pages co panel. Rozwiązanie omija problem CORS występujący przy próbie bezpośredniego wczytania pliku z `raw.githubusercontent.com` lub z GitHub Releases.

Pliki odtwarzacza:
- `replay.html` – interfejs odtwarzania.
- `replay/sw.js` – Service Worker ReplayWeb.page.

Biblioteka ReplayWeb.page jest przypięta do wersji 2.6.0.

## Weryfikacja i utrzymanie

Po każdej zmianie workflow należy sprawdzić:
- wynik uruchomienia GitHub Actions;
- obecność nowego WACZ i wpisu w `archives/index.json`;
- czy panel pokazuje nowy dzień;
- czy odtwarzacz uruchamia archiwum i pozwala przechodzić po zapisanych stronach.

WACZ jest przechowywany również w historii Git, dlatego rozmiar repozytorium będzie rósł wraz z kolejnymi migawkami. Workflow odrzuca pliki większe niż 90 MiB, aby nie przekroczyć typowego limitu pojedynczego pliku GitHub.

## Bezpieczeństwo

Repozytorium jest publiczne. Nie wolno umieszczać w nim haseł, tokenów, danych logowania ani prywatnych danych. Publikacja korzysta z wbudowanego `GITHUB_TOKEN` i uprawnienia `contents: write`; nie wymaga zewnętrznych usług ani danych płatniczych.
