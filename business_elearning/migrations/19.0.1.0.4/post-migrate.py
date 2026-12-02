# -*- coding: utf-8 -*-
from odoo import SUPERUSER_ID, api
from odoo.tools import convert_file


def migrate(cr, version):
    """The course data is noupdate, so a normal upgrade won't add new lessons
    or move existing ones. Reload it for the new "Spam leads and tickets"
    lesson (mail_mark_spam, now part of every suite). This replaces any hand
    edits made to these lessons. Loads after website_slides_publication_digest
    (through accounting_elearning), so the reload doesn't email anyone.
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    convert_file(
        env, "business_elearning", "data/slide_channel_data.xml", {},
        mode="init", noupdate=True)
