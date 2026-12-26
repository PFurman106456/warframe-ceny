# Ceny w Warframe

Strona z rankingiem cen z warframe.market: zestawy, części, mody, arkana i całe bronie. GitHub sprawdza ceny co 4 godziny i sam publikuje stronę.

## Uruchomienie

1. Załóż na GitHubie **publiczne** repozytorium `warframe-ceny` z gałęzią `main`.
2. W folderze z tymi plikami uruchom:

   ```
   git init -b main
   git add .
   git commit -m "Start"
   git remote add origin https://github.com/PFurman106456/warframe-ceny.git
   git push -u origin main
   ```

3. Od razu wejdź w **Settings > Pages** i w polu **Source** wybierz **GitHub Actions**.
4. W zakładce **Actions** zobaczysz pierwsze zbieranie. Powinno trwać około 40 do 60 minut, kolejne w ciągu dnia mniej więcej o połowę krócej. Jeśli skończy się błędem na publikacji, sprawdź krok 3 i kliknij **Re-run jobs**.

Strona będzie pod adresem `https://pfurman106456.github.io/warframe-ceny/`.

## Jak liczona jest cena

- Liczą się tylko gracze ze statusem online albo w grze.
- Każdy sprzedający liczy się raz, ze swoją najniższą ceną.
- **Wystawiane po** to mediana z 5 najtańszych ofert.
- Mody i arkana mają osobną cenę dla rangi 0 i maksymalnej. Rangi pośrednie są pomijane.
- Oferty sprzedaży pakietami są pomijane, bo dokumentacja API nie mówi jasno, czy cena dotyczy sztuki, czy pakietu.
- **Kupowane po** to mediana sprzedaży z ostatnich 7 dni. Dzień z większą sprzedażą waży więcej. Potrzebne są co najmniej 3 sztuki.
- **7 dni** porównuje ostatni tydzień z poprzednim, a **30 dni** z tygodniem sprzed 30 dni.
- Historia sprzedaży pochodzi ze statystyk warframe.market i od razu sięga 90 dni wstecz. Zbieracz dopisuje kolejne dni i trzyma do roku.
- Gdy sprzedaży jest za mało, zmiany liczone są z zapisanych ofert.

Relikty, skórki, soczewki i podobne rzeczy są pominięte. Listę kategorii zmienisz w funkcji `kategoria` w pliku `zbieracz.py`, a pozostałe ustawienia na jego początku.

## Gdy coś nie działa

- **W logu jest "Historia sprzedazy nie dziala":** statystyki idą ze starego API v1, które nie ma już wsparcia. Oferty zbierają się dalej, a zebrana historia zostaje.
- **Zbieranie kończy się błędem 403 lub 429:** warframe.market ogranicza ruch z serwerów GitHuba. Uruchom to u siebie:

  ```
  pip install requests
  python zbieracz.py
  python -m http.server -d strona
  ```

  Strona będzie pod `http://localhost:8000`.
- **Ceny przestały się odświeżać po kilku tygodniach:** GitHub wyłącza harmonogram w publicznych repozytoriach po 60 dniach bez aktywności. Wejdź w **Actions** i włącz go jednym kliknięciem.

Historia leży na gałęzi `dane`. Nie usuwaj jej, bo przepadnie.
