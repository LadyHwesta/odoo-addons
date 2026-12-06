# -*- coding: utf-8 -*-
from . import models


def _post_init_hook(env):
    env['website'].search([])._starter_skip_configurator()
