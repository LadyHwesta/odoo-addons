# -*- coding: utf-8 -*-
from markupsafe import Markup

from odoo import _, fields, models


class MailingList(models.Model):
    _inherit = 'mailing.list'

    signup_create_lead = fields.Boolean(
        string="Create a Lead",
        help="Everyone who signs up on this list's page or kiosk also becomes a CRM lead, "
             "to follow up. Someone who already has an open lead gets a note on it instead.")
    signup_lead_team_id = fields.Many2one('crm.team', string="Lead Sales Team")
    signup_lead_user_id = fields.Many2one(
        'res.users', string="Lead Salesperson", domain=[('share', '=', False)],
        help="Empty: the sales team's own assignment decides.")
    signup_lead_tag_ids = fields.Many2many(
        'crm.tag', 'mailing_list_signup_lead_tag_rel', 'list_id', 'tag_id', string="Lead Tags")

    def _signup_lead(self, name, email, kiosk):
        """A lead for one signup, or a note on the open lead the person already has."""
        self.ensure_one()
        where = _("the kiosk") if kiosk else _("the signup page")
        Lead = self.env['crm.lead']
        existing = Lead.search([
            ('email_normalized', '=', email), ('active', '=', True),
            ('stage_id.is_won', '=', False)], order='id desc', limit=1)
        if existing:
            existing.message_post(body=_(
                "Signed up for %(list)s again, on %(where)s.", list=self.name, where=where))
            return existing
        group_user = self.env.ref('base.group_user')
        uses_leads = self.env.ref('crm.group_use_lead') in group_user.all_implied_ids
        vals = {
            'name': _("%(list)s: %(who)s", list=self.name, who=name or email),
            'type': 'lead' if uses_leads else 'opportunity',
            'contact_name': name or False,
            'email_from': email,
            'description': Markup('<p>%s</p>') % _(
                "Signed up for %(list)s on %(where)s.", list=self.name, where=where),
            'tag_ids': [(6, 0, self.signup_lead_tag_ids.ids)],
        }
        if self.signup_lead_team_id:
            vals['team_id'] = self.signup_lead_team_id.id
        if self.signup_lead_user_id:
            vals['user_id'] = self.signup_lead_user_id.id
        else:
            # Not the public user, nor whoever holds the kiosk: the team decides.
            vals['user_id'] = False
        return Lead.create(vals)
