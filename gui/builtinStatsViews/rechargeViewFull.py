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

# noinspection PyPackageRequirements
import wx

import gui.globalEvents as GE
import gui.mainFrame
from gui.bitmap_loader import BitmapLoader
from gui.statsView import StatsView
from gui.utils.numberFormatter import formatAmount
from service.fit import Fit

_t = wx.GetTranslation


class RechargeViewFull(StatsView):
    name = "rechargeViewFull"

    def __init__(self, parent):
        StatsView.__init__(self)
        self.parent = parent
        self.mainFrame = gui.mainFrame.MainFrame.getInstance()
        self.mainFrame.Bind(GE.EFFECTIVE_HP_TOGGLED, self.toggleEffective)

    def getHeaderText(self, fit):
        return _t("Recharge rates")

    def getTextExtentW(self, text):
        width, height = self.parent.GetTextExtent(text)
        return width

    @property
    def effective(self):
        try:
            return self.parent.nameViewMap['resistancesViewFull'].showEffective
        except KeyError:
            return False

    def toggleEffective(self, event):
        event.Skip()
        sFit = Fit.getInstance()
        self.refreshPanel(sFit.getFit(self.mainFrame.getActiveFit()))

    def populatePanel(self, contentPanel, headerPanel):
        contentSizer = contentPanel.GetSizer()

        self.panel = contentPanel
        self.headerPanel = headerPanel
        sizerTankStats = wx.GridBagSizer()
        contentSizer.Add(sizerTankStats, 0, wx.EXPAND, 0)

        # Columns: 0 the row icons, 1 passive shield, 2 shield boost, 3 armor repair, 4 hull repair
        toolTipText = {
            "shieldPassive": _t("Passive shield recharge"),
            "shieldActive": _t("Active shield boost"),
            "armorActive": _t("Armor repair amount"),
            "hullActive": _t("Hull repair amount")}
        for col, tankType in enumerate(("shieldPassive", "shieldActive", "armorActive", "hullActive"), 1):
            bitmap = BitmapLoader.getStaticBitmap("%s_big" % tankType, contentPanel, "gui")
            tooltip = wx.ToolTip(toolTipText[tankType])
            bitmap.SetToolTip(tooltip)
            sizerTankStats.Add(bitmap, wx.GBPosition(0, col), wx.GBSpan(1, 1), wx.ALIGN_CENTER)

        def addValue(row, col, name, span=1, unit=True):
            lbl = wx.StaticText(contentPanel, wx.ID_ANY, "0.0", style=wx.ALIGN_RIGHT)
            setattr(self, "labelTank%s" % name, lbl)
            box = wx.BoxSizer(wx.HORIZONTAL)
            box.Add(lbl, 0, wx.EXPAND)
            if unit:
                unitlbl = wx.StaticText(contentPanel, wx.ID_ANY, " EHP/s")
                setattr(self, "unitLabelTank%s" % name, unitlbl)
                box.Add(unitlbl, 0, wx.EXPAND)
            sizerTankStats.Add(box, wx.GBPosition(row, col), wx.GBSpan(1, span), wx.ALIGN_CENTER)

        toolTipText = {
            "reinforced": _t("Reinforced"),
            "sustained": _t("Sustained")}
        for row, stability in enumerate(("reinforced", "sustained"), 1):
            bitmap = BitmapLoader.getStaticBitmap("regen%s_big" % stability.capitalize(), contentPanel, "gui")
            tooltip = wx.ToolTip(toolTipText[stability])
            bitmap.SetToolTip(tooltip)
            sizerTankStats.Add(bitmap, wx.GBPosition(row, 0), wx.GBSpan(1, 1), wx.ALIGN_CENTER)
            for col, tankType in enumerate(("shieldPassive", "shieldActive", "armorActive", "hullActive"), 1):
                if stability == "reinforced" and tankType == "shieldPassive":
                    continue
                addValue(row, col, stability.capitalize() + tankType[0].capitalize() + tankType[1:])

        # Damage the Projected tab's fits apply to each layer (hidden when none deals damage); the shield's
        # spans both shield columns. In the unit of the rows above, which the narrow columns leave no room to repeat
        self.bitmapIncoming = BitmapLoader.getStaticBitmap("turret_big", contentPanel, "gui")
        self.bitmapIncoming.SetToolTip(wx.ToolTip(_t("Incoming damage from the fits in the Projected tab")))
        sizerTankStats.Add(self.bitmapIncoming, wx.GBPosition(3, 0), wx.GBSpan(1, 1), wx.ALIGN_CENTER)
        addValue(3, 1, "IncomingShield", span=2, unit=False)
        addValue(3, 3, "IncomingArmor", unit=False)
        addValue(3, 4, "IncomingHull", unit=False)

        for col in range(1, 5):
            sizerTankStats.AddGrowableCol(col)

        contentPanel.Layout()

    def refreshPanel(self, fit):
        # If we did anything interesting, we'd update our labels to reflect the new fit's stats here
        unit = " EHP/s" if self.effective else " HP/s"

        for stability in ("reinforced", "sustained"):
            if stability == "reinforced" and fit is not None:
                tank = fit.effectiveTank if self.effective else fit.tank
            elif stability == "sustained" and fit is not None:
                tank = fit.effectiveSustainableTank if self.effective else fit.sustainableTank
            else:
                tank = None

            for name in ("shield", "armor", "hull"):
                lbl = getattr(self, "labelTank%s%sActive" % (stability.capitalize(), name.capitalize()))
                unitlbl = getattr(self, "unitLabelTank%s%sActive" % (stability.capitalize(), name.capitalize()))
                unitlbl.SetLabel(unit)
                if tank is not None:
                    amount = tank["{}Repair".format(name)]
                else:
                    amount = 0

                if tank is not None and name == "armor":
                    preSpoolAmount = tank["armorRepairPreSpool"]
                    fullSpoolAmount = tank["armorRepairFullSpool"]
                    if round(preSpoolAmount, 1) != round(fullSpoolAmount, 1):
                        ttText = "Spool up: {:.1f}-{:.1f}".format(preSpoolAmount, fullSpoolAmount)
                    else:
                        ttText = ""
                else:
                    ttText = ""

                lbl.SetLabel("{:.1f}{}".format(amount, "\u02e2" if ttText else ""))
                lbl.SetToolTip(wx.ToolTip(ttText))
                unitlbl.SetToolTip(wx.ToolTip(ttText))

        if fit is not None:
            label = getattr(self, "labelTankSustainedShieldPassive")
            value = fit.effectiveTank["passiveShield"] if self.effective else fit.tank["passiveShield"]
            label.SetLabel(formatAmount(value, 3, 0, 9))
            unitlbl = getattr(self, "unitLabelTankSustainedShieldPassive")
            unitlbl.SetLabel(unit)

        else:
            value = 0
            label = getattr(self, "labelTankSustainedShieldPassive")
            label.SetLabel("0")

        label.SetToolTip(wx.ToolTip("%.3f" % value))
        self.refreshIncoming(fit, unit)
        self.layoutIfNeeded()

    def refreshIncoming(self, fit, unit):
        """Damage the Projected tab's fits apply to each layer, as negative HP/s, or EHP/s converted with
        the fit's damage pattern like the repairs above it, so that per layer the two compare
        (service.appliedDamage.getIncomingDamage)."""
        from service.appliedDamage import getIncomingDamage
        incoming = getIncomingDamage(fit) if fit is not None else None
        shown = incoming is not None
        self.bitmapIncoming.Show(shown)
        for layer in ("shield", "armor", "hull"):
            lbl = getattr(self, "labelTankIncoming%s" % layer.capitalize())
            lbl.Show(shown)
            if not shown:
                continue
            factor = self.layerFactor(fit, layer)
            amount = incoming.layers[layer].applied * factor
            text = "{:.1f}".format(amount) if amount < 1000 else formatAmount(amount, 3, 0, 9)
            lbl.SetLabel("{}{}".format("\u2212" if amount else "", text))
            lbl.SetToolTip(self.incomingToolTip(fit, incoming, layer, factor, unit))
        self.panel.Layout()

    def layerFactor(self, fit, layer):
        """Raw HP (or HP/s) to the table's unit: the layer's resist multiplier against the fit's
        damage pattern in EHP mode, 1 in HP mode."""
        if not self.effective:
            return 1.0
        hp = fit.hp.get(layer, 0)
        return fit.ehp[layer] / hp if hp else 1.0

    @staticmethod
    def incomingToolTip(fit, incoming, layer, factor, unit):
        part = incoming.layers[layer]
        lines = [_t("{}: {:.1f}{} incoming").format(_t(layer.capitalize()), part.applied * factor, unit),
                 _t("{:.1f} HP/s applied of {:.1f} raw DPS").format(part.applied, part.raw)]
        lines.append(_t("resists: {:.3f}x, application: {:.3f}x").format(part.resistShare, part.applicationShare))
        for attacker in incoming.attackers:
            distance = "{:.1f} km".format(attacker.distance / 1000) if attacker.distance is not None else _t("no range")
            lines.append("  {}{} ({}): {:.1f} HP/s".format(
                attacker.name, " x{}".format(attacker.amount) if attacker.amount > 1 else "", distance,
                attacker.layers[layer].applied))
        # Repairs minus incoming, in the table's unit (the repairs are raw HP/s here)
        incomingAmount = part.applied * factor
        nets = []
        for name, tank in ((_t("reinforced"), fit.tank), (_t("sustained"), fit.sustainableTank)):
            repair = tank["{}Repair".format(layer)]
            if layer == "shield":
                repair += tank["passiveShield"]
            nets.append("{} {:+.1f}".format(name, repair * factor - incomingAmount))
        lines.append(_t("net{}: {}").format(unit, ", ".join(nets)))
        lines.append(_t("you: {:.0f} m/s ({:.0f}% speed), signature {:.0f} m").format(
            incoming.speed, incoming.speedFactor * 100, incoming.sigRadius))
        return "\n".join(lines)


RechargeViewFull.register()
