# Focuscan

OBD scanner for the Ford Focus mk3. It reads trouble codes from the engine and other modules, shows live data and saves reports. Windows desktop app, in English and Polish.

![Scan results in demo mode](docs/scan.png)

## Features

- **Engine codes:** stored, pending and permanent, with a description, urgency and what to check first.
- **Other modules:** ABS, airbags, BCM, instrument cluster, radio, SYNC and more, over HS-CAN and MS-CAN.
- **Live data:** gauges and charts for the parameters the car supports, with CSV recording and playback.
- **Car status:** VIN, check engine light, self-test readiness, distance since codes were cleared.
- **Reports:** HTML or PDF, with an option to hide the VIN.
- **Demo mode:** a simulated car, no cable needed.

![Live gauges in demo mode](docs/gauges.png)

## Compatibility

| Car | Status |
| --- | --- |
| Focus mk3, 2014, 1.6 petrol, no turbo | Tested; module list compared with FORScan |
| Focus mk3, other petrol engines | Should work, not tested |
| Focus mk3 diesel | Basic reading only; the app shows a warning |

Modules differ between trim levels. "No answer" can mean that the car does not have that module.

## Which cable to buy

<img src="docs/cable.jpg" alt="ELM327 USB cable with an HS/MS switch" width="300">

Look for an **ELM327 USB cable with a manual HS/MS switch**, usually sold as "FORScan compatible".

- **USB, not Bluetooth or Wi-Fi.** The app only talks to a serial (COM) port.
- **HS/MS switch.** Without it the app reads the engine and HS-CAN modules, but not those on MS-CAN, such as the radio.
- **Clones vary.** The same label does not guarantee the same electronics, so buy from a seller who accepts returns.

The app was tested with a cable like the one pictured, labelled "Interface v1.5". Adapters that switch buses electronically, such as OBDLink EX, have not been tested.

If Windows does not detect the cable, install the driver for its USB chip. The tested cable uses a CH340, with a driver available from [the manufacturer](https://www.wch-ic.com/downloads/CH341SER_EXE.html).

## Installation

Download `Focuscan.exe` from [Releases](../../releases). It needs no installation. The file is not signed, so Windows SmartScreen may show a warning.

To run from source, install Python 3 and start `Run.bat`. The first run downloads the dependencies.

## Usage

1. Plug the cable into USB and set its switch to **HS**.
2. With the ignition off, plug it into the OBD socket under the steering wheel.
3. Turn the ignition on and leave the engine off.
4. Open Focuscan, click **Start**, then **Scan**.
5. Move the HS/MS switch only when the app asks.
6. When finished, turn the ignition off and unplug the cable. Left in, it can drain the battery.

Close FORScan and similar programs first, because only one can use the cable at a time.

Recordings and connection logs go to `Documents\Focuscan` by default. Logs contain the VIN, so check them before sharing.

## Safety

Every command passes through a whitelist in [`focuscan/safety.py`](focuscan/safety.py). The app does not code modules, flash firmware or program keys.

The only write operation is clearing engine codes. It requires a saved report, your confirmation, the ignition on and the engine off. Clearing also resets the self-tests, so do not do it right before an inspection.

Focuscan is a hobby project and does not replace a proper diagnosis. Use it at your own risk, and never operate it while driving.

## Development

```bat
py -3 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt pytest
.venv\Scripts\python -m focuscan
.venv\Scripts\python -m pytest tests
```

`Build.bat` creates `Focuscan.exe` with PyInstaller.

| File | Purpose |
| --- | --- |
| `elm.py` | ELM327 connection and CAN frames |
| `safety.py` | Command whitelist |
| `obd.py`, `modules.py` | Engine and module diagnostics |
| `dtc.py` | Code descriptions |
| `worker.py` | Communication thread |
| `app.py`, `widgets.py`, `retro.py` | User interface |
| `report.py` | Reports and CSV files |
| `sim.py` | Simulated car for demo mode and tests |
| `i18n.py` | Translations |

Polish text is the translation key. Add the English version of any new text to `i18n.py`; a test checks for missing ones.

## Credits

Ford code descriptions are based on [dtc-database](https://github.com/Wal33D/dtc-database), see [THIRD_PARTY.md](THIRD_PARTY.md).

Not affiliated with Ford or FORScan.

## License

[MIT](LICENSE)
