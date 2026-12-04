# Komunikaty PSSE w Home Assistant

Integracja pobiera komunikaty z Gov.pl dla wybranej miejscowości. Pierwsza encja podaje liczbę dopasowanych wpisów i udostępnia ich listę. Druga pokazuje datę najnowszego komunikatu oraz przechowuje jego tytuł i adres w atrybutach. Domyślnie dane są odświeżane co 3 godziny.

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

W **Ustawienia → Urządzenia i usługi → Komunikaty PSSE → Konfiguruj** możesz zmienić miejscowość, aliasy, adres listy komunikatów, dodatkowy adres strony z PDF-ami, liczbę dni i interwał odświeżania. Interwał podaj w pełnych godzinach, co najmniej 1. Po zapisaniu zmian Home Assistant przeładuje integrację i pobierze dane od razu.

W automatyzacji użyj zmiany atrybutu `url` encji ostatniego komunikatu, aby wykryć nowy wpis również wtedy, gdy liczba komunikatów się nie zmieniła.

## Ostatni komunikat na pulpicie

Otwórz encję wyświetlającą datę ostatniego komunikatu i w jej ustawieniach skopiuj **Identyfikator encji** zaczynający się od `sensor.`. W edycji pulpitu dodaj kartę **Ręczna**, wklej poniższy YAML i podmień przykładowy identyfikator w linii `{% set entity = ... %}`. [Karta Markdown w Home Assistant](https://www.home-assistant.io/dashboards/markdown/)

```yaml
type: markdown
title: Ostatni komunikat PSSE
content: |
  {% set entity = 'sensor.psse_ostrownica_ostatni_komunikat' %}
  {% set notice = states[entity] %}
  {% if notice is none %}
  Nie znaleziono encji `{{ entity }}`. Sprawdź identyfikator w pierwszej linii szablonu.
  {% elif notice.state == 'unavailable' %}
  Komunikaty są chwilowo niedostępne.
  {% elif notice.state == 'unknown' %}
  Brak komunikatów w wybranym okresie.
  {% else %}
  **{{ notice.state }}** · {{ notice.attributes.get('title', '') | e }}

  {% if notice.attributes.get('url') %}
  [Otwórz komunikat](<{{ notice.attributes.url }}>)
  {% else %}
  Encja nie udostępnia adresu komunikatu. Sprawdź, czy karta wskazuje encję ostatniego komunikatu.
  {% endif %}
  {% endif %}
```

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
