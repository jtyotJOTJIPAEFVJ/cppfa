# =============================================================================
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

"""
Applied damage of a fit against its enabled target (the Target tab), at the Target tab's
engagement: the distance and the share of its speed the target moves at, fully across
(the attacker stands still). It uses the damage graph's code
(graphs/data/fitDamageStats): the fit's damage per item, its webs, target painters and
scramblers on the target, and the application of each weapon, drone and fighter ability;
lock range and drone control range count. The module optimizer's applied damage goal
models the same engagement (cpp/FIT_ENGINE.md, "Damage").

getIncomingDamage: the other way round, the damage the fits in the fit's Projected tab deal to
it, per tank layer, with the same application code.
"""

from contextlib import contextmanager
from copy import copy

from logbook import Logger

pyfalog = Logger(__name__)


def engagement():
    """(distance in m, target speed factor 0..1) as set in the Target tab."""
    from service.settings import ModuleOptimizerSettings
    settings = ModuleOptimizerSettings.getInstance()
    distance = max(0.0, float(settings.get('distance') or 0))
    speedFactor = min(1.0, max(0.0, float(settings.get('targetSpeed') or 0) / 100.0))
    return distance, speedFactor


def setEngagement(distance=None, speedFactor=None):
    from service.settings import ModuleOptimizerSettings
    settings = ModuleOptimizerSettings.getInstance()
    if distance is not None:
        settings.set('distance', max(0.0, float(distance)))
    if speedFactor is not None:
        settings.set('targetSpeed', min(100.0, max(0.0, float(speedFactor) * 100)))


@contextmanager
def _graphRules():
    """The graph settings the application code reads, as the optimizer models them (lock
    range and drone control range limit damage, drones keep up with slower targets),
    restored afterwards so the graph window keeps the user's choices."""
    from service.const import GraphDpsDroneMode
    from service.settings import GraphSettings
    settings = GraphSettings.getInstance()
    wanted = {'ignoreLockRange': False, 'ignoreDCR': False, 'mobileDroneMode': GraphDpsDroneMode.auto}
    saved = {key: settings.get(key) for key in wanted}
    try:
        for key, value in wanted.items():
            settings.set(key, value)
        yield
    finally:
        for key, value in saved.items():
            settings.set(key, value)


class Part:
    """Damage per second of a group of items: raw (no resists, no application), after the
    target's resists, and applied (resists and application)."""

    def __init__(self):
        self.raw = 0.0
        self.resisted = 0.0
        self.applied = 0.0

    @property
    def resistShare(self):
        """Share of the raw damage left after the target's resists (0..1)."""
        return self.resisted / self.raw if self.raw else 0.0

    @property
    def applicationShare(self):
        """Share of the resisted damage that applies (0..1)."""
        return self.applied / self.resisted if self.resisted else 0.0


class AppliedDamage:
    """weapons (modules), drones (drones and fighters) and total, Parts; target: the target's
    name; distance (m), speedFactor; targetSpeed, targetSigRadius: the target as tackled."""

    def __init__(self):
        self.weapons = Part()
        self.drones = Part()
        self.total = Part()
        self.target = ''
        self.distance = 0.0
        self.speedFactor = 1.0
        self.targetSpeed = 0.0
        self.targetSigRadius = 0.0


def _resolveTarget(fit):
    """The fit's enabled target (Target tab): a calculated fit or a target profile, or None."""
    from service.target import KIND_FIT, getActiveFitTarget, getTargetFit
    if fit is None:
        return None
    fitTarget = getActiveFitTarget(fit)
    if fitTarget is None:
        return None
    item = fitTarget.target
    if fitTarget.kind == KIND_FIT:
        item = getTargetFit(item)
    return item


def _resolveEngagement(distance, speedFactor):
    if distance is None or speedFactor is None:
        d, s = engagement()
        distance = d if distance is None else distance
        speedFactor = s if speedFactor is None else speedFactor
    return distance, speedFactor


def _engage(attacker, victim, distance, speedFactor):
    """attacker (a fit) shoots victim (a fit or a target profile), which moves at speedFactor of
    its maximum velocity straight across, under the attacker's webs, painters and scramblers, at
    distance; the attacker stands still. Returns (src, tgt, {key: dps}, {key: application
    multiplier}, tackled victim speed, victim signature radius)."""
    from graphs.data.fitDamageStats.cache.projected import ProjectedDataCache
    from graphs.data.fitDamageStats.calc.application import getApplicationPerKey
    from graphs.data.fitDamageStats.calc.projected import (
        getScramRange, getScrammables, getSigRadiusMult, getTackledSpeed)
    from graphs.data.fitDamageStats.getter import YDpsMixin
    from graphs.wrapper import SourceWrapper, TargetWrapper
    from service.const import TargetResistMode
    with _graphRules():
        src = SourceWrapper(item=attacker, colorID=None)
        tgt = TargetWrapper(item=victim, lightnessID=None, lineStyleID=None)
        tgt.resistMode = TargetResistMode.auto
        cache = ProjectedDataCache()
        webMods, tpMods = cache.getProjModData(src)
        webDrones, tpDrones = cache.getProjDroneData(src)
        webFighters, tpFighters = cache.getProjFighterData(src)
        scramRange = getScramRange(src=src)
        scrammables = getScrammables(tgt=tgt)
        speed = (tgt.getMaxVelocity() or 0) * speedFactor
        tgtSpeed = getTackledSpeed(
            src=src, tgt=tgt, currentUntackledSpeed=speed, srcScramRange=scramRange,
            tgtScrammables=scrammables, webMods=webMods, webDrones=webDrones, webFighters=webFighters,
            distance=distance)
        tgtSig = tgt.getSigRadius() * getSigRadiusMult(
            src=src, tgt=tgt, tgtSpeed=tgtSpeed, srcScramRange=scramRange, tgtScrammables=scrammables,
            tpMods=tpMods, tpDrones=tpDrones, tpFighters=tpFighters, distance=distance)
        application = getApplicationPerKey(
            src=src, tgt=tgt, atkSpeed=0, atkAngle=0, distance=distance, tgtSpeed=tgtSpeed, tgtAngle=90,
            tgtSigRadius=tgtSig)
        dpsMap = YDpsMixin._getDamagePerKey(None, src=src, time=None)
    return src, tgt, dpsMap, application, tgtSpeed, tgtSig


def _resisted(dps, profile):
    # On a copy: some damage objects are pyfa's cached ones
    resistedDps = copy(dps)
    resistedDps.profile = profile
    return resistedDps.total


def getAppliedDamage(fit, distance=None, speedFactor=None):
    """AppliedDamage of fit against its enabled target, None without one (or on failure)."""
    from eos.saveddata.module import Module
    from eos.saveddata.targetProfile import TargetProfile

    item = _resolveTarget(fit)
    if item is None:
        return None
    distance, speedFactor = _resolveEngagement(distance, speedFactor)
    try:
        src, tgt, dpsMap, application, tgtSpeed, tgtSig = _engage(fit, item, distance, speedFactor)
        em, thermal, kinetic, explosive = tgt.getResists()
        profile = TargetProfile(emAmount=em, thermalAmount=thermal, kineticAmount=kinetic,
                                explosiveAmount=explosive, hp=tgt.getFullHp())
        out = AppliedDamage()
        for key, dps in dpsMap.items():
            part = out.weapons if isinstance(key, Module) else out.drones
            raw = dps.total
            resisted = _resisted(dps, profile)
            mult = application.get(key, 0)
            for p in (part, out.total):
                p.raw += raw
                p.resisted += resisted
                p.applied += resisted * mult
    except Exception:
        pyfalog.exception('Failed to compute applied damage')
        return None
    out.target = tgt.name
    out.distance = distance
    out.speedFactor = speedFactor
    out.targetSpeed = tgtSpeed
    out.targetSigRadius = tgtSig
    return out


LAYERS = ('shield', 'armor', 'hull')


def ownSpeedFactor():
    """Share of its maximum velocity (0..1) the fit moves at, straight across, while the Projected
    tab's fits shoot it (set in the Projected tab)."""
    from service.settings import ModuleOptimizerSettings
    value = ModuleOptimizerSettings.getInstance().get('ownSpeed')
    return min(1.0, max(0.0, float(100.0 if value is None else value) / 100.0))


def setOwnSpeedFactor(speedFactor):
    from service.settings import ModuleOptimizerSettings
    ModuleOptimizerSettings.getInstance().set('ownSpeed', min(100.0, max(0.0, float(speedFactor) * 100)))


def layerProfiles(fit):
    """{layer: TargetProfile} with the resists of each of fit's tank layers and its full HP (for
    breacher damage)."""
    from eos.saveddata.targetProfile import TargetProfile
    ship = fit.ship
    fullHp = sum(fit.hp.get(layer, 0) for layer in LAYERS)
    profiles = {}
    for layer in LAYERS:
        prefix = '' if layer == 'hull' else layer
        resists = []
        for damageType in ('Em', 'Thermal', 'Kinetic', 'Explosive'):
            attr = '{}{}DamageResonance'.format(prefix, damageType)
            attr = attr[0].lower() + attr[1:]
            resonance = ship.getModifiedItemAttr(attr)
            resists.append(1 - (1 if resonance is None else resonance))
        profiles[layer] = TargetProfile(*resists, hp=fullHp)
    return profiles


class Attacker:
    """One projected fit shooting the fit: its fit and graph wrapper (src), how many of it
    (amount), its distance (m, None when the projection has no range: point blank), per layer
    Parts (all of them together) and per damage source keys: [(key, dps, coefficients)] with
    coefficients {layer: HP the layer loses per point of the key's raw damage}, application,
    the layer's resists and the amount included."""

    def __init__(self, fit, src, amount, distance):
        self.fit = fit
        self.src = src
        self.amount = amount
        self.distance = distance
        self.name = src.name
        self.layers = {layer: Part() for layer in LAYERS}
        self.keys = []


class IncomingDamage:
    """Damage the active fits in the fit's Projected tab deal to it. Each shoots from its
    projection range and stands still; the fit moves straight across at speedFactor of its
    maximum velocity, its speed and signature radius as pyfa calculates them (the projected
    webs, target painters and scramblers included).

    layers: {'shield' | 'armor' | 'hull': Part}, the sum over attackers with the layer's
    resists (raw and resisted / applied in HP per second); attackers: [Attacker]; speed,
    sigRadius: the fit's."""

    def __init__(self):
        self.layers = {layer: Part() for layer in LAYERS}
        self.attackers = []
        self.speedFactor = 1.0
        self.speed = 0.0
        self.sigRadius = 0.0


def getIncomingDamage(fit, speedFactor=None):
    """IncomingDamage from fit's Projected tab, None if no active projected fit deals damage (or
    on failure). Projected modules, drones and fighters (not fits) don't count."""
    from graphs.data.fitDamageStats.calc.application import getApplicationPerKey
    from graphs.data.fitDamageStats.getter import YDpsMixin
    from graphs.wrapper import SourceWrapper, TargetWrapper
    from service.target import getTargetFit

    if fit is None or fit.ship is None:
        return None
    if speedFactor is None:
        speedFactor = ownSpeedFactor()
    out = IncomingDamage()
    out.speedFactor = speedFactor
    try:
        tgt = TargetWrapper(item=fit, lightnessID=None, lineStyleID=None)
        out.speed = (tgt.getMaxVelocity() or 0) * speedFactor
        out.sigRadius = tgt.getSigRadius()
        profiles = layerProfiles(fit)
        with _graphRules():
            for projected in fit.projectedFits:
                info = projected.getProjectionInfo(fit.ID)
                if info is None or not info.active or not info.amount:
                    continue
                attackerFit = projected if projected is fit else getTargetFit(projected)
                if attackerFit is None:
                    continue
                src = SourceWrapper(item=attackerFit, colorID=None)
                dpsMap = YDpsMixin._getDamagePerKey(None, src=src, time=None)
                if not dpsMap:
                    continue
                application = getApplicationPerKey(
                    src=src, tgt=tgt, atkSpeed=0, atkAngle=0, distance=info.projectionRange or 0,
                    tgtSpeed=out.speed, tgtAngle=90, tgtSigRadius=out.sigRadius)
                attacker = Attacker(attackerFit, src, info.amount, info.projectionRange)
                for key, dps in dpsMap.items():
                    raw = dps.total
                    if not raw:
                        continue
                    mult = application.get(key, 0)
                    coefficients = {}
                    for layer, profile in profiles.items():
                        resisted = _resisted(dps, profile)
                        coefficients[layer] = resisted / raw * mult * info.amount
                        for part in (attacker.layers[layer], out.layers[layer]):
                            part.raw += raw * info.amount
                            part.resisted += resisted * info.amount
                            part.applied += resisted * mult * info.amount
                    attacker.keys.append((key, dps, coefficients))
                if attacker.keys:
                    out.attackers.append(attacker)
    except Exception:
        pyfalog.exception('Failed to compute incoming damage')
        return None
    if not out.attackers:
        return None
    return out
