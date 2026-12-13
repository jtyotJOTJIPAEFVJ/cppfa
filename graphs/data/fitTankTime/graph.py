# =============================================================================
# Copyright (C) 2010 Diego Duclos
#
# This file is part of pyfa.
#
# pyfa is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# pyfa is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with pyfa.  If not, see <http://www.gnu.org/licenses/>.
# =============================================================================



# Tank over time: the fit under fire from the fits in its Projected tab (service.tankSim), its
# shield, armor, hull and capacitor over time. The fit's own speed is the Projected tab's.

import wx

from graphs.data.base import FitGraph, Input, InputCheckbox, XDef, YDef
from .getter import (
    Time2ArmorHpGetter, Time2CapAmountGetter, Time2HullHpGetter, Time2ShieldHpGetter, Time2TotalHpGetter)

_t = wx.GetTranslation


class FitTankTimeGraph(FitGraph):

    # UI stuff
    internalName = 'tankTimeGraph'
    name = _t('Tank over Time')
    xDefs = [XDef(handle='time', unit='s', label=_t('Time'), mainInput=('time', 's'))]
    yDefs = [
        YDef(handle='totalHp', unit='HP', label=_t('Total HP')),
        YDef(handle='shieldHp', unit='HP', label=_t('Shield')),
        YDef(handle='armorHp', unit='HP', label=_t('Armor')),
        YDef(handle='hullHp', unit='HP', label=_t('Hull')),
        YDef(handle='capAmount', unit='GJ', label=_t('Capacitor'))]
    inputs = [Input(
        handle='time', unit='s', label=_t('Time'), iconID=1392, defaultValue=120, defaultRange=(0, 300),
        mainTooltip=_t('Under fire from the fits in the Projected tab, from their projection range; '
                       'you move across at the Projected tab\'s own speed'),
        conditions=[(('time', 's'), None)])]
    checkboxes = [InputCheckbox(handle='smoothDamage', label=_t('Smooth damage (DPS instead of volleys)'),
                                defaultValue=False)]

    def __init__(self):
        super().__init__()
        # {(fit ID, duration, smooth): SimResult}
        self._simCache = {}

    def getSimResult(self, src, duration, smooth, atLeast=False):
        """The simulation of src's fit for duration seconds; with atLeast, any cached run that long
        or longer (or a new one)."""
        from service.tankSim import simulate
        key = (src.item.ID, duration, smooth)
        if atLeast and key not in self._simCache:
            longer = [k for k in self._simCache if k[0] == key[0] and k[2] == smooth and k[1] >= duration]
            if longer:
                return self._simCache[min(longer, key=lambda k: k[1])]
        if key not in self._simCache:
            self._simCache[key] = simulate(src.item, duration=duration, smooth=smooth)
        return self._simCache[key]

    def clearCache(self, reason, extraData=None):
        # The simulation depends on the projected fits too: start over on any change
        self._plotCache.clear()
        self._pointCache.clear()
        self._simCache.clear()

    # Calculation stuff
    _limiters = {'time': lambda src, tgt: (0, 3600)}
    _getters = {
        ('time', 'totalHp'): Time2TotalHpGetter,
        ('time', 'shieldHp'): Time2ShieldHpGetter,
        ('time', 'armorHp'): Time2ArmorHpGetter,
        ('time', 'hullHp'): Time2HullHpGetter,
        ('time', 'capAmount'): Time2CapAmountGetter}
