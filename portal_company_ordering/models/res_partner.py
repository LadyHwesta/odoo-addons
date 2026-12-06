# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    portal_can_order = fields.Boolean(
        string='Can Order and Change Services',
        help="This contact can buy, accept and pay quotes, and change the company's "
             "services in the portal. Contacts without it can still see everything.")
    portal_company_admin = fields.Boolean(
        string='Company Administrator',
        help="Manages which of the company's contacts can order, from My Team in the "
             "portal. Always allowed to order.")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('portal_company_admin'):
                vals['portal_can_order'] = True
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('portal_company_admin'):
            vals = dict(vals, portal_can_order=True)
        return super().write(vals)

    def _portal_ordering_team(self):
        """Contacts of this partner's company ticked to order (admins included)."""
        self.ensure_one()
        company = self.commercial_partner_id
        return self.sudo().search([
            ('id', 'child_of', company.id), ('id', '!=', company.id),
            '|', ('portal_can_order', '=', True), ('portal_company_admin', '=', True)])

    def _portal_can_order(self):
        """Whether this contact may order and change services for its company."""
        self.ensure_one()
        partner = self.sudo()
        if partner.commercial_partner_id == partner:
            return True  # an individual, or the company itself
        if partner.portal_can_order or partner.portal_company_admin:
            return True
        # Nobody chosen yet at this company: don't lock everyone out.
        return not partner._portal_ordering_team()

    def _portal_claim_first_order(self):
        """The first contact to order for a company with nobody chosen yet
        becomes its administrator."""
        for partner in self.sudo():
            if (partner.commercial_partner_id != partner
                    and not partner._portal_ordering_team()):
                partner.portal_company_admin = True

    def _portal_team_members(self):
        """The company's contacts that have a portal login, for My Team."""
        self.ensure_one()
        company = self.commercial_partner_id
        users = self.env['res.users'].sudo().search([
            ('partner_id', 'child_of', company.id), ('share', '=', True)])
        return users.partner_id.filtered(lambda p: p != company).sorted('name')
