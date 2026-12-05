# -*- coding: utf-8 -*-
import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class NamecheapDomain(models.Model):
    """One domain this business owns through a namecheap.server account.

    Phase 1/2 don't yet automate actual registration
    (namecheap.domains.create isn't called anywhere yet - see the
    module README), so for now these are created by hand as domains
    are bought; a later phase should create them automatically as part
    of checkout instead of replacing this model.
    """
    _name = 'namecheap.domain'
    _description = 'Owned Domain'
    _inherit = ['mail.thread']
    _rec_name = 'name'
    _order = 'name'

    name = fields.Char(
        required=True, help="The full domain, e.g. \"example.com\".")
    tld = fields.Char(compute='_compute_tld', store=True)
    server_id = fields.Many2one('namecheap.server', required=True)
    partner_id = fields.Many2one('res.partner', string="Owner")
    registered_on = fields.Date()
    expires_on = fields.Date()
    state = fields.Selection([
        ('draft', 'Draft'),
        ('active', 'Active'),
        ('expired', 'Expired'),
    ], default='draft', required=True)
    nameservers = fields.Char(
        help="Comma-separated, e.g. \"ns1.cloudflare.com,ns2.cloudflare.com\". "
             "Set this and click Update Nameservers whenever this domain's DNS "
             "should be managed somewhere other than Namecheap's own default DNS - "
             "a hosting provider's own nameservers (see hestiacp_deployment's "
             "\"Let HestiaCP manage DNS\" toggle if that module's installed), "
             "Cloudflare's (assigned per-zone once the domain's added there), or "
             "anywhere else. Leave blank to keep Namecheap's own default DNS.")
    active = fields.Boolean(default=True)

    # What Namecheap says, refreshed by Refresh from Namecheap and the daily
    # account sync. Not edited here: the buttons change them at Namecheap.
    is_locked = fields.Boolean(
        string="Transfer Lock", readonly=True,
        help="Locked domains can't be transferred to another registrar. Unlock it "
             "before the owner moves it away.")
    privacy = fields.Selection(
        [('on', 'On'), ('off', 'Off'), ('none', 'Not Available')],
        string="Privacy Protection", default='none', readonly=True,
        help="On: the public WHOIS shows a privacy service instead of the owner's "
             "name, address, phone and email.")
    privacy_id = fields.Integer(string="Privacy Service ID", readonly=True, copy=False)
    privacy_email = fields.Char(
        string="Privacy Forwarding Email", readonly=True,
        help="Where mail sent to the domain's privacy address is forwarded.")
    uses_namecheap_dns = fields.Boolean(
        string="Uses Namecheap DNS", readonly=True,
        help="On: the domain uses Namecheap's own DNS. Off: it uses the nameservers "
             "listed below.")
    namecheap_auto_renew = fields.Boolean(
        string="Auto-Renew at Namecheap", readonly=True,
        help="Namecheap's own auto-renew setting for this domain.")
    missing_at_namecheap = fields.Boolean(
        readonly=True, copy=False,
        help="The daily sync didn't find this domain in the Namecheap account: it was "
             "transferred away, or deleted.")
    synced_on = fields.Datetime(string="Last Refreshed", readonly=True, copy=False)

    _name_uniq = models.Constraint('unique(name)', "This domain is already tracked.")

    @api.depends('name')
    def _compute_tld(self):
        for domain in self:
            domain.tld = domain.name.split('.', 1)[1] if domain.name and '.' in domain.name else False

    def _admin_partners(self):
        users = self.env.ref('base.group_system').sudo().all_user_ids
        return users.filtered(lambda u: u.active and not u.share).partner_id

    def _log(self, body, notify=False):
        """Chatter note naming who did it (staff or a customer from the portal)."""
        self.ensure_one()
        user = self.env.user
        if not user._is_superuser() and not user._is_public():
            body = _("%(change)s (by %(user)s)", change=body, user=user.name)
        self.sudo().message_post(
            body=body, partner_ids=self._admin_partners().ids if notify else [],
            subtype_xmlid='mail.mt_comment' if notify else 'mail.mt_note')

    def action_update_nameservers(self):
        self.ensure_one()
        if not self.nameservers:
            raise UserError(_("Enter one or more nameservers first."))
        nameservers = [ns.strip().lower() for ns in self.nameservers.replace('\n', ',').split(',')
                       if ns.strip()]
        self.server_id.set_custom_nameservers(self.name, nameservers)
        self.sudo().write({'nameservers': ','.join(nameservers), 'uses_namecheap_dns': False})
        self._log(_("Nameservers changed to %(nameservers)s.", nameservers=', '.join(nameservers)))

    def action_use_namecheap_dns(self):
        self.ensure_one()
        self.server_id.set_default_dns(self.name)
        self.sudo().write({'nameservers': False, 'uses_namecheap_dns': True})
        self._log(_("Switched back to Namecheap's own DNS."))

    def action_refresh_from_namecheap(self):
        for domain in self:
            domain._refresh_from_namecheap()

    def _refresh_from_namecheap(self):
        """Read this domain's dates, lock, privacy and DNS from Namecheap."""
        self.ensure_one()
        info = self.server_id.get_domain_info(self.name)
        locked = self.server_id.get_registrar_lock(self.name)
        values = {
            'is_locked': locked, 'privacy': info['privacy'],
            'privacy_id': info['privacy_id'], 'privacy_email': info['privacy_email'],
            'uses_namecheap_dns': info['uses_namecheap_dns'],
            'missing_at_namecheap': False, 'synced_on': fields.Datetime.now(),
        }
        if info['expires']:
            values['expires_on'] = info['expires']
        if info['created'] and not self.registered_on:
            values['registered_on'] = info['created']
        if not info['uses_namecheap_dns'] and info['nameservers']:
            values['nameservers'] = ','.join(info['nameservers'])
        elif info['uses_namecheap_dns']:
            values['nameservers'] = False
        self.sudo().write(values)

    def action_lock(self):
        self._set_lock(True)

    def action_unlock(self):
        self._set_lock(False)

    def _set_lock(self, locked):
        for domain in self:
            domain.server_id.set_registrar_lock(domain.name, locked)
            domain.sudo().is_locked = locked
            domain._log(_("Transfer lock turned on.") if locked else _("Transfer lock turned off."))

    def action_privacy_on(self):
        for domain in self:
            domain._set_privacy(True)

    def action_privacy_off(self):
        for domain in self:
            domain._set_privacy(False)

    def _set_privacy(self, enabled, forward_to=None):
        self.ensure_one()
        if not self.privacy_id:
            self._refresh_from_namecheap()
        if not self.privacy_id:
            raise UserError(_("%(domain)s has no privacy service at Namecheap.", domain=self.name))
        if enabled:
            forward_to = (forward_to or self.privacy_email or self.partner_id.email or '').strip()
            if not forward_to:
                raise UserError(_("Privacy protection needs an email address to forward mail to."))
            self.server_id.enable_privacy(self.privacy_id, forward_to)
            self.sudo().write({'privacy': 'on', 'privacy_email': forward_to})
            self._log(_("Privacy protection turned on (mail forwarded to %(email)s).",
                        email=forward_to))
        else:
            self.server_id.disable_privacy(self.privacy_id)
            self.sudo().privacy = 'off'
            self._log(_("Privacy protection turned off: the owner's details are now public."))

    def action_reactivate(self):
        """Staff: restore an expired domain in its grace period. Charged to the
        Namecheap balance; billing the customer is a separate decision."""
        for domain in self.filtered(lambda d: d.state == 'expired'):
            charged = domain.server_id.reactivate_domain(domain.name, 1)
            domain.sudo().state = 'active'
            try:
                domain._refresh_from_namecheap()
            except Exception:
                _logger.exception("Namecheap: refreshing %s after restoring it failed", domain.name)
            domain._log(_("Restored at Namecheap (charged %(charged).2f). It now expires on "
                          "%(date)s.", charged=charged, date=domain.expires_on), notify=True)

    def action_edit_contacts(self):
        self.ensure_one()
        wizard = self.env['namecheap.domain.contacts.wizard'].create({'domain_id': self.id})
        wizard._load_from_namecheap()
        return {
            'type': 'ir.actions.act_window', 'res_model': wizard._name, 'res_id': wizard.id,
            'view_mode': 'form', 'target': 'new', 'name': _("Contacts for %s", self.name),
        }

    # -- Contacts, shared by the staff wizard and the customer portal -------

    def _get_contacts(self):
        """:return: dict with owner and tech ({field: value}), tech_same and
            read_only. The owner is Namecheap's Registrant, also used for
            Admin and AuxBilling; tech is its Tech contact."""
        self.ensure_one()
        contacts, read_only = self.server_id.get_contacts(self.name)
        owner, tech = contacts['Registrant'], contacts['Tech']
        return {'owner': owner, 'tech': tech, 'tech_same': owner == tech, 'read_only': read_only}

    def _set_contacts(self, owner, tech=None):
        """Owner details go to the Registrant, Admin and Billing contacts;
        tech (or the owner again) to the Tech contact. Phones are put into
        Namecheap's +1.5555551234 form first.

        :return: True when the owner's name, organisation or email changed:
            an ICANN change of registrant.
        """
        self.ensure_one()
        Partner = self.env['res.partner']
        owner = dict(owner, Phone=Partner._namecheap_phone(owner.get('Phone'), owner.get('Country')))
        tech = dict(tech, Phone=Partner._namecheap_phone(tech.get('Phone'), tech.get('Country'))) \
            if tech else owner
        before = self._get_contacts()
        self.server_id.set_contacts(self.name, {
            'Registrant': owner, 'Admin': owner, 'AuxBilling': owner, 'Tech': tech})
        keys = ('FirstName', 'LastName', 'OrganizationName', 'EmailAddress')
        new_owner = any((owner.get(k) or '').strip() != (before['owner'].get(k) or '').strip()
                        for k in keys)
        self._log(_("Contacts updated at Namecheap.%(note)s", note=_(
            " The owner changed: this can lock the domain against transfers for 60 days.")
            if new_owner else ""), notify=new_owner)
        return new_owner

    # -- Daily account sync -------------------------------------------------

    @api.model
    def _cron_sync_with_namecheap(self):
        """Compare tracked domains with each Namecheap account's own list:
        expiry dates, lock, privacy, DNS, expired or not. A domain that's no
        longer in the account (moved away, deleted) is flagged once to the
        administrators."""
        for server in self.env['namecheap.server'].search([]):
            try:
                listed = {d['name']: d for d in server.list_domains()}
            except Exception:
                _logger.exception("Namecheap: listing the domains of %s failed", server.name)
                continue
            for domain in self.search([('server_id', '=', server.id),
                                       ('state', 'in', ('active', 'expired'))]):
                domain._apply_listing(listed.get(domain.name.strip().lower()))

    def _apply_listing(self, row):
        self.ensure_one()
        if not row:
            if not self.missing_at_namecheap:
                self.missing_at_namecheap = True
                self._log(_("%(domain)s is no longer in the Namecheap account: it was "
                            "transferred away or deleted.", domain=self.name), notify=True)
            return
        values = {
            'is_locked': row['is_locked'], 'namecheap_auto_renew': row['auto_renew'],
            'uses_namecheap_dns': row['uses_namecheap_dns'], 'missing_at_namecheap': False,
            'synced_on': fields.Datetime.now(),
        }
        if row['privacy'] != 'none' or self.privacy == 'none':
            values['privacy'] = row['privacy']
        if row['expires'] and row['expires'] != self.expires_on:
            values['expires_on'] = row['expires']
            self._log(_("Expiry date updated from Namecheap: %(old)s to %(new)s.",
                        old=self.expires_on or '-', new=row['expires']))
        if row['is_expired'] and self.state == 'active':
            values['state'] = 'expired'
        elif not row['is_expired'] and self.state == 'expired':
            values['state'] = 'active'
        if 'state' in values:
            self._log(_("Namecheap shows it as %(state)s.", state=dict(
                self._fields['state']._description_selection(self.env))[values['state']]))
        self.write(values)
