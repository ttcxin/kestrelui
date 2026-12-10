# Kestrel style: visual specification

Kestrel is KestrelUI's built-in look. It is a quiet, contemporary desktop style. It does not copy any OS, nor Qt's Fusion style.

Principles:
1. **Content first.** Chrome is low-contrast. Accent colour appears only where there is meaning: primary action, selection, focus, progress, and checked state.
2. **One geometry.** Spacing sits on a 4-px grid. Corner radii are 4, 6 and 8. Strokes are 1 px. The focus ring is 2 px.
3. **Calm motion.** Transitions are 120 ms and only change colour or opacity. There is no bounce, and nothing that slows down interaction. Turning animations off gives the same pixels at t = 1.
4. **Crisp at every DPR.** Strokes are aligned to physical pixels, using a half-pixel offset at odd stroke widths after DPR scaling. Every icon is drawn as a vector path.

All values are in logical px. All colours are sRGB. Implementations read them only through `kestrelui.widgets.style.tokens`. Never hard-code them in widgets.

---

## 1. Colour tokens

| Token | Light | Dark | Use |
|---|---|---|---|
| `window` | `#F5F6F8` | `#1C1E22` | Window and dialog background |
| `surface` | `#FFFFFF` | `#25282D` | Inputs, lists, cards, popups, button rest |
| `surface-sunken` | `#EEF0F3` | `#191B1F` | Groove of a slider or progress bar; scrollbar track on hover |
| `hover` | `#ECEEF2` | `#2E3238` | Hover fill (buttons, items, menu items) |
| `pressed` | `#E2E5EA` | `#363A41` | Pressed fill |
| `border` | `#D3D7DE` | `#3A3E46` | Control outline at rest |
| `border-strong` | `#B5BBC5` | `#50555F` | Outline on hover; outline of checkbox and radio at rest |
| `divider` | `#E5E8EC` | `#2F3238` | Separators, table grid, tab-bar baseline |
| `text` | `#1A1D21` | `#E8EAED` | Primary text |
| `text-secondary` | `#5D6470` | `#A0A6B0` | Captions, placeholders, inactive tabs, shortcuts in menus |
| `text-disabled` | `#A6ACB6` | `#5C626C` | Disabled text and glyphs |
| `accent` | `#2F64E0` | `#5B8DFF` | Primary button fill, checked fill, progress, focus ring base, links |
| `accent-hover` | `#2756C8` | `#76A0FF` | |
| `accent-pressed` | `#1F48AD` | `#4A7CF0` | |
| `on-accent` | `#FFFFFF` | `#0E1320` | Text and glyphs drawn on `accent` |
| `accent-soft` | accent @ 12 % | accent @ 20 % | Selected list, tree and table rows; current tab hover |
| `selection` | accent @ 28 % | accent @ 40 % | Text selection background (text keeps its colour) |
| `focus-ring` | accent @ 45 % | accent @ 60 % | 2-px ring |
| `danger` | `#D23B3B` | `#FF6B6B` | Validation errors, destructive buttons |
| `warning` | `#B86E00` | `#E6A23C` | |
| `success` | `#23935A` | `#4CC38A` | |
| `tooltip-bg` | `#262A31` | `#E8EAED` | Tooltips are inverted in both themes |
| `tooltip-text` | `#F2F3F5` | `#1A1D21` | |
| `shadow` | `#000000` @ 14 % | `#000000` @ 45 % | Popup elevation |

Colours are mapped onto the `QPalette` roles:

| QPalette role | Token |
|---|---|
| Window | `window` |
| WindowText | `text` |
| Base | `surface` |
| AlternateBase | `window` |
| Text | `text` |
| Button | `surface` |
| ButtonText | `text` |
| Highlight | `accent` |
| HighlightedText | `on-accent` |
| PlaceholderText | `text-secondary` |
| Link | `accent` |
| ToolTipBase | `tooltip-bg` |
| ToolTipText | `tooltip-text` |
| Mid | `border` |
| Dark | `border-strong` |
| Light | `surface` |

The Disabled group uses `text-disabled` for every text role. A user-set palette always overrides the tokens. The style reads `QPalette` first and falls back to tokens only for colours that have no palette role (`hover`, `pressed`, `focus-ring`, `accent-soft`, `shadow`).

## 2. Typography
- **UI font family list.**
  - Windows: `Segoe UI Variable Text`, `Segoe UI`, `Microsoft YaHei UI`, `Yu Gothic UI`, `Malgun Gothic`
  - macOS: `.AppleSystemUIFont`, `PingFang SC`, `Hiragino Sans`, `Apple SD Gothic Neo`
  - Linux: `Inter`, `Noto Sans`, `Cantarell`, `DejaVu Sans`, `Noto Sans CJK SC`
  - On every platform, emoji then fall back to the colour emoji font.
  - The CJK order follows the application locale: SC, TC, JP or KR first.
- **Sizes.** The default size is **13 px** (`pointSizeF` ≈ 9.75 at 96 dpi). Captions are 12 px. Group titles and dialog titles are 13 px semibold (weight 600). The window-title-like heading inside a `QMessageBox` is 15 px semibold.
- **Line height.** Text inside controls is centred using the font's ascent and descent. Multi-line text uses 1.4× the font size.
- **Numbers.** Spin boxes and progress percentages use tabular figures (OpenType feature `tnum`) when the font has them.

## 3. Metrics
| Name | Value |
|---|---|
| Control height (button, line edit, combo, spin) | **32** (compact mode 26) |
| Horizontal padding: button / input (text inset from the outer edge) | 14 / 8 |
| Radius: controls / popups and group boxes / checkbox / tooltip | 6 / 8 / 4 / 4 |
| Layout margins (top-level) / spacing | 16 / 8 |
| Nested layout margins | 0 (Qt semantics: a child layout adds no margins) |
| Icon size: small / toolbar / large | 16 / 20 / 32 |
| Focus ring | 2 px, offset 1 px outside the control outline, following the control's radius + 1 |
| Minimum hit target | 24 × 24 |

**Where the focus ring is drawn.** Controls never reserve space for the ring: the control's outline fills its widget rect, so a 32-px control is 32 px tall on screen. The ring is drawn by the kernel as an overlay after the window's widgets are painted, outside the focus widget's rect (offset 1 px, 2 px wide), clipped only by the nearest ancestor that clips its children's visible area (a scroll-area viewport, a tab page, the window). The style supplies the ring's shape through `KestrelStyle.focusRingPath(option, widget)` (default: the control's outline rounded rect grown by 1 px with radius + 1; checkboxes/radios: around the indicator only), and returns an empty path for widgets that draw no ring.

**When the focus ring shows (focus-visible).** A newly shown window starts in pointer mode unless the application's active window is in keyboard mode, which it inherits. The ring follows keyboard focus (`TabFocusReason`, `BacktabFocusReason`, `ShortcutFocusReason`) and programmatic focus in keyboard mode. A mouse press switches to pointer mode, and keyboard navigation (Tab, arrows in a group, or Alt+mnemonic) switches to keyboard mode. Focused text inputs always show their accent border and ring.

**Mnemonic underlines.** On Linux and Windows the `&` mnemonic underline is hidden until Alt is held (and stays visible while a menu bar is in keyboard navigation); on macOS it is never shown. The mnemonic still works either way. (`SH_UnderlineShortcut` reflects this.)

**Push-button width.** A push button with text is at least 64 px wide (otherwise its width is the content plus 14 px padding each side).

## 4. Elevation
Popups (menus, combo drop-downs, completers and tooltips) are drawn with `surface` and a 1-px `border`. On top of that come two shadow layers in `shadow` colour: blur 16 / y 6 at 100 % of the token alpha, and blur 3 / y 1 at 60 %. A popup window is enlarged by the shadow extent, its outside area stays transparent, and it uses `WindowFlags.TRANSPARENT`. When the platform cannot make windows transparent, the style drops the shadows and keeps the border.

## 5. Motion
- Hover, press and checked colours cross-fade over **120 ms**, ease-out cubic.
- The checkbox check mark is drawn on along its stroke over 150 ms. The radio dot scales 0.6→1 over 120 ms.
- Menus and drop-downs fade in from opacity 0 to 1 with a 4-px vertical slide over 100 ms. They close instantly.
- Turning animations off (`KESTRELUI_ANIMATIONS=0`, `QApplication.setEffectEnabled`) is honoured, and tests run with animations off.

## 6. Controls

### Push button (`QPushButton`)
- **Rest:** `surface` fill, 1-px `border`, `text`.
- **Hover:** `hover` fill, `border-strong`.
- **Pressed:** `pressed` fill. The content does not move.
- **Default or primary** (`setDefault(True)` / `autoDefault` in dialogs when focused): `accent` fill, no border, `on-accent` text. Hover and press use `accent-hover` and `accent-pressed`.
- **Flat** (`setFlat(True)`): no fill and no border at rest; `hover` and `pressed` fills only.
- **Disabled:** `window` fill, `divider` border, `text-disabled`.
- **Checkable and checked:** `accent-soft` fill, `accent` 1-px border, `text`.
- **Layout:** icon and text centred with a 6-px gap. A menu button (`setMenu`) gets a 10-px chevron at the right, 8 px from the edge.

### Tool button (`QToolButton`)
Square, 32 × 32 by default, radius 6. There is no border at rest. On hover it gets the `hover` fill; while checked, `accent-soft` with the icon tinted `accent`.

### Line edit (`QLineEdit`) and the input part of spin boxes and editable combos
- **Rest:** `surface`, 1-px `border`.
- **Hover:** `border-strong`.
- **Focus:** 1-px `accent` border plus the focus ring.
- **Invalid** (a validator returns Invalid on finish, or `setProperty("invalid", True)`): `danger` border and a `danger` @ 35 % ring.
- **Text:** the placeholder uses `text-secondary`. The selection uses the `selection` background and the text keeps its colour.
- **Caret:** 1 logical px wide, snapped to whole physical pixels (so 1 physical px at DPR 1, 2 at DPR 2), in `text` colour, blinking at 530 ms. The caret stays solid for 530 ms after any edit or movement.
- **IME preedit:** drawn inline with a 1-px underline in `text`. The preedit cursor is the caret.
- **Clear button** (`setClearButtonEnabled`): a 16-px circle-x in `text-secondary`, shown only when there is text.
- **Read-only:** `window` fill instead of `surface`, `border` kept, no hover change; the caret is shown only while focused.
- **Text inset:** text starts 8 px from the outer leading edge in every input-like control (line edit, spin box, editable and non-editable combo), so values line up in forms.
- **Spin buttons:** a 20-px-wide zone at the trailing edge, split into two halves. Each half gets its own `hover` / `pressed` fill as a rounded rect (radius 4) inset 2 px from the frame and 1 px from the other half. The `spin-up` / `spin-down` glyphs are drawn at 14 px, centred in each half, in `text-secondary` (`text` on hover, `text-disabled` when disabled or at the limit without wrapping).

### Checkbox / radio
- **Checkbox:** 16 × 16, radius 4, 1-px `border-strong`, `surface` fill. Hover turns the border `accent`.
  - Checked: `accent` fill with the `check` glyph (§7) in `on-accent`, stroked at 2 px instead of 1.5 (the box is small, so the mark needs the extra weight).
  - Partially checked: `accent` fill with the `indeterminate` glyph in `on-accent` at 2 px (a 9 × 2 bar including the round caps).
- **Radio:** 16 px circle, 1-px `border-strong`. Checked shows an `accent` ring of 5 px width, which leaves a 6-px `on-accent` centre.
- **Label:** 8-px gap to the indicator. The focus ring goes around the indicator only.

### Combo box (`QComboBox`)
- Looks like a push button when not editable, or like a line edit when editable. A 10-px chevron sits 10 px from the right edge. Keyboard focus draws the focus ring around the whole control in both modes (hover and pressed fills follow the push button).
- The popup is a list using elevation §4. It has 4-px inner padding, 28-px rows, radius 4 on the row highlight (`hover`), and a 14-px check mark in `accent` at the left of the current item.

### Slider (`QSlider`)
- **Groove:** 4 px thick, radius 2, `surface-sunken`. The filled part, from the minimum to the handle, is `accent`.
- **Handle:** an 18-px circle with `surface` fill, 1-px `border-strong` and a small shadow (blur 2, y 1, `shadow` @ 60 %).
  - Hover: border `accent`.
  - Pressed: a 4-px `accent` @ 20 % halo.
- **Tick marks:** 1 × 4 in `border-strong`.

### Progress bar (`QProgressBar`)
- 6 px tall, radius 3, `surface-sunken` track, `accent` chunk.
- The text appears to the right in `text-secondary` with tabular figures, sized by the widest string "100%".
- **Busy** (min == max == 0): a 30 %-wide chunk slides across in 1.4 s, ease-in-out, and loops.

### Scroll bar (`QScrollBar`)
- The track is 12 px wide and transparent. The thumb is 6 px wide (8 px on hover or drag), radius 3–4, `text` at 28 %. On hover it is 40 % and the track shows `surface-sunken`; while dragging the thumb is 52 %.
- There are no arrow buttons.
- The minimum thumb length is 24.

### Tabs (`QTabWidget` / `QTabBar`)
- The tab bar sits on a 1-px `divider` baseline. Tabs are text-only, with 12-px padding and a height of 34.
- A regular tab widget uses the bar's natural width up to the available space. Kestrel aligns the bar to the leading edge on Linux and Windows and centres it on macOS. The baseline continues across the page width. Document-mode tab widgets use the full available width.
- Selected tab: `text`, semibold, with a 2-px `accent` indicator on the baseline that is 4 px shorter than the tab at each end and has a radius of 1.
- Other tabs use `text-secondary`. On hover a tab turns `text` and gets an `accent-soft` pill behind it, radius 6, inset 4.
- Close buttons are 16-px x icons that appear on hover or when the tab is selected.

### Group box (`QGroupBox`)
The title is 13 px semibold, placed above the frame rather than notched into the border. Below it sits a frame with radius 8, a 1-px `divider` border and no fill. Content padding is 12. A checkable group box draws a checkbox before the title.

### Frames (`QFrame`)
- `Box` and `Panel` shapes: 1-px `border`, radius 6.
- `HLine` and `VLine`: 1-px `divider`.
- `StyledPanel`: same as `Box`.
- Sunken and raised shadows are ignored on purpose: the look is flat.

### Lists, trees and tables (items)
- Rows are 28 px tall. Text is padded 8 px on the left.
- Hover rows get `hover`. Selected rows get `accent-soft` with `text` (not inverted). When the view has focus, the selected row also gets a 2-px `accent` bar at its left, inset 4 vertically, radius 1.
- Tree branch indicators are 10-px chevrons in `text-secondary`, rotated 90° when expanded, and indentation is 20 px.
- Table grid lines use `divider`. The header is `window`-coloured, semibold, 30 px tall, with a 1-px bottom `divider`.

### Menu (`QMenu`) and menu bar
- **Menu:** elevation §4, radius 8, 4-px padding, minimum width 180.
  - Items are 28 px tall, radius 4, with 12-px padding. The highlighted item uses `hover` (not accent).
  - Shortcuts are right-aligned in `text-secondary`. The submenu chevron is 10 px.
  - Separators are a 1-px `divider` with a 4-px vertical margin.
  - Checkable items show a 14-px check in `accent` inside a 20-px left gutter.
- **Menu bar:** `window` background. Items have 10-px padding and a 4-px vertical inset, radius 6. An open item uses `pressed`.

### Tooltip
`tooltip-bg`, radius 4, 6 × 8 padding, 12 px text, maximum width 360 with word wrap. It appears after 700 ms, has no shadow, and is offset 16 px below the cursor.

### Dialog / message box
- Buttons are right-aligned. The order follows the platform: Windows and Linux put OK before Cancel; macOS puts Cancel before OK.
- The primary button uses the default style.
- A `QMessageBox` icon is a 32-px vector glyph:
  - information: `accent` circle with an "i"
  - warning: `warning` triangle with "!"
  - critical: `danger` circle with "×"
  - question: `accent` circle with "?"

### Status bar, tool bar and splitter
- **Status bar:** 26 px tall, `window` background, 1-px top `divider`, `text-secondary` 12-px text.
- **Tool bar:** 40 px tall, `window` background, holding tool buttons. Separators are 1 × 20 `divider` lines.
- **Splitter handle:** 6 px wide with an invisible line. On hover it shows a 2-px `accent` @ 50 % line in the centre.


### Drag and drop

- Between rows, paint a 2-px accent line with a 4-px accent circle at the
  leading end. For an on-item target, paint a 1-px accent outline with a
  4-px corner radius.
- In text editors, paint an accent drop caret 1 logical pixel wide at the
  insertion position.
- Composite a supplied drag pixmap at 80% opacity relative to its hotspot
  in the window under the pointer.

### Tool box (`QToolBox`)
Each header is 40 px tall with a leading icon and label, and a trailing 10 px
chevron. Page content starts at the corresponding title's leading edge, 12 px
from the edge plus the icon width and an 8 px gap when an icon is present. A
1 px `divider` runs along the top of each header after the first. Headers are
transparent at rest. Flat-button fills provide hover and press feedback. The
open page turns its chevron 90° over 120 ms and the other page bodies collapse.
The layout mirrors in RTL.

### Colour dialog (`QColorDialog`)
Hue and Opacity labels share one column and their slider tracks share both
horizontal endpoints. Hue shows the full spectrum and Opacity shows a
transparent-to-current-colour gradient over an 8 px checkerboard. Both tracks
mirror in RTL and use the standard slider knob.

### Progress dialog (`QProgressDialog`)
The operation label wraps over a Kestrel progress bar. Cancel occupies the trailing
footer, with the standard dialog margins and spacing.

### Splash screen (`QSplashScreen`)
The supplied pixmap sets the window size. A frameless surface holds its status
message with an 8 px inset in the requested alignment and color.

### LCD number (`QLCDNumber`)
Rounded vector segments use WindowText by default and accept the foreground
palette role. Digits align at the trailing edge of the numeric display. The
point may occupy a cell or sit between digits. The digit 1 uses the right-hand
segments at the standard cell width, with a narrow break between them.

### Command link (`QCommandLinkButton`)
A 16 px accent arrow sits at the leading edge. A semibold title and secondary
description form two lines. Optional icons take the arrow's place. Flat-button
fills apply on hover and press, and the default action uses the accent fill.

### Key sequence edit (`QKeySequenceEdit`)
Use the 32 px line-edit chrome and native shortcut notation. The empty editor
displays “Press shortcut” in the placeholder palette role.

### Font combo box (`QFontComboBox`)
Use the editable combo frame and virtualized popup. Each visible family name
is painted using that family's typeface with the standard 28 px row height.

### Error message (`QErrorMessage`)
A wrapped message sits above the “Show this message again” checkbox.
The standard default confirmation button closes or advances the dialog.

### Wizard (`QWizard` / `QWizardPage`)
Use a 15 px semibold title, secondary subtitle, and a standard dialog footer.
The optional leading list highlights the current title in accent and semibold.
Page contents use the same layout metrics as the rest of the toolkit.

### Rubber band (`QRubberBand`)
A 1 px accent outline surrounds a 12% accent fill and a 2 px corner radius.
The line shape uses a centered 1 px accent stroke.

### Desktop and tray (`QDesktopWidget` / `QSystemTrayIcon`)
Desktop accessors provide screen geometry without visible chrome. SDL tray
objects store requested state and have no Kestrel-rendered surface.

### Context help (`QWhatsThis`)
Use the tooltip palette and typography with rich text, 6 × 8 px padding, and
a 320 px maximum width.

### Focus frame (`QFocusFrame`)
Follow the target's Kestrel focus-ring path using the 2 px ring and 1 px exterior
offset. An already visible keyboard ring supplies the same outline.

### Graphics View

- Default shape-item paint keeps the item's pen and fill. A selected item
  has a solid 1-px accent outline 2 px outside its bounds.
- The rubber band has a 1-px accent outline and a 12% accent fill in both
  themes. Embedded widgets keep their own control style and focus treatment.

Framed graphics widgets use the scene palette and dock title typography.
The title and frame margins use Window. A 1 px outline uses Dark when active
and Midlight when inactive. A 1 px Midlight divider separates the title from
the content. The active title uses semibold WindowText and the inactive title
uses regular PlaceholderText. A trailing Kestrel close glyph follows the window
flags and mirrors in RTL. Drag the title to move the window and the frame edges
to resize it. Graphics View stylesheet colors and font declarations can
override the frame's palette and typography.

### Document windows (`QMdiArea` / `QMdiSubWindow`)
The workspace tints `window` by 4%, darker in the light theme and lighter in the dark theme.
One 1 px outline with an 8 px radius encloses the document and its 28 px
`window` title bar. A 1 px `divider` separates the title bar from the document.
Active windows use the `border-strong` outline (palette Dark) and semibold
window text. Inactive windows use the `divider` outline and `text-secondary`
title. Title bar glyphs use `text-secondary`.
Title bar buttons are 24 px square with a radius of 6, and use `hover` and `pressed`.
Maximized windows use a 24 px title strip. Minimized windows sit on the bottom shelf.
Tabbed mode uses the document tab bar. SDL internal windows have no shadow.

### Undo history and column browser (`QUndoView` / `QColumnView`)
Both reuse the standard list row treatment. The undo history starts with an initial position and can mark
the clean position with an icon. The column browser uses 200 px columns by default, a 1 px `divider` between
columns, and 10 px trailing chevrons for items with children.

### Date and time editors (`QDateTimeEdit`, `QDateEdit`, `QTimeEdit`)
Date and time editors share spin-box geometry and tokens. The inline text selection follows the current
section. A calendar popup replaces the stepper with a trailing 24 px button carrying the 10 px
down chevron. The popup uses a 1 px outline on SDL.

### Calendar (`QCalendarWidget`)
The preferred month grid uses 32 px square cells. The selected day uses a radius-6 `accent` fill and
`on-accent` text. Today has a 1 px `accent` ring. Adjacent-month dates use `text-secondary` at 45%
opacity, and dates outside the range use `text-disabled`. Weekends follow the same day styling.
The navigation bar uses `window` with a 1 px `divider` below the month and year controls. Optional
ISO week numbers and weekday names use secondary text.

### SVG and movie previews

SVG widgets and movie labels use their artwork as the content. They add no
control chrome and preserve the artwork's colors in light and dark themes.
A movie label uses its normal content alignment or fits the available area
when scaled contents are enabled. Media controls use the standard 32 px
Kestrel buttons and inputs.

### Printing

The print dialog uses one field column, including the paired page-range inputs,
and the standard dialog footer. Print and Page Setup display margins in whole
millimetres and keep the stored precision of unedited fields.
The setup dialog previews the sheet and outlines the printable area with a
dashed accent line.

Print preview uses 32 px auto-raise buttons with 20 px glyphs and 1 × 20 px
`divider` lines between toolbar groups. The pressed and checked treatments match
other Kestrel tool buttons. White paper has a
1 px `divider` outline and no shadow. The backdrop is `window` darkened
by 8%, with 24 px gaps around and between sheets.

### OpenGL surfaces

A GL widget or window presents the application's framebuffer colors and adds
no control chrome. Widget backgrounds and overlapping controls use their
normal Kestrel or stylesheet styling. Use standard control styles for any
controls that operate on the GL content.

## 7. Iconography
Built-in glyphs (check, chevrons, close, arrows, message-box icons, spin up and down, clear) are `QPainterPath` definitions drawn at a 1.5-px stroke with round caps and joins on a 16-px grid, scaled for other sizes. Bitmap assets are not used.

The geometry is fixed in `src/kestrelui/gui/glyphs.py` (`GLYPHS`), which is the single source; the style builds `QPainterPath`s from it and caches them per size. Usage:

- `check` / `indeterminate`: checkbox (on-accent inside the accent box), checked menu items, checkable list items.
- `chevron-down`: combo box arrow, collapsed→expanded tree branch (`chevron-right` when collapsed), menu-button indicator. `chevron-right`: submenu indicator (mirrored to `chevron-left` in RTL). `chevron-up`/`-down` at 10 px: header sort indicators.
- `spin-up` / `spin-down`: spin-box buttons (smaller on purpose, as each button is half the control height).
- `close`: closable tabs, dialog-less close affordances. `clear`: line-edit clear button (`FG@45` disc with the X cut out in `BG`).
- `arrow-*`: scroll-bar arrow buttons are not drawn (Kestrel scroll bars have none); arrows are for tool buttons (`Qt.UpArrow` etc.) and tab-bar scroll buttons.
- `info` / `warning` / `critical` / `question`: `QMessageBox` standard icons at 32 px, and `QStyle.SP_MessageBox*` pixmaps.
- `grip`: `QSizeGrip`. `more`: overflow buttons (tool-bar extension).

A rendered preview of every glyph at 16/24/32 px in both themes is `docs/glyphs-preview.png`.
