# -*- coding: utf-8 -*-
"""Reading payroll files. Every service has its own layout, so columns are
found by what they're called, and money by what it looks like."""
import csv
import io
import re
from collections import OrderedDict
from decimal import Decimal, InvalidOperation
from zipfile import BadZipFile

import openpyxl

NUMBER = re.compile(r'^\(?-?\$?\s*-?[\d,]*\.?\d+\)?-?$')
# Columns of numbers that aren't money.
NOT_MONEY = re.compile(
    r'\b(hours?|hrs|rate|date|id|ein|ssn|zip|check|number|no|#|days?|percent|year|period|code|phone)\b|%|#', re.I)
TOTAL = re.compile(r'^\s*(grand |report |company |sub ?-?)?totals?\b', re.I)
JOURNAL_COLUMNS = {
    'account': re.compile(r'\b(account|gl code|category|ledger)\b', re.I),
    'debit': re.compile(r'\bdebits?\b', re.I),
    'credit': re.compile(r'\bcredits?\b', re.I),
}


class PayrollFileError(Exception):
    pass


def to_amount(value):
    """Money as a Decimal, or None if it isn't a number."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float, Decimal)):
        return Decimal(str(value))
    text = str(value).strip().replace('\u2212', '-')
    if not NUMBER.match(text):
        return None
    negative = '-' in text or text.startswith('(')
    try:
        amount = Decimal(re.sub(r'[^\d.]', '', text))
    except InvalidOperation:
        return None
    return -amount if negative else amount


def is_empty(value):
    return value is None or str(value).strip() in ('', '-', '—')


def read_rows(content):
    if content[:2] == b'PK':
        try:
            book = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            return [list(row) for row in book.worksheets[0].iter_rows(values_only=True)]
        except (BadZipFile, KeyError, ValueError, IndexError) as error:
            raise PayrollFileError('unreadable') from error
    if content[:4] in (b'\xd0\xcf\x11\xe0', b'%PDF'):
        raise PayrollFileError('format')
    try:
        text = content.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = content.decode('cp1252', errors='replace')
    sample = '\n'.join(text.splitlines()[:20])
    delimiter = max(',;\t', key=sample.count)
    return list(csv.reader(io.StringIO(text), delimiter=delimiter))


def _names(row):
    """The header's names, told apart when a name comes twice."""
    names, seen = [], {}
    for cell in row:
        name = ' '.join(str(cell).split()) if not is_empty(cell) else ''
        if name:
            seen[name] = seen.get(name, 0) + 1
            if seen[name] > 1:
                name = f'{name} ({seen[name]})'
        names.append(name)
    return names


def read_journal(rows):
    """{account name in the file: [debit, credit]}"""
    for index, row in enumerate(rows[:40]):
        names = _names(row)
        columns = {}
        for key, pattern in JOURNAL_COLUMNS.items():
            columns[key] = next((i for i, name in enumerate(names) if pattern.search(name)), None)
        if columns['debit'] is not None and columns['credit'] is not None:
            break
    else:
        raise PayrollFileError('journal')
    if columns['account'] is None:
        raise PayrollFileError('journal')
    result = OrderedDict()
    for row in rows[index + 1:]:
        row = list(row) + [None] * (len(names) - len(row))
        label = row[columns['account']]
        if is_empty(label) or TOTAL.match(str(label)) or any(TOTAL.match(str(c)) for c in row[:1] if c):
            continue
        debit, credit = (to_amount(row[columns[key]]) or Decimal(0) for key in ('debit', 'credit'))
        # A negative debit is a credit, and the other way round.
        if debit < 0:
            debit, credit = Decimal(0), credit - debit
        if credit < 0:
            debit, credit = debit - credit, Decimal(0)
        if debit or credit:
            totals = result.setdefault(' '.join(str(label).split()), [Decimal(0), Decimal(0)])
            totals[0] += debit
            totals[1] += credit
    return result


def read_people(rows):
    """{column name: total}, for the columns that hold money"""
    for index, row in enumerate(rows[:40]):
        filled = [cell for cell in row if not is_empty(cell)]
        if (len(filled) >= 3 and all(to_amount(cell) is None for cell in filled)
                and any(to_amount(cell) is not None for later in rows[index + 1:index + 4] for cell in later)):
            break
    else:
        raise PayrollFileError('people')
    names = _names(row)
    body = []
    for row in rows[index + 1:]:
        first = next((cell for cell in row if not is_empty(cell)), None)
        if first is not None and to_amount(first) is None and not TOTAL.match(str(first)):
            body.append(row)
    columns = OrderedDict()
    for i, name in enumerate(names):
        if not name or NOT_MONEY.search(name):
            continue
        cells = [row[i] for row in body if i < len(row) and not is_empty(row[i])]
        amounts = [to_amount(cell) for cell in cells]
        if amounts and None not in amounts and any(amounts):
            columns[name] = amounts
    # Some reports show deductions as negative numbers. Turn those round, but
    # not when the whole payroll is a reversal.
    normal = any(sum(amounts) > 0 for amounts in columns.values())
    return OrderedDict(
        (name, -sum(amounts) if normal and all(a <= 0 for a in amounts) else sum(amounts))
        for name, amounts in columns.items())
