# Public Web Archive

Cotygodniowe archiwum publicznej witryny https://taniecerotycznygdansk.pl/.

## Założenia

- Archiwum jest niezależne od hostingu źródłowej witryny.
- Nie korzystamy z Google Drive, Cloudflare R2, FTP ani SFTP.
- Nie są wymagane dane płatnicze ani dodatkowe sekrety.
- Migawki WACZ są publikowane w repozytorium i jako GitHub Releases.
- Odtwarzanie odbywa się w przeglądarce, bez ręcznego pobierania pliku na komputer. Odtwarzacz udostępnia listę podstron dostępnych w wybranej migawce, zapamiętuje ostatnią podstronę i obsługuje skróty klawiaturowe.
- Witryna źródłowa jest publiczna; publiczne są również jej migawki.

## Automatyzacja

Workflow: `.github/workflows/weekly-archive.yml`.

1. Uruchamia Browsertrix Crawler w GitHub Actions.
2. Archiwizuje host `taniecerotycznygdansk.pl`, zaczynając od `/stronaglowna.htm` (adresu docelowego przycisku „WCHODZĘ”) oraz `/grafik.htm`. Strona ostrzegawcza z bramką wejściową nie jest archiwizowana jako początek przeglądania. Odtwarzacz otwiera najpierw `/grafik.htm`, a kolejne podstrony są odkrywane z linków w obszarze strony po wejściu.
3. Tworzy plik `taniecerotycznygdansk-YYYY-MM-DD.wacz`.
4. Audytuje `pages/pages.jsonl`, `pages/extraPages.jsonl` oraz `reports/skippedPages.jsonl`. Nie wymaga pola `filename` — uznaje poprawny wpis strony na podstawie jej metadanych przechwycenia. Braki są ponawiane maksymalnie w dwóch dodatkowych rundach, każdorazowo wyłącznie dla brakujących adresów.
5. Zapisuje raport kontroli w `archives/audits/page-audit-YYYY-MM-DD.json`, zawierający listę odkrytych adresów, liczbę pominięć i przyczyny.
6. Sprawdza ZIP, CRC, obecność `datapackage.json`, rozmiar i sumę SHA-256.
7. Po dwóch dodatkowych rundach ponownie audytuje kolekcję. Jeśli pozostają nierozwiązane adresy wewnętrzne, blokuje publikację zamiast oznaczać częściową migawkę jako udaną. Stałe wykluczenia (np. robots.txt) pozostają jawnie opisane w raporcie.
8. Weryfikuje, czy zbiór URL-i w indeksie stron WACZ jest dokładnie zgodny ze zbiorem audytowanych stron oraz czy każda z nich ma rekord odpowiedzi/revisit w WARC.
9. Uruchamia audyt jakości WACZ: ZIP/CRC, datapackage, indeks CDXJ, strumienie WARC gzip i zależności revisit. Dopiero po przejściu wszystkich bramek publikuje plik, aktualizuje indeks i tworzy GitHub Release.
10. Po udanym zapisie jawnie uruchamia workflow odświeżający katalog i wdrażający GitHub Pages (nie polega na zdarzeniu `push` wywołanym przez `GITHUB_TOKEN`).
11. Porównuje pokrycie z poprzednią migawką i monitoruje sumaryczny rozmiar opublikowanych plików WACZ.

Harmonogram: sobota 01:00 UTC (02:00 w Polsce zimą, 03:00 latem). Workflow można uruchomić ręcznie w zakładce Actions.

## Deduplikacja między migawkami

**Deduplikacja między migawkami jest obecnie wyłączona.** Workflow działa w trybie SAFE REPLAY: każde uruchomienie tworzy samodzielny plik WACZ, bez odwołań WARC revisit do odpowiedzi zapisanych w innych migawkach.

- Parametry Redis i Actions Cache pozostają w pliku workflow wyłącznie jako nieaktywna infrastruktura przygotowana do przyszłych testów. Kroki odtwarzania, uruchamiania, zasilania i zapisywania indeksu mają warunek `if: false`.
- Crawler nie dostaje argumentów deduplikacji między archiwami. Powtarzające się obrazy, strony i inne odpowiedzi są zapisywane ponownie w każdej migawce.
- Każda nowa migawka powinna być odtwarzalna samodzielnie; replay otwiera bezpośrednio wybrany plik WACZ.
- Nowe wpisy w `archives/index.json` zapisują dokładny `crawlId` przekazany jawnie do Browsertrix CLI. Identyfikator nie jest zgadywany z nazwy pliku ani z `datapackage.id`.
- Starsze WACZ-y bez wiarygodnego identyfikatora pozostają bez zależności MultiWACZ. Generator usuwa nieaktualny manifest, jeśli nie może zweryfikować źródłowych crawl ID; odtwarzacz pokazuje wtedy ostrzeżenie o możliwych brakujących zasobach revisit.
- `archives/multiwacz.json` jest obecnie manifestem pojedynczego bieżącego archiwum, a nie zestawem zależności historycznych.
- Starsze archiwa pozostają zachowane. Nie wolno ich usuwać ani przebudowywać bez uprzedniej kontroli zależności i testu odtwarzania.

Powrót do deduplikacji wymaga osobnego wdrożenia i testów: wiarygodnego mapowania identyfikatorów crawl, kompletnego manifestu zależności, sprawdzenia rekordów revisit oraz testu replay na migawkach obejmujących więcej niż jeden WACZ. Do czasu pozytywnego przejścia tych testów tryb standalone jest celowym zabezpieczeniem integralności archiwum.

## Publiczny panel

GitHub Pages:
https://mink8594.github.io/private-web-archive/

Panel pobiera listę z `archives/index.json` oraz `archives/catalog.json`. Katalog jest generowany bezpośrednio z metadanych każdego pliku WACZ i zawiera dokładne czasy przechwycenia oraz listę zapisanych podstron. Kalendarz pozwala filtrować dni według liczby kopii. Kliknięcie dnia od razu otwiera najnowszą migawkę z tego dnia, bez dodatkowego okna wyboru. Motyw jasny/ciemny jest przełączany w interfejsie. Przy dniach z wieloma kopiami widoczny jest licznik; status podaje liczbę wszystkich migawek, liczbę dni z archiwum i datę najnowszej opublikowanej migawki. Na szerokim ekranie wyświetla sześć kompaktowych miesięcy w rzędzie (dwa rzędy na cały rok); na mniejszych ekranach układ przechodzi kolejno na cztery, trzy i dwie kolumny. Kliknięcie zielonego dnia otwiera migawkę z danego dnia bezpośrednio na `/grafik.htm`. Główna strona kalendarza nie ma dodatkowego paska adresu; adres podstrony jest obsługiwany przez natywny pasek ReplayWeb.page.

## Katalog metadanych i funkcje UX

`scripts/build_archive_catalog.py` odczytuje z każdego standalone WACZ `pages/pages.jsonl` oraz `pages/extraPages.jsonl`, buduje listę podstron i wyznacza rzeczywisty zakres czasu przechwycenia. Dołącza również raport kompletności dla danego dnia. Raport ma zakres dzienny — nie należy interpretować go jako osobnego audytu każdej kopii z tego samego dnia. `replay.html` wykorzystuje katalog do wyboru godziny i historii podstrony. `compare.html` otwiera dwie wybrane migawki obok siebie. Motyw jasny/ciemny jest zapamiętywany lokalnie w przeglądarce.

## Odtwarzanie

Plik jest otwierany przez lokalny `replay.html`, który osadza ReplayWeb.page. Górna belka została przebudowana na zwarty pasek: zawiera powrót, datę, nawigację, wybór kopii z dokładną godziną, historię podstrony, porównanie i przełącznik motywu. Oś czasu łączy wybór roku i miesiące w jeden kompaktowy wiersz. Źródło WACZ jest pobierane ze ścieżki względnej `./archives/nazwa-pliku.wacz`, czyli z tej samej domeny GitHub Pages co panel. Rozwiązanie omija problem CORS występujący przy próbie bezpośredniego wczytania pliku z `raw.githubusercontent.com` lub z GitHub Releases.

Pliki odtwarzacza:
- `replay.html` – interfejs odtwarzania i historia podstrony.
- `compare.html` – porównanie dwóch migawek obok siebie.
- `replay/sw.js` – Service Worker ReplayWeb.page.

Biblioteka ReplayWeb.page jest przypięta do wersji 2.6.0.

## Weryfikacja i utrzymanie

Jeśli audyt wykryje pominięte adresy wewnętrzne, workflow automatycznie uruchamia maksymalnie dwie dodatkowe rundy Browsertrix, przekazując crawlerowi wyłącznie listę brakujących URL-i (bez ponownego skanowania całej witryny). Każda runda korzysta z tej samej kolekcji. Nie ponawiamy adresów odrzuconych przez `robots.txt`, przekierowanych poza zakres ani duplikatów. Po wyczerpaniu rund każdy nierozwiązany adres blokuje publikację.

Każda próba kończy się audytem pokrycia. „Kompletne” oznacza: oba adresy startowe są obecne, raport pominiętych stron nie zawiera nierozwiązanych adresów wewnętrznych, a indeks stron WACZ dokładnie odpowiada audytowanej kolekcji. Dodatkowo każdy audytowany URL strony musi mieć rekord odpowiedzi/revisit w WARC. Duplikaty i wykluczenia stałe są raportowane osobno. Jeśli po ponowieniach pozostaną nierozwiązane adresy, WACZ nie jest publikowany; stan i lista braków trafiają do logów, a workflow planuje ograniczone ponowienie. Audyt nie dowodzi istnienia stron, do których crawler nie dotarł (np. ukrytych za formularzem, logowaniem lub skryptem bez linków).

Po każdej zmianie workflow należy sprawdzić:
- wynik uruchomienia GitHub Actions;
- obecność nowego WACZ i wpisu w `archives/index.json`;
- czy panel pokazuje nowy dzień;
- czy odtwarzacz uruchamia archiwum i pozwala przechodzić po zapisanych stronach.

WACZ jest przechowywany również w historii Git, dlatego rozmiar repozytorium będzie rósł wraz z kolejnymi migawkami. Workflow odrzuca pliki większe niż 90 MiB, aby nie przekroczyć typowego limitu pojedynczego pliku GitHub.

## Bezpieczeństwo

Repozytorium jest publiczne. Nie wolno umieszczać w nim haseł, tokenów, danych logowania ani prywatnych danych. Publikacja korzysta z wbudowanego `GITHUB_TOKEN` i uprawnienia `contents: write`; nie wymaga zewnętrznych usług ani danych płatniczych.


## Nawigacja historyczna

- Strona główna pokazuje kompaktowy kalendarz roczny; zielone dni otwierają migawkę z danego dnia na `/grafik.htm`.
- Odtwarzacz ma zwarty pasek narzędzi z linkiem powrotu, wyborem konkretnej kopii, historią podstrony, porównaniem i przełącznikiem motywu. Oś czasu łączy wybór roku z 12 miesiącami; każdy pionowy znacznik odpowiada jednej opublikowanej kopii.
- Odtwarzacz ma strzałki poprzedniej i następnej migawki, licznik `Kopia X z Y` dla wybranego dnia oraz skróty klawiaturowe: strzałka w lewo przechodzi do starszej kopii, a strzałka w prawo do nowszej. Miesiące na osi czasu są przyciskami z opisami dostępności i liczbą kopii; puste miesiące są nieaktywne.
- Zmiana migawki zachowuje aktualny adres strony (np. `/grafik.htm`), o ile ReplayWeb.page udostępnia go w stanie osadzonego odtwarzacza. Jeśli danej podstrony nie ma w starszej migawce, odtwarzacz pokaże informację o braku tej strony.

## Ponawianie nieudanego backupu

Workflow sprawdza harmonogram co 15 minut, dzięki czemu ponowienie następuje blisko wyznaczonego terminu. Po nieudanej próbie przechwytywania lub publikacji zapisuje termin kolejnej próby z opóźnieniem 1, 2, 4 i 8 godzin. Po czterech ponowieniach zatrzymuje automatyczne próby i wymaga ręcznej kontroli. Stan jest przechowywany w `archives/retry-state.json`; po udanym backupie licznik i termin ponowienia są resetowane. Błędy niezwiązane z przechwytywaniem lub publikacją (np. awaria późniejszego wdrożenia strony) nie uruchamiają ponownego crawlowania. Godzinowy harmonogram nie uruchamia crawlów bez potrzeby — poza sobotnim terminem wykonuje jedynie kontrolę stanu.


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
- nie tworzy drugiej, szybszej kolejki ponowień dla błędów crawlowania — ten harmonogram należy do `weekly-archive.yml`;
- po sukcesie sprawdza obecność i integralność każdego WACZ z `archives/index.json`, a osobno weryfikuje hash, rozmiar i crawl ID zasobów wskazanych przez bieżący `archives/multiwacz.json`;
- jeśli weryfikacja publikacji nie przejdzie, używa tego samego ograniczonego harmonogramu 1/2/4/8 godzin; W trybie standalone manifest może celowo zawierać tylko bieżącą migawkę; starsze WACZ są sprawdzane jako samodzielne pliki, nie jako zasoby tego manifestu.

Agent nie usuwa archiwów ani zależności revisit. Nie wykonuje automatycznych, spekulacyjnych zmian kodu dla nieznanych błędów — w takim przypadku zapisuje diagnostykę i zatrzymuje się po limicie prób, aby nie wprowadzać ryzykownych zmian. Weryfikacja plików i metadanych nie zastępuje testu odtwarzania w prawdziwej przeglądarce ReplayWeb.page. Test przeglądarkowy sprawdza wszystkie indeksowane WACZ-y; testuje wszystkie podstrony najnowszej i drugiej reprezentatywnej migawki. Test zależności MultiWACZ uruchamia się tylko wtedy, gdy istnieje zweryfikowany manifest; w przeciwnym razie sprawdzany jest bezpieczny tryb standalone.


### Dodatkowe zabezpieczenia i dostępność interfejsu (30.12.2026)

- Odtwarzacz i porównywarka akceptują wyłącznie adresy HTTPS z dokładnej domeny archiwizowanej witryny; adresy zewnętrzne i adresy zawierające dane logowania są odrzucane.
- Odtwarzacz pokazuje stan przygotowania i informuje, gdy wybranej podstrony nie ma w katalogu danej migawki. Udostępnia wtedy bezpośredni powrót do `/grafik.htm`.
- Porównywarka pokazuje osobny stan dostępności wybranej podstrony dla obu migawek. Liczniki rozróżniają rzeczywiste różnice od przypadków, w których brakuje hashy potrzebnych do porównania.
- Układ porównywarki wykorzystuje elastyczny podział wysokości okna, także na telefonach. Kontrolki mają widoczny fokus klawiatury, a interfejs respektuje ustawienie ograniczenia animacji.
- Kalendarz pamięta wybrany rok i dzień oraz udostępnia skrót do najnowszej migawki.

### Dodatkowe usprawnienia UX (30.12.2026)

- W odtwarzaczu dostępne jest szybkie przejście do podstrony z autouzupełnianiem na podstawie listy stron w aktualnej migawce.
- Status kopii rozdziela liczbę stron w konkretnym WACZ od audytu kompletności całego dnia; szczegóły audytu są rozwijane.
- Ostatnio otwarta migawka i podstrona są zapamiętywane lokalnie.
- Pomoc kontekstowa opisuje skróty klawiaturowe.
- Porównywarka oferuje widok dwóch kolumn i suwak odsłaniający wersję B na wersji A. Zapamiętuje wybrane migawki, adres, motyw i ustawienia widoku.
- Audyt dzienny jest prezentowany jako informacja o dniu, a nie gwarancja kompletności każdej kopii z osobna.


### Audyt integralności i porównanie historyczne

- `scripts/audit_wacz_quality.py` wykonuje tylko odczyt: sprawdza obecność pliku, strukturę ZIP, CRC wszystkich wpisów, `datapackage.json`, `pages/pages.jsonl`, strumienie WARC gzip oraz indeksy CDXJ. Wynik zapisuje do `archives/quality-report.json`; skrypt nie modyfikuje ani nie usuwa WACZ.
- Katalog `archives/catalog.json` przenosi status integralności do metadanych każdej migawki. Interfejs rozróżnia kontrolę techniczną konkretnego pliku od audytu pokrycia podstron z całego dnia.
- Historia wyszukiwanej podstrony pokazuje oddzielne wpisy dla każdej migawki z rzeczywistym czasem przechwycenia.
- Porównywarka pokazuje adresy dodane i nieobecne w migawce B. Wspólne adresy można porównać wizualnie w widoku dwóch kolumn lub suwakiem; samo występowanie adresu w obu kopiach nie dowodzi identyczności treści.
- Audyt WACZ jest uruchamiany przed publikacją katalogu. Każdy błąd integralności blokuje odświeżenie katalogu, zamiast publikować mylący status zdrowej kopii.


### Porównanie zawartości i indeksów WACZ (30.12.2026)

- Audyt rozpoznaje indeksy WACZ w katalogu `indexes/` z rozszerzeniami `.cdx`, `.cdxj`, `.cdx.gz`, `.cdxj.gz` oraz `.idx`. Indeks skompresowany jest rozpakowywany i sprawdzany pod kątem wpisów CDXJ; sama obecność pliku nie wystarcza.
- Raport jakości zapisuje SHA-256 treści odpowiedzi HTTP przechwyconych w WARC, z pominięciem nagłówków transportowych HTTP. Katalog migawki udostępnia te odciski porównywarce.
- Dla stron, dla których Browsertrix zapisał pole tekstowe `text` w metadanych stron, katalog wylicza osobny SHA-256 wyekstrahowanego tekstu.
- Porównywarka rozróżnia: nowe/usunięte adresy podstron, zmiany tekstu stron oraz zmiany bajtowej zawartości zasobów (HTML, obrazy, CSS, JS i inne odpowiedzi HTTP). Hash bajtów wskazuje zmianę odpowiedzi, ale nie rozstrzyga, czy jest ona istotna wizualnie.
- Brak odpowiedzi HTTP dla strony wymienionej w `pages.jsonl` jest ostrzeżeniem wymagającym kontroli, a nie automatycznym dowodem uszkodzenia archiwum. W szczególności migawka z 2026-12-29 ma tylko dwie odpowiedzi HTTP przy 16 adresach w metadanych; wymaga odrębnego sprawdzenia odtwarzania.
- W publikacji ścieżka katalogu Browsertrix jest przekazywana z kroku przechwytywania jako rzeczywiście wykryta ścieżka. Nie wolno zakładać stałej nazwy `collection/` ani `collections/`.


### Odtwarzanie kopii z zależnościami revisit

- Audyt odczytuje z WARC pola `WARC-Type`, `WARC-Date`, `WARC-Refers-To-Target-URI` i `WARC-Refers-To-Date`. Dopasowuje źródłową odpowiedź HTTP do revisita po adresie i czasie z dokładnością do sekundy.
- Dla każdego WACZ raport rozróżnia revisity rozwiązywane w tym samym pliku, zależności od innego WACZ oraz nierozwiązane referencje.
- Odczytywane są również jawne zależności z `datapackage.json` (`relation.requires`). Są one łączone z wynikami dopasowania rekordów WARC.
- `scripts/build_replay_manifests.py` generuje osobny MultiWACZ manifest tylko wtedy, gdy wszystkie zależności wskazane dla danej migawki istnieją, a jej revisity nie mają nierozwiązanych źródeł. Manifest nie kopiuje ani nie modyfikuje plików WACZ; wskazuje je przez względne ścieżki, SHA-256, rozmiar i crawl ID.
- Odtwarzacz i porównywarka używają manifestu tylko dla migawek, które go mają. Pozostałe migawki nadal są odtwarzane bezpośrednio jako pojedyncze WACZ.
- WACZ-y źródłowe pozostają w archiwum. Nie usuwamy ich, nawet jeśli inna migawka korzysta z ich odpowiedzi.


### Semantyka porównania zasobów (30.12.2026)

- `resourceHashes` w katalogu oznacza efektywny zestaw zasobów dostępnych dla odtwarzania danej migawki: sumę hashy jej WACZ oraz wszystkich zależności revisit wskazanych przez zweryfikowany manifest MultiWACZ. W przypadku konfliktu adresu pierwszeństwo ma odpowiedź z głównego WACZ, zgodnie z kolejnością zasobów manifestu.
- `ownResourceHashes` zachowuje osobno wyłącznie odpowiedzi z głównego pliku WACZ. Dzięki temu można odróżnić zawartość samego pliku od zasobów odziedziczonych z archiwów źródłowych.
- SHA-256 zasobów jest liczony wyłącznie dla odpowiedzi HTTP 2xx. Przekierowania 3xx i błędy 4xx/5xx są raportowane osobno jako statusy HTTP, a ich puste/diagnostyczne treści nie są traktowane jako zawartość zasobu w porównaniu.
- Porównanie migawki revisit-only z jej archiwum źródłowym nie zgłasza już wszystkich odziedziczonych zasobów jako „nowych”. Dla migawek z 29.12.2026 oba zestawy efektywnych hashy zawierają 111 zasobów, 16 wspólnych podstron, bez różnic tekstu ani bajtowej zawartości.
- Workflow po publikacji strony uruchamia test Chromium: otwiera każdą migawkę z indeksu, sprawdza każdą podstronę w najnowszym archiwum standalone i w migawce z zależnością revisit, weryfikuje obsługę HTTP Range dla wszystkich plików WACZ oraz renderowanie obu paneli porównywarki.
