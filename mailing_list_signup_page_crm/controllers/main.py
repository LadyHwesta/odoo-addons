# -*- coding: utf-8 -*-
from odoo.addons.mailing_list_signup_page.controllers.main import MailingListSignupPage


class MailingListSignupPageCrm(MailingListSignupPage):

    def _after_signup(self, mailing_list, name, email, kiosk, new):
        super()._after_signup(mailing_list, name, email, kiosk, new)
        if mailing_list.signup_create_lead:
            mailing_list.sudo()._signup_lead(name, email, kiosk)
