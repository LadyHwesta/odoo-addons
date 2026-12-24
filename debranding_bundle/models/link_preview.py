# -*- coding: utf-8 -*-
"""The picture phones show when a video call or chat link is texted.

Phones want a PNG or JPEG about twice as wide as it is tall, and most ignore
SVG, so the company's logo is placed on a card. Without a usable logo (none
chosen, or an SVG) the card carries the company's name instead.
"""
import base64
import io

from PIL import Image, ImageDraw, ImageFont, UnidentifiedImageError
# Odoo only turns on the common formats, and websites save logos as WebP.
from PIL import WebPImagePlugin  # noqa: F401

from odoo import fields, models
from odoo.tools import file_path

CARD_SIZE = (1200, 630)
ICON_SIZE = (256, 256)
FONT = 'web/static/fonts/google/Montserrat/Montserrat-Bold.ttf'
DEFAULT_COLOR = '#22252b'


class ResCompany(models.Model):
    _inherit = 'res.company'

    link_preview_image = fields.Image(
        string="Link Preview Picture", max_width=1200, max_height=1200,
        help="Shown when a link to a video call or chat is sent in a text message. "
             "Use a PNG or JPEG; 1200 x 630 pixels fills the preview. "
             "Without one, the company logo is used, or the company's name if the logo is an SVG.")

    def _link_preview_version(self):
        self.ensure_one()
        changed = max(self.write_date, self.partner_id.write_date)
        return int(changed.timestamp())

    def _link_preview_picture(self):
        """The chosen picture or the logo as a PIL image, or None."""
        self.ensure_one()
        company = self.with_context(bin_size=False)
        logo = not company.uses_default_logo and company.logo
        for content in (company.link_preview_image, logo):
            if not content:
                continue
            try:
                return Image.open(io.BytesIO(base64.b64decode(content))).convert('RGBA')
            except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
                continue  # an SVG, or not a picture
        return None

    def _link_preview_card(self):
        return self._link_preview_draw(CARD_SIZE, self.name or '')

    def _link_preview_icon(self):
        return self._link_preview_draw(ICON_SIZE, (self.name or '').strip()[:1].upper(), margin=0)

    def _link_preview_draw(self, size, text, margin=0.1):
        picture = self._link_preview_picture()
        if picture:
            card = self._link_preview_place(picture, size, margin)
        else:
            card = self._link_preview_write(text, size)
        output = io.BytesIO()
        card.save(output, format='PNG', optimize=True)
        return output.getvalue()

    def _link_preview_place(self, picture, size, margin):
        """The picture centred on a card, uncropped. A picture with its own
        background colour has it carried on to the edges."""
        width, height = picture.size
        corners = {picture.getpixel(xy) for xy in
                   ((0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1))}
        corner = corners.pop() if len(corners) == 1 else (0, 0, 0, 0)
        plain = corner[3] == 255
        card = Image.new('RGB', size, corner[:3] if plain else (255, 255, 255))
        if plain or abs(width / height - size[0] / size[1]) < 0.05:
            margin = 0
        room = [side * (1 - 2 * margin) for side in size]
        scale = min(room[0] / width, room[1] / height)
        picture = picture.resize((max(1, round(width * scale)), max(1, round(height * scale))),
                                 Image.Resampling.LANCZOS)
        card.paste(picture, ((size[0] - picture.width) // 2, (size[1] - picture.height) // 2), picture)
        return card

    def _link_preview_write(self, text, size):
        """The text on the company's colour, as large as fits on up to three lines."""
        try:
            card = Image.new('RGB', size, self.primary_color or DEFAULT_COLOR)
        except ValueError:
            card = Image.new('RGB', size, DEFAULT_COLOR)
        red, green, blue = card.getpixel((0, 0))
        ink = 'white' if red * 0.299 + green * 0.587 + blue * 0.114 < 150 else '#111111'
        draw = ImageDraw.Draw(card)
        points = int(size[1] * 0.7) if len(text) == 1 else int(size[1] * 0.22)
        while True:
            font = ImageFont.truetype(file_path(FONT), points)
            lines = self._link_preview_wrap(text, font, size[0] * 0.84)
            wide = max((font.getlength(line) for line in lines), default=0)
            if (len(lines) <= 3 and wide <= size[0] * 0.84) or points <= 24:
                break
            points -= 6
        draw.multiline_text((size[0] / 2, size[1] / 2), '\n'.join(lines), font=font,
                            fill=ink, anchor='mm', align='center')
        return card

    @staticmethod
    def _link_preview_wrap(text, font, room):
        lines = []
        for word in text.split():
            if lines and font.getlength(f'{lines[-1]} {word}') <= room:
                lines[-1] += f' {word}'
            else:
                lines.append(word)
        return lines
