# -*- coding: utf-8 -*-
import hashlib
from urllib.parse import urlencode
from datetime import time

from babel.dates import format_time, get_day_names
from lxml import etree

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import misc

# o-color-1 primary, 2 secondary, 3 light background, 4 page, 5 dark text:
# the slot order Odoo's own palettes use, so the editor's colour presets
# (o_cc1..o_cc5) come out right.
PALETTES = {
    'sage': ('#4E7262', '#B98B4E', '#EEF2EC', '#FFFFFF', '#1F2A24'),
    'lavender': ('#6B5B95', '#C27C92', '#F3F0F7', '#FFFFFF', '#26222F'),
    'clay': ('#A4512F', '#5E7A63', '#F6EEE8', '#FFFFFF', '#2B211C'),
    'ocean': ('#25657B', '#B9772A', '#EAF3F5', '#FFFFFF', '#18282E'),
    'ink': ('#2A2A2E', '#B0174F', '#F4F1EE', '#FFFFFF', '#121214'),
}

# (headings, body), all from the fonts the website editor already offers.
FONT_PAIRS = {
    'modern': ('Inter Tight', 'Inter'),
    'friendly': ('Raleway', 'Open Sans'),
    'classic': ('Noto Serif', 'Source Sans Pro'),
    'warm': ('Arvo', 'Roboto'),
}

# Odoo's own footer layouts; the starter footer replaces whichever is on.
ODOO_FOOTERS = [
    'website.footer_custom',
    'website.template_footer_descriptive',
    'website.template_footer_centered',
    'website.template_footer_links',
    'website.template_footer_minimalist',
    'website.template_footer_contact',
    'website.template_footer_call_to_action',
    'website.template_footer_headline',
    'website.template_footer_mega',
    'website.template_footer_mega_columns',
    'website.template_footer_mega_links',
    'website.template_footer_mega_cards',
]
STARTER_FOOTER = 'website_starter.footer_starter'

# Odoo views with placeholder text -> the starter's live version.
STARTER_PARTS = {
    'website.header_call_to_action': 'website_starter.header_cta',
    'website.header_text_element': 'website_starter.header_text',
    'website.option_header_brand_name': 'website_starter.header_brand_name',
    'website.footer_copyright_company_name': 'website_starter.copyright',
}

# Menu items Odoo creates itself when Website and its apps are installed.
# Rebuilding the menu may adopt or remove these; anything else someone added
# is left alone.
ODOO_DEFAULT_MENU_URLS = {'/', '/contactus', '/blog', '/slides', '/event', '/shop'}


def _hex_mix(color, other, weight):
    """``weight`` of ``color`` mixed with ``other`` (both #RRGGBB)."""
    a = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(other[i:i + 2], 16) for i in (1, 3, 5)]
    return '#%02X%02X%02X' % tuple(round(x * weight + y * (1 - weight)) for x, y in zip(a, b))


def _arch_hash(arch):
    return hashlib.sha256((arch or '').encode()).hexdigest()


class Website(models.Model):
    _inherit = 'website'

    starter_tagline = fields.Char(
        string='Tagline', translate=True,
        help='One short line under your name on the home page, e.g. '
             '"Massage and herbal care in Santa Rosa".')
    starter_palette = fields.Selection(
        [('sage', 'Sage (calm green)'), ('lavender', 'Lavender'), ('clay', 'Clay (warm)'),
         ('ocean', 'Ocean (teal)'), ('ink', 'Ink (bold, dark)'), ('custom', 'My own colours')],
        string='Colours', default='sage', required=True)
    starter_color_primary = fields.Char(
        string='Main Colour', default='#4E7262',
        help='Buttons, the top of the home page and links. Pick a darker shade: '
             'white text goes on it.')
    starter_color_secondary = fields.Char(string='Accent Colour', default='#B98B4E')
    starter_fonts = fields.Selection(
        [('modern', 'Modern (Inter Tight + Inter)'),
         ('friendly', 'Friendly (Raleway + Open Sans)'),
         ('classic', 'Classic (Noto Serif + Source Sans Pro)'),
         ('warm', 'Warm (Arvo + Roboto)')],
        string='Fonts', default='modern', required=True)
    starter_hours_calendar_id = fields.Many2one(
        'resource.calendar', string='Opening Hours',
        help='The working schedule shown as your opening hours on the website. '
             'Leave empty to show no hours.')

    # The company's own facts, editable here: the website reads them live.
    starter_company_name = fields.Char(related='company_id.name', readonly=False)
    starter_phone = fields.Char(related='company_id.phone', readonly=False, string='Phone')
    starter_email = fields.Char(related='company_id.email', readonly=False, string='Email')
    starter_street = fields.Char(related='company_id.street', readonly=False, string='Street')
    starter_street2 = fields.Char(related='company_id.street2', readonly=False, string='Street 2')
    starter_city = fields.Char(related='company_id.city', readonly=False, string='City')
    starter_state_id = fields.Many2one(related='company_id.state_id', readonly=False, string='State')
    starter_zip = fields.Char(related='company_id.zip', readonly=False, string='ZIP')
    starter_country_id = fields.Many2one(related='company_id.country_id', readonly=False,
                                         string='Country')

    # ------------------------------------------------------------------
    # Odoo's configurator: off
    # ------------------------------------------------------------------
    def _starter_skip_configurator(self):
        """Odoo's configurator fetches text, images and themes from odoo.com;
        the Website Setup screen replaces it."""
        self.write({'configurator_done': True})
        todo = self.env.ref('website.website_configurator_todo', raise_if_not_found=False)
        if todo:
            todo.sudo().state = 'done'

    @api.model_create_multi
    def create(self, vals_list):
        websites = super().create(vals_list)
        websites._starter_skip_configurator()
        return websites

    def create_and_redirect_configurator(self):
        self._force()
        return self.action_starter_setup()

    # ------------------------------------------------------------------
    # Setup screen
    # ------------------------------------------------------------------
    def action_starter_setup(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Website Setup'),
            'res_model': 'website',
            'res_id': self.id,
            'view_mode': 'form',
            'views': [(self.env.ref('website_starter.website_view_form_starter').id, 'form')],
            'target': 'current',
        }

    def _starter_notify(self, title, message, kind='success'):
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {'title': title, 'message': message, 'type': kind, 'sticky': kind != 'success'},
        }

    def action_starter_set_up_all(self):
        self.ensure_one()
        if self.name == 'My Website' and self.company_id.name:
            # Odoo's default name shows in every browser tab and search result.
            self.name = self.company_id.name
        self._starter_apply_look()
        skipped = self._starter_build_pages()
        self._starter_rebuild_menu()
        message = self.env._('Colours, fonts, pages and menu are set. Open the website to see it.')
        if skipped:
            message += ' ' + self._starter_skipped_message(skipped)
        return self._starter_notify(self.env._('Website set up'), message,
                                    'warning' if skipped else 'success')

    def action_starter_apply_look(self):
        self.ensure_one()
        self._starter_apply_look()
        return self._starter_notify(
            self.env._('Look applied'),
            self.env._('Colours and fonts are on the website. Reload it to see them.'))

    def action_starter_build_pages(self):
        self.ensure_one()
        skipped = self._starter_build_pages()
        if skipped:
            return self._starter_notify(self.env._('Pages built'),
                                        self._starter_skipped_message(skipped), 'warning')
        return self._starter_notify(self.env._('Pages built'),
                                    self.env._('The starter pages and footer are on the website.'))

    def action_starter_rebuild_menu(self):
        self.ensure_one()
        self._starter_rebuild_menu()
        return self._starter_notify(
            self.env._('Menu rebuilt'),
            self.env._('The menu follows your installed apps. Items you added yourself are unchanged.'))

    def _starter_skipped_message(self, skipped):
        return self.env._(
            'Kept as they are, because they were changed in the website editor: %s.',
            ', '.join(skipped))

    # ------------------------------------------------------------------
    # Look: colours and fonts, written where the website editor writes them
    # ------------------------------------------------------------------
    def _starter_palette_colors(self):
        self.ensure_one()
        if self.starter_palette == 'custom':
            primary = (self.starter_color_primary or '').upper()
            secondary = (self.starter_color_secondary or '').upper()
            for color in (primary, secondary):
                if not (len(color) == 7 and color.startswith('#')
                        and all(c in '0123456789ABCDEF' for c in color[1:])):
                    raise UserError(self.env._(
                        'Pick both colours with the colour picker (like #4E7262).'))
            colors = (primary, secondary, _hex_mix(primary, '#FFFFFF', 0.1), '#FFFFFF',
                      _hex_mix(primary, '#000000', 0.25))
        else:
            colors = PALETTES[self.starter_palette]
        return {'o-color-%d' % (i + 1): color for i, color in enumerate(colors)}

    def _starter_apply_look(self):
        self.ensure_one()
        assets = self.env['website.assets'].with_context(website_id=self.id)
        assets.make_scss_customization(
            '/website/static/src/scss/options/colors/user_color_palette.scss',
            self._starter_palette_colors())
        headings, body = FONT_PAIRS[self.starter_fonts]
        assets.make_scss_customization(
            '/website/static/src/scss/options/user_values.scss',
            {'font': "'%s'" % body, 'headings-font': "'%s'" % headings,
             'navbar-font': "'%s'" % body, 'buttons-font': "'%s'" % body})

    # ------------------------------------------------------------------
    # Live facts
    # ------------------------------------------------------------------
    def _starter_opening_hours(self):
        """[(days, hours)], e.g. [('Mon – Fri', '9:00 AM – 12:00 PM, 1:00 PM – 5:00 PM')],
        from the chosen working schedule; lunch breaks are left out."""
        self.ensure_one()
        calendar = self.sudo().starter_hours_calendar_id
        if not calendar:
            return []
        locale = misc.babel_locale_parse(self.env.lang or 'en_US')
        day_names = get_day_names('abbreviated', locale=locale)

        def fmt(hour):
            hours, minutes = divmod(round(hour * 60), 60)
            if hours >= 24:
                hours, minutes = 23, 59
            return format_time(time(hours, minutes), format='short', locale=locale)

        lines = calendar.attendance_ids.filtered(
            lambda a: a.day_period != 'lunch' and not a.display_type
            and (not calendar.two_weeks_calendar or a.week_type == '0'))
        by_day = {}
        for line in lines.sorted(lambda a: (int(a.dayofweek), a.hour_from)):
            by_day.setdefault(int(line.dayofweek), []).append((line.hour_from, line.hour_to))
        # Join periods that touch (8-12 and 12-17 read as 8-17).
        labels = {}
        for day, periods in by_day.items():
            merged = []
            for start, end in periods:
                if merged and start <= merged[-1][1]:
                    merged[-1][1] = max(merged[-1][1], end)
                else:
                    merged.append([start, end])
            labels[day] = ', '.join('%s – %s' % (fmt(s), fmt(e)) for s, e in merged)
        # Group consecutive days with the same hours.
        rows = []
        for day in sorted(labels):
            if rows and rows[-1][2] == labels[day] and rows[-1][1] == day - 1:
                rows[-1][1] = day
            else:
                rows.append([day, day, labels[day]])
        return [((day_names[first] if first == last
                  else '%s – %s' % (day_names[first], day_names[last])), label)
                for first, last, label in rows]

    def _starter_directions_url(self):
        self.ensure_one()
        partner = self.company_id.partner_id.sudo()
        parts = [partner.street, partner.city, partner.state_id.name, partner.zip,
                 partner.country_id.name]
        query = ', '.join(p for p in parts if p)
        if not partner.street:
            return False
        return 'https://www.openstreetmap.org/search?' + urlencode({'query': query})

    def _starter_social_links(self):
        self.ensure_one()
        icons = [('social_facebook', 'fa-facebook', 'Facebook'),
                 ('social_instagram', 'fa-instagram', 'Instagram'),
                 ('social_tiktok', 'fa-tiktok', 'TikTok'),
                 ('social_youtube', 'fa-youtube-play', 'YouTube'),
                 ('social_linkedin', 'fa-linkedin', 'LinkedIn'),
                 ('social_twitter', 'fa-twitter', 'X'),
                 ('social_discord', 'fa-discord', 'Discord'),
                 ('social_github', 'fa-github', 'GitHub')]
        return [(self[field], icon, label) for field, icon, label in icons if self[field]]

    # ------------------------------------------------------------------
    # Pages
    # ------------------------------------------------------------------
    def _starter_cta(self):
        """(label, url) of the button in the header and on the home page."""
        return self.env._('Contact Us'), '/contactus'

    def _starter_pages(self):
        """Pages the setup builds: url -> (name, template xml id). Suites
        replace or add entries."""
        return {
            '/': (self.env._('Home'), 'website_starter.page_home'),
            '/contactus': (self.env._('Contact Us'), 'website_starter.page_contact'),
        }

    def _starter_write_view(self, view, template_xmlid):
        """Write ``template_xmlid``'s content onto ``view`` (as this website's
        own copy) unless someone changed it in the editor since we last wrote
        it. True when written.

        The arch goes in with arch_updated set, so Odoo module updates never
        reset it, and its hash is kept so a later rebuild can tell our own
        arch from an edited one."""
        if view.arch_updated and _arch_hash(view.arch_db) != view.starter_arch_hash:
            return False
        source = etree.fromstring(self.env.ref(template_xmlid).arch)
        if view.inherit_id:
            root = etree.Element('data')
            root.extend(list(source))
        else:
            source.set('t-name', view.key)
            root = source
        arch = etree.tostring(root, encoding='unicode')
        view.with_context(website_id=self.id).write({'arch_db': arch, 'arch_updated': True})
        written = self.env['ir.ui.view'].with_context(active_test=False).search(
            [('key', '=', view.key), ('website_id', '=', self.id)], limit=1) or view
        written.with_context(no_cow=True).starter_arch_hash = _arch_hash(written.arch_db)
        return True

    def _starter_build_pages(self):
        """Build the starter pages, the header button and the footer; returns
        the names of pages kept because someone edited them."""
        self.ensure_one()
        Page = self.env['website.page'].with_context(website_id=self.id)
        skipped = []
        for url, (name, template) in self._starter_pages().items():
            pages = Page.search([('url', '=', url)] + self.website_domain())
            page = pages.filtered(lambda p: p.website_id == self)[:1] or pages[:1]
            if not page:
                view = self.env['ir.ui.view'].create({
                    'name': name, 'type': 'qweb', 'website_id': self.id,
                    'key': 'website_starter.page_%s' % (url.strip('/').replace('/', '_') or 'home'),
                    'arch': '<t/>',
                })
                page = Page.create({'url': url, 'view_id': view.id, 'website_id': self.id,
                                    'is_published': True, 'name': name})
            if not self._starter_write_view(page.view_id, template):
                skipped.append(name)
        # Odoo's header button, header phone/email, brand name and copyright
        # line ship with placeholder text; these replace it with live facts.
        View = self.env['ir.ui.view'].with_context(active_test=False)
        for key, template in STARTER_PARTS.items():
            views = View.search([('key', '=', key)] + self.website_domain())
            view = views.filtered(lambda v: v.website_id == self)[:1] or views[:1]
            if view:
                self._starter_write_view(view, template)
        # The search button crowds a small site's menu into a "+" overflow.
        self._starter_toggle_views(enable=[STARTER_FOOTER],
                                   disable=ODOO_FOOTERS + ['website.header_search_box'])
        if self._starter_has_logo():
            self._starter_toggle_views(enable=['website.option_header_brand_logo'],
                                       disable=['website.option_header_brand_name'])
        else:
            self._starter_toggle_views(enable=['website.option_header_brand_name'],
                                       disable=['website.option_header_brand_logo'])
        return skipped

    def _starter_has_logo(self):
        """False while the website still has Odoo's "Your Logo" placeholder."""
        self.ensure_one()
        return bool(self.logo) and self.logo != self._default_logo()

    def _starter_toggle_views(self, enable=(), disable=()):
        """Switch template options on or off for this website only, the way
        the website editor does."""
        View = self.env['ir.ui.view'].with_context(website_id=self.id, active_test=False)
        views = View.search([('key', 'in', list(enable) + list(disable))]
                            + self.website_domain()).filter_duplicate()
        views.filtered(lambda v: v.key in disable and v.active).write({'active': False})
        views.filtered(lambda v: v.key in enable and not v.active).write({'active': True})

    # ------------------------------------------------------------------
    # Menu
    # ------------------------------------------------------------------
    def _starter_installed(self, module):
        return bool(self.env['ir.module.module'].sudo().search_count(
            [('name', '=', module), ('state', '=', 'installed')]))

    def _starter_hidden_blogs(self):
        """Blogs that get their own menu entry (or none) from a suite."""
        return self.env['blog.blog'] if 'blog.blog' in self.env else None

    def _starter_menu_entries(self):
        """[{'key', 'name', 'url', 'sequence'}] for the top menu."""
        self.ensure_one()
        entries = [
            {'key': 'home', 'name': self.env._('Home'), 'url': '/', 'sequence': 10},
            {'key': 'contact', 'name': self.env._('Contact Us'), 'url': '/contactus',
             'sequence': 90},
        ]
        domain = self.website_domain()
        if self._starter_installed('website_sale'):
            entries.append({'key': 'shop', 'name': self.env._('Shop'), 'url': '/shop',
                            'sequence': 50})
        if self._starter_installed('website_event') and self.env['event.event'].sudo().search_count(
                [('website_published', '=', True)] + domain, limit=1):
            entries.append({'key': 'events', 'name': self.env._('Events'), 'url': '/event',
                            'sequence': 60})
        if self._starter_installed('website_blog'):
            Post = self.env['blog.post'].sudo()
            blogs = Post.search([('is_published', '=', True)] + domain).blog_id \
                - self._starter_hidden_blogs()
            if len(blogs) == 1:
                entries.append({'key': 'blog', 'name': blogs.name, 'url': '/blog/%s' % self.env[
                    'ir.http']._slug(blogs), 'sequence': 70})
            elif blogs:
                entries.append({'key': 'blog', 'name': self.env._('Blog'), 'url': '/blog',
                                'sequence': 70})
        if self._starter_installed('website_slides') and self.env['slide.channel'].sudo().search_count(
                [('is_published', '=', True), ('visibility', '=', 'public')] + domain, limit=1):
            entries.append({'key': 'courses', 'name': self.env._('Courses'), 'url': '/slides',
                            'sequence': 80})
        return entries

    def _starter_rebuild_menu(self):
        self.ensure_one()
        Menu = self.env['website.menu']
        top = self.menu_id
        if not top:
            raise UserError(self.env._('This website has no main menu.'))
        wanted = {entry['key']: entry for entry in self._starter_menu_entries()}
        done = set()
        for menu in Menu.search([('website_id', '=', self.id), ('parent_id', '=', top.id)]):
            entry = wanted.get(menu.starter_key)
            if not entry and not menu.starter_key and menu.url in ODOO_DEFAULT_MENU_URLS:
                entry = next((e for e in wanted.values()
                              if e['url'] == menu.url and e['key'] not in done), None)
                if not entry:
                    menu.unlink()
                    continue
            elif not entry:
                if menu.starter_key:
                    menu.unlink()
                continue
            if entry['key'] in done:
                menu.unlink()
                continue
            menu.write({'name': entry['name'], 'url': entry['url'],
                        'sequence': entry['sequence'], 'starter_key': entry['key']})
            done.add(entry['key'])
        for key, entry in wanted.items():
            if key not in done:
                Menu.create({'name': entry['name'], 'url': entry['url'],
                             'sequence': entry['sequence'], 'starter_key': key,
                             'parent_id': top.id, 'website_id': self.id})


class WebsiteMenu(models.Model):
    _inherit = 'website.menu'

    starter_key = fields.Char(
        copy=False, help='Set on menu items the Website Setup manages; a rebuild '
                         'never touches items without it, except Odoo\'s own defaults.')


class IrUiView(models.Model):
    _inherit = 'ir.ui.view'

    starter_arch_hash = fields.Char(
        copy=False, help='Hash of the arch the Website Setup last wrote, to tell it '
                         'apart from an arch changed in the website editor.')
