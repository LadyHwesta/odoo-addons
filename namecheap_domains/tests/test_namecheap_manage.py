# -*- coding: utf-8 -*-
from datetime import date
from unittest.mock import MagicMock, patch
from xml.etree import ElementTree

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged

# Shapes as in Namecheap's official Go SDK, namespace already stripped.
GET_INFO = """<CommandResponse>
    <DomainGetInfoResult Status="Ok" ID="77" DomainName="hers.com" IsOwner="true">
        <DomainDetails>
            <CreatedDate>03/14/2019</CreatedDate>
            <ExpiredDate>06/02/2028</ExpiredDate>
        </DomainDetails>
        <Whoisguard Enabled="True">
            <ID>4242</ID>
            <EmailDetails WhoisGuardEmail="x@withheldforprivacy.com" ForwardedTo="jane@example.com" />
        </Whoisguard>
        <DnsDetails ProviderType="CUSTOM" IsUsingOurDNS="false">
            <Nameserver>NS1.EXAMPLE.NET</Nameserver>
            <Nameserver>ns2.example.net</Nameserver>
        </DnsDetails>
    </DomainGetInfoResult>
</CommandResponse>"""

LOCKED = """<CommandResponse>
    <DomainGetRegistrarLockResult Domain="hers.com" RegistrarLockStatus="true" />
</CommandResponse>"""


def _contact(first, email='jane@example.com'):
    return f"""<FirstName>{first}</FirstName><LastName>Doe</LastName>
        <OrganizationName /><JobTitle /><Address1>1 Main St</Address1><Address2 />
        <City>Springfield</City><StateProvince>CA</StateProvince><PostalCode>95404</PostalCode>
        <Country>US</Country><Phone>+1.5555550100</Phone><EmailAddress>{email}</EmailAddress>"""


def _contacts(tech='Jane'):
    return f"""<CommandResponse>
    <DomainContactsResult Domain="hers.com" domainnameid="77" Readonly="false">
        <Registrant>{_contact('Jane')}</Registrant>
        <Tech>{_contact(tech, 'it@example.com' if tech != 'Jane' else 'jane@example.com')}</Tech>
        <Admin>{_contact('Jane')}</Admin>
        <AuxBilling>{_contact('Jane')}</AuxBilling>
    </DomainContactsResult>
</CommandResponse>"""


SET_CONTACTS_OK = """<CommandResponse><DomainSetContactResult Domain="hers.com" IsSuccess="true" /></CommandResponse>"""


def _list(*rows, total=None):
    body = ''.join(
        f'<Domain ID="{i}" Name="{name}" User="u" Created="01/02/2020" Expires="{expires}" '
        f'IsExpired="{expired}" IsLocked="{locked}" AutoRenew="false" WhoisGuard="{guard}" '
        f'IsPremium="false" IsOurDNS="true" />'
        for i, (name, expires, expired, locked, guard) in enumerate(rows, 1))
    return f"""<CommandResponse><DomainGetListResult>{body}</DomainGetListResult>
    <Paging><TotalItems>{total if total is not None else len(rows)}</TotalItems>
    <CurrentPage>1</CurrentPage><PageSize>100</PageSize></Paging></CommandResponse>"""


@tagged('post_install', '-at_install')
class TestNamecheapManage(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.server = cls.env['namecheap.server'].create({
            'name': 'Test Namecheap', 'api_user': 'tester', 'api_key': 'key123',
            'username': 'tester', 'client_ip': '1.2.3.4', 'sandbox': True,
        })
        cls.partner = cls.env['res.partner'].create({
            'name': 'Jane Doe', 'email': 'jane@example.com'})
        cls.domain = cls.env['namecheap.domain'].create({
            'name': 'hers.com', 'server_id': cls.server.id, 'partner_id': cls.partner.id,
            'state': 'active', 'expires_on': date(2027, 6, 2),
        })

    def _mock(self, *responses):
        client = MagicMock()
        client.call.side_effect = [ElementTree.fromstring(r) for r in responses]
        patcher = patch(
            'odoo.addons.namecheap_domains.models.namecheap_server.NamecheapServer._get_client',
            return_value=client)
        patcher.start()
        self.addCleanup(patcher.stop)
        return client

    # -- Reading and refreshing ---------------------------------------------

    def test_domain_info_reads_privacy_and_dns(self):
        self._mock(GET_INFO)
        info = self.server.get_domain_info('hers.com')
        self.assertEqual(info['created'], date(2019, 3, 14))
        self.assertEqual(info['expires'], date(2028, 6, 2))
        self.assertEqual(info['privacy'], 'on')
        self.assertEqual(info['privacy_id'], 4242)
        self.assertEqual(info['privacy_email'], 'jane@example.com')
        self.assertFalse(info['uses_namecheap_dns'])
        self.assertEqual(info['nameservers'], ['ns1.example.net', 'ns2.example.net'])

    def test_refresh_stores_what_namecheap_says(self):
        self._mock(GET_INFO, LOCKED)
        self.domain.action_refresh_from_namecheap()
        self.assertTrue(self.domain.is_locked)
        self.assertEqual(self.domain.privacy, 'on')
        self.assertEqual(self.domain.privacy_id, 4242)
        self.assertEqual(self.domain.expires_on, date(2028, 6, 2))
        self.assertEqual(self.domain.nameservers, 'ns1.example.net,ns2.example.net')
        self.assertTrue(self.domain.synced_on)

    # -- Lock, DNS, privacy, restoring ----------------------------------------

    def test_unlock_and_lock(self):
        client = self._mock(
            '<CommandResponse><DomainSetRegistrarLockResult Domain="hers.com" IsSuccess="true" /></CommandResponse>',
            '<CommandResponse><DomainSetRegistrarLockResult Domain="hers.com" IsSuccess="true" /></CommandResponse>')
        self.domain.is_locked = True
        self.domain.action_unlock()
        self.assertEqual(client.call.call_args.kwargs['LockAction'], 'UNLOCK')
        self.assertFalse(self.domain.is_locked)
        self.domain.action_lock()
        self.assertEqual(client.call.call_args.kwargs['LockAction'], 'LOCK')
        self.assertTrue(self.domain.is_locked)

    def test_a_lock_change_namecheap_doesnt_confirm_is_an_error(self):
        self._mock('<CommandResponse><DomainSetRegistrarLockResult Domain="hers.com" IsSuccess="false" /></CommandResponse>')
        self.domain.is_locked = True
        with self.assertRaises(UserError):
            self.domain.action_unlock()
        self.assertTrue(self.domain.is_locked)

    def test_back_to_namecheap_dns(self):
        client = self._mock('<CommandResponse><DomainDNSSetDefaultResult Domain="hers.com" Updated="true" /></CommandResponse>')
        self.domain.nameservers = 'ns1.example.net'
        self.domain.action_use_namecheap_dns()
        self.assertEqual(client.call.call_args.args[0], 'namecheap.domains.dns.setDefault')
        self.assertEqual(client.call.call_args.kwargs, {'SLD': 'hers', 'TLD': 'com'})
        self.assertFalse(self.domain.nameservers)
        self.assertTrue(self.domain.uses_namecheap_dns)

    def test_privacy_off_and_on(self):
        client = self._mock(
            '<CommandResponse><WhoisguardDisableResult DomainName="hers.com" IsSuccess="true" /></CommandResponse>',
            '<CommandResponse><WhoisguardEnableResult DomainName="hers.com" IsSuccess="true" /></CommandResponse>')
        self.domain.write({'privacy': 'on', 'privacy_id': 4242})
        self.domain.action_privacy_off()
        self.assertEqual(client.call.call_args.kwargs, {'WhoisguardID': 4242})
        self.assertEqual(self.domain.privacy, 'off')
        self.domain.action_privacy_on()
        self.assertEqual(client.call.call_args.kwargs,
                         {'WhoisguardID': 4242, 'ForwardedToEmail': 'jane@example.com'})
        self.assertEqual(self.domain.privacy, 'on')

    def test_restoring_an_expired_domain(self):
        client = self._mock(
            '<CommandResponse><DomainReactivateResult Domain="hers.com" IsSuccess="true" ChargedAmount="79.00" OrderID="1" TransactionID="2" /></CommandResponse>',
            GET_INFO, LOCKED)
        self.domain.state = 'expired'
        self.domain.action_reactivate()
        self.assertEqual(client.call.call_args_list[0].args[0], 'namecheap.domains.reactivate')
        self.assertEqual(self.domain.state, 'active')
        self.assertEqual(self.domain.expires_on, date(2028, 6, 2))
        self.assertIn('79.00', self.domain.message_ids[0].body)

    # -- Contacts ---------------------------------------------------------------

    def test_contacts_are_read_as_owner_and_tech(self):
        self._mock(_contacts(tech='Sam'))
        contacts = self.domain._get_contacts()
        self.assertEqual(contacts['owner']['FirstName'], 'Jane')
        self.assertEqual(contacts['tech']['FirstName'], 'Sam')
        self.assertFalse(contacts['tech_same'])
        self.assertFalse(contacts['read_only'])

    def test_saving_contacts_sends_the_owner_three_times_and_the_tech_once(self):
        client = self._mock(_contacts(), _contacts(), SET_CONTACTS_OK)
        wizard = self.env['namecheap.domain.contacts.wizard'].create({'domain_id': self.domain.id})
        wizard._load_from_namecheap()
        self.assertTrue(wizard.tech_same)
        self.assertEqual(wizard.owner_country_id, self.env.ref('base.us'))
        wizard.write({'owner_phone': '(555) 555-0199', 'tech_same': False,
                      'tech_first_name': 'Sam', 'tech_last_name': 'IT', 'tech_email': 'it@example.com',
                      'tech_street': '2 Side St', 'tech_city': 'Santa Rosa', 'tech_state': 'CA',
                      'tech_zip': '95401', 'tech_country_id': self.env.ref('base.us').id,
                      'tech_phone': '+1.5555550123'})
        self.assertFalse(wizard.owner_changes, "a phone change isn't a change of owner")
        wizard.action_save()
        args = client.call.call_args
        self.assertEqual(args.args[0], 'namecheap.domains.setContacts')
        params = args.kwargs
        for role in ('Registrant', 'Admin', 'AuxBilling'):
            self.assertEqual(params[f'{role}FirstName'], 'Jane')
            self.assertEqual(params[f'{role}Phone'], '+1.5555550199')
        self.assertEqual(params['TechFirstName'], 'Sam')
        self.assertEqual(params['TechPhone'], '+1.5555550123')
        self.assertNotIn('RegistrantOrganizationName', params, "empty optional fields are left out")

    def test_a_new_owner_is_flagged(self):
        self._mock(_contacts(), _contacts(), SET_CONTACTS_OK)
        wizard = self.env['namecheap.domain.contacts.wizard'].create({'domain_id': self.domain.id})
        wizard._load_from_namecheap()
        wizard.owner_email = 'new-owner@example.com'
        self.assertTrue(wizard.owner_changes)
        wizard.action_save()
        self.assertIn('60 days', self.domain.message_ids[0].body)

    def test_missing_contact_details_are_refused_before_sending(self):
        client = self._mock()
        with self.assertRaises(UserError):
            self.server.set_contacts('hers.com', {'Registrant': {'FirstName': 'Jane'}})
        client.call.assert_not_called()

    def test_fill_owner_from_a_contact(self):
        company = self.env['res.partner'].create({'name': 'Acme Bakery', 'is_company': True})
        person = self.env['res.partner'].create({
            'name': 'Ana Lopez', 'parent_id': company.id, 'street': '5 Oak Ave',
            'city': 'Petaluma', 'zip': '94952', 'country_id': self.env.ref('base.us').id,
            'phone': '555 555 0142', 'email': 'ana@acme.test'})
        wizard = self.env['namecheap.domain.contacts.wizard'].new({'fill_partner_id': person.id})
        wizard._onchange_fill_partner_id()
        self.assertEqual(wizard.owner_first_name, 'Ana')
        self.assertEqual(wizard.owner_last_name, 'Lopez')
        self.assertEqual(wizard.owner_organization, 'Acme Bakery')
        self.assertEqual(wizard.owner_city, 'Petaluma')

    def test_phone_formats(self):
        Partner = self.env['res.partner']
        self.assertEqual(Partner._namecheap_phone('+1.5555550100', 'US'), '+1.5555550100')
        self.assertEqual(Partner._namecheap_phone('(555) 555-0100', 'US'), '+1.5555550100')
        self.assertEqual(Partner._namecheap_phone('+1 555 555 0100', 'US'), '+1.5555550100')

    # -- Daily account sync -------------------------------------------------------

    def test_sync_updates_expiry_lock_and_privacy(self):
        self._mock(_list(('HERS.COM', '06/02/2029', 'false', 'true', 'ENABLED')))
        self.env['namecheap.domain']._cron_sync_with_namecheap()
        self.assertEqual(self.domain.expires_on, date(2029, 6, 2))
        self.assertTrue(self.domain.is_locked)
        self.assertEqual(self.domain.privacy, 'on')
        self.assertTrue(self.domain.uses_namecheap_dns)
        self.assertEqual(self.domain.state, 'active')

    def test_sync_marks_an_expired_domain_and_back(self):
        self._mock(_list(('hers.com', '06/02/2027', 'true', 'false', 'ENABLED')),
                   _list(('hers.com', '06/02/2028', 'false', 'false', 'ENABLED')))
        self.env['namecheap.domain']._cron_sync_with_namecheap()
        self.assertEqual(self.domain.state, 'expired')
        self.env['namecheap.domain']._cron_sync_with_namecheap()
        self.assertEqual(self.domain.state, 'active')

    def test_sync_flags_a_domain_gone_from_the_account_once(self):
        self._mock(_list(), _list())
        self.env['namecheap.domain']._cron_sync_with_namecheap()
        self.assertTrue(self.domain.missing_at_namecheap)
        count = len(self.domain.message_ids)
        self.env['namecheap.domain']._cron_sync_with_namecheap()
        self.assertEqual(len(self.domain.message_ids), count, "flagged once, not daily")

    def test_sync_reads_every_page(self):
        client = self._mock(_list(('a.com', '01/01/2030', 'false', 'false', 'NOTPRESENT'), total=150),
                            _list(('hers.com', '06/02/2029', 'false', 'false', 'ENABLED'), total=150))
        names = [d['name'] for d in self.server.list_domains()]
        self.assertEqual(names, ['a.com', 'hers.com'])
        self.assertEqual(client.call.call_args.kwargs['Page'], 2)

    def test_a_failed_listing_changes_nothing(self):
        client = MagicMock()
        client.call.side_effect = Exception("down")
        with patch('odoo.addons.namecheap_domains.models.namecheap_server.'
                   'NamecheapServer._get_client', return_value=client):
            self.env['namecheap.domain']._cron_sync_with_namecheap()
        self.assertFalse(self.domain.missing_at_namecheap)
