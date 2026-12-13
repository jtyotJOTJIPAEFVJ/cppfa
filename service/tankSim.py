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
Tank simulation: the fit under fire from the fits in its Projected tab, over time.

The incoming damage is service.appliedDamage.getIncomingDamage's (each projected fit shooting
from its projection range, the fit moving across at the Projected tab's own speed), either as
the attackers' real volleys (weapon cycles and reloads, from the damage graph's time cache) or
smoothed into a constant DPS. It hits the shield, then the armor, then the hull; what a volley
leaves after emptying a layer goes on to the next one, with that layer's resists.

The fit defends itself the way a pilot would:
- shield passive regeneration and capacitor recharge follow the game's curve;
- remote repairs from the Projected tab arrive as a constant HP/s;
- every other active module that needs capacitor (weapons, propulsion, hardeners, ...) and the
  projected neutralizers and nosferatus cycle all the time; the fit's modules only when the
  capacitor has enough for them;
- local repairers (shield boosters, armor and hull repairers, ancillary ones) start a cycle
  only when their layer is missing at least what the cycle repairs (counting what repairers
  already running will land and, for armor and hull repairers, which repair at the end of the
  cycle, the damage the layer takes meanwhile) and the capacitor has enough. Ancillary
  repairers use their charges and reload when empty;
- capacitor boosters inject when the capacitor has room for a whole charge, or when a repairer
  wanted to start and the capacitor was short; they reload when empty.

The resists are the fit's own (pyfa's), fixed over the run.
"""

import math
from bisect import bisect_right

from logbook import Logger

pyfalog = Logger(__name__)

LAYERS = ('shield', 'armor', 'hull')
# Seconds per simulation step
STEP = 0.1

_REPAIR_EFFECTS = {
    'shieldBoosting': 'shield', 'fueledShieldBoosting': 'shield',
    'armorRepair': 'armor', 'fueledArmorRepair': 'armor',
    'structureRepair': 'hull'}


class SimResult:
    """
    times, and per time shield, armor, hull, cap (HP / GJ left; lists of the same length);
    death: the time the hull ran out, None if the fit lived through the whole duration;
    duration: the simulated time (s); hp: {layer: full HP}; capCapacity;
    repaired: {layer: HP repaired (local repairers, passive shield regeneration, remote
    repairs) while it lived}; damage: {layer: HP lost}; attackers: their names; smooth.
    """

    def __init__(self):
        self.times = []
        self.shield = []
        self.armor = []
        self.hull = []
        self.cap = []
        self.death = None
        self.duration = 0.0
        self.hp = {}
        self.capCapacity = 0.0
        self.repaired = {layer: 0.0 for layer in LAYERS}
        self.damage = {layer: 0.0 for layer in LAYERS}
        self.attackers = []
        self.smooth = False

    def series(self, name):
        if name == 'total':
            return [s + a + h for s, a, h in zip(self.shield, self.armor, self.hull)]
        return getattr(self, name)

    def valueAt(self, name, time):
        """name ('shield', 'armor', 'hull', 'total', 'cap') at time, linear between samples;
        None after the end."""
        if not self.times or time > self.times[-1] + 1e-9:
            return None
        values = self.series(name)
        i = bisect_right(self.times, time)
        if i <= 0:
            return values[0]
        if i >= len(self.times):
            return values[-1]
        t0, t1 = self.times[i - 1], self.times[i]
        v0, v1 = values[i - 1], values[i]
        return v0 if t1 == t0 else v0 + (v1 - v0) * (time - t0) / (t1 - t0)

    def tanked(self, layer):
        """HP the layer took in before the fit died (or the run ended): its HP plus what was
        repaired on it."""
        return self.hp[layer] + self.repaired[layer]


def _regen(amount, capacity, tau, dt):
    """Shield or capacitor after dt seconds of the game's recharge curve (tau: recharge time, s)."""
    if capacity <= 0 or tau <= 0:
        return amount
    ratio = min(1.0, max(0.0, amount / capacity))
    return capacity * (1 + math.exp(-5 * dt / tau) * (math.sqrt(ratio) - 1)) ** 2


class _Cycler:
    """A module or effect that cycles: capacitor per cycle (negative: adds), cycle time, clip
    (cycles before a reload; math.inf for none), reload time."""

    def __init__(self, capNeed, cycle, clip=math.inf, reload=0.0):
        self.capNeed = capNeed
        self.cycle = cycle
        self.clip = clip if clip and clip > 0 else math.inf
        self.reload = reload
        self.left = self.clip
        self.readyAt = 0.0

    def started(self, start):
        """Bookkeeping after a cycle started at start: when the module can start again."""
        self.left -= 1
        if self.left <= 0:
            self.left = self.clip
            self.readyAt = start + self.cycle + self.reload
        else:
            self.readyAt = start + self.cycle


class _Repairer(_Cycler):

    def __init__(self, layer, amount, atStart, **kwargs):
        super().__init__(**kwargs)
        self.layer = layer
        self.amount = amount
        self.atStart = atStart


def _moduleCycle(mod):
    cycle = (mod.rawCycleTime or 0) / 1000
    delay = (mod.getModifiedItemAttr('moduleReactivationDelay') or 0) / 1000
    return cycle + delay


def _buildModules(fit, reloads):
    """(repairers, cap boosters, other cap users) of the fit's active modules."""
    repairers, boosters, users = [], [], []
    for mod in fit.activeModulesIter():
        if mod.item is None:
            continue
        cycle = _moduleCycle(mod)
        if cycle <= 0:
            continue
        capNeed = mod.getModifiedItemAttr('capacitorNeed') or 0
        effects = mod.item.effects
        layer = next((_REPAIR_EFFECTS[e] for e in _REPAIR_EFFECTS if e in effects), None)
        clip = mod.numShots or math.inf
        reload = (mod.reloadTime or 0) / 1000
        if layer is not None:
            if layer == 'shield':
                amount = mod.getModifiedItemAttr('shieldBonus') or 0
            elif layer == 'armor':
                amount = mod.getModifiedItemAttr('armorDamageAmount') or 0
                if 'fueledArmorRepair' in effects and mod.charge is not None and mod.charge.name == 'Nanite Repair Paste':
                    amount *= 3
            else:
                amount = mod.getModifiedItemAttr('structureDamageAmount') or 0
            fueled = 'fueledShieldBoosting' in effects or 'fueledArmorRepair' in effects
            if not (fueled and mod.charge is not None):
                clip = math.inf
            repairers.append(_Repairer(layer=layer, amount=amount, atStart=layer == 'shield', capNeed=max(0, capNeed),
                                       cycle=cycle, clip=clip, reload=reload))
        elif mod.item.group.name == 'Capacitor Booster':
            if mod.charge is not None and capNeed < 0:
                boosters.append(_Cycler(capNeed=capNeed, cycle=cycle, clip=clip, reload=reload))
        elif capNeed:
            users.append(_Cycler(capNeed=capNeed, cycle=cycle, clip=clip if reloads else math.inf,
                                 reload=reload if reloads else 0))
    return repairers, boosters, users


def _volleyEvents(incoming, duration):
    """[(time, {layer: HP}), ...] sorted: every volley of every attacker within duration."""
    from graphs.data.fitDamageStats.cache.time import TimeCache
    events = []
    for attacker in incoming.attackers:
        coefficients = {key: coefs for key, dps, coefs in attacker.keys}
        cache = TimeCache()
        cache.prepareDmgData(src=attacker.src, maxTime=duration)
        data = cache.getDmgData(src=attacker.src)
        previous = {}
        for time in sorted(data):
            if time > duration:
                break
            for key, dmg in data[time].items():
                coefs = coefficients.get(key)
                if coefs is None:
                    continue
                total = dmg.total
                delta = total - previous.get(key, 0)
                previous[key] = total
                if delta > 0:
                    events.append((time, {layer: delta * coefs[layer] for layer in LAYERS}))
    events.sort(key=lambda e: e[0])
    return events


def simulate(fit, duration=600.0, speedFactor=None, smooth=False, startCap=None):
    """SimResult of fit under its Projected tab's fire for duration seconds (until it dies), None
    without an attacker that deals damage (or on failure)."""
    from service.appliedDamage import getIncomingDamage
    incoming = getIncomingDamage(fit, speedFactor=speedFactor)
    if incoming is None:
        return None
    try:
        return _run(fit, incoming, duration, smooth, startCap)
    except Exception:
        pyfalog.exception('Tank simulation failed')
        return None


def _run(fit, incoming, duration, smooth, startCap):
    ship = fit.ship
    hpMax = dict(fit.hp)
    hp = dict(hpMax)
    capCapacity = ship.getModifiedItemAttr('capacitorCapacity') or 0
    capTau = (ship.getModifiedItemAttr('rechargeRate') or 0) / 1000
    shieldTau = (ship.getModifiedItemAttr('shieldRechargeRate') or 0) / 1000
    cap = capCapacity if startCap is None else min(capCapacity, startCap)
    remote = {'shield': fit._getAppliedShieldRr(), 'armor': fit._getAppliedArmorRr(), 'hull': fit._getAppliedHullRr()}
    repairers, boosters, users = _buildModules(fit, reloads=fit.factorReload)
    drains = [_Cycler(capNeed=capNeed, cycle=cycleTime / 1000, clip=clip or math.inf,
                      reload=(reloadTime or 0) / 1000)
              for cycleTime, capNeed, clip, reloadTime in fit.iterDrains() if cycleTime]
    rates = {layer: part.applied for layer, part in incoming.layers.items()}
    events = [] if smooth else _volleyEvents(incoming, duration)

    out = SimResult()
    out.duration = duration
    out.hp = hpMax
    out.capCapacity = capCapacity
    out.attackers = [a.name for a in incoming.attackers]
    out.smooth = smooth
    repaired = out.repaired
    damage = out.damage

    def record(time):
        out.times.append(time)
        out.shield.append(hp['shield'])
        out.armor.append(hp['armor'])
        out.hull.append(hp['hull'])
        out.cap.append(cap)

    def repair(layer, amount):
        done = min(amount, hpMax[layer] - hp[layer])
        if done > 0:
            hp[layer] += done
            repaired[layer] += done

    def hit(perLayer, share=1.0):
        """Damage: perLayer {layer: HP} it would do to each layer alone; share of it. Returns
        True if the hull ran out."""
        for layer in LAYERS:
            amount = perLayer[layer] * share
            if amount <= 0:
                return False
            if hp[layer] >= amount:
                hp[layer] -= amount
                damage[layer] += amount
                return False
            # The layer runs out: what's left of the damage goes on to the next layer
            share *= 1 - hp[layer] / amount
            damage[layer] += hp[layer]
            hp[layer] = 0.0
        return True

    def topLayer():
        return next((layer for layer in LAYERS if hp[layer] > 0), 'hull')

    pending = []  # (time, layer, amount): end-of-cycle repairs
    eventIndex = 0
    t = 0.0
    record(t)
    steps = int(math.ceil(duration / STEP))
    for step in range(steps):
        t1 = min(duration, (step + 1) * STEP)
        dt = t1 - t
        # Projected neutralizers / nosferatus: always cycling
        for drain in drains:
            while drain.readyAt <= t:
                cap = min(capCapacity, max(0.0, cap - drain.capNeed))
                drain.started(drain.readyAt)
        # The fit's other modules: cycling whenever the capacitor allows
        for user in users:
            while user.readyAt <= t:
                if user.capNeed > cap:
                    user.readyAt = t1
                    break
                cap = min(capCapacity, cap - user.capNeed)
                user.started(user.readyAt)
        # Repairers: when their layer needs a whole cycle's worth
        capShort = False
        top = topLayer()
        for rep in repairers:
            if rep.readyAt > t:
                continue
            layer = rep.layer
            missing = hpMax[layer] - hp[layer] - sum(a for _, l, a in pending if l == layer)
            if not rep.atStart and layer == top:
                missing += rates[layer] * rep.cycle
            if missing < rep.amount:
                continue
            if rep.capNeed > cap:
                capShort = True
                continue
            cap -= rep.capNeed
            # Running back to back: the cycle starts when the last one ended
            start = rep.readyAt if rep.readyAt > t - STEP else t
            rep.started(start)
            if rep.atStart:
                repair(layer, rep.amount)
            else:
                pending.append((start + rep.cycle, layer, rep.amount))
        # Capacitor boosters
        for booster in boosters:
            if booster.readyAt <= t and (capCapacity - cap >= -booster.capNeed or capShort):
                cap = min(capCapacity, cap - booster.capNeed)
                booster.started(booster.readyAt if booster.readyAt > t - STEP else t)
                capShort = False
        # Over the step: recharge, remote repairs, damage, repairs landing
        cap = _regen(cap, capCapacity, capTau, dt)
        shieldBefore = hp['shield']
        hp['shield'] = _regen(hp['shield'], hpMax['shield'], shieldTau, dt)
        repaired['shield'] += hp['shield'] - shieldBefore
        for layer in LAYERS:
            if remote[layer]:
                repair(layer, remote[layer] * dt)
        dead = False
        happenings = []
        if smooth:
            happenings.append((t1, 'hit', rates))
        else:
            while eventIndex < len(events) and events[eventIndex][0] <= t1:
                happenings.append((events[eventIndex][0], 'hit', events[eventIndex][1]))
                eventIndex += 1
        if pending:
            landing = [p for p in pending if p[0] <= t1]
            if landing:
                pending = [p for p in pending if p[0] > t1]
                happenings.extend((time, 'repair', (layer, amount)) for time, layer, amount in landing)
        happenings.sort(key=lambda h: h[0])
        for time, kind, data in happenings:
            if kind == 'repair':
                repair(*data)
                continue
            if smooth:
                # Constant damage: find when within the step the hull runs out
                before = dict(hp)
                if hit(data, dt):
                    total = sum(before[layer] / data[layer] for layer in LAYERS if data[layer] > 0)
                    out.death = t + min(dt, total)
                    dead = True
            elif hit(data):
                out.death = time
                dead = True
            if dead:
                break
        t = t1
        if dead:
            record(out.death)
            break
        record(t)
    return out
