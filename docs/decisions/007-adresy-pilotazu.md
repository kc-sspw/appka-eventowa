# ADR 007: ścieżki pod jedną domeną dla pilotażu

**Status:** zatwierdzone przez właściciela 08.12.2026. Zmienia sposób adresowania
z ADR 002 dla wdrożenia pilota, nie zasady dostępu do danych.

**Decyzja.** Jeden host aplikacji, wydarzenia pod `/eventy/<slug>/`. Panel
platformy, gotowość i jeden callback OAuth są poza trasami wydarzeń. Lokalny
tryb subdomen pozostaje wspierany; pilot domyślnie używa ścieżek.

**Konsekwencje.** DNS i TLS wymagają jednego hosta, nie wildcarda. Każde
wydarzenie ma własny cookie sesji związany ze ścieżką. Token CSRF i komunikaty
interfejsu przechowujemy w danej sesji. Zdarzenie jest wybierane na podstawie
zweryfikowanej ścieżki, a backend nadal sprawdza członkostwo i odbiorców każdej
operacji. Path cookies nie zastępują izolacji przeglądarkowej: nie współdzielimy
pochodzenia z niezaufanym kodem ani inną, nietestowaną aplikacją. Zdjęcia i pliki
organizatora nie są publicznymi zasobami statycznymi.

Adresy operacji, w tym import XLSX i powrót z Google, zachowują ścieżkę
wydarzenia. Weryfikacja obejmuje dwie aktywne sesje w jednej przeglądarce,
dostęp do prywatnych materiałów, zasoby statyczne, ważność sesji OAuth,
pełne scenariusze Chromium i uruchomienie pakietu Compose w trybie `path`.
To nie potwierdza jeszcze routingu ani Google OAuth w infrastrukturze PW.
