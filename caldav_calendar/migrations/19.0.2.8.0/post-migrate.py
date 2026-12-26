# -*- coding: utf-8 -*-
import logging

from odoo.addons.caldav_calendar.models.caldav_service import canonical_href

_logger = logging.getLogger(__name__)

# The rules in a calendar file's time zone part: "the 1st (or last) Sunday of a
# month, every year". Odoo's own yearly series never look like this.
CLOCK_CHANGE = r'^FREQ=YEARLY;BYMONTH=\d+;BYDAY=-?\d[A-Z]{2}(;UNTIL=[0-9TZ]+)?$'


def migrate(cr, version):
    """Tidy up after a misread rule (see _caldav_parse_ics): remove the yearly
    copies it made of ordinary events. The events themselves carry a CalDAV
    UID or a link to one, and stay."""
    for table in ('calendar_event', 'caldav_pending_delete'):
        column = 'caldav_href' if table == 'calendar_event' else 'href'
        cr.execute(f"SELECT id, {column} FROM {table} WHERE {column} IS NOT NULL")
        for row_id, href in cr.fetchall():
            if canonical_href(href) != href:
                cr.execute(f"UPDATE {table} SET {column} = %s WHERE id = %s", (canonical_href(href), row_id))

    # A series with a synced event in it, or a call or a deal, is a real one.
    cr.execute("""
        CREATE TEMP TABLE bad_series ON COMMIT DROP AS
        SELECT id FROM calendar_recurrence WHERE rrule ~ %s
        EXCEPT
        SELECT recurrence_id FROM calendar_event
         WHERE recurrence_id IS NOT NULL
           AND (caldav_uid IS NOT NULL OR videocall_channel_id IS NOT NULL OR res_id > 0)
    """, (CLOCK_CHANGE,))
    cr.execute("""
        CREATE TEMP TABLE bad_events ON COMMIT DROP AS
        SELECT e.id FROM calendar_event e JOIN bad_series s ON s.id = e.recurrence_id
    """)
    cr.execute("CREATE UNIQUE INDEX ON bad_events (id)")
    cr.execute("ANALYZE bad_events")
    cr.execute("SELECT count(*) FROM bad_events")
    count = cr.fetchone()[0]
    if not count:
        cr.execute("DELETE FROM calendar_recurrence WHERE id IN (SELECT id FROM bad_series)")
        return
    _logger.info("CalDAV: removing %s yearly copies made by a misread time zone rule", count)

    # There can be millions, and checking every link to every one of them would
    # take the better part of an hour. So: empty the linked tables ourselves,
    # set the links aside, delete, and put them back, which checks them all.
    cr.execute("""
        SELECT c.conname, c.conrelid::regclass::text, a.attname, c.confdeltype,
               pg_get_constraintdef(c.oid)
          FROM pg_constraint c
          JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[1]
         WHERE c.contype = 'f' AND c.confrelid = 'calendar_event'::regclass
    """)
    links = cr.fetchall()
    for _name, table, column, on_delete, _definition in links:
        if on_delete == 'c':
            cr.execute(f"DELETE FROM {table} t USING bad_events b WHERE t.\"{column}\" = b.id")
        else:
            cr.execute(f"UPDATE {table} t SET \"{column}\" = NULL FROM bad_events b WHERE t.\"{column}\" = b.id")
    for name, table, *_rest in links:
        cr.execute(f'ALTER TABLE {table} DROP CONSTRAINT "{name}"')
    cr.execute("DELETE FROM calendar_event e USING bad_events b WHERE e.id = b.id")
    for name, table, _column, _on_delete, definition in links:
        cr.execute(f'ALTER TABLE {table} ADD CONSTRAINT "{name}" {definition}')
    cr.execute("DELETE FROM calendar_recurrence WHERE id IN (SELECT id FROM bad_series)")
