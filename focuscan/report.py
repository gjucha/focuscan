"""HTML/PDF report and CSV recordings."""
import csv
import os
from datetime import datetime
from html import escape

from .dtc import SOON, STOP, WATCH, describe
from .i18n import language, num, t
from .modules import HS, MS, PROBLEMS

_CSS = """
body{font-family:'Segoe UI',Arial,sans-serif;color:#1c1c1a;margin:32px;font-size:11pt}
h1{font-size:18pt} h2{font-size:13pt;margin-top:20px}
table{border-collapse:collapse;width:100%}
td,th{padding:6px 10px;text-align:left;border-bottom:1px solid #d8d7d0;vertical-align:top}
th{background-color:#f0efe9}
.warn{color:#8a2020;font-weight:bold} .muted{color:#66655f}
"""


def fmt(pid, value) -> str:
    return num(value, pid.digits) + (f" {t(pid.unit)}" if pid.unit else "")


def mask_vin(vin: str) -> str:
    return vin[:3] + "•" * 14 if vin else ""


def table(rows, header=(), widths=()) -> str:
    """Full-width table; widths are column percentages."""
    size = lambda i: f" width='{widths[i]}%'" if widths else ""
    head = ("<tr>" + "".join(f"<th align='left'{size(i)}>{escape(h)}</th>"
                             for i, h in enumerate(header)) + "</tr>") if header else ""
    body = "".join("<tr>" + "".join(f"<td{size(i)}>{escape(str(c))}</td>"
                                    for i, c in enumerate(row)) + "</tr>" for row in rows)
    return f"<table width='100%' cellspacing='0'>{head}{body}</table>"


def _count(codes) -> str:
    if codes.codes is None:
        return f"❔ {t('Nie odczytano')}. {t(codes.problem)}"
    return str(len(codes.codes)) if codes.codes else f"✔ {t('Brak błędów')}"


def summary_rows(scan, hide_vin: bool = False) -> list:
    vin = (mask_vin(scan.vin) if hide_vin else scan.vin) or t(scan.vin_problem)
    mil = {True: "⚠ " + t("WŁĄCZONA"), False: t("wyłączona"), None: "❔ " + t("Nie odczytano")}
    rows = [(t("Data"), scan.when.strftime("%Y-%m-%d %H:%M")), (t("VIN"), vin),
            (t("Kontrolka silnika"), mil[scan.mil]),
            (t("Błędy zapisane"), _count(scan.stored)),
            (t("Błędy oczekujące"), _count(scan.pending)),
            (t("Błędy trwałe"), _count(scan.permanent))]
    if scan.monitors:
        done = sum(ok for _, ok in scan.monitors)
        rows.append((t("Autotesty"), t("Ukończone: {done} z {total}").format(
            done=done, total=len(scan.monitors))))
    if scan.distance_clear is not None:
        rows.append((t("Dystans od kasowania błędów"), f"{scan.distance_clear:.0f} km"))
    if scan.distance_mil is not None:
        rows.append((t("Dystans z włączoną kontrolką"), f"{scan.distance_mil:.0f} km"))
    if scan.voltage is not None:
        rows.append((t("Napięcie na złączu"), num(scan.voltage, 1) + " V"))
    return rows


def code_rows(scan) -> list:
    """Each code once, with all its statuses; most urgent on top."""
    states = {}
    for state, codes in ((t("zapisany"), scan.stored), (t("oczekujący"), scan.pending),
                         (t("trwały"), scan.permanent)):
        for code in codes.codes or ():
            states.setdefault(code, []).append(state)
    order = [STOP, SOON, WATCH]
    infos = [describe(code) for code in states]
    infos.sort(key=lambda i: order.index(i.urgency) if i.urgency in order else len(order))
    return [(i.code, i.text, ", ".join(states[i.code]), t(i.urgency), t(i.check))
            for i in infos]


def _codes_html(scan) -> str:
    out = [f"<h2>{t('Wykryte błędy')}</h2>"]
    rows = code_rows(scan)
    if rows:
        out.append(table(rows, (t("Kod"), t("Opis"), t("Stan"), t("Pilność"),
                                t("Sprawdź najpierw")), (9, 32, 17, 11, 31)))
        out.append("<p class='muted'>" + t(
            "Oczekujący: zauważony, jeszcze niepotwierdzony. Trwały: znika sam po naprawie i "
            "jeździe, nie da się go skasować.") + "</p>")
    elif any(c.codes is not None for c in (scan.stored, scan.pending, scan.permanent)):
        out.append(f"<p>{t('Odczytane listy nie zawierają błędów.')}</p>")
    # A list that could not be read must show next to the codes, not only in the summary.
    for name, codes in ((t("Błędy zapisane"), scan.stored), (t("Błędy oczekujące"), scan.pending),
                        (t("Błędy trwałe"), scan.permanent)):
        if codes.codes is None:
            out.append(f"<p class='warn'>{name}: {escape(_count(codes))}</p>")
    return "".join(out)


def _modules_html(results) -> str:
    """Modules that did not answer stay visible: silence is not the same as no codes."""
    rows, codes = [], []
    for r in results:
        where = r.bus or ", ".join(r.asked)
        if r.codes is not None:
            state = str(len(r.codes)) if r.codes else f"✔ {t('Brak błędów')}"
        elif not r.asked:
            state = f"❔ {t('Nie sprawdzono')}"
        else:
            state = f"❔ {t(PROBLEMS[r.status])}"
            if HS not in r.asked:
                state += " " + t("Nie sprawdzono na HS.")
            if MS not in r.asked:
                state += " " + t("Nie sprawdzono na MS.")
        rows.append((t(r.name), where or "—", state))
        codes += [(t(r.name), f"{code}-{kind}", describe(code).text, t(status))
                  for code, kind, status in r.codes or ()]
    out = [f"<h2>{t('Inne moduły')}</h2>",
           table(rows, (t("Moduł"), t("Sieć"), t("Błędy")), (32, 12, 56))]
    if codes:
        out.append(f"<h2>{t('Błędy w innych modułach')}</h2>")
        out.append(table(codes, (t("Moduł"), t("Kod"), t("Opis"), t("Stan")), (26, 16, 42, 16)))
        out.append("<p class='muted'>" + t(
            "Końcówka po myślniku to rodzaj usterki. Aktywny: występuje teraz. "
            "Zapisany: wystąpił wcześniej, często po spadku napięcia akumulatora.") + "</p>")
    return "".join(out)


def body_html(scan, details: bool, hide_vin: bool = False, codes_first: bool = False) -> str:
    """Shared layout of the Scan tab (codes on top) and the report (summary on top)."""
    pair = (40, 60)
    out = [f"<h2>{t('Podsumowanie')}</h2>" + table(summary_rows(scan, hide_vin), widths=pair)]
    out.insert(0 if codes_first else 1, _codes_html(scan))
    if scan.modules:
        out.insert(1 if codes_first else 2, _modules_html(scan.modules))
    if scan.diesel:
        out.insert(0, "<p class='warn'>⚠ " + t(
            "Silnik Diesla. Program był sprawdzany tylko z silnikiem benzynowym: opisy błędów "
            "i wskazówki mogą nie pasować, a stanu filtra DPF program nie pokazuje.") + "</p>")
    out.append(f"<h2>{t('Autotesty przed przeglądem')}</h2>")
    if scan.monitors:
        out.append(table([(t(n), "✔ " + t("ukończony") if ok else "⚠ " + t("NIEUKOŃCZONY"))
                          for n, ok in scan.monitors], (t("Test"), t("Stan")), pair))
        if not all(ok for _, ok in scan.monitors):
            out.append("<p class='muted'>" + t(
                "Nieukończone testy zwykle kończą się po kilku dniach normalnej jazdy.") + "</p>")
    else:
        out.append(f"<p class='warn'>❔ {t('Nie odczytano')}</p>")
    if details:
        header = (t("Parametr"), t("Wartość"))
        if scan.freeze_code:
            title = t("Warunki wystąpienia {code}").format(code=scan.freeze_code)
            out.append(f"<h2>{escape(title)}</h2>")
            out.append(table([(t(p.name), fmt(p, v)) for p, v in scan.freeze], header, pair))
        out.append(f"<h2>{t('Parametry w chwili badania')}</h2>")
        out.append(table([(t(p.name), fmt(p, v)) for p, v in scan.live], header, pair))
    return "".join(out)


def build_html(scan, mechanic: bool = False, hide_vin: bool = False) -> str:
    title = t("Raport: Ford Focus mk3")
    out = [f"<h1>{title}</h1>"]
    if scan.demo:
        out.append("<p class='warn'>" + t("TRYB DEMO: dane są zmyślone, nie pochodzą z auta.")
                   + "</p>")
    out.append(body_html(scan, mechanic, hide_vin))
    if mechanic:
        out.append(f"<p class='muted'>{t('Kabel')}: {escape(scan.cable)}</p>")
    out.append("<p class='muted'>" + (t(
        "Moduł, który nie odpowiedział, nie został sprawdzony. Kod wskazuje obwód lub objaw, "
        "a nie zawsze uszkodzoną część.") if scan.modules else t(
        "Raport obejmuje tylko sterownik silnika. Inne moduły (ABS, poduszki itd.) nie były "
        "sprawdzane. Kod wskazuje obwód lub objaw, a nie zawsze uszkodzoną część.")) + "</p>")
    return (f"<!DOCTYPE html><html lang='{language()}'><head><meta charset='utf-8'>"
            f"<title>{title}</title><style>{_CSS}</style></head><body>{''.join(out)}</body></html>")


def suggest_path(folder: str, prefix: str, extension: str) -> str:
    """An unused file name with the date."""
    stem = os.path.join(folder, f"{prefix}_{datetime.now():%Y-%m-%d_%H-%M-%S}")
    path, n = f"{stem}.{extension}", 2
    while os.path.exists(path):
        path, n = f"{stem}_{n}.{extension}", n + 1
    return path


def save_html(html: str, path: str) -> str:
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    return path


def pdf_document(html: str):
    from PySide6.QtGui import QFont, QTextDocument
    document = QTextDocument()
    # The window font is set in pixels, which makes headings and page numbers tiny in a PDF.
    document.setDefaultFont(QFont("Segoe UI", 11))
    document.setHtml(html)
    return document


def save_pdf(html: str, path: str) -> str:
    from PySide6.QtGui import QPageSize, QPdfWriter
    # QPdfWriter reports no errors, so write alongside and swap in the finished file.
    part = path + ".part"
    writer = QPdfWriter(part)
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    pdf_document(html).print_(writer)
    del writer  # closes the file
    if not os.path.isfile(part) or not os.path.getsize(part):
        raise OSError(t("Nie udało się zapisać PDF."))
    try:
        os.replace(part, path)
    except OSError:
        os.remove(part)
        raise
    return path


class CsvRecorder:
    """Semicolon and decimal comma in every language: Polish Excel reads it that way."""

    def __init__(self, folder: str, pids):
        os.makedirs(folder, exist_ok=True)
        self.path = suggest_path(folder, "focuscan", "csv")
        self._pids = pids
        self._file = open(self.path, "w", newline="", encoding="utf-8-sig")
        self._writer = csv.writer(self._file, delimiter=";")
        self._writer.writerow([t("Czas [s]")] + [
            f"{p.code:02X} {t(p.name)}" + (f" [{t(p.unit)}]" if p.unit else "") for p in pids])
        self._start = None

    def add(self, moment: float, values: dict) -> None:
        if self._start is None:
            self._start = moment
        cells = [f"{moment - self._start:.3f}"]
        cells += [f"{values[p.code]:.3f}" if p.code in values else "" for p in self._pids]
        self._writer.writerow([c.replace(".", ",") for c in cells])
        self._file.flush()

    def close(self) -> None:
        self._file.close()


def load_csv(path: str) -> list:
    """Loads a recording as [(time, {pid: value})]."""
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            rows = list(csv.reader(f, delimiter=";"))
        if rows[0][0] not in ("Czas [s]", "Time [s]"):
            raise ValueError("Unknown header")
        codes = [int(h.split()[0], 16) for h in rows[0][1:]]
        number = lambda text: float(text.replace(",", "."))
        return [(number(r[0]), {c: number(v) for c, v in zip(codes, r[1:]) if v})
                for r in rows[1:] if r]
    except (ValueError, IndexError, UnicodeDecodeError) as exc:
        raise ValueError(t("To nie jest nagranie z tego programu.")) from exc
