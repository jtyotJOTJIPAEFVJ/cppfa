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



from graphs.data.base import PointGetter


class _Time2TankGetter(PointGetter):
    """Values straight from the simulation's samples; nothing after the fit died. series: the
    SimResult series."""

    series = None

    def getRange(self, xRange, miscParams, src, tgt):
        result = self.graph.getSimResult(src, float(max(xRange)), bool(miscParams.get('smoothDamage')))
        if result is None:
            return [], []
        low = min(xRange)
        xs, ys = [], []
        for time, value in zip(result.times, result.series(self.series)):
            if time >= low:
                xs.append(time)
                ys.append(value)
        return xs, ys

    def getPoint(self, x, miscParams, src, tgt):
        # A run at least as long as x: the plotted one if there is one
        result = self.graph.getSimResult(src, float(x), bool(miscParams.get('smoothDamage')), atLeast=True)
        if result is None:
            return None
        return result.valueAt(self.series, x)


class Time2TotalHpGetter(_Time2TankGetter):
    series = 'total'


class Time2ShieldHpGetter(_Time2TankGetter):
    series = 'shield'


class Time2ArmorHpGetter(_Time2TankGetter):
    series = 'armor'


class Time2HullHpGetter(_Time2TankGetter):
    series = 'hull'


class Time2CapAmountGetter(_Time2TankGetter):
    series = 'cap'
