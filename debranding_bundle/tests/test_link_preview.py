# -*- coding: utf-8 -*-
import base64
import io

from lxml import html
from PIL import Image

from odoo.tests.common import HttpCase, tagged


def _picture(size, color, fmt='PNG', mode='RGBA'):
    output = io.BytesIO()
    Image.new(mode, size, color).save(output, format=fmt)
    return base64.b64encode(output.getvalue())


@tagged('post_install', '-at_install')
class TestLinkPreview(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        if 'website' in cls.env:
            cls.company = cls.env['website'].get_current_website().company_id
        cls.company.write({'name': 'Bear Valley Bakery', 'link_preview_image': False,
                           'logo': cls.company._get_logo(), 'primary_color': '#204080'})
        cls.call = cls.env['discuss.channel'].create({
            'name': 'Private staff matter', 'channel_type': 'channel', 'group_public_id': False,
            'default_display_mode': 'video_full_screen'})

    def _page(self, channel):
        response = self.url_open(f'/chat/{channel.id}/{channel.uuid}')
        self.assertEqual(response.status_code, 200)
        return html.fromstring(response.content)

    def _og(self, page, name):
        return page.xpath(f"//meta[@property='og:{name}']/@content")[0]

    def _card(self):
        return Image.open(io.BytesIO(self.company._link_preview_card())).convert('RGB')

    def test_call_link_shows_the_company(self):
        page = self._page(self.call)
        self.assertEqual(page.xpath('//title/text()'), ['Video call with Bear Valley Bakery'])
        self.assertEqual(self._og(page, 'title'), 'Video call with Bear Valley Bakery')
        self.assertEqual(self._og(page, 'site_name'), 'Bear Valley Bakery')
        self.assertNotIn('favicon.ico', page.xpath("//link[@rel='shortcut icon']/@href")[0])
        for tag in page.xpath('//head/meta/@content'):
            self.assertNotIn('Private staff matter', tag)
            self.assertNotIn('Odoo', tag)

    def test_the_picture_can_be_fetched(self):
        page = self._page(self.call)
        address = self._og(page, 'image')
        self.assertTrue(address.startswith('http'))
        for path in (address[address.index('/debranding'):],
                     page.xpath("//link[@rel='shortcut icon']/@href")[0]):
            response = self.url_open(path)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers['Content-Type'], 'image/png')
            Image.open(io.BytesIO(response.content)).verify()

    def test_a_chat_is_not_called_a_video_call(self):
        self.call.default_display_mode = False
        self.assertEqual(self._og(self._page(self.call), 'title'), 'Chat with Bear Valley Bakery')

    def test_name_instead_of_the_stock_logo_or_an_svg(self):
        self.assertEqual(self._card().size, (1200, 630))
        self.assertEqual(self._card().getpixel((5, 5)), (0x20, 0x40, 0x80))
        self.company.logo = base64.b64encode(
            b'<svg xmlns="http://www.w3.org/2000/svg" width="9" height="9"><rect width="9" height="9"/></svg>')
        self.assertEqual(self._card().getpixel((5, 5)), (0x20, 0x40, 0x80))

    def test_logo_then_chosen_picture(self):
        self.company.logo = _picture((300, 300), (250, 0, 0, 255), 'WEBP')
        red = self._card()
        self.assertEqual(red.size, (1200, 630))
        self.assertGreater(red.getpixel((600, 315))[0], 200)
        self.company.link_preview_image = _picture((1200, 630), (0, 250, 0, 255))
        self.assertEqual(self._card().getpixel((600, 315)), (0, 250, 0))

    def test_a_transparent_logo_sits_on_white(self):
        self.company.logo = _picture((300, 300), (0, 0, 0, 0))
        self.assertEqual(self._card().getpixel((600, 315)), (255, 255, 255))

    def test_long_names_fit(self):
        self.company.name = 'The Transforming Lives Conference Foundation of Greater Northern California'
        self.assertEqual(self._card().size, (1200, 630))
