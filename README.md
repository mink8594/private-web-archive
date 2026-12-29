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
4. Audytuje `pages/pages.jsonl`, `pages/extraPages.jsonl` oraz `reports/skippedPages.jsonl`. Nie wymaga pola `filename` — uznaje poprawny wpis strony na podstawie jej metadanych przechwycenia. Braki są ponawiane maksymalnie w dwóch dodatkowych rundach, każdorazowo wyłącznie dla brakujących adresów.
5. Zapisuje raport kontroli w `archives/audits/page-audit-YYYY-MM-DD.json`, zawierający listę odkrytych adresów, liczbę pominięć i przyczyny.
6. Sprawdza ZIP, CRC, obecność `datapackage.json`, rozmiar i sumę SHA-256.
7. Publikuje WACZ nawet wtedy, gdy po ponowieniach pozostaną braki. Raport oznacza wtedy migawkę jako niekompletną i wymienia nierozwiązane adresy.
8. Porównuje pokrycie z poprzednią migawką i monitoruje sumaryczny rozmiar opublikowanych plików WACZ.
9. Publikuje WACZ w katalogu `archives/`, aktualizuje `archives/index.json` i tworzy GitHub Release.

Harmonogram: sobota 01:00 UTC (02:00 w Polsce zimą, 03:00 latem). Workflow można uruchomić ręcznie w zakładce Actions.

## Deduplikacja między migawkami

Crawler korzysta z trwałego indeksu Redis dla sum treści (payload digest). Indeks jest przenoszony między efemerycznymi runnerami GitHub Actions przez Actions Cache (dump.rdb). Przy pierwszym uruchomieniu indeks jest zasilany istniejącymi plikami WACZ; po poprawnym crawl'u nowy stan indeksu jest zapisywany do cache.

- Identyczna zawartość odpowiedzi HTTP (w tym obrazów) nie jest ponownie zapisywana w całości. WACZ zapisuje rekord WARC revisit wskazujący oryginalną odpowiedź.
- Deduplikacja działa także między różnymi adresami URL, jeśli treść ma identyczny hash.
- Nie włączamy pomijania całych niezmienionych stron HTML (dedupePagesMinDepth). Każda strona nadal jest odwiedzana, dzięki czemu crawler może wykrywać nowe linki i sprawdzać zasoby; oszczędność dotyczy powtarzających się danych odpowiedzi.
- Nowe WACZ mogą zależeć od starszych WACZ zawierających oryginalne odpowiedzi. Starszych archiwów nie wolno usuwać, dopóki istnieją migawki z rekordami revisit, które się do nich odwołują.
- Jeśli cache indeksu nie zostanie odnaleziony, workflow odbudowuje indeks z WACZ przechowywanych w repozytorium.

Uwaga: cache GitHub Actions nie jest niezależnym backupem indeksu. Jeśli cache zostanie usunięty lub wygaśnie, indeks zostanie odtworzony z zachowanych WACZ. Deduplikacja między archiwami wymaga również odtwarzania zestawu zależności WACZ; dlatego nie należy traktować pojedynczego pliku z nowej migawki jako samowystarczalnego, dopóki replay nie zostanie przełączony na manifest MultiWACZ i sprawdzony na rzeczywistym archiwum z rekordami revisit.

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

Jeśli audyt wykryje pominięte adresy wewnętrzne, workflow automatycznie uruchamia maksymalnie dwie dodatkowe rundy Browsertrix, przekazując crawlerowi wyłącznie listę brakujących URL-i (bez ponownego skanowania całej witryny). Każda runda korzysta z tej samej kolekcji. Nie ponawiamy adresów odrzuconych przez `robots.txt`, przekierowanych poza zakres ani duplikatów.

Każda próba kończy się audytem pokrycia. „Kompletne” oznacza: oba adresy startowe są obecne, a raport pominiętych stron nie zawiera nierozwiązanych adresów wewnętrznych. Duplikaty i wykluczenia stałe są raportowane osobno. Jeśli audyt wykryje braki, ale WACZ jest poprawny technicznie, archiwum i tak zostanie opublikowane — niekompletność będzie jawnie wskazana w `archives/audits/page-audit-YYYY-MM-DD.json`. Audyt nie dowodzi istnienia stron, do których crawler nie dotarł (np. ukrytych za formularzem, logowaniem lub skryptem bez linków).

Po każdej zmianie workflow należy sprawdzić:
- wynik uruchomienia GitHub Actions;
- obecność nowego WACZ i wpisu w `archives/index.json`;
- czy panel pokazuje nowy dzień;
- czy odtwarzacz uruchamia archiwum i pozwala przechodzić po zapisanych stronach.

WACZ jest przechowywany również w historii Git, dlatego rozmiar repozytorium będzie rósł wraz z kolejnymi migawkami. Workflow odrzuca pliki większe niż 90 MiB, aby nie przekroczyć typowego limitu pojedynczego pliku GitHub.

## Bezpieczeństwo

Repozytorium jest publiczne. Nie wolno umieszczać w nim haseł, tokenów, danych logowania ani prywatnych danych. Publikacja korzysta z wbudowanego `GITHUB_TOKEN` i uprawnienia `contents: write`; nie wymaga zewnętrznych usług ani danych płatniczych.


## Nawigacja historyczna

- Strona główna ma pasek adresu i przycisk Go oraz roczną i miesięczną oś czasu w stylu Wayback Machine.
- Odtwarzacz pokazuje własną oś lat/miesięcy oraz strzałki poprzedniej i następnej migawki.
- Zmiana migawki zachowuje aktualny adres strony (np. `/grafik.htm`), o ile ReplayWeb.page udostępnia go w stanie osadzonego odtwarzacza. Jeśli danej podstrony nie ma w starszej migawce, odtwarzacz pokaże informację o braku tej strony.
- Po kliknięciu Go na stronie głównej można otworzyć najnowszą migawkę od razu pod wskazanym adresem.

## Ponawianie nieudanego backupu

Workflow sprawdza harmonogram co 15 minut, dzięki czemu ponowienie następuje blisko wyznaczonego terminu. Po nieudanej próbie (w tym niedostępności adresów startowych) zapisuje termin kolejnej próby z opóźnieniem 1, 2, 4, 8, 16, a następnie maksymalnie 24 godziny. Stan jest przechowywany w `archives/retry-state.json`; po udanym backupie licznik i termin ponowienia są resetowane. Godzinowy harmonogram nie uruchamia crawlów bez potrzeby — poza sobotnim terminem wykonuje jedynie kontrolę stanu.


## Audyt zmian i rozmiaru

- `scripts/audit_archive.py` analizuje dane Browsertrix i tworzy raport oraz listę URL-i do ponowienia.
- `scripts/archive_health.py` porównuje zapisane adresy z poprzednią migawką i zapisuje różnice w `archives/audits/archive-health-YYYY-MM-DD.json`.
- Ostrzeżenie pojawia się po przekroczeniu 500 MiB sumy plików WACZ widocznych w indeksie, a poziom krytyczny po przekroczeniu 900 MiB.
- To monitoruje sumę archiwów w indeksie, nie pełny rozmiar obiektów Git w historii repozytorium. GitHub Actions nadal odrzuca pojedynczy WACZ większy niż 90 MiB.

## Agent odzyskiwania archiwizacji

Workflow `.github/workflows/archive-agent.yml` uruchamia się po zakończeniu `Weekly website archive` oraz co 5 minut. Skrypt `scripts/archive_agent.py`:

- pobiera logi nieudanego uruchomienia;
- wykonuje wyłącznie jawnie zdefiniowane, bezpieczne poprawki znanych usterek;
- zapisuje stan, ostatni błąd i historię prób w `archives/agent-state.json`;
- po bezpiecznej poprawce jawnie uruchamia kolejną próbę archiwizacji;
- dla błędu nierozpoznanego planuje ograniczone ponowienie z rosnącym opóźnieniem;
- po sukcesie sprawdza spójność `archives/index.json`, `archives/multiwacz.json`, SHA-256, rozmiary, identyfikatory crawl, integralność ZIP/WACZ i obecność stron odtwarzacza.

Agent nie usuwa archiwów ani zależności revisit. Nie wykonuje automatycznych, spekulacyjnych zmian kodu dla nieznanych błędów — w takim przypadku zapisuje diagnostykę i zatrzymuje się po limicie prób, aby nie wprowadzać ryzykownych zmian. Weryfikacja plików i metadanych nie zastępuje testu odtwarzania w prawdziwej przeglądarce ReplayWeb.page.
