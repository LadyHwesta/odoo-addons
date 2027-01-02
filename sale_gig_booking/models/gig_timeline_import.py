# -*- coding: utf-8 -*-
"""Reads a planner's timeline from a spreadsheet, or from text pasted out of
one, whatever its columns are called. Nothing is stored here: the client checks
what was read before it goes on their timeline."""
import csv
import re
import zipfile
from datetime import date, datetime, time, timedelta
from io import BytesIO, StringIO

from odoo import _, models
from odoo.exceptions import UserError

MAX_FILE = 2 * 1024 * 1024
MAX_UNPACKED = 40 * 1024 * 1024  # an .xlsx is a zip: what it may grow to
MAX_ROWS = 400
MAX_COLUMNS = 25
MAX_SHEETS = 10
MAX_MOMENTS = 100

TIME_WORDS = ('start time', 'begin time', 'time', 'start', 'starts', 'begins', 'from', 'when', 'hour')
MOMENT_WORDS = ('what happens', 'moment', 'activity', 'event', 'what', 'item', 'action', 'agenda', 'program',
                'timeline', 'task', 'description', 'title')
NOTE_WORDS = ('details', 'detail', 'notes', 'note', 'comments', 'comment', 'description', 'song', 'songs', 'music',
              'location', 'where', 'who', 'info')
RANGE = re.compile(r'\s*(?:-|–|—|\bto\b|\buntil\b|\btill\b)\s*', re.I)


def _words(cell):
    return ' '.join(re.sub(r'[^\w]+', ' ', cell).lower().split()) if isinstance(cell, str) else ''


def _text(cell):
    if cell is None or isinstance(cell, (time, datetime, date, timedelta)):
        return ''
    if isinstance(cell, float) and cell.is_integer():
        cell = int(cell)
    return ' '.join(str(cell).split())


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    # ---- from a file or pasted text to rows of cells ----

    def _gig_sheets_from_file(self, name, content):
        """Each sheet as rows of cells. Raises UserError with what to do about it."""
        if len(content) > MAX_FILE:
            raise UserError(_("That file is too big. Save just the timeline in a file of its own and try again."))
        if content[:2] == b'PK' and (name or '').lower().endswith(('.xlsx', '.xlsm')):
            return self._gig_sheets_from_excel(content)
        if (name or '').lower().endswith(('.csv', '.tsv', '.txt')):
            wide = content[:2] in (b'\xff\xfe', b'\xfe\xff')  # Excel's "Unicode Text"
            for encoding in ('utf-16',) if wide else ('utf-8-sig', 'cp1252', 'latin-1'):
                try:
                    return self._gig_sheets_from_text(content.decode(encoding))
                except UnicodeDecodeError:
                    continue
        raise UserError(_("We can read Excel (.xlsx) and CSV files. For anything else, save it as one of those, "
                          "or copy the timeline and paste it below."))

    def _gig_sheets_from_excel(self, content):
        from openpyxl import load_workbook
        problem = _("We couldn't open that spreadsheet. Save it again as .xlsx or CSV, or paste the timeline below.")
        try:
            with zipfile.ZipFile(BytesIO(content)) as archive:
                if sum(part.file_size for part in archive.infolist()) > MAX_UNPACKED:
                    raise UserError(problem)
            book = load_workbook(BytesIO(content), read_only=True, data_only=True)
            try:
                return [
                    [list(row) for row in sheet.iter_rows(max_row=MAX_ROWS, max_col=MAX_COLUMNS, values_only=True)]
                    for sheet in book.worksheets[:MAX_SHEETS] if sheet.sheet_state == 'visible']
            finally:
                book.close()
        except UserError:
            raise
        except Exception as error:  # a damaged file fails in many ways
            raise UserError(problem) from error

    def _gig_sheets_from_text(self, text):
        text = text.replace('\0', '')[:MAX_FILE]
        lines = [line for line in text.splitlines() if line.strip()][:MAX_ROWS]
        # The separator most lines have. Pasted cells come with tabs.
        counts = {mark: sum(mark in line for line in lines) for mark in '\t;,'}
        mark = max(counts, key=counts.get)
        if lines and counts[mark] * 2 >= len(lines):
            try:
                return [[row[:MAX_COLUMNS] for row in csv.reader(StringIO(text, newline=''), delimiter=mark)
                         if row][:MAX_ROWS]]
            except csv.Error:
                pass
        # Plain lines: "6:30 PM Grand entrance" or "6:30 - Grand entrance".
        rows = []
        for line in lines:
            found = re.match(r'\s*[^\w]*(\d{1,2}(?:[:.]\d{2})?\s*(?:[ap]\.?m\.?)?(?!\w|:\d))\s*[-–—:|]*\s*(.+)', line, re.I)
            rows.append([found[1], found[2]] if found else ['', line.strip()])
        return [rows]

    # ---- from cells to moments ----

    def _gig_cell_time(self, cell):
        """A cell as (hour, error, text to show); hour None without a time."""
        if isinstance(cell, datetime):
            cell = cell.time()
        if isinstance(cell, timedelta):
            cell = cell.total_seconds() / 86400
        if isinstance(cell, time):
            cell = (cell.hour + cell.minute / 60 + cell.second / 3600) / 24
        if isinstance(cell, float) and 0 <= cell < 1:
            hour = round(cell * 1440) % 1440 / 60
            return hour, False, self._gig_clock(hour)
        text = _text(cell)
        if not text or not (re.search(r'\d', text) or text.lower() in ('noon', 'midnight')):
            return None, False, ''
        first, *rest = [part for part in RANGE.split(text.strip(' ~*')) if part] or ['']
        hour, error = self._gig_read_time(first)
        if error and rest and re.fullmatch(r'[\d:.]+', first):
            # "6:00 - 6:30 PM": the half is written once, at the end.
            half = re.search(r'([ap])\.?m?\.?$', rest[-1], re.I)
            if half:
                hour, error = self._gig_read_time(f'{first} {half[1]}m')
        return (None, error, text) if error else (hour, False, self._gig_clock(hour))

    def _gig_find_columns(self, rows):
        """(first row of data, time column, moment column, note columns)."""
        for index, row in enumerate(rows[:20]):
            names = [_words(cell) for cell in row]
            when = next((names.index(word) for word in TIME_WORDS if word in names), None)
            what = next((names.index(word) for word in MOMENT_WORDS if word in names), None)
            if when is not None and what is not None:
                notes = [i for i, name in enumerate(names) if name in NOTE_WORDS and i not in (when, what)]
                return index + 1, when, what, notes
        # No headings: the column with the most times, then the words after it.
        width = max(map(len, rows), default=0)
        cell = lambda row, i: row[i] if i < len(row) else None
        times = [sum(self._gig_cell_time(cell(row, i))[0] is not None for row in rows) for i in range(width)]
        if not any(times):
            return None
        when = times.index(max(times))
        wordy = [i for i in range(width) if i != when
                 and sum(bool(re.search(r'[^\W\d_]{2}', _text(cell(row, i)))) for row in rows) * 2 >= max(times)]
        wordy.sort(key=lambda i: (i < when, i))
        return (0, when, wordy[0], wordy[1:2]) if wordy else None

    def _gig_read_timeline(self, sheets):
        """What the sheets hold, as dicts with time, moment, note, error and
        add (whether it's ticked to begin with), from the sheet with the most times."""
        self.ensure_one()
        best = []
        for rows in sheets:
            found = self._gig_find_columns(rows)
            if not found:
                continue
            first, when, what, notes = found
            lines = []
            for row in rows[first:]:
                row = row + [None] * (MAX_COLUMNS - len(row))
                moment = _text(row[what])
                hour, error, shown = self._gig_cell_time(row[when])
                if not moment:
                    continue
                lines.append({
                    'time': shown, 'moment': moment[:80], 'error': error,
                    'note': ' · '.join(filter(None, (_text(row[i]) for i in notes)))[:120],
                    'add': bool(hour is not None or error), 'hour': hour})
            if sum(line['add'] for line in lines) > sum(line['add'] for line in best):
                best = lines
        if not best:
            raise UserError(_("We couldn't find a timeline in there. It needs a column with times and a column "
                              "with what happens."))
        have = {(round(line.hour * 60), line.moment.lower()) for line in self.gig_timeline_ids}
        for line in best:
            hour = line.pop('hour')
            if hour is not None and (round(hour * 60), line['moment'].lower()) in have:
                line.update(add=False, known=True)
        return best[:MAX_MOMENTS]
