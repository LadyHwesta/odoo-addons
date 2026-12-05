# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError

# (API field, wizard field suffix)
_FIELDS = [
    ('FirstName', 'first_name'), ('LastName', 'last_name'),
    ('OrganizationName', 'organization'), ('JobTitle', 'job_title'),
    ('Address1', 'street'), ('Address2', 'street2'), ('City', 'city'),
    ('StateProvince', 'state'), ('PostalCode', 'zip'), ('Phone', 'phone'),
    ('EmailAddress', 'email'),
]


class NamecheapDomainContactsWizard(models.TransientModel):
    """Edit a domain's contacts at Namecheap. The owner is used for the
    Registrant, Admin and Billing contacts; the technical contact (someone
    who looks after the customer's IT, say) can differ."""
    _name = 'namecheap.domain.contacts.wizard'
    _description = 'Domain Contacts'

    domain_id = fields.Many2one('namecheap.domain', required=True, ondelete='cascade')
    read_only = fields.Boolean(readonly=True)
    fill_partner_id = fields.Many2one(
        'res.partner', string="Fill Owner From",
        help="Copy an Odoo contact's name, address, phone and email into the owner "
             "details below.")

    owner_first_name = fields.Char("First Name")
    owner_last_name = fields.Char("Last Name")
    owner_organization = fields.Char("Organization")
    owner_job_title = fields.Char("Job Title")
    owner_street = fields.Char("Street")
    owner_street2 = fields.Char("Street 2")
    owner_city = fields.Char("City")
    owner_state = fields.Char("State / Province")
    owner_zip = fields.Char("Postal Code")
    owner_country_id = fields.Many2one('res.country', "Country")
    owner_phone = fields.Char("Phone", help="Any format; sent as +1.5555551234.")
    owner_email = fields.Char("Email")

    tech_same = fields.Boolean(
        "Technical contact is the owner", default=True,
        help="Untick to give the domain a separate technical contact, such as whoever "
             "looks after the owner's IT.")
    tech_first_name = fields.Char("First Name")
    tech_last_name = fields.Char("Last Name")
    tech_organization = fields.Char("Organization")
    tech_job_title = fields.Char("Job Title")
    tech_street = fields.Char("Street")
    tech_street2 = fields.Char("Street 2")
    tech_city = fields.Char("City")
    tech_state = fields.Char("State / Province")
    tech_zip = fields.Char("Postal Code")
    tech_country_id = fields.Many2one('res.country', "Country")
    tech_phone = fields.Char("Phone", help="Any format; sent as +1.5555551234.")
    tech_email = fields.Char("Email")

    loaded_owner_key = fields.Char(readonly=True)
    owner_changes = fields.Boolean(compute='_compute_owner_changes')

    def _owner_key(self):
        return '|'.join((self[f'owner_{f}'] or '').strip() for f in (
            'first_name', 'last_name', 'organization', 'email'))

    @api.depends('owner_first_name', 'owner_last_name', 'owner_organization', 'owner_email',
                 'loaded_owner_key')
    def _compute_owner_changes(self):
        for wizard in self:
            wizard.owner_changes = bool(wizard.loaded_owner_key) and \
                wizard._owner_key() != wizard.loaded_owner_key

    def _load_from_namecheap(self):
        self.ensure_one()
        contacts = self.domain_id._get_contacts()
        values = {'read_only': contacts['read_only'], 'tech_same': contacts['tech_same']}
        for prefix in ('owner', 'tech'):
            values.update(self._wizard_values(prefix, contacts[prefix]))
        self.write(values)
        self.loaded_owner_key = self._owner_key()

    def _wizard_values(self, prefix, contact):
        values = {f'{prefix}_{name}': contact.get(key) or False for key, name in _FIELDS}
        country = self.env['res.country'].search(
            [('code', '=', (contact.get('Country') or '').upper())], limit=1) \
            if contact.get('Country') else self.env['res.country']
        values[f'{prefix}_country_id'] = country.id
        return values

    def _contact(self, prefix):
        contact = {key: (self[f'{prefix}_{name}'] or '').strip() for key, name in _FIELDS}
        contact['Country'] = self[f'{prefix}_country_id'].code or ''
        return contact

    @api.onchange('fill_partner_id')
    def _onchange_fill_partner_id(self):
        partner = self.fill_partner_id
        if not partner:
            return
        name = (partner.name or '').strip().split(maxsplit=1)
        self.update({
            'owner_first_name': name[0] if name else False,
            'owner_last_name': name[1] if len(name) > 1 else (name[0] if name else False),
            'owner_organization': partner.commercial_company_name
            if partner.commercial_company_name and partner.commercial_company_name != partner.name
            else (partner.name if partner.is_company else False),
            'owner_street': partner.street, 'owner_street2': partner.street2,
            'owner_city': partner.city, 'owner_state': partner.state_id.name,
            'owner_zip': partner.zip, 'owner_country_id': partner.country_id,
            'owner_phone': partner.phone, 'owner_email': partner.email,
        })

    def action_save(self):
        self.ensure_one()
        if self.read_only:
            raise UserError(_("Namecheap doesn't allow changing this domain's contacts."))
        owner = self._contact('owner')
        tech = None if self.tech_same else self._contact('tech')
        self.domain_id._set_contacts(owner, tech)
        return {'type': 'ir.actions.act_window_close'}
