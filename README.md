# Private Web Archive

Cotygodniowe archiwum witryny https://taniecerotycznygdansk.pl/.

## Docelowa architektura

- GitHub Actions uruchamia Browsertrix Crawler w każdą sobotę i tworzy plik WACZ.
- WACZ jest wysyłany do Google Drive konta technicznego jako kopia zapasowa.
- Ten sam WACZ jest wysyłany do Cloudflare R2.
- R2 udostępnia publiczny, tylko do odczytu adres pliku.
- Panel Apps Script pobiera listę dat z Google Drive, a ReplayWeb.page odtwarza WACZ bezpośrednio z publicznego URL R2.
- Użytkownik nie musi logować się do Google w ReplayWeb.page ani pobierać archiwum na komputer.

Google Drive pozostaje kopią zapasową. R2 jest źródłem dla publicznego odtwarzacza.

## Status konfiguracji

Kod integracji R2 został dodany do repozytorium. Aby uruchomić przepływ, trzeba jeszcze:
1. utworzyć bucket R2 i włączyć publiczny URL (na start r2.dev);
2. skonfigurować CORS bucketu;
3. utworzyć klucz API R2 i dodać sekrety GitHub;
4. dodać adres publiczny R2 do właściwości projektu Apps Script panelu;
5. ponownie wdrożyć panel Apps Script;
6. uruchomić testowy workflow GitHub Actions i sprawdzić odtwarzanie.

Do czasu wykonania tych kroków dotychczasowe archiwum w Google Drive nadal istnieje. Nie należy traktować integracji R2 jako aktywnej przed pozytywnym testem.

## 1. Cloudflare R2 — bucket

W Cloudflare:
1. Otwórz **R2 Object Storage**.
2. Utwórz bucket, np. `private-web-archive` (lub użyj innej wybranej nazwy).
3. Otwórz bucket → **Settings**.
4. W sekcji **Public Development URL** włącz dostęp publiczny i potwierdź wpisując `allow`.
5. Skopiuj wygenerowany **Public Bucket URL**, np. `https://pub-....r2.dev`. Nie dopisuj nazwy bucketa do tego adresu — to jest już adres bazowy bucketu.

Uwaga: każdy, kto zna adres obiektu, będzie mógł pobrać/odtworzyć publiczną migawkę. To jest zamierzone dla tego projektu. Publiczny URL `r2.dev` jest przeznaczony głównie do testów i ma ograniczenia wydajnościowe. Jeśli archiwum będzie intensywnie używane, można później podpiąć własną domenę.

## 2. CORS w R2

W bucket → **Settings** → **CORS Policy** → **Add CORS policy** → zakładka JSON wklej zawartość pliku `config/r2-cors.json` i zapisz.

Polityka dopuszcza publiczne żądania GET/HEAD i nagłówki potrzebne do odczytu zakresowego (HTTP Range), z którego ReplayWeb.page korzysta przy odtwarzaniu WACZ. Publiczny bucket jest tylko do odczytu dla odwiedzających; klucz API używany przez GitHub Actions pozostaje prywatny.

## 3. Klucz API R2

W Cloudflare → **R2 Object Storage** → **Manage R2 API Tokens** utwórz token z uprawnieniami **Object Read & Write** ograniczonymi wyłącznie do utworzonego bucketa.

Zapisz:
- Account ID z panelu Cloudflare;
- Access Key ID;
- Secret Access Key.

Secret Access Key jest pokazywany tylko przy tworzeniu tokenu. Nie umieszczaj go w repozytorium ani w kodzie Apps Script.

## 4. Sekrety GitHub Actions

W repozytorium GitHub przejdź do **Settings → Secrets and variables → Actions → New repository secret** i dodaj:

| Nazwa sekretu | Wartość |
|---|---|
| `CLOUDFLARE_ACCOUNT_ID` | Cloudflare Account ID |
| `R2_ACCESS_KEY_ID` | Access Key ID z tokenu R2 |
| `R2_SECRET_ACCESS_KEY` | Secret Access Key z tokenu R2 |
| `R2_BUCKET_NAME` | dokładna nazwa bucketa |
| `R2_PUBLIC_BASE_URL` | Public Bucket URL, np. `https://pub-....r2.dev`, bez końcowego ukośnika |

Dotychczasowe sekrety Google Drive pozostają bez zmian:
- `ARCHIVE_UPLOAD_URL`
- `ARCHIVE_UPLOAD_TOKEN`

Workflow przesyła każdy nowy WACZ najpierw do Google Drive, a następnie do R2. Upload do R2 weryfikuje rozmiar obiektu przez S3 HEAD. Błąd któregokolwiek z uploadów oznacza nieudany przebieg workflow i będzie widoczny w GitHub Actions.

## 5. Konfiguracja panelu Apps Script

W projekcie Apps Script **Private Web Archive – Viewer** (panel B), otwórz **Ustawienia projektu → Właściwości skryptu** i dodaj:

| Właściwość | Wartość |
|---|---|
| `ARCHIVE_FOLDER_ID` | istniejący ID folderu Google Drive `private-web-archive` |
| `R2_PUBLIC_BASE_URL` | ten sam Public Bucket URL co sekret GitHub |

Następnie zaktualizuj kod projektu:
- `Code.gs` — skopiuj pełną zawartość `gas/panel/Code.gs`;
- `Index.html` — skopiuj pełną zawartość `gas/Index.html`.

Zapisz zmiany i wybierz **Wdróż → Zarządzaj wdrożeniami → Edytuj → Nowa wersja → Wdróż**. Zachowaj obecny sposób wykonywania i dostęp panelu. URL wdrożenia pozostanie taki sam przy aktualizacji istniejącego wdrożenia.

Panel nadal odczytuje listę dat z Google Drive, ale odtwarzacz i link „Otwórz odtwarzacz” korzystają z adresu HTTPS pliku w R2.

## 6. Test

1. W GitHub → **Actions** uruchom ręcznie workflow **Weekly website archive** przez **Run workflow**.
2. Sprawdź, czy zakończyły się powodzeniem oba kroki uploadu: Google Drive i Cloudflare R2.
3. Otwórz publiczny adres WACZ z kroku R2. Powinien zwrócić plik, a nie stronę błędu.
4. Otwórz panel Apps Script. Wybierz datę nowej migawki.
5. Sprawdź, czy ReplayWeb.page ładuje stronę bez logowania do Google i bez pobierania pliku na komputer.

Jeżeli ReplayWeb.page zgłosi błąd CORS, sprawdź zapis polityki CORS w R2. Jeżeli wystąpi błąd 404, porównaj nazwę obiektu z nazwą pliku WACZ i sprawdź `R2_PUBLIC_BASE_URL`.

## 7. Harmonogram i limity

- Harmonogram: sobota 01:00 UTC, czyli 02:00 w Polsce zimą i 03:00 latem.
- Browsertrix: limit 20 minut; job GitHub Actions: limit 25 minut.
- Zakres crawla: host `taniecerotycznygdansk.pl`.
- Google Apps Script odbiornik ma limit bezpieczeństwa 30 MB na plik.
- R2 przechowuje publicznie dostępne kopie WACZ; Google Drive pozostaje drugą kopią.
- Crawler nie omija logowania ani CAPTCHA.

## Struktura

- `.github/workflows/weekly-archive.yml` — cotygodniowy crawl i upload do obu magazynów.
- `scripts/upload_to_gas.py` — przesyłanie WACZ do Google Drive.
- `scripts/upload_to_r2.py` — przesyłanie WACZ do Cloudflare R2.
- `config/r2-cors.json` — polityka CORS dla ReplayWeb.page.
- `gas/Code.gs` — odbiornik Google Drive.
- `gas/panel/Code.gs` — logika panelu.
- `gas/Index.html` — kalendarz i odtwarzacz.
- `config/site.json` — ustawienia witryny.

## Bezpieczeństwo

Nie zapisuj haseł, tokenów ani kluczy API w repozytorium. Publiczne są wyłącznie pliki archiwów WACZ i ich metadane. Klucze API R2 oraz token odbiornika Google Drive muszą pozostać sekretami GitHub.
