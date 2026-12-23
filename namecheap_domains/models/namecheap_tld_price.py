# -*- coding: utf-8 -*-
import logging

from odoo import api, fields, models

from .namecheap_api import PRICING_TIMEOUT

_logger = logging.getLogger(__name__)


class NamecheapTldPrice(models.Model):
    """One TLD's cached cost from Namecheap's own price sheet
    (namecheap.users.getPricing), plus the sell price this business
    charges after the server's markup_percentage. Namecheap's own docs
    describe this sheet as large and slow-changing and recommend
    fetching it once and caching it rather than querying live per
    customer search - this table *is* that cache, refreshed by a daily
    cron (see data/ir_cron.xml), not read fresh from Namecheap on every
    domain search.

    USD only for now - Namecheap's pricing sheet is returned in one
    currency per account and multi-currency storefronts aren't in
    scope yet (see README).
    """
    _name = 'namecheap.tld.price'
    _description = 'Namecheap TLD Pricing (cached)'
    _rec_name = 'tld'
    _order = 'tld'

    server_id = fields.Many2one('namecheap.server', required=True, ondelete='cascade')
    tld = fields.Char(required=True, help='Without the leading dot, e.g. "com".')
    register_cost = fields.Float(string="Namecheap Cost (1yr register)")
    renew_cost = fields.Float(string="Namecheap Cost (1yr renew)")
    transfer_cost = fields.Float(
        string="Namecheap Cost (transfer)",
        help="Transferring a domain in, which adds a year to it.")
    sell_register_price = fields.Float(
        string="Sell Price (register)", compute='_compute_sell_prices', store=True)
    sell_renew_price = fields.Float(
        string="Sell Price (renew)", compute='_compute_sell_prices', store=True)
    sell_transfer_price = fields.Float(
        string="Sell Price (transfer)", compute='_compute_sell_prices', store=True)
    register_tiers = fields.Json(
        string="Namecheap Cost by Years",
        help="What registering for each number of years costs in total, as Namecheap lists it. "
             "A first-year offer counts once: each further year costs the regular price.")
    active = fields.Boolean(default=True)

    _tld_server_uniq = models.Constraint(
        'unique(server_id, tld)',
        "There's already a cached price for this TLD on this server.")

    @api.depends('register_cost', 'renew_cost', 'transfer_cost', 'server_id.markup_percentage')
    def _compute_sell_prices(self):
        for price in self:
            markup = 1 + (price.server_id.markup_percentage or 0.0) / 100.0
            price.sell_register_price = price.register_cost * markup
            price.sell_renew_price = price.renew_cost * markup
            price.sell_transfer_price = price.transfer_cost * markup

    def _register_cost_for(self, years):
        """Namecheap's total for registering for `years`, or None if it isn't
        sold for that long (or the prices haven't been fetched yet)."""
        if not self:
            return None
        self.ensure_one()
        if years == 1:
            return self.register_cost or None
        return (self.register_tiers or {}).get(str(years)) or None

    @api.model
    def _sync_from_namecheap(self, server):
        """Refresh every TLD's cached cost from
        namecheap.users.getPricing (ProductType "DOMAINS" ->
        ProductCategory "register"/"renew" -> one Product per TLD ->
        a Price child per registration-length tier. The 1-year price of
        each is kept, and for "register" every tier too (register_tiers):
        verified live 2026-12-23, a register tier's price is the total for
        all its years (.com: 12.08, 28.06, 44.04), while "renew" repeats
        the same price per year on every tier. **Verified live against the sandbox
        2026-09-14**: the overall nesting (ProductType > ProductCategory
        > Product > Price) was right, but two things weren't -
        ``ProductType`` must be ``'domain'`` (lowercase, singular; the
        response itself comes back ``Name="domains"``, plural, which
        doesn't matter here since only the request value is used), and
        the ``ProductCategory`` request parameter doesn't actually
        filter anything server-side - every category (register, renew,
        transfer, redemption, reactivate, landrush, preorder) comes
        back in a single response regardless of what's requested, so
        this makes one call and picks out "register"/"renew" from it
        instead of two calls each assumed to be pre-filtered.
        """
        client = server._get_client()
        result = client.call(
            'namecheap.users.getPricing', timeout=PRICING_TIMEOUT, ProductType='domain')
        costs = {}  # tld -> {'register': x, 'renew': y, 'transfer': z}
        tiers = {}  # tld -> {'1': total, '2': total...}

        def amount(node):
            return float(node.get('YourPrice') or node.get('Price') or node.get('RegularPrice') or 0.0)
        for product_type in result.iter('ProductType'):
            for product_category in product_type.iter('ProductCategory'):
                key = product_category.get('Name')
                if key not in ('register', 'renew', 'transfer'):
                    continue
                for product in product_category.iter('Product'):
                    tld = (product.get('Name') or '').lower()
                    if not tld:
                        continue
                    one_year = next(
                        (p for p in product.iter('Price') if p.get('Duration') == '1'),
                        None)
                    if one_year is None:
                        continue
                    costs.setdefault(tld, {})[key] = amount(one_year)
                    if key == 'register':
                        tiers[tld] = {
                            p.get('Duration'): amount(p) for p in product.iter('Price')
                            if (p.get('DurationType') or 'YEAR').upper() == 'YEAR' and amount(p)}

        existing = {p.tld: p for p in self.search([('server_id', '=', server.id)])}
        for tld, values in costs.items():
            vals = {
                'register_cost': values.get('register', 0.0),
                'renew_cost': values.get('renew', 0.0),
                'transfer_cost': values.get('transfer', 0.0),
                'register_tiers': tiers.get(tld) or False,
            }
            if tld in existing:
                existing[tld].write(vals)
            else:
                self.create({'server_id': server.id, 'tld': tld, **vals})
        _logger.info('Namecheap: synced pricing for %d TLDs', len(costs))

    @api.model
    def _cron_sync_pricing(self):
        for server in self.env['namecheap.server'].search([]):
            try:
                self._sync_from_namecheap(server)
            except Exception:
                _logger.exception('Namecheap: pricing sync failed for %s', server.name)
