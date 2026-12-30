# -*- coding: utf-8 -*-
from urllib.parse import urlsplit

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.http import request

# Meta sends people back to an address that's listed in their app.
META = ('facebook', 'instagram')
KEYS = ('facebook_app_id', 'facebook_app_secret', 'instagram_app_id', 'instagram_app_secret', 'instagram_config_id')


class WizardSocialAccount(models.TransientModel):
    """What someone needs to know to connect an account without help."""
    _inherit = 'wizard.social.account'

    connect_company_id = fields.Many2one(
        'res.company', string="For", default=lambda self: self.env.company,
        help="The Share button suggests this account for this company's blog posts and events.")
    connect_redirect_url = fields.Char(string="Redirect Address", compute='_compute_connect_help')
    connect_problem = fields.Text(compute='_compute_connect_help')
    connect_go_to = fields.Char(compute='_compute_connect_help')

    @api.depends('media_id')
    def _compute_connect_help(self):
        base = self.env['social.account'].get_base_url().rstrip('/')
        for wizard in self:
            wizard.connect_redirect_url = base + wizard._get_url_redirect() if wizard.media_type in META else False
            wizard.connect_problem, wizard.connect_go_to = wizard._connect_problem(base)

    def _connect_problem(self, base):
        """What would make connecting fail, before anyone tries, and the
        address to go to if that solves it."""
        if self.media_type in META:
            if not base.startswith('https://'):
                return _("Meta only sends people back to a secure address (https://), and this Odoo's is %s. "
                         "Whoever runs your Odoo can change that.", base), False
            if request and request.httprequest.host != urlsplit(base).netloc:
                # The sign-in here doesn't count at the address they come back to.
                return _("You're signed in at %(here)s, but Meta will send you back to %(there)s. "
                         "Sign in there first, then connect.",
                         here=request.httprequest.host, there=urlsplit(base).netloc), base + '/odoo/social-media'
        if self.media_type == 'fediverse' and not self.env.user.has_group('activitypub.group_activitypub_manager'):
            return _("You need the Fediverse Manager permission for this. An administrator can give it to you "
                     "in Settings, Users."), False
        return False, False

    def _connect_as_company(self):
        """The account is saved after a trip to the other site, in a request
        that only knows the person's usual company. Remember the right one."""
        self.ensure_one()
        company = self.account_id.sudo().company_id or self.connect_company_id or self.env.company
        if request:
            request.session['social_connect_company'] = company.id
        return self.with_company(company)

    def _tidy_keys(self):
        """Copying often brings a space along, and Meta's answer to that
        doesn't say so."""
        for name in KEYS:
            value = name in self._fields and self[name]
            if value and value != value.strip():
                self[name] = value.strip()
        app_id = self.media_type in META and self['%s_app_id' % self.media_type]
        if app_id and not app_id.isdecimal():
            raise UserError(_("The App ID is only digits. It's in your Meta app under App settings, Basic."))

    def action_associate_social_account(self):
        self._tidy_keys()
        return super(WizardSocialAccount, self._connect_as_company()).action_associate_social_account()

    def action_update_account(self):
        self._tidy_keys()
        return super(WizardSocialAccount, self._connect_as_company()).action_update_account()
