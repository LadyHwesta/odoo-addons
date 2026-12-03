# -*- coding: utf-8 -*-
from odoo import _, api, models


class MyDay(models.AbstractModel):
    _inherit = 'my.day'

    @api.model
    def _my_day_sections(self):
        sections = super()._my_day_sections()
        # Last in the left column, after calls and texts.
        plan = [i for i, (column, _key) in enumerate(sections) if column == 'plan']
        at = plan[-1] + 1 if plan else len(sections)
        return sections[:at] + [('plan', 'signup')] + sections[at:]

    def _my_day_section_signup(self, today):
        """Signup pages, one tap from the kiosk for the next event."""
        List = self._my_day_model('mailing.list')
        if List is None:
            return None
        domain = [('signup_page_slug', '!=', False), ('is_public', '=', True)]
        lists = List.search(domain, order='name', limit=self._my_day_limit('signup'))
        items = [self._my_day_item(
            mailing_list, name=mailing_list.name, meta=f'/join/{mailing_list.signup_page_slug}',
            buttons=[
                self._my_day_button(_("Kiosk"), 'fa-tablet', model='mailing.list',
                                    method='action_open_signup_kiosk', after='action', style='primary'),
                self._my_day_button(_("QR"), 'fa-qrcode', model='mailing.list',
                                    method='action_open_signup_qr', after='action'),
            ]) for mailing_list in lists]
        return {
            'title': _("Signup pages"), 'icon': 'fa-user-plus', 'count': List.search_count(domain),
            'items': items,
            'empty': _("No signup pages yet: give a public mailing list a Signup Page Address."),
            'note': '' if self.env.user.signup_kiosk_pin_set else _(
                "Set a kiosk PIN in My Preferences to use the kiosk."),
            'more': self._my_day_more(_("Mailing lists"), 'mailing.list', domain, _("Signup Pages")),
        }
