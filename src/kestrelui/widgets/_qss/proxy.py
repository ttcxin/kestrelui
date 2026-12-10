"""Stylesheet interception layered over the current widget style."""

from kestrelui.core._dispatch import _virtual
from kestrelui.core import Qt
from kestrelui.gui import QPainterPath, QPalette

from ..style import QProxyStyle, QStyle
from ..style.kestrel import _qss as controls, _qss_chrome as chrome, _qss_inputs as inputs
from ..style.kestrel import _qss_ranges as ranges, _qss_tabs as tabs, _qss_views as views, _views
from ..style.kestrel._qss_parts import has_parts, paint
from ..style.kestrel._mainwindow import CHROME_BUTTON, DOCK_DIVIDER, DOCK_TITLE, STATUS_PANEL
from ..style.kestrel._p7_widgets_b import COLUMN_BRANCH, DATE_POPUP_BUTTON
from ..style.kestrel._widgets_a import RUBBER_BAND
from ..style.kestrel._textedit import TEXT_EDIT_PANEL
from ..style.kestrel._tooltip import TOOLTIP_PADDING_X, TOOLTIP_PADDING_Y
from .computed import EMPTY
from .render import draw_box, draw_image


def _rule(widget, part=""):
    return widget._qss_rule(part) if widget is not None else EMPTY


def _owner_part(widget, part):
    owner = type(widget).parentWidget(widget)
    context = owner._qss_context if owner is not None else None
    if context is None:
        return EMPTY
    return context.resolve(owner, part, {"hover": type(widget).underMouse(widget),
                                         "pressed": getattr(widget, "_anchor", None) is not None})


class StyleSheetStyle(QProxyStyle):
    """Delegate unchanged drawing and overlay the parts covered by QSS."""

    def __init__(self, base, engine):
        QStyle.__init__(self)
        self._base_style = base
        self._engine = engine

    def __getattr__(self, name):
        return getattr(self._base_style, name)

    def polish(self, target):
        """Run base polish and recompute the widget's stylesheet values."""
        result = self._base_style.polish(target)
        if hasattr(target, "_qss_context"):
            self._engine.polish(target)
        return result

    def unpolish(self, target):
        """Remove the widget's stylesheet overlays until polish runs."""
        if hasattr(target, "_qss_context"):
            self._engine.unpolish(target)
        _virtual(self._base_style, "unpolish")(target)

    def drawPrimitive(self, element, option, painter, widget=None):
        """Draw styled panels and retain independent content primitives."""
        if element == self.PE_IndicatorItemViewItemCheck and widget is not None:
            if paint(painter, widget, views.indicator_rule(widget, option), option.rect):
                return
        if element == COLUMN_BRANCH and widget is not None:
            column = getattr(widget, "owner", None)
            if column is not None and views.column_arrow(option, painter, column):
                return
        if element == self.PE_IndicatorBranch and has_parts(widget, ("branch",)):
            return views.branch_draw(self._base_style, option, painter, widget)
        if element == self.PE_FrameTabWidget and has_parts(widget, ("pane",)):
            if paint(painter, widget, _rule(widget, "pane"), getattr(option, "paneRect", option.rect)):
                return
        if element in (self.PE_IndicatorTabTear, self.PE_IndicatorTabTearRight) and widget is not None:
            if paint(painter, widget, _rule(widget, "tear"), option.rect):
                return
        if element == DOCK_TITLE and has_parts(widget, ("title", "close-button", "float-button")):
            return chrome.dock_draw(option, painter, widget)
        if element == CHROME_BUTTON and widget is not None and chrome.dock_button_draw(
                self._base_style, option, painter, widget):
            return
        if element == DATE_POPUP_BUTTON and widget is not None and chrome.date_button_draw(
                self._base_style, option, painter, widget):
            return
        if element == self.PE_PanelScrollAreaCorner and widget is not None:
            if paint(painter, widget, _rule(widget, "corner"), option.rect):
                return
        if element == _views.ITEM_VIEWPORT and _rule(widget).box:
            return
        rule = _rule(widget)
        if element == RUBBER_BAND and rule.box:
            return
        if element == self.PE_Widget and rule.box:
            return draw_box(painter, widget, rule, option.rect)
        if element in (self.PE_PanelLineEdit, self.PE_FrameLineEdit, TEXT_EDIT_PANEL) and rule.box:
            return
        if element == STATUS_PANEL:
            _virtual(self._base_style, "drawPrimitive")(element, option, painter, widget)
            item = _rule(widget, "item")
            if item.box:
                for child, _, _ in widget._items:
                    if not child.isHidden():
                        draw_box(painter, widget, item, child.geometry())
            return
        if element == self.PE_PanelTipLabel and rule.values:
            if rule.box:
                draw_box(painter, widget, rule, option.rect)
            elif rule.get("opacity") is None and not rule.font:
                return self._base_style.drawPrimitive(element, option, painter, widget)
            else:
                painter.setRenderHint(painter.Antialiasing)
                painter.setPen(Qt.NoPen)
                painter.setBrush(option.palette.brush(QPalette.ToolTipBase))
                painter.drawRoundedRect(option.rect, 4, 4)
            layout = widget._text_layout
            if layout is not None:
                rect = (rule.metrics(widget).rects(option.rect)["content"] if rule.box else
                        option.rect.adjusted(TOOLTIP_PADDING_X, TOOLTIP_PADDING_Y, 0, 0))
                layout.draw(painter._canvas, rect.x(), rect.y(), option.palette.color(QPalette.ToolTipText).rgba())
            return
        if element == DOCK_DIVIDER and widget is not None:
            separator = _owner_part(widget, "separator")
            if separator.box or separator.get("image"):
                draw_box(painter, widget, separator, option.rect)
                draw_image(painter, separator, option.rect)
                return
        return _virtual(self._base_style, "drawPrimitive")(element, option, painter, widget)

    def drawControl(self, element, option, painter, widget=None):
        """Draw push buttons, splitter handles, and size-grip images."""
        if element == self.CE_ItemViewItem and widget is not None:
            item = views.item_rule(widget, option)
            indicator = has_parts(widget, ("indicator",)) and bool(option.features & option.HasCheckIndicator)
            if item.values or indicator:
                return _views._item(self._base_style, option, painter, widget, part=item, proxy=self)
            return _virtual(self._base_style, "drawControl")(element, option, painter, widget)
        if element == self.CE_Header and has_parts(widget, ("section", "up-arrow", "down-arrow")):
            if views.header_draw(self._base_style, option, painter, widget):
                return
        if element == self.CE_TabBarTab and widget is not None:
            if getattr(option, "scrollArrow", 0):
                if tabs.draw_scroller(self._base_style, option, painter, widget):
                    return
            elif has_parts(widget, ("tab", "close-button")) and tabs.draw(self._base_style, option, painter, widget):
                return
        rule = _rule(widget)
        if element == self.CE_ToolBar and (rule.box or has_parts(widget, ("handle", "separator"))):
            return chrome.toolbar_draw(option, painter, widget)
        if element in (self.CE_CheckBox, self.CE_RadioButton) and widget is not None:
            if inputs.choice_draw(self._base_style, element, option, painter, widget):
                return
        if element == self.CE_ProgressBar and ranges.progress_active(widget):
            return ranges.progress_draw(self._base_style, option, painter, widget)
        if element == self.CE_ShapedFrame and rule.box:
            return
        if element == self.CE_PushButton and (rule.box or rule.get("image") or rule.get("text-align") is not None
                                              or rule.get("icon-size") is not None
                                              or _rule(widget, "menu-indicator").values):
            return controls.button(self._base_style, option, painter, widget, rule)
        if element == self.CE_PushButton and rule.get("color") is not None:
            from ..style import QStyleOptionButton

            if option.features & QStyleOptionButton.DefaultButton:
                option.palette.setBrush(QPalette.HighlightedText, option.palette.brush(QPalette.ButtonText))
        if element == self.CE_Splitter and widget is not None and not getattr(option, "preview", False):
            part = _owner_part(widget, "handle")
            if part.box or part.get("image"):
                draw_box(painter, widget, part, option.rect)
                draw_image(painter, part, option.rect)
                return
        if element == self.CE_SizeGrip and "image" in rule.values:
            draw_image(painter, rule, option.rect)
            return
        return _virtual(self._base_style, "drawControl")(element, option, painter, widget)

    def drawComplexControl(self, control, option, painter, widget=None):
        """Draw titled group frames and tool buttons with stylesheet geometry."""
        rule = _rule(widget)
        if control == self.CC_ComboBox and inputs.combo_active(widget):
            return inputs.combo_draw(self._base_style, option, painter, widget)
        if control == self.CC_SpinBox and inputs.spin_active(widget):
            return inputs.spin_draw(self._base_style, option, painter, widget)
        if control == self.CC_Slider and ranges.slider_active(widget):
            return ranges.slider_draw(self._base_style, option, painter, widget)
        if control == self.CC_ScrollBar and ranges.scroll_active(widget):
            return ranges.scroll_draw(self._base_style, option, painter, widget)
        if control == self.CC_Dial and rule.box:
            from ..style import QStyleOptionSlider

            option = QStyleOptionSlider(option)
            option.rect = rule.metrics(widget).rects(option.rect)["content"]
        if control == self.CC_ToolButton and getattr(widget, "_qss_class_name", None) == "QTableCornerButton":
            section = widget._qss_rule("section", {"hover": type(widget).underMouse(widget), "pressed": type(widget).isDown(widget)})
            if paint(painter, widget, section, option.rect):
                return
        if control == self.CC_ToolButton and (rule.box or rule.get("text-align") is not None
                                             or rule.get("icon-size") is not None
                                             or has_parts(widget, ("menu-button", "menu-arrow", "menu-indicator", "arrow"))):
            return controls.button(self._base_style, option, painter, widget, rule, tool=True)
        if control == self.CC_GroupBox and widget is not None:
            if controls.group_box(self._base_style, option, painter, widget, rule, _rule(widget, "title")):
                return
        return _virtual(self._base_style, "drawComplexControl")(control, option, painter, widget)

    def subControlRect(self, control, option, subControl, widget=None):
        """Return the same part bounds used by painting and input."""
        base = self._base_style
        if option is not None:
            if control == self.CC_ToolButton and widget is not None:
                if subControl == self.SC_ToolButtonMenu and option.features & option.features.MenuButtonPopup:
                    return controls.tool_menu_rect(option, widget)
                if subControl == self.SC_ToolButton:
                    return option.rect
            if control == self.CC_SpinBox and getattr(option, "calendarPopup", False):
                if subControl == self.SC_SpinBoxDown:
                    return chrome.date_popup_rect(option, widget)[1]
            if control == self.CC_ComboBox and inputs.combo_active(widget):
                return inputs.combo_rect(base, option, subControl, widget)
            if control == self.CC_SpinBox and inputs.spin_active(widget):
                return inputs.spin_rect(base, option, subControl, widget)
            if control == self.CC_Slider and ranges.slider_active(widget):
                return ranges.slider_rect(base, option, subControl, widget)
            if control == self.CC_ScrollBar and ranges.scroll_active(widget):
                return ranges.scroll_rect(base, option, subControl, widget)
        return _virtual(base, "subControlRect")(control, option, subControl, widget)

    def hitTestComplexControl(self, control, option, pos, widget=None):
        """Check styled hit regions in front-to-back order."""
        parts = ()
        if option is not None:
            if control == self.CC_ToolButton:
                parts = (self.SC_ToolButtonMenu, self.SC_ToolButton)
            elif control == self.CC_ComboBox and inputs.combo_active(widget):
                _, _, drop, _, arrow = inputs.combo_parts(self._base_style, option, widget)
                if drop.contains(pos) or arrow.contains(pos):
                    return self.SC_ComboBoxArrow
                parts = (self.SC_ComboBoxEditField, self.SC_ComboBoxFrame)
            elif control == self.CC_SpinBox and (inputs.spin_active(widget) or getattr(option, "calendarPopup", False)):
                parts = (self.SC_SpinBoxUp, self.SC_SpinBoxDown, self.SC_SpinBoxEditField, self.SC_SpinBoxFrame)
            elif control == self.CC_Slider and ranges.slider_active(widget):
                rects = ranges.slider_rects(self._base_style, option, widget)
                return next((sub for sub in (self.SC_SliderHandle, self.SC_SliderSubPage,
                                             self.SC_SliderAddPage, self.SC_SliderGroove)
                             if rects[sub].contains(pos)), self.SC_None)
            elif control == self.CC_ScrollBar and ranges.scroll_active(widget):
                slots = ranges.scroll_parts(self._base_style, option, widget)
                for sub in (self.SC_ScrollBarSubLine, self.SC_ScrollBarAddLine, self.SC_ScrollBarSlider,
                            self.SC_ScrollBarSubPage, self.SC_ScrollBarAddPage):
                    if sub in slots and ranges.part_boundary(widget, *slots[sub]).contains(pos):
                        return sub
                return self.SC_None
        if parts:
            return next((part for part in parts if _virtual(self, "subControlRect")(control, option, part, widget).contains(pos)),
                        self.SC_None)
        return self._base_style.hitTestComplexControl(control, option, pos, widget)

    def subElementRect(self, element, option, widget=None):
        """Expose stylesheet geometry for simple control parts."""
        if option is not None and widget is not None:
            if element == self.SE_ItemViewItemCheckIndicator and has_parts(widget, ("indicator",)):
                return views.indicator_rect(self._base_style, option, widget)
            if element in (self.SE_ItemViewItemText, self.SE_ItemViewItemDecoration, self.SE_ItemViewItemFocusRect):
                if has_parts(widget, ("item", "indicator")):
                    return views.item_geometry(self._base_style, element, option, widget)
            if element == self.SE_TreeViewDisclosureItem and has_parts(widget, ("branch",)):
                return views.branch_rect(option, widget)[1]
            if element in (self.SE_HeaderArrow, self.SE_HeaderLabel) and has_parts(widget, ("section", "up-arrow", "down-arrow")):
                return views.header_rects(option, widget)[2 if element == self.SE_HeaderArrow else 3]
            if element == self.SE_TabWidgetTabBar and hasattr(option, "tabBarRect"):
                return option.tabBarRect
            if element == self.SE_TabWidgetTabPane and hasattr(option, "paneRect"):
                return option.paneRect
            if element == self.SE_TabWidgetTabContents and hasattr(option, "contentRect"):
                return option.contentRect
            if (element in (self.SE_TabBarTabLeftButton, self.SE_TabBarTabRightButton)
                    and hasattr(widget, "tabButton") and has_parts(widget, ("tab", "close-button"))):
                return tabs.button_rect(option, widget, element == self.SE_TabBarTabLeftButton)
            if element in (self.SE_TabBarTearIndicatorLeft, self.SE_TabBarTearIndicatorRight) and hasattr(widget, "_clip"):
                return tabs.tear_rect(option, widget, element == self.SE_TabBarTearIndicatorRight)
            if element == self.SE_ToolBoxTabContents and hasattr(widget, "_tab_rule"):
                return widget._tab_rule().metrics(widget).rects(option.rect)["content"]
            if element in (self.SE_TabBarScrollLeftButton, self.SE_TabBarScrollRightButton) and hasattr(widget, "_left"):
                return (widget._left if element == self.SE_TabBarScrollLeftButton else widget._right).geometry()
            if element == self.SE_ToolBarHandle and hasattr(widget, "_separators"):
                return chrome.toolbar_handle(option, widget)
            if element in (self.SE_DockWidgetCloseButton, self.SE_DockWidgetFloatButton, self.SE_DockWidgetTitleBarText):
                if hasattr(widget, "_title_option"):
                    title = widget._title_option() if option.rect == type(widget).rect(widget) else option
                    if element == self.SE_DockWidgetTitleBarText:
                        return chrome.dock_title_rect(title, widget)
                    return dict(chrome.dock_buttons(title, widget))[element]
            rect = inputs.choice_element(self._base_style, element, option, widget)
            if rect is not None:
                return rect
            if element in (self.SE_ProgressBarContents, self.SE_ProgressBarGroove,
                           self.SE_ProgressBarLabel) and ranges.progress_active(widget):
                return ranges.progress_rect(option, widget)
        return self._base_style.subElementRect(element, option, widget)

    def focusRingPath(self, option, widget):
        """Keep Kestrel's focus overlay unless the sheet overrides it."""
        rule = _rule(widget)
        if rule.get("outline") == "none":
            return QPainterPath()
        if rule.box:
            box = rule.metrics(widget)
            if rule.focus_border and any(box.border):
                return QPainterPath()
            option.rect = box.rects(option.rect)["border"]
        if ranges.slider_active(widget) and getattr(widget, "_control", None) == self.CC_Slider:
            from ..style.kestrel._base import focus_ring_path

            probe = widget._option()
            handle = _virtual(self, "subControlRect")(self.CC_Slider, probe, self.SC_SliderHandle, widget)
            return focus_ring_path(handle, min(handle.width(), handle.height()) / 2)
        indicator = getattr(widget, "_kestrel_focus_indicator", None)
        if indicator is not None and inputs.choice_active(widget):
            from ..style import QStyleOptionButton
            from ..style.kestrel._base import focus_ring_path

            button = QStyleOptionButton()
            widget.initStyleOption(button)
            rect = _virtual(self, "subElementRect")(indicator[0], button, widget)
            return focus_ring_path(rect, indicator[1])
        return type(self._base_style).focusRingPath(self._base_style, option, widget)

    def sizeFromContents(self, kind, option, size, widget=None):
        """Apply stylesheet box sizing to push and tool button measurements."""
        rule = _rule(widget)
        if kind in (self.CT_CheckBox, self.CT_RadioButton) and widget is not None and inputs.choice_active(widget):
            return inputs.choice_geometry(self._base_style, option, widget, kind == self.CT_RadioButton)[3]
        if kind in (self.CT_PushButton, self.CT_ToolButton) and rule.values:
            return controls.button_size(self._base_style, kind, option, size, widget, rule)
        return self._base_style.sizeFromContents(kind, option, size, widget)

    def pixelMetric(self, metric, option=None, widget=None):
        """Resolve stylesheet metrics used by layouts and splitter geometry."""
        rule = _rule(widget)
        if metric == self.PM_ScrollBarExtent and getattr(widget, "_scrollbar", False) and ranges.scroll_active(widget):
            axis = "height" if type(widget).orientation(widget) == Qt.Horizontal else "width"
            box = rule.metrics(widget)
            inset = box.insets[0] + box.insets[2] if axis == "height" else box.insets[1] + box.insets[3]
            return max(1, box.length(axis, _virtual(self._base_style, "pixelMetric")(metric, option, widget)) + inset)
        if metric in (self.PM_IndicatorWidth, self.PM_IndicatorHeight,
                      self.PM_ExclusiveIndicatorWidth, self.PM_ExclusiveIndicatorHeight) and has_parts(widget, ("indicator",)):
            from kestrelui.core import QSize
            from ..style.kestrel._qss_parts import dimensions

            part = _rule(widget, "indicator")
            size = dimensions(widget, part, QSize(16, 16), intrinsic=True)
            return size.width() if metric in (self.PM_IndicatorWidth, self.PM_ExclusiveIndicatorWidth) else size.height()
        if metric == self.PM_CheckBoxLabelSpacing and rule.get("spacing") is not None:
            return rule.metrics(widget).length("spacing")
        if metric == self.PM_SplitterWidth and widget is not None:
            handle = _rule(widget, "handle")
            if handle.values:
                axis = "width" if widget.orientation() == Qt.Horizontal else "height"
                if handle.get(axis) is not None:
                    return max(1, handle.metrics(widget).length(axis))
        if metric in (self.PM_LayoutHorizontalSpacing, self.PM_LayoutVerticalSpacing) and rule.get("spacing") is not None:
            return rule.metrics(widget).length("spacing")
        if metric in (self.PM_ButtonIconSize, self.PM_SmallIconSize) and rule.get("icon-size") is not None:
            return rule.metrics(widget).length("icon-size")
        return _virtual(self._base_style, "pixelMetric")(metric, option, widget)

    def styleHint(self, hint, option=None, widget=None, returnData=None):
        """Supply stylesheet-specific password echo hints."""
        name = {self.SH_LineEdit_PasswordCharacter: "lineedit-password-character",
                self.SH_LineEdit_PasswordMaskDelay: "lineedit-password-mask-delay",
                self.SH_ComboBox_Popup: "combobox-popup", self.SH_Menu_Scrollable: "menu-scrollable",
                self.SH_ItemView_ShowDecorationSelected: "show-decoration-selected"}.get(hint)
        if hint == self.SH_ScrollBar_Transient and getattr(widget, "_scrollbar", False) and ranges.scroll_active(widget):
            return False
        if hint == self.SH_TabBar_Alignment and widget is not None:
            align = _rule(widget, "tab-bar").get("subcontrol-position")
            if align is not None:
                return align
        if name is not None:
            value = _rule(widget).get(name)
            if value is not None:
                return value
        return _virtual(self._base_style, "styleHint")(hint, option, widget, returnData)
