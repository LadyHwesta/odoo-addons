# -*- coding: utf-8 -*-
import logging
from datetime import datetime

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .namecheap_api import NamecheapAPIError, NamecheapClient

_logger = logging.getLogger(__name__)

# The four contact roles every domain has, and each one's fields, as
# domains.getContacts / domains.setContacts name them.
CONTACT_ROLES = ('Registrant', 'Tech', 'Admin', 'AuxBilling')
CONTACT_FIELDS = ('FirstName', 'LastName', 'OrganizationName', 'JobTitle', 'Address1',
                  'Address2', 'City', 'StateProvince', 'PostalCode', 'Country', 'Phone',
                  'EmailAddress')
CONTACT_REQUIRED = ('FirstName', 'LastName', 'Address1', 'City', 'StateProvince',
                    'PostalCode', 'Country', 'Phone', 'EmailAddress')


def _is_true(value):
    return (value or '').strip().lower() == 'true'


def _parse_date(text):
    """Namecheap's dates: MM/DD/YYYY, sometimes with a time after them."""
    text = (text or '').strip().split(' ')[0].split('T')[0]
    for fmt in ('%m/%d/%Y', '%m/%d/%y', '%Y-%m-%d'):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return False


class NamecheapServer(models.Model):
    """One Namecheap reseller account's connection settings, plus the
    business policy (markup %) applied on top of whatever it charges -
    kept on the same record as the credentials, matching how
    hestiacp.server holds this integration's per-connection settings,
    since in practice there's one Namecheap account for the business.
    """
    _name = 'namecheap.server'
    _description = 'Namecheap Reseller Account'

    name = fields.Char(required=True, default='Namecheap')
    api_user = fields.Char(
        string="API User", required=True, groups="base.group_system",
        help="The Namecheap account username API access was enabled "
             "on - almost always the same as Username below.")
    api_key = fields.Char(
        string="API Key", required=True, groups="base.group_system",
        help="Generated under Namecheap's Profile > Tools > API Access "
             "once enabled. Production API access itself requires the "
             "account to have 20+ domains, or a $50+ balance, or $50+ "
             "spent in the last 2 years - the sandbox has no such gate.")
    username = fields.Char(
        string="Username", required=True, groups="base.group_system",
        help="Almost always the same as API User - kept separate "
             "because Namecheap's own API does, to support reseller "
             "sub-accounts.")
    client_ip = fields.Char(
        string="Whitelisted IP", required=True, groups="base.group_system",
        help="This Odoo server's own outbound IP. Must be added to "
             "this account's API IP whitelist (Namecheap: Profile > "
             "Tools > API Access > Whitelisted IPs, up to 10 IPv4 "
             "addresses) before any call will succeed - otherwise "
             "every call fails with an error that looks like a bad "
             "key rather than a missing whitelist entry.")
    sandbox = fields.Boolean(
        default=True,
        help="Use api.sandbox.namecheap.com (fake domains, fake money, "
             "a separate account signup at sandbox.namecheap.com "
             "unconnected to the real one) instead of the production "
             "API. Leave this on until everything's been tested end "
             "to end - nothing here should touch a real balance or "
             "register a real domain before then.")
    markup_percentage = fields.Float(
        string="Markup %", default=20.0, required=True,
        help="Applied over Namecheap's own registration/renewal price "
             "for every TLD - a single global percentage, not set per "
             "TLD, so it scales naturally even though TLD costs vary "
             "a lot (e.g. a $9 .com and a $40 ccTLD both get the same "
             "% on top).")
    active = fields.Boolean(default=True)

    def _get_client(self):
        self.ensure_one()
        return NamecheapClient(
            api_user=self.api_user, api_key=self.api_key,
            username=self.username, client_ip=self.client_ip,
            sandbox=self.sandbox)

    def action_test_connection(self):
        self.ensure_one()
        client = self._get_client()
        result = client.call('namecheap.users.getBalances')
        balances = result.find('UserGetBalancesResult')
        available = balances.get('AvailableBalance') if balances is not None else '?'
        raise UserError(_(
            "Connected. Available balance: %(balance)s %(currency)s.",
            balance=available,
            currency=balances.get('Currency') if balances is not None else ''))

    def check_domain_availability(self, domain_names):
        """Check up to 50 domains at once (Namecheap's own limit per
        call - not enforced here, callers shouldn't exceed it) and
        return one dict per domain:

        ``{'domain': ..., 'available': bool, 'premium': bool,
        'sell_price': float or None, 'renew_price': float or None}``

        renew_price is what each year costs after the first period, with the
        same markup: often far more than a first-year offer.

        For a normal (non-premium) domain, sell_price comes from the
        cached namecheap.tld.price sheet (see that model - not fetched
        live here); a TLD with no cached price yet returns
        ``sell_price: None`` rather than guessing. A premium domain's
        price is Namecheap's own ad-hoc PremiumRegistrationPrice for
        that exact name (there's no per-TLD sheet rate for these), with
        the same markup applied on top.
        """
        self.ensure_one()
        result = self._get_client().call(
            'namecheap.domains.check', DomainList=','.join(domain_names))
        markup = 1 + (self.markup_percentage or 0.0) / 100.0
        prices_by_tld = {
            p.tld: p for p in self.env['namecheap.tld.price'].search(
                [('server_id', '=', self.id)])
        }

        results = []
        for node in result.iter('DomainCheckResult'):
            domain = node.get('Domain') or ''
            available = (node.get('Available') or '').lower() == 'true'
            premium = (node.get('IsPremiumName') or '').lower() == 'true'
            sell_price = renew_price = None
            if available and premium:
                premium_cost = float(node.get('PremiumRegistrationPrice') or 0.0)
                sell_price = premium_cost * markup
                renew_price = float(node.get('PremiumRenewalPrice') or 0.0) * markup or None
            elif available:
                tld = domain.split('.', 1)[1] if '.' in domain else ''
                cached = prices_by_tld.get(tld)
                if cached:
                    sell_price = cached.sell_register_price
                    renew_price = cached.sell_renew_price or None
            results.append({
                'domain': domain,
                'available': available,
                'premium': premium,
                'sell_price': sell_price,
                'renew_price': renew_price,
            })
        return results

    def set_custom_nameservers(self, domain_name, nameservers):
        """Point `domain_name` at `nameservers` (a list of hostnames)
        instead of Namecheap's own DNS, via domains.dns.setCustom.
        Needed for a domain to actually resolve wherever it's hosted -
        adding it to a hosting account's control panel (HestiaCP or
        otherwise) doesn't touch DNS at the registrar by itself.

        Note this method's own name: URL forwarding, email forwarding,
        and Namecheap's Dynamic DNS stop working for a domain once it's
        on custom nameservers, per Namecheap's own docs for this
        method - expected and fine once the destination's own DNS
        (e.g. HestiaCP's) is what's actually serving the domain, but
        worth knowing before calling this for any other reason.
        """
        self.ensure_one()
        if '.' not in domain_name:
            raise UserError(_("%(domain)s doesn't look like a valid domain.",
                               domain=domain_name))
        sld, tld = domain_name.split('.', 1)
        self._get_client().call(
            'namecheap.domains.dns.setCustom',
            SLD=sld, TLD=tld, NameServers=','.join(nameservers))

    # -- Transfers in -------------------------------------------------------
    # Commands and fields as in Namecheap's official Go SDK
    # (github.com/namecheap/go-namecheap-sdk, namecheap/domains_transfer_*.go,
    # read 2026-11-24): Namecheap's own docs pages refuse automated fetching.

    def transfer_domain(self, domain_name, years, epp_code):
        """Start a transfer in (domains.transfer.create). Namecheap charges the
        account's balance and adds `years` to the domain. Its contacts come
        across with it, so none are sent.

        :return: dict with transfer_id, status_id, order_id, charged (float)
        :raises NamecheapAPIError: e.g. an extension that can't be
            transferred through the API, or an insufficient balance.
        """
        self.ensure_one()
        result = self._get_client().call(
            'namecheap.domains.transfer.create', DomainName=domain_name, Years=years,
            EPPCode=epp_code, AddFreeWhoisguard='yes', WGenable='yes')
        node = result.find('DomainTransferCreateResult')
        if node is None or not node.get('TransferID'):
            raise UserError(_("Namecheap didn't return a transfer for %(domain)s.",
                              domain=domain_name))
        return {
            'transfer_id': int(node.get('TransferID')),
            'status_id': int(node.get('StatusID') or 0),
            'order_id': int(node.get('OrderID') or 0),
            'charged': float(node.get('ChargedAmount') or 0.0),
        }

    def get_transfer_status(self, transfer_id):
        """Where a transfer stands (domains.transfer.getStatus).

        :return: (state, status text), state one of 'completed', 'cancelled'
            or 'in_progress', classified as the SDK does: Namecheap's status
            texts vary, but end in "complete" or "cancel". A guess, as the
            SDK itself says: Namecheap doesn't document the texts, and a
            finished transfer may say neither (2026-12-05 one stayed "in
            progress" after Namecheap's own "transferred" email). Callers
            should also check `is_in_account()`, which doesn't guess.
        """
        self.ensure_one()
        result = self._get_client().call(
            'namecheap.domains.transfer.getStatus', TransferID=transfer_id)
        node = result.find('DomainTransferGetStatusResult')
        status = (node.get('Status') if node is not None else '') or ''
        lowered = status.strip().lower()
        if 'complete' in lowered or 'success' in lowered:
            state = 'completed'
        elif 'cancel' in lowered:
            state = 'cancelled'
        else:
            state = 'in_progress'
        return state, status.strip()

    def is_in_account(self, domain_name):
        """True once the domain is in this Namecheap account (domains.getInfo
        answers with IsOwner="true"): the sure sign that a transfer in has
        finished, whatever its status text says. Until then getInfo refuses
        the domain, and a refusal or a network error reads as False (keep
        waiting), never as an error."""
        self.ensure_one()
        try:
            result = self._get_client().call('namecheap.domains.getInfo', DomainName=domain_name)
        except NamecheapAPIError:
            return False
        node = result.find('DomainGetInfoResult')
        return node is not None and (node.get('IsOwner') or '').strip().lower() == 'true'

    def resubmit_transfer(self, transfer_id):
        """Try a stuck transfer again (domains.transfer.updateStatus, Resubmit),
        e.g. once the domain has been unlocked at the old registrar."""
        self.ensure_one()
        self._get_client().call(
            'namecheap.domains.transfer.updateStatus', TransferID=transfer_id,
            Resubmit='true')

    def get_domain_dates(self, domain_name):
        """(created, expires) as dates, from domains.getInfo."""
        info = self.get_domain_info(domain_name)
        return info['created'], info['expires']

    def get_domain_info(self, domain_name):
        """What Namecheap knows about one of our domains (domains.getInfo).

        :return: dict with created, expires (dates or False), privacy
            ('on', 'off' or 'none' when the domain has no privacy
            service), privacy_id (0 when none), privacy_email (where
            privacy-protected mail is forwarded), uses_namecheap_dns and
            nameservers (list).
        """
        self.ensure_one()
        result = self._get_client().call('namecheap.domains.getInfo', DomainName=domain_name)
        node = result.find('DomainGetInfoResult')
        details = node.find('DomainDetails') if node is not None else None
        guard = node.find('Whoisguard') if node is not None else None
        dns = node.find('DnsDetails') if node is not None else None
        enabled = ((guard.get('Enabled') if guard is not None else '') or '').strip().lower()
        try:
            privacy_id = int((guard.findtext('ID') if guard is not None else '') or 0)
        except ValueError:
            privacy_id = 0
        email = guard.find('EmailDetails') if guard is not None else None
        return {
            'created': _parse_date(details.findtext('CreatedDate') if details is not None else ''),
            'expires': _parse_date(details.findtext('ExpiredDate') if details is not None else ''),
            'privacy': ('on' if enabled == 'true' else 'off' if enabled == 'false' else 'none')
            if privacy_id else 'none',
            'privacy_id': privacy_id,
            'privacy_email': (email.get('ForwardedTo') if email is not None else '') or '',
            'uses_namecheap_dns': _is_true(dns.get('IsUsingOurDNS') if dns is not None else ''),
            'nameservers': [(ns.text or '').strip().lower()
                            for ns in (dns.findall('Nameserver') if dns is not None else [])
                            if (ns.text or '').strip()],
        }

    # -- Contacts -----------------------------------------------------------
    # Four roles, each with the same fields (domains.getContacts /
    # domains.setContacts, shapes as in the Go SDK's contact_info.go).

    def get_contacts(self, domain_name):
        """:return: ({role: {field: value}}, read_only) for the four roles in
            CONTACT_ROLES, fields as in CONTACT_FIELDS."""
        self.ensure_one()
        result = self._get_client().call('namecheap.domains.getContacts', DomainName=domain_name)
        node = result.find('DomainContactsResult')
        contacts = {}
        for role in CONTACT_ROLES:
            block = node.find(role) if node is not None else None
            contacts[role] = {
                key: ((block.findtext(key) if block is not None else '') or '').strip()
                for key in CONTACT_FIELDS}
        read_only = _is_true(node.get('Readonly') if node is not None else '')
        return contacts, read_only

    def set_contacts(self, domain_name, contacts):
        """Replace all four contacts. `contacts` maps each role in
        CONTACT_ROLES to a {field: value} dict; empty optional fields are
        left out, a missing required one is an error before anything is
        sent."""
        self.ensure_one()
        params = {'DomainName': domain_name}
        missing = []
        for role in CONTACT_ROLES:
            values = contacts.get(role) or {}
            for key in CONTACT_FIELDS:
                value = (values.get(key) or '').strip()
                if value:
                    params[role + key] = value
                elif key in CONTACT_REQUIRED:
                    missing.append(role + key)
        if missing:
            raise UserError(_("These contact details are missing: %(fields)s.",
                              fields=', '.join(missing)))
        result = self._get_client().call('namecheap.domains.setContacts', **params)
        node = result.find('DomainSetContactResult')
        if node is None or not _is_true(node.get('IsSuccess')):
            raise UserError(_("Namecheap didn't confirm the new contacts for %(domain)s.",
                              domain=domain_name))

    # -- Transfer lock, DNS, privacy, restoring -----------------------------

    def get_registrar_lock(self, domain_name):
        """True when the domain is locked against transfers out."""
        self.ensure_one()
        result = self._get_client().call(
            'namecheap.domains.getRegistrarLock', DomainName=domain_name)
        node = result.find('DomainGetRegistrarLockResult')
        return _is_true(node.get('RegistrarLockStatus') if node is not None else '')

    def set_registrar_lock(self, domain_name, locked):
        self.ensure_one()
        result = self._get_client().call(
            'namecheap.domains.setRegistrarLock', DomainName=domain_name,
            LockAction='LOCK' if locked else 'UNLOCK')
        node = result.find('DomainSetRegistrarLockResult')
        if node is None or not _is_true(node.get('IsSuccess')):
            raise UserError(_("Namecheap didn't confirm the lock change for %(domain)s.",
                              domain=domain_name))

    def set_default_dns(self, domain_name):
        """Back to Namecheap's own DNS (domains.dns.setDefault), undoing
        custom nameservers."""
        self.ensure_one()
        sld, tld = domain_name.split('.', 1)
        self._get_client().call('namecheap.domains.dns.setDefault', SLD=sld, TLD=tld)

    def enable_privacy(self, privacy_id, forward_to):
        """Hide the contacts from public WHOIS; mail sent to the privacy
        address goes to `forward_to`."""
        self.ensure_one()
        result = self._get_client().call(
            'namecheap.whoisguard.enable', WhoisguardID=privacy_id, ForwardedToEmail=forward_to)
        node = result.find('WhoisguardEnableResult')
        if node is None or not _is_true(node.get('IsSuccess')):
            raise UserError(_("Namecheap didn't confirm turning privacy on."))

    def disable_privacy(self, privacy_id):
        self.ensure_one()
        result = self._get_client().call('namecheap.whoisguard.disable', WhoisguardID=privacy_id)
        node = result.find('WhoisguardDisableResult')
        if node is None or not _is_true(node.get('IsSuccess')):
            raise UserError(_("Namecheap didn't confirm turning privacy off."))

    def reactivate_domain(self, domain_name, years=1):
        """Restore an expired domain in its grace period (domains.reactivate).
        Charged to the account balance.

        :return: the amount charged (float)
        """
        self.ensure_one()
        result = self._get_client().call(
            'namecheap.domains.reactivate', DomainName=domain_name, YearsToAdd=years)
        node = result.find('DomainReactivateResult')
        if node is None or not _is_true(node.get('IsSuccess')):
            raise UserError(_("Namecheap didn't restore %(domain)s.", domain=domain_name))
        try:
            return float(node.get('ChargedAmount') or 0.0)
        except ValueError:
            return 0.0

    def list_domains(self):
        """Every domain in the account (domains.getList, 100 a page).

        :return: list of dicts: name, created, expires, is_expired,
            is_locked, auto_renew, privacy ('on', 'off' or 'none'),
            uses_namecheap_dns
        """
        self.ensure_one()
        domains, page = [], 1
        while True:
            result = self._get_client().call(
                'namecheap.domains.getList', ListType='ALL', Page=page, PageSize=100)
            for node in result.findall('DomainGetListResult/Domain'):
                guard = (node.get('WhoisGuard') or '').strip().lower()
                domains.append({
                    'name': (node.get('Name') or '').strip().lower(),
                    'created': _parse_date(node.get('Created')),
                    'expires': _parse_date(node.get('Expires')),
                    'is_expired': _is_true(node.get('IsExpired')),
                    'is_locked': _is_true(node.get('IsLocked')),
                    'auto_renew': _is_true(node.get('AutoRenew')),
                    'privacy': 'on' if guard.startswith('enable') else
                               'off' if guard.startswith('disable') else 'none',
                    'uses_namecheap_dns': _is_true(node.get('IsOurDNS')),
                })
            try:
                total = int(result.findtext('Paging/TotalItems') or 0)
            except ValueError:
                total = 0
            if page * 100 >= total or page >= 100:
                return domains
            page += 1

    def _get_available_balance(self):
        """Namecheap's real account balance right now, in whatever
        currency the account is denominated in - used for the
        low-balance alert (see the pricing-sync cron), since
        registering a domain draws this down immediately with no
        separate authorize/capture step: if it runs out between a
        customer paying via Stripe and this module calling
        domains.create, the business has been paid and can't deliver.
        """
        self.ensure_one()
        result = self._get_client().call('namecheap.users.getBalances')
        balances = result.find('UserGetBalancesResult')
        if balances is None:
            raise UserError(_("Namecheap didn't return a balance."))
        return float(balances.get('AvailableBalance', 0.0))
