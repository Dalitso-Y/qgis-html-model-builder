# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Dalitso Yambani

def classFactory(iface):
    from .plugin import ModelBuilderPlugin
    return ModelBuilderPlugin(iface)
