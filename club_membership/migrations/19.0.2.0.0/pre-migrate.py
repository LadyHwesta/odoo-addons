# -*- coding: utf-8 -*-


def migrate(cr, version):
    """Evacuation zones moved to the Amateur Radio Club Pack
    (club_amateur_radio), which now builds on this module. Hand their
    records over before this module loads, so the upgrade keeps the zones,
    each member's zone and the screens instead of deleting them as records
    this module no longer has."""
    cr.execute("""
        UPDATE ir_model_data
           SET module = 'club_amateur_radio'
         WHERE module = 'club_membership'
           AND (name LIKE '%%evacuation_zone%%')
    """)
