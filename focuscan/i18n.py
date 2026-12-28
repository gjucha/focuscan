"""Program language. The Polish text is the key, the dictionary gives the English version.

A test checks that every text passed to t() has a translation.
"""
LANGUAGES = {"en": "English", "pl": "Polski"}
DEFAULT = "en"
_language = DEFAULT


def set_language(code: str) -> None:
    global _language
    _language = code if code in LANGUAGES else DEFAULT


def language() -> str:
    return _language


def t(text: str) -> str:
    return text if _language == "pl" or not text else EN.get(text, text)


def num(value: float, digits: int = 0) -> str:
    text = f"{value:.{digits}f}"
    return text.replace(".", ",") if _language == "pl" else text


EN = {
    # parameters and units
    "Obroty silnika": "Engine speed",
    "obr/min": "rpm",
    "Prędkość": "Vehicle speed",
    "Temperatura płynu": "Coolant temperature",
    "Obciążenie silnika": "Engine load",
    "Napięcie sterownika": "ECU voltage",
    "Położenie przepustnicy": "Throttle position",
    "Położenie pedału gazu": "Accelerator pedal",
    "Ciśnienie w dolocie": "Intake pressure",
    "Przepływ powietrza": "Air flow",
    "Korekta paliwa krótka": "Short-term fuel trim",
    "Korekta paliwa długa": "Long-term fuel trim",
    "Temperatura w dolocie": "Intake air temperature",
    "Temperatura otoczenia": "Outside temperature",
    "Temperatura oleju": "Oil temperature",
    "Wyprzedzenie zapłonu": "Ignition advance",
    "Lambda zadana": "Commanded lambda",
    "Poziom paliwa": "Fuel level",
    "Ciśnienie otoczenia": "Barometric pressure",
    "Czas od rozruchu": "Time since start",
    "Dystans z włączoną kontrolką": "Distance with warning light on",
    "Dystans od kasowania błędów": "Distance since codes cleared",
    # self-tests
    "Wypadanie zapłonów": "Misfire",
    "Układ paliwowy": "Fuel system",
    "Podzespoły elektryczne": "Electrical components",
    "Katalizator": "Catalytic converter",
    "Podgrzewany katalizator": "Heated catalyst",
    "Odpowietrzanie zbiornika (EVAP)": "Fuel vapour system (EVAP)",
    "Powietrze wtórne": "Secondary air",
    "Klimatyzacja / filtr GPF": "A/C system / GPF filter",
    "Sondy lambda": "Oxygen sensors",
    "Grzałki sond lambda": "Oxygen sensor heaters",
    "EGR / zmienne fazy rozrządu": "EGR / variable valve timing",
    "Katalizator NMHC": "NMHC catalyst",
    "Układ NOx / SCR": "NOx / SCR system",
    "Ciśnienie doładowania": "Boost pressure",
    "Czujnik spalin": "Exhaust gas sensor",
    "Filtr cząstek stałych (DPF)": "Particulate filter (DPF)",
    # read statuses
    "Brak odpowiedzi sterownika. To nie znaczy, że nie ma błędów.":
        "The ECU did not answer. This does not mean there are no codes.",
    "Sterownik odmówił odpowiedzi.": "The ECU refused to answer.",
    "Kabel nie obsługuje tego zapytania.": "The cable does not support this request.",
    "Błąd transmisji, odczyt jest niepewny.": "Transmission error, the reading is unreliable.",
    "Sterownik przysłał niepełną listę błędów. Odczyt jest niepewny.":
        "The ECU sent an incomplete code list. The reading is unreliable.",
    "Nie udało się odczytać VIN. Niektóre klony kabla gubią dłuższe odpowiedzi.":
        "Could not read the VIN. Some cloned cables lose longer answers.",
    # connection
    "Nie mogę otworzyć portu {port}. Sprawdź, czy nie używa go inny program, np. FORScan. ({error})":
        "Cannot open port {port}. Check that no other program, such as FORScan, is using it. ({error})",
    "Utracono połączenie z kablem.": "Connection to the cable was lost.",
    "Kabel nie odpowiada.": "The cable is not responding.",
    "Nie widzę kabla USB. Sprawdź wtyczkę i sterownik, albo wskaż port ręcznie w Opcjach.":
        "No USB cable found. Check the plug and the driver, or choose the port in Options.",
    "Sprawdzam {port}, prędkość {baud}…": "Checking {port} at {baud} baud…",
    "Port działa, ale nie odpowiada na nim kabel ELM327. "
    "Odłącz kabel od USB, podłącz ponownie i spróbuj jeszcze raz.":
        "The port works, but no ELM327 cable answers on it. "
        "Unplug the cable from USB, plug it back in and try again.",
    "Ten kabel nie obsługuje potrzebnych komend: {commands}.":
        "This cable does not support required commands: {commands}.",
    "Kabel działa, ale silnik nie odpowiada. Włącz zapłon, sprawdź "
    "przełącznik (pozycja HS) i wciśnij wtyczkę do oporu.":
        "The cable works, but the engine does not answer. Turn the ignition on, check "
        "the switch (HS position) and push the plug all the way in.",
    "Kabel znaleziony. Łączę się z silnikiem…": "Cable found. Connecting to the engine…",
    "Komenda spoza białej listy: {command}": "Command not on the whitelist: {command}",
    "Nieoczekiwany błąd: {error}": "Unexpected error: {error}",
    # scan progress
    "Czytam VIN…": "Reading VIN…",
    "Czytam błędy…": "Reading codes…",
    "Sprawdzam kontrolkę i autotesty…": "Checking the warning light and self-tests…",
    "Czytam warunki wystąpienia błędu…": "Reading freeze frame…",
    "Czytam bieżące parametry…": "Reading current values…",
    # clearing
    "Brak potwierdzenia.": "Not confirmed.",
    "Najpierw musi powstać raport.": "A report must be saved first.",
    "Nie mogę sprawdzić, czy silnik jest zgaszony.": "Cannot verify that the engine is off.",
    "Zgaś silnik i zostaw włączony zapłon. Kasowanie działa tylko na postoju.":
        "Turn the engine off and leave the ignition on. Clearing only works when parked.",
    "Sterownik nie potwierdził kasowania.": "The ECU did not confirm the clearing.",
    "Skasuj błędy silnika…": "Clear engine codes…",
    "Nie kasuję": "Codes not cleared",
    "Błędów nie udało się odczytać, więc nie ma czego zapisać w raporcie. Sprawdź auto ponownie.":
        "The codes could not be read, so there is nothing to put in the report. Scan the car again.",
    "Bez zapisanego raportu nie kasuję błędów.": "Codes are not cleared without a saved report.",
    "Skasować błędy silnika?": "Clear engine codes?",
    "Raport zapisany:\n{path}\n\nKasowanie nie naprawia usterki. Zeruje też autotesty, więc nie "
    "rób tego tuż przed przeglądem.\n\nSilnik musi być zgaszony, a zapłon włączony.":
        "Report saved:\n{path}\n\nClearing does not fix the fault. It also resets the self-tests, "
        "so do not do it right before an inspection.\n\nThe engine must be off and the ignition on.",
    "Rozumiem i chcę skasować błędy": "I understand and want to clear the codes",
    "Skasuj": "Clear",
    "Anuluj": "Cancel",
    "Błędy skasowane, sprawdzam ponownie…": "Codes cleared, scanning again…",
    "Błędów nie skasowano": "Codes were not cleared",
    "Focuscan jest już otwarty. Użyj okna, które już działa.":
        "Focuscan is already open. Use the window that is already running.",
    # tabs and Start
    "Start": "Start",
    "Błędy": "Codes",
    "Skan": "Scan",
    "Skanuj": "Scan",
    "Postęp": "Progress",
    "Przejdź do skanowania": "Go to the scan",
    "Kliknij „Skanuj”. Program połączy się z autem, sprawdzi silnik, a potem pozostałe moduły.":
        "Click “Scan”. The program connects to the car, checks the engine, then the other modules.",
    "Zanim zaczniesz: kabel w USB i w aucie, przełącznik (jeśli jest) na HS, zapłon włączony, "
    "silnik zgaszony.":
        "Before you start: cable in USB and in the car, switch (if there is one) on HS, ignition on, "
        "engine off.",
    "Przełącznik HS/MS": "HS/MS switch",
    "Silnik sprawdzony. Czy Twoje złącze OBD ma przełącznik HS/MS?\n\n"
    "Tak: sprawdzę też sieć MS (np. licznik i radio) i powiem, kiedy go przestawić.\n"
    "Nie: sprawdzę tylko moduły w sieci HS.":
        "The engine is done. Does your OBD connector have an HS/MS switch?\n\n"
        "Yes: the MS bus (e.g. instrument cluster and radio) is checked too, and you are told when "
        "to move the switch.\nNo: only the modules on the HS bus are checked.",
    "Tak": "Yes",
    "Nie": "No",
    "Pomoc w podłączeniu": "Connection help",
    "Zminimalizuj": "Minimise",
    "Maksymalizuj lub przywróć": "Maximise or restore",
    "Zamknij": "Close",
    "Zegary": "Gauges",
    "Wykresy": "Charts",
    "Raport": "Report",
    "Opcje": "Options",
    "Witaj w Focuscan": "Welcome to Focuscan",
    "Program czyta błędy i dane z auta. Nie koduje modułów i nie zmienia ustawień. "
    "Jedyny wyjątek to kasowanie błędów silnika, zawsze po raporcie i potwierdzeniu.\n\n"
    "Kabel już podłączony? Kliknij Start. Robisz to pierwszy raz? Otwórz instrukcję.\n"
    "Nie masz teraz auta pod ręką? Wypróbuj tryb demo.":
        "This program reads codes and data from the car. It does not code modules or change settings. "
        "The only exception is clearing engine codes, always after a report and your confirmation.\n\n"
        "Cable already connected? Click Start. First time? Open the step-by-step guide.\n"
        "No car nearby? Try the demo mode.",
    "Podłącz auto krok po kroku": "Connect the car step by step",
    "Tryb demo": "Demo mode",
    "Wstecz": "Back",
    "Dalej": "Next",
    "Sprawdź ponownie": "Check again",
    "Krok 1 z 4: sterownik i USB": "Step 1 of 4: driver and USB",
    "Zainstaluj sterownik kabla od sprzedawcy, a potem podłącz kabel do USB. "
    "Do auta jeszcze go nie wpinaj.":
        "Install the cable driver from the seller, then plug the cable into USB. "
        "Do not plug it into the car yet.",
    "Krok 2 z 4: kabel do auta": "Step 2 of 4: cable to the car",
    "Ustaw przełącznik na kablu w pozycji HS.\nPrzy wyłączonym zapłonie wciśnij wtyczkę "
    "do oporu w gniazdo OBD (pod kierownicą).":
        "Set the switch on the cable to HS.\nWith the ignition off, push the plug all the way "
        "into the OBD socket (under the steering wheel).",
    "Krok 3 z 4: zapłon": "Step 3 of 4: ignition",
    "Auto stoi, zaciągnięty hamulec ręczny, dźwignia biegów na luzie.\n"
    "Włącz zapłon, ale nie uruchamiaj silnika.\n\n"
    "Nie zostawiaj tak auta na długo, bo zapłon rozładowuje akumulator.":
        "Car parked, handbrake on, gear lever in neutral.\n"
        "Turn the ignition on, but do not start the engine.\n\n"
        "Do not leave the car like this for long, because the ignition drains the battery.",
    "Krok 4 z 4: test połączenia": "Step 4 of 4: connection test",
    "Kliknij Start. Program sam znajdzie kabel i jego prędkość, a potem otworzy okno "
    "skanowania. Może to potrwać kilkanaście sekund.":
        "Click Start. The program finds the cable and its speed by itself, then opens the scan "
        "window. This may take several seconds.",
    "Rozłącz": "Disconnect",
    "Połączono": "Connected",
    "Pokaż zegary": "Show gauges",
    "Niepołączony": "Not connected",
    "Rozłączono": "Disconnected",
    "Połączono: demo": "Connected: demo",
    "Połączono z autem": "Connected to the car",
    "✔ Widzę urządzenie USB:": "✔ USB device found:",
    "✖ Nie widzę kabla. Jeśli jest podłączony, zwykle brakuje sterownika. W Menedżerze "
    "urządzeń Windows kabel powinien być w grupie „Porty (COM i LPT)”.":
        "✖ No cable found. If it is plugged in, the driver is usually missing. In Windows Device "
        "Manager the cable should be listed under “Ports (COM & LPT)”.",
    "Tryb demo działa. Dane są zmyślone.": "Demo mode is running. The data is made up.",
    "Kabel i silnik odpowiadają.": "The cable and the engine are responding.",
    "Rozpoznane parametry na żywo: {count}": "Recognised live parameters: {count}",
    "Kabel: {version}, port {port}, prędkość {baud}": "Cable: {version}, port {port}, speed {baud}",
    "Szybki odczyt zbiorczy: {value}": "Fast grouped reading: {value}",
    "tak": "yes",
    "nie": "no",
    "Komendy nieobsługiwane przez kabel: {value}": "Commands the cable does not support: {value}",
    "brak": "none",
    "Odepnij kabel": "Unplug the cable",
    "Wyłącz zapłon i odepnij kabel od auta. Zostawiony może rozładować akumulator.":
        "Turn the ignition off and unplug the cable from the car. Left in, it may drain the battery.",
    "TRYB DEMO: wszystkie dane są zmyślone.": "DEMO MODE: all data is made up.",
    "ODTWARZANIE: {name}. To nie są bieżące dane.": "PLAYBACK: {name}. This is not live data.",
    "Demo: udawany silnik": "Demo: simulated engine",
    "Silnik włączony": "Engine running",
    "Gaz (przeciągnij i puść):": "Throttle (drag and release):",
    # codes and report
    "Badanie zakończone": "Scan finished",
    "Podsumowanie": "Summary",
    "Data": "Date",
    "VIN": "VIN",
    "Kontrolka silnika": "Check engine light",
    "WŁĄCZONA": "ON",
    "wyłączona": "off",
    "Błędy zapisane": "Stored codes",
    "Błędy oczekujące": "Pending codes",
    "Błędy trwałe": "Permanent codes",
    "Brak błędów": "No codes",
    "Nie odczytano": "Not read",
    "Napięcie na złączu": "Voltage at the socket",
    "Autotesty": "Self-tests",
    "Ukończone: {done} z {total}": "Completed: {done} of {total}",
    "Wykryte błędy": "Detected codes",
    "Kod": "Code",
    "Opis": "Description",
    "Stan": "Status",
    "Pilność": "Urgency",
    "Sprawdź najpierw": "Check first",
    "zapisany": "stored",
    "oczekujący": "pending",
    "trwały": "permanent",
    "Odczytane listy nie zawierają błędów.": "The lists that were read contain no codes.",
    "Autotesty przed przeglądem": "Self-tests before inspection",
    "Test": "Test",
    "ukończony": "complete",
    "NIEUKOŃCZONY": "INCOMPLETE",
    "Nieukończone testy zwykle kończą się po kilku dniach normalnej jazdy.":
        "Incomplete tests usually finish after a few days of normal driving.",
    "Warunki wystąpienia {code}": "Conditions when {code} was set",
    "Parametry w chwili badania": "Values during the scan",
    "Parametr": "Parameter",
    "Wartość": "Value",
    "Oczekujący: zauważony, jeszcze niepotwierdzony. Trwały: znika sam po naprawie i jeździe, "
    "nie da się go skasować.":
        "Pending: noticed, not confirmed yet. Permanent: disappears by itself after repair and "
        "driving, cannot be cleared.",
    "Raport: Ford Focus mk3": "Report: Ford Focus mk3",
    "Silnik Diesla. Program był sprawdzany tylko z silnikiem benzynowym: opisy błędów "
    "i wskazówki mogą nie pasować, a stanu filtra DPF program nie pokazuje.":
        "Diesel engine. The program was only tested with a petrol engine: code descriptions "
        "and hints may not fit, and the state of the DPF filter is not shown.",
    "TRYB DEMO: dane są zmyślone, nie pochodzą z auta.":
        "DEMO MODE: the data is made up and does not come from a car.",
    "Raport obejmuje tylko sterownik silnika. Inne moduły (ABS, poduszki itd.) nie były "
    "sprawdzane. Kod wskazuje obwód lub objaw, a nie zawsze uszkodzoną część.":
        "This report covers the engine ECU only. Other modules (ABS, airbags etc.) were not "
        "checked. A code points to a circuit or symptom, not always to the faulty part.",
    "Kabel": "Cable",
    "Rodzaj:": "Type:",
    "Prosty": "Simple",
    "Dla mechanika": "For a mechanic",
    "Ukryj VIN": "Hide VIN",
    "Zapisz HTML…": "Save HTML…",
    "Zapisz PDF…": "Save PDF…",
    "Otwórz folder": "Open folder",
    "Raport pojawi się po sprawdzeniu auta.": "The report appears after the car is scanned.",
    "Gdzie zapisać raport?": "Where should the report be saved?",
    "Nie zapisano raportu.": "Report not saved.",
    "Nie udało się zapisać: {error}": "Could not save: {error}",
    "Nie udało się zapisać PDF.": "Could not save the PDF.",
    "Zapisano: {path}": "Saved: {path}",
    # gauges and charts
    "Rekordy sesji:": "Session peaks:",
    "Wyzeruj rekordy": "Reset peaks",
    "Połącz się z autem albo włącz demo w zakładce Start.":
        "Connect to the car or start the demo in the Start tab.",
    "Silnik jest zimny: nie wkręcaj go na wysokie obroty.": "The engine is cold: do not rev it high.",
    "Gazuj tylko na postoju, na luzie i na otwartej przestrzeni (spaliny).":
        "Rev only when parked, in neutral and in the open air (exhaust fumes).",
    "Auto przestało odpowiadać. Sprawdź zapłon i wtyczkę.":
        "The car stopped responding. Check the ignition and the plug.",
    "⚠ Próg przekroczony": "⚠ Limit exceeded",
    "Czekam na dane…": "Waiting for data…",
    "teraz": "now",
    "Teraz": "Now",
    "Min.": "Min",
    "Maks.": "Max",
    "Jednostka": "Unit",
    "Nagrywaj do CSV": "Record to CSV",
    "■ Zatrzymaj nagrywanie": "■ Stop recording",
    "Odtwórz nagranie…": "Play recording…",
    "■ Zatrzymaj odtwarzanie": "■ Stop playback",
    "Nagranie": "Recording",
    "Nagrywam: {path}": "Recording: {path}",
    "Nagrywanie przerwane: {error}": "Recording stopped: {error}",
    "Koniec odtwarzania": "Playback finished",
    "To nie jest nagranie z tego programu.": "This is not a recording from this program.",
    "Czas [s]": "Time [s]",
    # options
    "Połączenie": "Connection",
    "Port:": "Port:",
    "Odśwież": "Refresh",
    "Automatycznie": "Automatic",
    "Automatycznie (USB)": "Automatic (USB)",
    "{port} (teraz niewidoczny)": "{port} (not visible now)",
    "Prędkość:": "Speed:",
    "Wygląd": "Appearance",
    "Motyw:": "Theme:",
    "Jasny": "Light",
    "Ciemny": "Dark",
    "Tryb zaawansowany (warunki błędu i szczegóły kabla)":
        "Advanced mode (freeze frame and cable details)",
    "Progi ostrzeżeń": "Warning limits",
    "Obroty [obr/min]:": "Engine speed [rpm]:",
    "Temperatura płynu [°C]:": "Coolant temperature [°C]:",
    "Pliki": "Files",
    "Folder nagrań i dziennika:": "Recordings and log folder:",
    "Folder nagrań i dziennika": "Recordings and log folder",
    "Zmień…": "Change…",
    "Gdy coś nie działa:": "If something does not work:",
    "Zapisz dziennik połączenia": "Save connection log",
    "Dziennik można zapisać, gdy program jest połączony.":
        "The log can be saved while the program is connected.",
    "Zapisano: {path} (zawiera VIN)": "Saved: {path} (contains the VIN)",
    # other modules
    "ABS / ESP":
        "ABS / ESP",
    "Poduszki powietrzne":
        "Airbags",
    "Wspomaganie kierownicy":
        "Power steering",
    "Licznik":
        "Instrument cluster",
    "Komputer nadwozia (BCM)":
        "Body control module (BCM)",
    "Klimatyzacja":
        "Climate control",
    "Radio (ACM)":
        "Radio (ACM)",
    "Panel sterowania radia (FCIM)":
        "Radio control panel (FCIM)",
    "SYNC (APIM)":
        "SYNC (APIM)",
    "Czujnik skrętu kierownicy (SASM)": "Steering angle sensor (SASM)",
    "Wyświetlacz i panel przedni (FCDIM)": "Front display and controls (FCDIM)",
    "Nawigacja GPS (GPSM)": "GPS module (GPSM)",
    "Drzwi kierowcy":
        "Driver door",
    "Drzwi pasażera":
        "Passenger door",
    "Czujniki parkowania":
        "Parking sensors",
    "Brak odpowiedzi. Auto może nie mieć tego modułu. To nie znaczy, że nie ma błędów.":
        "No answer. The car may not have this module. This does not mean there are no codes.",
    "Moduł jest w aucie, ale nie zdążył podać błędów. Spróbuj ponownie. To nie znaczy, że nie ma błędów.":
        "The module is in the car but did not list its codes in time. Try again. This does not mean there are no codes.",
    "Moduł zgłasza błędy, ale kabel nie odebrał całej listy. Odczytaj je w FORScan.":
        "The module reports codes, but the cable did not receive the whole list. Read them in FORScan.",
    "Moduł odpowiada, ale odmówił podania błędów.":
        "The module answers but refused to list its codes.",
    "aktywny":
        "active",
    "Pytam moduł: {name} ({bus})…":
        "Asking module: {name} ({bus})…",
    "Najpierw dokończ skan innych modułów.":
        "Finish the scan of the other modules first.",
    "Nie sprawdzono na HS.": "Not checked on HS.",
    "Nie sprawdzono na MS.": "Not checked on MS.",
    "Nie sprawdzono":
        "Not checked",
    "Inne moduły":
        "Other modules",
    "Moduł":
        "Module",
    "Sieć":
        "Bus",
    "Błędy w innych modułach":
        "Codes in other modules",
    "Końcówka po myślniku to rodzaj usterki. Aktywny: występuje teraz. Zapisany: wystąpił wcześniej, często po spadku napięcia akumulatora.":
        "The part after the dash is the failure type. Active: present now. Stored: happened earlier, often after a battery voltage drop.",
    "Moduł, który nie odpowiedział, nie został sprawdzony. Kod wskazuje obwód lub objaw, a nie zawsze uszkodzoną część.":
        "A module that did not answer was not checked. A code points to a circuit or symptom, not always to the faulty part.",
    "Przestaw przełącznik na kablu z powrotem na HS.":
        "Set the switch on the cable back to HS.",
    "Przestaw przełącznik na MS":
        "Set the switch to MS",
    "Sieć HS sprawdzona. Teraz przestaw przełącznik na kablu w pozycję MS i kliknij Dalej.\n\nZapłon zostaje włączony, silnik zgaszony.":
        "The HS bus is done. Now set the switch on the cable to MS and click Next.\n\nKeep the ignition on and the engine off.",
    "Pomiń MS":
        "Skip MS",
    "Sieć MS sprawdzona. Przestaw przełącznik na kablu z powrotem na HS i kliknij Dalej.":
        "The MS bus is done. Set the switch on the cable back to HS and click Next.",
    "Przestaw przełącznik na HS":
        "Set the switch to HS",
    "Silnik nie odpowiada. Sprawdź, czy przełącznik jest w pozycji HS, a zapłon włączony, i kliknij Dalej.":
        "The engine does not answer. Check that the switch is set to HS and the ignition is on, then click Next.",
    # urgency and hints for codes
    "Pilne": "Urgent",
    "Wkrótce": "Soon",
    "Obserwuj": "Monitor",
    "Nieznana": "Unknown",
    "nieszczelności dolotu, wtyczkę i czystość czujnika": "intake leaks, sensor plug and cleanliness",
    "wtyczkę i przewody, potem sam podzespół": "plug and wiring, then the part itself",
    "przewody sondy i szczelność wydechu, potem samą sondę":
        "sensor wiring and exhaust leaks, then the sensor itself",
    "świece i cewki, potem wtryskiwacze i kompresję": "spark plugs and coils, then injectors and compression",
    "poziom i stan oleju, potem elektrozawór faz rozrządu": "oil level and condition, then the timing solenoid",
    "korek wlewu paliwa, potem przewody i zawór odpowietrzania": "fuel cap, then hoses and the purge valve",
    "wtyczki pedału gazu i przepustnicy": "accelerator pedal and throttle body plugs",
    "akumulator, bezpieczniki i masy; dalej potrzebny jest mechanik":
        "battery, fuses and grounds; beyond that you need a mechanic",
    "akumulator, bezpiecznik modułu i wtyczki; błąd bywa skutkiem spadku napięcia":
        "battery, module fuse and plugs; a voltage drop can cause this code",
    "napęd rozrządu, nie zwlekaj": "timing drive, do not delay",
    "filtr i pompę paliwa": "fuel filter and pump",
    "poziom płynu, termostat i czujnik": "coolant level, thermostat and sensor",
    "termostat i poziom płynu": "thermostat and coolant level",
    "nieszczelności dolotu, przepływ powietrza i ciśnienie paliwa": "intake leaks, air flow and fuel pressure",
    "filtr powietrza, wtryskiwacze i ciśnienie paliwa": "air filter, injectors and fuel pressure",
    "szczelność wydechu i sondy lambda, dopiero potem katalizator":
        "exhaust leaks and oxygen sensors, only then the converter",
    "bezpiecznik i przekaźnik wentylatora; pilnuj temperatury": "fan fuse and relay; watch the temperature",
    "błędy ABS i czujniki kół": "ABS codes and wheel sensors",
    "czystość przepustnicy i nieszczelności dolotu": "throttle body cleanliness and intake leaks",
    "poziom oleju od razu, potem czujnik": "oil level right away, then the sensor",
    "akumulator, klemy i ładowanie": "battery, terminals and charging",
    "alternator i ładowanie": "alternator and charging",
    "czy działają światła stop": "whether the brake lights work",
    "błędy w module skrzyni": "codes in the transmission module",
    "opis tego kodu dla Forda, np. w FORScan": "the Ford description of this code, e.g. in FORScan",
    "potwierdź kod w FORScan; wtyczka i przewody":
        "confirm the code in FORScan; plug and wiring",
    "potwierdź kod w FORScan; nieszczelności dolotu i czujnik":
        "confirm the code in FORScan; intake leaks and the sensor",
    "potwierdź kod w FORScan; przewody sondy i szczelność wydechu":
        "confirm the code in FORScan; sensor wiring and exhaust leaks",
    "poziom płynu i wentylator; nie jedź z przegrzanym silnikiem":
        "coolant level and fan; do not drive with an overheated engine",
    "potwierdź kod w FORScan; bezpiecznik i przekaźnik pompy paliwa":
        "confirm the code in FORScan; fuel pump fuse and relay",
    "potwierdź kod w FORScan; korek wlewu, przewody i zawór odpowietrzania":
        "confirm the code in FORScan; fuel cap, hoses and the purge valve",
    "potwierdź kod w FORScan; wtyczki pedału gazu i przepustnicy":
        "confirm the code in FORScan; accelerator pedal and throttle body plugs",
    "potwierdź kod w FORScan; akumulator, bezpieczniki i masy":
        "confirm the code in FORScan; battery, fuses and grounds",
    "nic, to normalne po kasowaniu błędów lub odłączeniu akumulatora":
        "nothing, this is normal after clearing codes or disconnecting the battery",
    "kluczyk i immobilizer":
        "the key and the immobiliser",
    "potwierdź kod w FORScan; sam w sobie nie wskazuje usterki":
        "confirm the code in FORScan; by itself it does not point to a fault",
    "Brak opisu w bazie ({area})": "No description in the database ({area})",
    "silnik lub skrzynia": "engine or transmission",
    "podwozie": "chassis",
    "nadwozie": "body",
    "łączność modułów": "module communication",
}
