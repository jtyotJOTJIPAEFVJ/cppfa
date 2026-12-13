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
from gui.pyfa_gauge import PyGauge
from gui.statsView import StatsView
from gui.utils import fonts
from gui.utils.numberFormatter import formatAmount

_t = wx.GetTranslation


class ResistancesViewFull(StatsView):
    name = "resistancesViewFull"

    def __init__(self, parent):
        StatsView.__init__(self)
        self.parent = parent
        self._cachedValues = []
        self.showEffective = True
        self.activeFit = None
        self.mainFrame = gui.mainFrame.MainFrame.getInstance()
        self.mainFrame.Bind(GE.EFFECTIVE_HP_TOGGLED, self.ehpSwitch)

    def getHeaderText(self, fit):
        return _t("Resistances")

    def getTextExtentW(self, text):
        width, height = self.parent.GetTextExtent(text)
        return width

    def populatePanel(self, contentPanel, headerPanel):
        contentSizer = contentPanel.GetSizer()
        self.panel = contentPanel

        self.headerPanel = headerPanel
        # Custom header  EHP
        headerContentSizer = self.headerPanel.Parent.GetHeaderContentSizer()

        self.stEff = wx.StaticText(headerPanel, wx.ID_ANY, "(" + _t("Effective HP: "))
        headerContentSizer.Add(self.stEff)
        headerPanel.GetParent().AddToggleItem(self.stEff)

        self.labelEhp = wx.StaticText(headerPanel, wx.ID_ANY, "0")
        headerContentSizer.Add(self.labelEhp, 0)
        headerPanel.GetParent().AddToggleItem(self.labelEhp)

        # Under the Projected tab's fire (service.tankSim; empty without an attacker)
        self.labelEhpSim = wx.StaticText(headerPanel, wx.ID_ANY, "")
        headerContentSizer.Add(self.labelEhpSim, 0)
        headerPanel.GetParent().AddToggleItem(self.labelEhpSim)

        stCls = wx.StaticText(headerPanel, wx.ID_ANY, ")")

        headerPanel.GetParent().AddToggleItem(stCls)
        headerContentSizer.Add(stCls)
        #        headerContentSizer.Add(wx.StaticLine(headerPanel, wx.ID_ANY), 1, wx.ALIGN_CENTER)

        # Display table
        col = 0
        row = 0
        sizerResistances = wx.GridBagSizer()
        contentSizer.Add(sizerResistances, 0, wx.EXPAND, 0)

        # Add an empty label, then the rest.
        sizerResistances.Add(wx.StaticText(contentPanel, wx.ID_ANY), wx.GBPosition(row, col), wx.GBSpan(1, 1))
        col += 1
        toolTipText = {
            "em": _t("Electromagnetic resistance"),
            "thermal": _t("Thermal resistance"),
            "kinetic": _t("Kinetic resistance"),
            "explosive": _t("Explosive resistance")
        }
        for damageType in ("em", "thermal", "kinetic", "explosive"):
            bitmap = BitmapLoader.getStaticBitmap("%s_big" % damageType, contentPanel, "gui")
            tooltip = wx.ToolTip(toolTipText[damageType])
            bitmap.SetToolTip(tooltip)
            sizerResistances.Add(bitmap, wx.GBPosition(row, col), wx.GBSpan(1, 1), wx.ALIGN_CENTER)
            col += 1
        self.stEHPs = wx.Button(contentPanel, style=wx.BU_EXACTFIT, label=_t("EHP"))
        self.stEHPs.SetToolTip(wx.ToolTip(_t("Click to toggle between effective HP and raw HP")))

        self.stEHPs.Bind(wx.EVT_BUTTON, self.toggleEHP)

        for i in range(4):
            sizerResistances.AddGrowableCol(i + 1)

        sizerResistances.Add(self.stEHPs, wx.GBPosition(row, col), wx.GBSpan(1, 1), wx.ALIGN_CENTER)
        col = 0
        row += 1

        gaugeColors = (((38, 133, 198), (52, 86, 98)), ((198, 38, 38), (83, 65, 67)), ((163, 163, 163), (74, 90, 93)),
                        ((198, 133, 38), (81, 83, 67)))

        toolTipText = {
            "shield": _t("Shield resistance"),
            "armor": _t("Armor resistance"),
            "hull": _t("Hull resistance"),
            "damagePattern": _t("Incoming damage pattern")
        }
        for tankType in ("shield", "armor", "hull", "separator", "damagePattern"):
            if tankType != "separator":
                bitmap = BitmapLoader.getStaticBitmap("%s_big" % tankType, contentPanel, "gui")
                tooltip = wx.ToolTip(toolTipText[tankType])
                bitmap.SetToolTip(tooltip)
                sizerResistances.Add(bitmap, wx.GBPosition(row, col), wx.GBSpan(1, 1), wx.ALIGN_CENTER)
                col += 1

            else:
                sizerResistances.Add(wx.StaticLine(contentPanel, wx.ID_ANY), wx.GBPosition(row, col), wx.GBSpan(1, 6),
                                     wx.EXPAND | wx.ALIGN_CENTER)
                row += 1
                col = 0

                continue
            currGColor = 0

            font = wx.Font(fonts.NORMAL, wx.SWISS, wx.NORMAL, wx.NORMAL, False)

            for damageType in ("em", "thermal", "kinetic", "explosive"):
                box = wx.BoxSizer(wx.HORIZONTAL)
                sizerResistances.Add(box, wx.GBPosition(row, col), wx.GBSpan(1, 1), wx.ALIGN_CENTER)

                # Fancy gauges addon

                pgColor = gaugeColors[currGColor]
                fc = pgColor[0]
                bc = pgColor[1]
                currGColor += 1

                lbl = PyGauge(contentPanel, font, 100)
                lbl.SetMinSize((48, 16))
                lbl.SetBackgroundColour(wx.Colour(round(bc[0]), round(bc[1]), round(bc[2])))
                lbl.SetBarColor(wx.Colour(round(fc[0]), round(fc[1]), round(fc[2])))
                lbl.SetBarGradient()
                lbl.SetFractionDigits(1)

                setattr(self, "gaugeResistance%s%s" % (tankType.capitalize(), damageType.capitalize()), lbl)
                box.Add(lbl, 0, wx.ALIGN_CENTER)

                col += 1
            box = wx.BoxSizer(wx.VERTICAL)
            box.SetMinSize(wx.Size(self.getTextExtentW("WWWWk"), -1))

            lbl = wx.StaticText(contentPanel, wx.ID_ANY, "0" if tankType != "damagePattern" else "")
            box.Add(lbl, 0, wx.ALIGN_CENTER)

            setattr(self, "labelResistance%sEhp" % tankType.capitalize(), lbl)
            if tankType != "damagePattern":
                # What the layer took in under the Projected tab's fire (hidden without an attacker)
                lbl = wx.StaticText(contentPanel, wx.ID_ANY, "")
                box.Add(lbl, 0, wx.ALIGN_CENTER)
                setattr(self, "labelResistance%sSimEhp" % tankType.capitalize(), lbl)
            sizerResistances.Add(box, wx.GBPosition(row, col), wx.GBSpan(1, 1), wx.ALIGN_CENTER)
            row += 1
            col = 0

        self.stEHPs.SetToolTip(wx.ToolTip(_t("Click to toggle between effective HP and raw HP")))

    def toggleEHP(self, event):
        wx.PostEvent(self.mainFrame, GE.EffectiveHpToggled(effective=self.stEHPs.GetLabel() == _t("HP")))

    def ehpSwitch(self, event):
        event.Skip()
        self.showEffective = event.effective
        fitID = self.mainFrame.getActiveFit()
        wx.PostEvent(self.mainFrame, GE.FitChanged(fitIDs=(fitID,)))

    def refreshPanel(self, fit):
        # If we did anything intresting, we'd update our labels to reflect the new fit's stats here
        if fit is None and not self.showEffective:
            self.showEffective = True
            wx.PostEvent(self.mainFrame, GE.EffectiveHpToggled(effective=True))
            return

        self.stEHPs.SetLabel(_t("EHP") if self.showEffective else _t("HP"))
        self.activeFit = fit.ID if fit is not None else None

        for tankType in ("shield", "armor", "hull"):
            for damageType in ("em", "thermal", "kinetic", "explosive"):
                if fit is not None:
                    resonanceType = tankType if tankType != "hull" else ""
                    resonance = "%s%sDamageResonance" % (resonanceType, damageType.capitalize())
                    resonance = resonance[0].lower() + resonance[1:]
                    resonance = (1 - fit.ship.getModifiedItemAttr(resonance)) * 100
                else:
                    resonance = 0

                lbl = getattr(self, "gaugeResistance%s%s" % (tankType.capitalize(), damageType.capitalize()))

                lbl.SetValue(resonance)

        ehp = (fit.ehp if self.showEffective else fit.hp) if fit is not None else None
        total = 0
        for tankType, tooltip in (("shield", _t("Shield: ")), ("armor", _t("Armor: ")), ("hull", _t("Hull: "))):
            lbl = getattr(self, "labelResistance%sEhp" % tankType.capitalize())
            if ehp is not None:
                total += ehp[tankType]
                rrFactor = fit.ehp[tankType] / fit.hp[tankType]
                lbl.SetLabel(formatAmount(ehp[tankType], 3, 0, 9))
                lbl.SetToolTip(
                        wx.ToolTip(tooltip + "%d\n" % ehp[tankType] + _t("Resist Multiplier: ") + "%.2fx" % rrFactor))
            else:
                lbl.SetLabel("0")

        self.labelEhp.SetLabel("%s" % formatAmount(total, 3, 0, 9))
        self.refreshSim(fit)
        if self.showEffective:
            self.stEff.SetLabel("(" + _t("Effective HP: "))
            self.labelEhp.SetToolTip(wx.ToolTip(_t("Effective: %d HP") % total))
        else:
            self.stEff.SetLabel("(" + _t("Raw HP: "))
            self.labelEhp.SetToolTip(wx.ToolTip(_t("Raw: %d HP") % total))

        damagePattern = fit.damagePattern if fit is not None and self.showEffective else None
        total = sum((damagePattern.emAmount, damagePattern.thermalAmount,
                     damagePattern.kineticAmount, damagePattern.explosiveAmount)) if damagePattern is not None else 0

        for damageType in ("em", "thermal", "kinetic", "explosive"):
            lbl = getattr(self, "gaugeResistanceDamagepattern%s" % damageType.capitalize())

            if damagePattern is not None:
                lbl.SetValueRange(getattr(damagePattern, "%sAmount" % damageType), total)
            else:
                lbl.SetValue(0)

        self.layoutIfNeeded()

    # Seconds the tank simulation runs for the brackets
    SIM_DURATION = 600

    def refreshSim(self, fit):
        """Under the fire of the Projected tab's fits (service.tankSim, real volleys), what each
        layer took in before the fit died or the simulation ended: its HP plus what was repaired
        on it (local repairers, passive shield regeneration, remote repairs), in the table's unit;
        the header adds the total and how long the fit lived."""
        from service.tankSim import LAYERS, simulate
        result = simulate(fit, duration=self.SIM_DURATION) if fit is not None else None
        if result is None:
            for tankType in LAYERS:
                lbl = getattr(self, "labelResistance%sSimEhp" % tankType.capitalize())
                lbl.SetLabel("")
                lbl.SetToolTip(None)
                lbl.Hide()
            self.labelEhpSim.SetLabel("")
            self.labelEhpSim.SetToolTip(None)
            self.headerPanel.Layout()
            return
        unit = "EHP" if self.showEffective else "HP"
        lived = result.death if result.death is not None else result.duration
        total = 0
        for tankType in LAYERS:
            factor = fit.ehp[tankType] / fit.hp[tankType] if self.showEffective and fit.hp[tankType] else 1
            value = result.tanked(tankType) * factor
            total += value
            lbl = getattr(self, "labelResistance%sSimEhp" % tankType.capitalize())
            lbl.SetLabel("({})".format(formatAmount(value, 3, 0, 9)))
            lbl.SetToolTip(wx.ToolTip(_t(
                "{layer} under the Projected tab's fire, over {time}: {value:.0f} {unit}\n"
                "{hp:.0f} HP + {repaired:.0f} HP repaired; {damage:.0f} HP of damage taken").format(
                    layer=_t(tankType.capitalize()), time=formatTime(lived), value=value, unit=unit,
                    hp=result.hp[tankType], repaired=result.repaired[tankType], damage=result.damage[tankType])))
            lbl.Show()
        if result.death is not None:
            outcome = formatTime(result.death)
            summary = _t("Dies after {}").format(outcome)
        else:
            outcome = formatTime(result.duration) + "+"
            summary = _t("Alive after {} (shield {:.0%}, armor {:.0%}, hull {:.0%}, capacitor {:.0%})").format(
                formatTime(result.duration),
                *(getattr(result, layer)[-1] / result.hp[layer] if result.hp[layer] else 0 for layer in LAYERS),
                result.cap[-1] / result.capCapacity if result.capCapacity else 0)
        self.labelEhpSim.SetLabel(" ({}, {})".format(formatAmount(total, 3, 0, 9), outcome))
        self.labelEhpSim.SetToolTip(wx.ToolTip("{}\n{}\n{}".format(
            _t("Under fire from: {}").format(", ".join(result.attackers)),
            summary,
            _t("{:.0f} {} taken in: HP plus repairs (Graphs: Tank over Time)").format(total, unit))))
        self.headerPanel.Layout()


def formatTime(seconds):
    seconds = int(round(seconds))
    return "{}:{:02d}".format(seconds // 60, seconds % 60)


ResistancesViewFull.register()
