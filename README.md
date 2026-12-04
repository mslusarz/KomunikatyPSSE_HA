# Komunikaty PSSE w Home Assistant

Integracja pobiera komunikaty z Gov.pl dla wybranej miejscowości. Stan encji to liczba dopasowanych wpisów. Atrybuty zawierają listę komunikatów oraz datę, tytuł i adres najnowszego wpisu. Domyślnie dane są odświeżane co 3 godziny.

## Instalacja z GitHuba

<!-- ha-marketplace:exclude-start -->

**Home Assistant 2026.11 lub nowszy**

1. Otwórz **Ustawienia → Marketplace → Dodaj z linku**.
2. Wklej adres tego publicznego repozytorium i połącz konto GitHub, gdy panel o to poprosi.
3. Otwórz pozycję **Komunikaty PSSE** i wybierz **Zainstaluj**. [Dokumentacja Marketplace](https://www.home-assistant.io/integrations/marketplace/#custom-repositories)

**Starszy Home Assistant z HACS**

1. W menu HACS otwórz **Niestandardowe repozytoria**.
2. Dodaj adres tego repozytorium jako typ **Integracja** i zainstaluj **Komunikaty PSSE**. [Dokumentacja HACS](https://www.hacs.xyz/docs/faq/custom_repositories/)

<!-- ha-marketplace:exclude-end -->

## Konfiguracja integracji

W **Ustawienia → Urządzenia i usługi → Dodaj integrację** wybierz **Komunikaty PSSE**. Domyślna konfiguracja korzysta z listy PSSE w Zwoleniu i wyszukuje komunikaty dla Ostrownicy z ostatnich 365 dni.

Interwał odświeżania zmienisz w opcjach skonfigurowanej integracji. Podaj liczbę pełnych godzin, co najmniej 1. Po zapisaniu ustawienia Home Assistant przeładuje integrację i pobierze dane od razu.

W automatyzacji użyj zmiany atrybutu `latest_url`, aby wykryć inny najnowszy komunikat również wtedy, gdy liczba wpisów się nie zmieniła.

## Uruchamianie skryptu w terminalu

Integracja i CLI korzystają z tego samego pliku `psse_info.py`. Przykład dla Ostrownicy:

```bash
python3 -m pip install -r requirements.txt
python3 psse_info.py Ostrownica --alias Ostrownicy -n 365 \
  --source https://www.gov.pl/web/psse-zwolen/komunikaty-i-ostrzezenia2
```

Testy lokalne uruchom poleceniem `python3 -m unittest -v`.

## Licencja

Kod udostępniono na licencji MIT. [Tekst licencji](LICENSE)
