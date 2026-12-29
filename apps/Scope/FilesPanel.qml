import QtQuick 6.9  // per-corner radii (6.7), Flickable.acceptedButtons (6.9)
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "Theme/tag_chips.js" as TagChips
import "js/Brand.js" as Brand
import "Theme/tag_chip_style.js" as TagChipStyle
import "Theme/panel_colors.js" as PanelColors
import "js/DropUtils.js" as DropUtils
import "js/FormatUtils.js" as FormatUtils

Rectangle { // Files panel
    id: root
    property var itemsModel: null
    property real embryoOpacity: 0.4  // as FolderBrowser's
    property int baseFont: 14
    property color text
    property color textMuted
    property color panelAlt
    property color pillBorder
    // The middle, where the files lie: a colour of each scheme. The project's colour shows through
    // it.
    property color centerColor
    property real centerTintMix: 0.52
    property color fileSelectionFill
    property color fileSelectionBorder
    property color selectionBoxFill
    property color selectionBoxBorder
    property color itemFillColor
    property color itemBorderColor
    property color smallButtonBg
    property color smallButtonBorder
    property color smallButtonActiveBg
    property color smallButtonActiveBorder
    property color smallButtonText
    property color projectTint
    property color projectTintBorder
    property color uPanelTintColor: projectTint
    /// Mix für Panel-Hintergrund mit CWP-/Projektfarbe (0…1). Wird von main mit 0.65 gesetzt.
    property real uPanelTintMix: 0.65
    property real projectTintOpacity: 1.0
    property bool allowDrags: true
    property bool showFolders: false
    property var availableTags: []
    property var folderTags: []
    property var subfolderTags: []
    property var fileTags: []
    property var folderTagColors: ({})
    property var subfolderTagColors: ({})
    property var fileTagColors: ({})
    property var tagSuggestions: []
    property var selectedTags: []
    property var selectedPaths: []
    property string tagSource: "visible"
    /** Bindung an Fenster-Sprache, damit Tag-Beschriftungen bei Sprachumschaltung neu übersetzt werden. */
    property string uiLanguage: ""
    property bool isTagIndexing: false
    /// ACL filter panel (left, "set by the system"): principals of the listed folder, see
    /// ScopeApi.acl_summary. Shown only when the project has an ACLs.md.
    property bool aclPanelVisible: false
    property var aclPrincipals: []
    property int aclEntryCount: 0
    property string selectedAclPrincipal: ""
    signal aclPrincipalToggled(string id)
    /// The user may change the ACLs here ("change" on ACLs.md): right click edits a group.
    property bool aclCanEdit: false
    signal aclRoleEditRequested(string roleKey, string roleName, var rights)
    signal aclPersonEditRequested(string userKey)
    signal aclPersonAddRequested()
    /// The user is not one of the people of this project (e.g. on another computer);
    /// aclWhoChoices: whom they may say they are (admins only by hand, in Identity.md).
    property bool aclListed: true
    property var aclWhoChoices: []
    signal aclIdentityChosen(string name)
    /// Size of the listed folder from the live measurement; < 0 while unknown.
    property real folderSizeBytes: -1
    property bool folderSizeComplete: false
    /// Folder sizes of this listing were asked for (hover/click); file sizes are always shown.
    property bool folderSizesActive: false
    property bool folderSizesMeasuring: false
    /// Pointer rested on the size column head or the sidebar total: measure folder sizes.
    signal folderSizesRequested()
    /// Dwell time before hovering starts a measurement (a pointer just passing by does not).
    property int folderSizesHoverDelayMs: 300
    property real templatesBrowserWidth: 0
    property real projectsBrowserWidth: 0
    property string iconFolder: ""
    property string iconFolderOff: ""
    property string iconFolderXray: ""
    property string iconFile: ""
    property string iconGear: ""
    /// "largeIcon" (tiles) or "smallIcon" (list with right-aligned size column).
    property string itemStyle: "largeIcon"
    /// Visible list view columns (ids); the name column is always shown.
    property var listColumns: ["modified", "size"]
    readonly property int listDetailFontPx: Math.max(9, Math.round(baseFont * 0.85))
    property string sortKey: "name"
    property bool sortAscending: true

    /// Row geometry for header, rows and hover areas: { nameX, columns: [{.., x}] }, x from
    /// the start of a row's content (6 px inside the row).
    readonly property var listLayout: FormatUtils.placeListColumns(visibleListColumns, listDetailFontPx, listNameColumnWidth)

    /// The visible size column ({id, width, align, side, x}) or null when hidden.
    readonly property var sizeColumn: {
        for (var i = 0; i < listLayout.columns.length; i++) {
            if (listLayout.columns[i].id === "size") return listLayout.columns[i]
        }
        return null
    }

    // Name column: as wide as the longest name, so the other columns move up to the
    // names instead of sitting at the far right; at least 12 em, and narrow enough for
    // all columns to fit (long names are then elided).
    property real longestNameWidth: 0
    property int _measuredNameCount: 0
    readonly property int listNameColumnWidth: {
        var minimum = 12 * baseFont
        var available = filesGrid.width - gridSpacing - 12
            - FormatUtils.sideWidth(visibleListColumns, "left", listDetailFontPx)
            - FormatUtils.sideWidth(visibleListColumns, "right", listDetailFontPx)
        var wanted = longestNameWidth + iconSizeSmall + 30
        return Math.round(Math.max(minimum, Math.min(wanted, available)))
    }

    FontMetrics {
        id: nameMetrics
        font.pixelSize: root.baseFont
    }

    /// Track the widest name incrementally as rows are appended (the model fills in chunks).
    function measureNames() {
        var model = itemsModel
        if (!model) return
        if (model.count < _measuredNameCount) {
            longestNameWidth = 0
            _measuredNameCount = 0
        }
        var widest = longestNameWidth
        for (var i = _measuredNameCount; i < model.count; i++) {
            widest = Math.max(widest, nameMetrics.advanceWidth(String(model.get(i).name || "")))
        }
        longestNameWidth = widest
        _measuredNameCount = model.count
    }

    Connections {
        target: root.itemsModel
        function onCountChanged() { root.measureNames() }
    }

    function sortArrow(key) {
        return sortKey === key ? (sortAscending ? " ▲" : " ▼") : ""
    }
    readonly property var visibleListColumns: FormatUtils.visibleListColumns(listColumns, listDetailFontPx)

    function listColumnTitle(id) {
        if (id === "size") return qsTr("Size")
        if (id === "modified") return qsTr("Modified")
        if (id === "type") return qsTr("Type")
        if (id === "tags") return qsTr("Tags")
        if (id === "accessed") return qsTr("Access")
        if (id === "permissions") return qsTr("Permissions")
        if (id === "owner") return qsTr("Owner")
        if (id === "group") return qsTr("Group")
        return id
    }

    function toggleListColumn(id) {
        var next = []
        for (var i = 0; i < FormatUtils.LIST_COLUMNS.length; i++) {
            var colId = FormatUtils.LIST_COLUMNS[i].id
            var on = listColumns.indexOf(colId) !== -1
            if (colId === id) on = !on
            if (on) next.push(colId)
        }
        listColumnsChangeRequested(next)
    }
    /// Folder currently listed (may be an unborn embryo); target for drops on free panel space.
    property string currentPath: ""
    signal folderActivated(string name)
    /// Unified navigation intent (double-click = CWD+CTD). gesture: "double", source: "filesPanel".
    signal navigationRequested(string path, string gesture, string source)
    signal fileActivated(string name)
    signal openSettingsFolder()
    signal leaveSettingsFolder()
    signal createProject()
    /// Context menu on one folder: make it a project, or an ordinary folder again.
    signal createProjectAtRequested(string path)
    signal removeProjectAtRequested(string path)
    /// What the context menu offers for a folder: "create", "remove" or "" (set by the window).
    property var projectActionFor: function(path) { return "" }
    property string contextProjectAction: ""
    /// Context menu on one Markdown file: build it as PDF, Word, slides ... (seiton render).
    /// The formats offered grow with the document (render.offers; set by the window).
    signal renderRequested(string path, string fmt)
    property var renderOffersFor: function(path) { return [] }
    /// While something is being made (Pandoc takes seconds): said at the bottom, with a spinner.
    property string busyText: ""
    property var contextRenderOffers: []
    /// The offers by kind (core/render.py OFFER_GROUPS, decided 2026-12-10): "print" (the PDF),
    /// "text" (edited further: Word, LibreOffice, web page), "transform" (slides ...), a submenu
    /// each. Without groups everything is under "Edit further as".
    property var renderGroups: ({})
    function renderOffersIn(group) {
        var groups = renderGroups || {}
        var known = Object.keys(groups).length > 0
        return contextRenderOffers.filter(function(fmt) {
            return known ? (groups[group] || []).indexOf(fmt) >= 0 : group === "text"
        })
    }
    /// The printers a note can be printed on as Pandoc's PDF ({name, label}).
    signal printRequested(string path, string printer)
    property var printers: []
    /// A built file out of date: its source and format, to build it again.
    property string contextRenderAgainSource: ""
    property string contextRenderAgainFormat: ""
    function renderFormatName(fmt) {
        if (fmt === "pdf") return qsTr("PDF")
        if (fmt === "docx") return qsTr("Word document")
        if (fmt === "pptx") return qsTr("PowerPoint")
        if (fmt === "odt") return qsTr("LibreOffice text")
        if (fmt === "odp") return qsTr("LibreOffice presentation")
        if (fmt === "html") return qsTr("Web page")
        if (fmt === "slides") return qsTr("Slides")
        if (fmt === "epub") return qsTr("E-book (EPUB)")
        if (fmt === "email") return qsTr("E-mail")
        if (fmt === "email_pdf") return qsTr("E-mail with PDF")
        return fmt
    }
    /// "← Bericht.md" behind a built file's name.
    function builtNote(row) {
        if (!row || !row.builtFrom) return ""
        if (row.builtLost) return qsTr("← %1, which is gone").arg(row.builtFrom)
        if (row.builtStale) return qsTr("← %1, out of date").arg(row.builtFrom)
        return "← " + row.builtFrom
    }
    signal createSettingsAndEnter()
    signal xrayClicked()
    /// X-ray view on (button highlighted); see visibleCapacity.
    property bool xrayActive: false
    /// Entries the list shows without a scrollbar: the x-ray view's budget (core/xray.py).
    readonly property int visibleCapacity: {
        if (filesGrid.width <= 0 || filesGrid.height <= 0) return 0
        var columns = itemStyle === "largeIcon" ? Math.max(1, Math.floor(filesGrid.width / filesGrid.cellWidth)) : 1
        return columns * Math.max(1, Math.floor(filesGrid.height / filesGrid.cellHeight))
    }
    /// Side panel button: switch between tiles and list.
    signal itemStyleToggleRequested()
    /// Entries in the trash of the shown project (that the user may see); 0 hides the button.
    property int trashCount: 0
    signal trashRequested()
    /// Header context menu: new set of visible list columns (ids, see FormatUtils.LIST_COLUMNS).
    signal listColumnsChangeRequested(var columns)
    /// Header click: sort by this key ("name", "modified", "size"); main flips the direction.
    signal sortRequested(string key)
    property bool showLeaveSettingsButton: false
    /// Folder the P-Button turns into a project ("" = button off), chosen by the window.
    property string projectCreateTarget: ""
    readonly property bool canCreateProject: projectCreateTarget.length > 0
    /// Project the button turns back into a folder (crossed-out P); "" = not offered.
    property string projectRemoveTarget: ""
    readonly property bool canRemoveProject: !canCreateProject && projectRemoveTarget.length > 0
    signal removeProject()
    property bool hasSettingsDirInCwp: false
    /** Farbe für den P-Button wenn CWD nicht in einem Projekt liegt (Wurzelprojekt-Farbe). */
    property color pButtonActiveColor

    property int compactButtonHeight: 32
    property int largeButtonHeight: 88
    property int largeButtonPadding: 6
    property int iconSizeSmall: 24
    property int iconSizeLarge: 64
    property int smallIconSize: Math.round(compactButtonHeight * 0.6)
    property int topRightButtonSize: Math.max(24, Math.round(Math.max(compactButtonHeight, 32) * 0.85))
    property int gridSpacing: 8
    /** Rahmen um das runde Panel (Hintergrund sichtbar). Halbiert für schlankeren Rahmen. */
    property int filesPanelFrameMargin: 8
    property int filesPanelFrameMarginRight: 5
    /** Zusätzlicher Innenabstand des Grids zum Panel. */
    property int filesPanelContentPadding: 4
    property int prefetchThreshold: 200
    property int chipRadiusMedium: TagChips.CHIP_RADIUS_MEDIUM
    property int tagChipRadius: TagChips.TAG_CHIP_RADIUS
    property int tagChipMinHeight: TagChips.TAG_CHIP_MIN_HEIGHT
    property real tagChipHeightFactor: TagChips.TAG_CHIP_HEIGHT_FACTOR
    property real tagChipSelectedFillAlpha: TagChips.TAG_CHIP_SELECTED_FILL_ALPHA
    property real tagChipIdleFillAlpha: TagChips.TAG_CHIP_IDLE_FILL_ALPHA
    property real tagChipSelectedBorderAlpha: TagChips.TAG_CHIP_SELECTED_BORDER_ALPHA
    property real tagChipIdleBorderAlpha: TagChips.TAG_CHIP_IDLE_BORDER_ALPHA
    property real tagFilterIdleBgAlpha: TagChips.TAG_FILTER_IDLE_BG_ALPHA
    property int tagChipLeftRadius: TagChipStyle.CHIP_LEFT_RADIUS
    property int tagChipRightRadius: TagChipStyle.CHIP_RIGHT_RADIUS
    property int tagChipPadV: TagChipStyle.CHIP_PADDING_V
    property int tagChipPadH: TagChipStyle.CHIP_PADDING_H
    property int tagChipMargin: TagChipStyle.CHIP_MARGIN
    // Explicit chip sizing for PostFix-like proportions (independent from compact buttons).
    property int tagChipHeightPx: Math.max(18, Math.round(baseFont * 1.25))
    property int tagChipFontPx: Math.max(9, Math.round(baseFont * 0.74))
    property int tagSectionLabelPx: Math.max(9, Math.round(baseFont * 0.74))
    property int tagInputHeightPx: Math.max(tagChipHeightPx, 22)
    property int sidePanelInnerMargin: 8
    property int sidePanelButtonSpacing: 6
    readonly property int sidePanelDesiredInnerWidth: (2 * topRightButtonSize) + sidePanelButtonSpacing
    readonly property int sidePanelDesiredWidth: sidePanelDesiredInnerWidth + (2 * sidePanelInnerMargin)
    readonly property string longestTagForMeasure: {
        var folder = root.folderTags || []
        var file = (root.subfolderTags || []).concat(root.fileTags || [])
        var best = ""
        for (var i = 0; i < folder.length; i++) {
            var t = String(folder[i])
            if (t.length > best.length) best = t
        }
        for (var j = 0; j < file.length; j++) {
            var u = String(file[j])
            if (u.length > best.length) best = u
        }
        return best
    }
    // uPanelTintColor kommt gebunden aus main (filesPanelTintColor): the frame has the colour of the
    // current folder's tab.
    readonly property color filesCenterColor: PanelColors.uPanelColor(true, centerColor, uPanelTintColor, centerTintMix)

    radius: 0
    color: root.uPanelTintColor
    border.width: 0
    implicitWidth: 280
    implicitHeight: 200

    signal requestMore()
    signal filterChanged(bool showFolders)
    signal tagToggled(string tag)
    signal requestTagSourceChange(string source)
    signal addFolderTagRequested(string tag)
    signal removeFolderTagRequested(string tag)
    signal folderTagColorRequested(string tag, string color)
    signal itemActivated(string path, bool ctrlPressed, bool shiftPressed)
    signal selectionBoxApplied(var paths, bool additive)
    signal emptyAreaClicked()
    signal moveEntriesRequested(string payload, string targetDir)
    signal createNoteRequested()
    signal createFolderRequested(string basePath)
    signal moveSelectedIntoNewFolderRequested(var sourcePaths)
    signal renameRequested(var paths)
    signal deleteRequested(var paths)
    signal selectAllRequested()
    /// Copy (cut false) or cut (true) the selection into the Clipboard; paste the next batch
    /// (again: the same once more); duplicate; undo (FileOps.qml).
    signal copyRequested(bool cut)
    signal pasteRequested(bool again)
    signal duplicateRequested()
    signal propertiesRequested(string path)
    signal undoRequested()
    signal openRequested(string path)
    signal openWithRequested(string path)

    onShowFoldersChanged: filterChanged(showFolders)
    property string folderTagColorTarget: ""

    /// Keeps the ghost image of the dragged item alive for the duration of a drag.
    property var fileDragGrabResult: null

    /// Start a file drag for the item under the press (scene coordinates).
    /// Payload, size and look are copied into fileDragProxy, so the drag no longer
    /// depends on the delegate.
    function beginFileDrag(scenePress) {
        var press = filesGrid.contentItem.mapFromItem(null, scenePress.x, scenePress.y)
        var gridX = press.x
        var gridY = press.y
        var idx = filesGrid.indexAt(gridX, gridY)
        var item = idx >= 0 ? filesGrid.itemAtIndex(idx) : null
        if (!item || !item.canDrag) return
        var localX = gridX - item.x
        var localY = gridY - item.y
        if (!item.hitAcceptsPoint(localX, localY)) return
        var payload = selectedPayloadFor(item.itemPath, item.selected)
        if (payload.length === 0) return
        fileDragProxy.dragPayload = payload
        fileDragProxy.width = item.width
        fileDragProxy.height = item.height
        fileDragProxy.Drag.hotSpot.x = localX
        fileDragProxy.Drag.hotSpot.y = localY
        fileDragProxy.ghostSource = ""
        item.grabToImage(function(result) {
            root.fileDragGrabResult = result
            if (fileDragProxy.Drag.active) fileDragProxy.ghostSource = result.url
        })
        moveFileDrag(scenePress)
        fileDragProxy.Drag.active = true
    }

    /// Out of the window with it: from here on it is the desktop's drag, so another Scope beside
    /// this one (the Headline's "Open in Scope", 2026-12-27) or another program can take it.
    /// The one who takes it moves it; this list follows what changed in its folder.
    function handOutFileDrag() {
        var uris = DropUtils.payloadUris(fileDragProxy.dragPayload)
        var picture = fileDragProxy.ghostSource
        endFileDrag(false)
        if (uris.length === 0) return
        fileDragOut.Drag.imageSource = picture
        fileDragOut.uris = uris
        fileDragOut.Drag.active = true  // runs until dropped or given up
        fileDragOut.Drag.active = false
        fileDragOut.uris = []
    }

    function moveFileDrag(scenePos) {
        if (!fileDragProxy.parent) return
        var overlay = fileDragProxy.parent
        if (fileDragProxy.Drag.active && (scenePos.x < 0 || scenePos.y < 0
                || scenePos.x >= overlay.width || scenePos.y >= overlay.height)) {
            handOutFileDrag()
            return
        }
        var p = fileDragProxy.parent.mapFromItem(null, scenePos.x, scenePos.y)
        fileDragProxy.x = p.x - fileDragProxy.Drag.hotSpot.x
        fileDragProxy.y = p.y - fileDragProxy.Drag.hotSpot.y
    }

    function endFileDrag(dropIt) {
        if (fileDragProxy.Drag.active) {
            if (dropIt) {
                fileDragProxy.Drag.drop()
            } else {
                fileDragProxy.Drag.cancel()
            }
            fileDragProxy.Drag.active = false
        }
        fileDragProxy.dragPayload = ""
        fileDragProxy.ghostSource = ""
        fileDragGrabResult = null
    }

    // --- keys in the list (Designdocument File browser.md, step 1) -------------------------
    /// The entry the arrow keys go on from: the last one clicked or reached by key.
    property string keyCursorPath: ""
    property string typedPrefix: ""

    // Filter while typing ("Designdocument File browser.md", step 4): Ctrl+F opens the field
    // over the list; the window narrows its entries to what is typed (nameFilterEdited).
    property bool nameFilterOpen: false
    property string nameFilter: ""
    signal nameFilterEdited(string text)

    // Preview pane (F7, step 4): what the window found of the selected entry.
    property bool previewOpen: false
    property var preview: ({})
    property bool previewLoading: false
    property int previewWidth: 360
    signal previewWidthEdited(int width)
    signal previewToggleRequested()

    function openNameFilter() {
        nameFilterOpen = true
        nameFilterField.forceActiveFocus()
        nameFilterField.selectAll()
    }

    function closeNameFilter() {
        nameFilterOpen = false
        if (nameFilterField.text.length > 0) {
            nameFilterField.text = ""
            nameFilterEdited("")
        }
        filesGrid.forceActiveFocus()
    }

    // The window empties the filter in a new folder: the field follows, and closes.
    onNameFilterChanged: {
        if (nameFilterField.text !== nameFilter) nameFilterField.text = nameFilter
        if (nameFilter.length === 0 && !nameFilterField.activeFocus) nameFilterOpen = false
    }

    function _pathAt(index) {
        if (!itemsModel || index < 0 || index >= itemsModel.count) return ""
        var entry = itemsModel.get(index)
        return entry && entry.path ? String(entry.path) : ""
    }

    function _indexOfPath(path) {
        if (!itemsModel || !path) return -1
        for (var i = 0; i < itemsModel.count; i++) {
            if (_pathAt(i) === path) return i
        }
        return -1
    }

    function _columns() {
        return itemStyle === "largeIcon" ? Math.max(1, Math.floor(filesGrid.width / filesGrid.cellWidth)) : 1
    }

    /// The cursor goes to index (kept inside the list); Shift selects the range from the anchor.
    function moveKeyCursor(index, shiftPressed) {
        if (!itemsModel || itemsModel.count === 0) return false
        var next = Math.max(0, Math.min(itemsModel.count - 1, index))
        var path = _pathAt(next)
        if (path.length === 0) return false
        keyCursorPath = path
        filesGrid.positionViewAtIndex(next, GridView.Contain)
        root.itemActivated(path, false, shiftPressed)
        return true
    }

    /// Arrows, Home/End, Page Up/Down and typing the start of a name.
    function handleListKey(key, text, modifiers) {
        var shift = (modifiers & Qt.ShiftModifier) !== 0
        var at = _indexOfPath(keyCursorPath)
        var columns = _columns()
        var page = Math.max(1, visibleCapacity - columns)
        if (key === Qt.Key_Right) return moveKeyCursor(at < 0 ? 0 : at + 1, shift)
        if (key === Qt.Key_Left) return moveKeyCursor(at < 0 ? 0 : at - 1, shift)
        if (key === Qt.Key_Down) return moveKeyCursor(at < 0 ? 0 : at + columns, shift)
        if (key === Qt.Key_Up) return moveKeyCursor(at < 0 ? 0 : at - columns, shift)
        if (key === Qt.Key_Home) return moveKeyCursor(0, shift)
        if (key === Qt.Key_End) return moveKeyCursor(itemsModel ? itemsModel.count - 1 : 0, shift)
        if (key === Qt.Key_PageDown) return moveKeyCursor(at < 0 ? 0 : at + page, shift)
        if (key === Qt.Key_PageUp) return moveKeyCursor(at < 0 ? 0 : at - page, shift)
        if ((modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)) === 0
                && text && text.length === 1 && text.trim().length === 1) {
            typedPrefix += text.toLowerCase()
            typedTimer.restart()
            return jumpToPrefix(typedPrefix)
        }
        return false
    }

    /// The first entry whose name starts with prefix (from the cursor on, then from the top).
    function jumpToPrefix(prefix) {
        if (!itemsModel || itemsModel.count === 0) return false
        var start = Math.max(0, _indexOfPath(keyCursorPath))
        for (var n = 0; n < itemsModel.count; n++) {
            var i = (start + n) % itemsModel.count
            var entry = itemsModel.get(i)
            if (entry && String(entry.name || "").toLowerCase().indexOf(prefix) === 0) {
                return moveKeyCursor(i, false)
            }
        }
        return true  // typed, nothing found: still taken
    }

    Timer { id: typedTimer; interval: 1000; onTriggered: root.typedPrefix = "" }

    function selectedPayloadFor(itemPath, itemIsSelected) {
        var paths = []
        if (itemIsSelected && selectedPaths && selectedPaths.length > 0) {
            for (var i = 0; i < selectedPaths.length; i++) {
                var p = selectedPaths[i]
                // Suggestions and virtual folders are not on disk: they are not dragged along (F10).
                if (p && p.length > 0 && !isPathEmbryo(p)) {
                    paths.push(p)
                }
            }
        } else if (itemPath && itemPath.length > 0) {
            paths = [itemPath]
        }
        if (paths.length <= 1) {
            return paths.length === 1 ? paths[0] : ""
        }
        return "__SCOPE_PATHS__" + JSON.stringify(paths)
    }

    function selectedFolderPaths() {
        var result = []
        if (!selectedPaths || selectedPaths.length === 0 || !itemsModel) {
            return result
        }
        for (var i = 0; i < selectedPaths.length; i++) {
            var selectedPath = String(selectedPaths[i] || "")
            if (!selectedPath) {
                continue
            }
            for (var j = 0; j < itemsModel.count; j++) {
                var entry = itemsModel.get(j)
                if (!entry) {
                    continue
                }
                var entryPath = String(entry.path || "")
                if (entryPath === selectedPath && entry.isDir) {
                    result.push(selectedPath)
                    break
                }
            }
        }
        return result
    }

    function isPathDirectory(path) {
        if (!itemsModel || !path) {
            return false
        }
        for (var i = 0; i < itemsModel.count; i++) {
            var entry = itemsModel.get(i)
            if (!entry) {
                continue
            }
            if (String(entry.path || "") === path) {
                return !!entry.isDir
            }
        }
        return false
    }

    function selectedPathsForContext(itemPath, itemIsSelected) {
        var result = []
        if (itemIsSelected && selectedPaths && selectedPaths.length > 0) {
            for (var i = 0; i < selectedPaths.length; i++) {
                var p = String(selectedPaths[i] || "")
                if (p) {
                    result.push(p)
                }
            }
            return result
        }
        if (itemPath && itemPath.length > 0) {
            result.push(itemPath)
        }
        return result
    }

    function fileOnlyPaths(paths) {
        var result = []
        for (var i = 0; i < (paths || []).length; i++) {
            var p = String(paths[i] || "")
            if (!p) {
                continue
            }
            if (!isPathDirectory(p)) {
                result.push(p)
            }
        }
        return result
    }

    property string contextTargetPath: ""
    property bool contextTargetIsDir: false
    property var contextTargetSelection: []
    property var contextTargetFileSelection: []
    property bool contextTargetIsEmbryo: false
    /// Selection without embryos (what can be renamed or deleted).
    property var contextTargetRealSelection: []

    function entryAt(path) {
        if (!itemsModel || !path) return null
        for (var i = 0; i < itemsModel.count; i++) {
            var entry = itemsModel.get(i)
            if (entry && String(entry.path || "") === path) return entry
        }
        return null
    }

    function isPathEmbryo(path) {
        if (!itemsModel || !path) return false
        for (var i = 0; i < itemsModel.count; i++) {
            var entry = itemsModel.get(i)
            // Virtual folders (sorting by date, core/filing.py) are not on disk either.
            if (entry && String(entry.path || "") === path) return !!entry.isEmbryo || !!entry.isVirtual
        }
        return false
    }

    function openItemContextMenu(itemPath, itemIsDir, itemIsSelected, mouseX, mouseY) {
        contextTargetPath = itemPath || ""
        contextTargetIsDir = !!itemIsDir
        contextTargetIsEmbryo = isPathEmbryo(contextTargetPath)
        contextTargetSelection = selectedPathsForContext(contextTargetPath, itemIsSelected)
        contextTargetFileSelection = fileOnlyPaths(contextTargetSelection)
        // Embryos and virtual folders are not on disk: they can be neither renamed nor deleted.
        var real = []
        for (var r = 0; r < contextTargetSelection.length; r++) {
            if (!isPathEmbryo(contextTargetSelection[r])) real.push(contextTargetSelection[r])
        }
        contextTargetRealSelection = real
        contextProjectAction = (contextTargetIsDir && !contextTargetIsEmbryo && contextTargetSelection.length === 1)
            ? String(projectActionFor(contextTargetPath) || "") : ""
        var single = !contextTargetIsDir && contextTargetFileSelection.length === 1
        contextRenderOffers = single ? (renderOffersFor(contextTargetPath) || []) : []
        var row = single ? entryAt(contextTargetPath) : null
        var again = row && row.builtStale && !row.builtLost && row.builtSource && row.builtFormat
        contextRenderAgainSource = again ? String(row.builtSource) : ""
        contextRenderAgainFormat = again ? String(row.builtFormat) : ""
        itemContextMenu.x = mouseX
        itemContextMenu.y = mouseY
        itemContextMenu.open()
    }

    // Rights on a chip (as in PostFix): read is an arrow out of the document ("◂" left of
    // the name), write an arrow into it ("▸" right of it); execute and change stay
    // letters on the left.
    function aclRightsLetters(rights) {
        var letters = { execute: "x", change: "c", delete: "d" }
        var out = []
        for (var i = 0; i < (rights || []).length; i++) {
            if (letters[rights[i]]) out.push(letters[rights[i]])
        }
        return out.join(" ")
    }

    /// Space between a chip's name and each arrow (px, equal on both sides).
    readonly property int aclArrowGap: 4

    function aclHas(rights, right) {
        return (rights || []).indexOf(right) !== -1
    }

    function aclRightsNames(rights) {
        var names = { read: qsTr("Read"), write: qsTr("Write"), execute: qsTr("Execute"), change: qsTr("Change rights"), delete: qsTr("Delete") }
        var out = []
        for (var i = 0; i < (rights || []).length; i++) {
            out.push(names[rights[i]] || rights[i])
        }
        return out.join(", ")
    }

    function aclChipTip(p) {
        var tip
        if (p.section === "exception") {
            tip = qsTr("No access to this folder, but to %1 of %2 entries").arg(p.count).arg(aclEntryCount)
        } else if (p.section === "locked") {
            tip = qsTr("Access to this folder, but locked out of %1 of %2 entries").arg(p.count).arg(aclEntryCount)
        } else {
            tip = qsTr("Here: %1").arg(aclRightsNames(p.rights))
        }
        if (aclCanEdit && aclRoleKey(p).length > 0) {
            tip += "\n" + qsTr("Right click: change the rights for this folder")
        }
        return tip
    }

    /// Role key of a group chip ("role:team", "locked:role:team" -> "team"); "" for people.
    function aclRoleKey(p) {
        var id = String(p.principal || p.id || "")
        return id.indexOf("role:") === 0 ? id.slice(5) : ""
    }

    function aclUserKey(p) {
        var id = String(p.principal || p.id || "")
        return id.indexOf("user:") === 0 ? id.slice(5) : ""
    }

    /// Chips of a panel section. "Ausnahmen" (exception) also holds the locked-out
    /// principals (struck through), after those with access to some entries only.
    function aclSection(section) {
        var out = []
        for (var i = 0; i < (aclPrincipals || []).length; i++) {
            var s = aclPrincipals[i].section
            if (s === section || (section === "exception" && s === "locked")) out.push(aclPrincipals[i])
        }
        return out
    }

    readonly property string longestAclNameForMeasure: {
        var best = ""
        for (var i = 0; i < (aclPrincipals || []).length; i++) {
            var n = String(aclPrincipals[i].name || "")
            if (n.length > best.length) best = n
        }
        return best
    }

    // ACL filter panel: left of the list, mirroring the tag filter on the right. Who may
    // access the listed folder on top, who may access only some of its entries below.
    // Clicking a chip shows only the entries that role or person has rights on.
    Rectangle {
        id: aclPanel
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        anchors.left: parent.left
        anchors.topMargin: 10
        anchors.bottomMargin: 10
        anchors.leftMargin: 10
        visible: root.aclPanelVisible
        width: visible ? Math.max(74, Math.min(14 * root.baseFont, aclContentWidth)) : 0
        color: "transparent"
        z: 2

        FontMetrics {
            id: aclArrowMetrics
            font.pixelSize: root.tagChipFontPx
        }
        ToolTip {
            id: aclPersonHint
            objectName: "aclPersonHint"
            timeout: 4000
            y: parent ? parent.height + 4 : 0
        }
        Text {
            id: measureAcl
            visible: false
            font.pixelSize: root.tagChipFontPx
            text: "✓ x c d  ◂ " + root.longestAclNameForMeasure + "  ▸"
        }
        readonly property int aclContentWidth: measureAcl.implicitWidth + root.tagChipPadH * 2 + 6 + (2 * root.sidePanelInnerMargin)

        Flickable {
            anchors.fill: parent
            anchors.margins: root.sidePanelInnerMargin
            contentWidth: width
            contentHeight: aclColumn.height
            clip: true

            Column {
                id: aclColumn
                width: parent.width
                spacing: 4
                readonly property bool hasSelection: root.selectedAclPrincipal.length > 0

                Repeater {
                    model: [
                        { section: "folder", title: qsTr("Access") },
                        { section: "exception", title: qsTr("Exceptions") }
                    ]
                    delegate: Column {
                        readonly property var chips: root.aclSection(modelData.section)
                        width: aclColumn.width
                        spacing: 4
                        visible: chips.length > 0
                        topPadding: index > 0 ? 6 : 0

                        Text {
                            width: parent.width
                            text: modelData.title
                            color: root.smallButtonText
                            font.pixelSize: root.tagSectionLabelPx
                            elide: Text.ElideRight
                        }

                        Repeater {
                            model: parent.chips
                            delegate: Rectangle {
                                id: aclChip
                                objectName: "aclChip"
                                readonly property bool selected: root.selectedAclPrincipal === modelData.id
                                // Same greys as PostFix's ACL sidebar: people lighter than groups.
                                readonly property color baseColor: modelData.kind === "user" ? "#d6d6d6" : "#b5b5b5"
                                x: root.tagChipMargin
                                width: Math.max(20, aclColumn.width - (2 * root.tagChipMargin))
                                height: root.tagChipHeightPx
                                radius: root.tagChipRightRadius
                                color: baseColor
                                // Others are dimmed while one is selected (their texts).
                                readonly property real textOpacity: aclColumn.hasSelection && !selected ? 0.55 : 1.0
                                border.width: selected || aclChipMouse.containsMouse ? 2 : 1
                                border.color: selected
                                    ? Qt.rgba(0, 0, 0, TagChipStyle.CHIP_BORDER_HOVER_ALPHA)
                                    : Qt.rgba(0, 0, 0, TagChipStyle.CHIP_BORDER_IDLE_ALPHA)

                                // Mirrored to the tags on the right: rounded left edge, square right
                                // edge towards the list.
                                topRightRadius: 0
                                bottomRightRadius: 0

                                Text {
                                    id: aclRightsText
                                    anchors.verticalCenter: parent.verticalCenter
                                    anchors.left: parent.left
                                    anchors.leftMargin: root.tagChipPadH
                                    // x/c here; for exceptions the number of entries (with or, struck
                                    // through, without access) instead.
                                    text: (aclChip.selected ? "✓ " : "") + (modelData.section === "folder"
                                        ? root.aclRightsLetters(modelData.rights)
                                        : String(modelData.count))
                                    color: "#555555"
                                    opacity: aclChip.textOpacity
                                    font.pixelSize: Math.max(8, root.tagChipFontPx - 1)
                                }
                                // Arrows sit aclArrowGap from the name on both sides; the write
                                // slot stays when empty, so names line up.
                                Text {
                                    id: aclReadArrow
                                    anchors.verticalCenter: parent.verticalCenter
                                    anchors.right: aclNameText.left
                                    anchors.rightMargin: root.aclArrowGap
                                    text: root.aclHas(modelData.rights, "read") ? "◂" : ""
                                    color: "#333333"
                                    opacity: aclChip.textOpacity
                                    font.pixelSize: root.tagChipFontPx
                                }
                                Text {
                                    id: aclNameText
                                    anchors.verticalCenter: parent.verticalCenter
                                    anchors.right: aclWriteArrow.left
                                    anchors.rightMargin: root.aclArrowGap
                                    // As wide as the name, elided only when the chip is too narrow.
                                    width: Math.max(0, Math.min(implicitWidth, aclWriteArrow.x - root.aclArrowGap
                                        - (aclRightsText.x + aclRightsText.width + 6 + aclArrowMetrics.advanceWidth("◂") + root.aclArrowGap)))
                                    text: modelData.name
                                    color: "#333333"
                                    opacity: aclChip.textOpacity
                                    font.pixelSize: root.tagChipFontPx
                                    // Struck through: rights taken away for some entries here.
                                    font.strikeout: modelData.section === "locked"
                                    elide: Text.ElideLeft
                                    horizontalAlignment: Text.AlignRight
                                }
                                Text {
                                    id: aclWriteArrow
                                    anchors.verticalCenter: parent.verticalCenter
                                    anchors.right: parent.right
                                    anchors.rightMargin: root.tagChipPadH
                                    width: Math.ceil(aclArrowMetrics.advanceWidth("▸"))
                                    text: root.aclHas(modelData.rights, "write") ? "▸" : ""
                                    color: "#333333"
                                    opacity: aclChip.textOpacity
                                    font.pixelSize: root.tagChipFontPx
                                    horizontalAlignment: Text.AlignRight
                                }
                                MouseArea {
                                    id: aclChipMouse
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                                    onClicked: function(mouse) {
                                        // Left click filters; right click edits a group's rights or
                                        // a person's groups (only for users who may change the ACLs).
                                        if (mouse.button === Qt.RightButton) {
                                            var key = root.aclRoleKey(modelData)
                                            var userKey = root.aclUserKey(modelData)
                                            if (userKey.length > 0 && root.aclCanEdit) {
                                                root.aclPersonEditRequested(userKey)
                                            } else if (key.length === 0) {
                                                // People have no rules of their own: say where
                                                // their rights come from instead of doing nothing.
                                                aclPersonHint.parent = aclChip
                                                aclPersonHint.text = qsTr("People get their rights through their groups.")
                                                aclPersonHint.open()
                                            } else if (root.aclCanEdit) {
                                                root.aclRoleEditRequested(key, modelData.name,
                                                    modelData.section === "folder" ? modelData.rights : [])
                                            }
                                            return
                                        }
                                        root.aclPrincipalToggled(modelData.id)
                                    }
                                }
                                ToolTip.visible: aclChipMouse.containsMouse
                                ToolTip.delay: 600
                                ToolTip.text: root.aclChipTip(modelData)
                            }
                        }
                    }
                }

                // Add a person to "# Users" (only for users who may change the ACLs).
                Text {
                    objectName: "aclAddPerson"
                    visible: root.aclCanEdit
                    x: root.tagChipMargin
                    topPadding: 6
                    text: "+ " + qsTr("Person")
                    color: root.smallButtonText
                    font.pixelSize: root.tagSectionLabelPx
                    font.underline: aclAddPersonMouse.containsMouse
                    MouseArea {
                        id: aclAddPersonMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.aclPersonAddRequested()
                    }
                    ToolTip.visible: aclAddPersonMouse.containsMouse
                    ToolTip.delay: 600
                    ToolTip.text: qsTr("Add a person and choose their groups")
                }

                // Not one of the people here: a quiet hint, no dialog in the way.
                Column {
                    objectName: "aclNotListed"
                    visible: !root.aclListed
                    x: root.tagChipMargin
                    width: aclColumn.width - 2 * root.tagChipMargin
                    topPadding: 6
                    spacing: 2
                    Text {
                        width: parent.width
                        text: qsTr("You are not listed in this project.")
                        color: root.smallButtonText
                        font.pixelSize: root.tagSectionLabelPx
                        wrapMode: Text.WordWrap
                        ToolTip.visible: aclNotListedMouse.containsMouse
                        ToolTip.delay: 600
                        ToolTip.text: qsTr("People who may change the rights add their name to ~/.config/%1/Identity.md themselves.").arg(Brand.CONFIG_DIR)
                        MouseArea {
                            id: aclNotListedMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            acceptedButtons: Qt.NoButton
                        }
                    }
                    Text {
                        objectName: "aclWhoAreYou"
                        visible: (root.aclWhoChoices || []).length > 0
                        text: qsTr("Who are you?")
                        color: root.smallButtonText
                        font.pixelSize: root.tagSectionLabelPx
                        font.underline: true
                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: aclWhoMenu.popup()
                        }
                    }
                }
            }
        }
    }

    Rectangle {
        id: sidePanel
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        anchors.right: parent.right
        anchors.topMargin: 10
        anchors.bottomMargin: 10
        anchors.rightMargin: 10
        width: Math.max(74, Math.max(root.sidePanelDesiredWidth, sidePanelTagContentWidth))
        radius: 0
        border.width: 0
        color: "transparent"
        z: 2

        Text {
            id: measureTag
            visible: false
            font.pixelSize: root.tagChipFontPx
            text: "  #" + root.longestTagForMeasure
        }
        readonly property int sidePanelTagContentWidth: measureTag.implicitWidth + root.tagChipPadH * 2 + 6 + 15 + (2 * root.sidePanelInnerMargin)

        Column {
            anchors.fill: parent
            anchors.margins: root.sidePanelInnerMargin
            spacing: root.sidePanelInnerMargin

            // Zeile 1: P-Button + Edit/Exit-Button
            Row {
                width: parent.width
                spacing: root.sidePanelButtonSpacing

                // P-Button: always visible; strong in the project colour when a folder can become
                // a project (the one selected, else the one shown), greyed out otherwise.
                Rectangle {
                    objectName: "pButton"
                    radius: root.chipRadiusMedium
                    width: root.topRightButtonSize
                    height: root.topRightButtonSize
                    color: root.canCreateProject ? root.pButtonActiveColor : root.smallButtonBg
                    border.color: root.canCreateProject ? root.pButtonActiveColor : root.smallButtonBorder
                    opacity: root.canCreateProject || root.canRemoveProject ? 1 : 0.5
                    // The italic "P" of the project badges on the folders.
                    Text {
                        id: pButtonLetter
                        objectName: "pButtonLetter"
                        anchors.centerIn: parent
                        text: "P"
                        color: root.canCreateProject ? "#ffffff" : root.smallButtonText
                        font.pixelSize: Math.round(root.baseFont * 0.9)
                        font.bold: true
                        font.italic: true
                        // Crossed out: the project can become an ordinary folder again. A drawn
                        // stroke over the letter only (the font's strikeout line was hardly
                        // visible), against the letter's slant.
                        Rectangle {
                            objectName: "pButtonStrike"
                            visible: root.canRemoveProject
                            anchors.centerIn: parent
                            width: pButtonLetter.contentHeight * 0.95
                            height: Math.max(2, Math.round(pButtonLetter.contentHeight * 0.12))
                            radius: height / 2
                            rotation: 45
                            color: "#d64f4f"
                        }
                    }
                    MouseArea {
                        id: pButtonMouse
                        objectName: "pButtonMouse"
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: root.canCreateProject || root.canRemoveProject ? Qt.PointingHandCursor : Qt.ArrowCursor
                        onClicked: {
                            if (root.canCreateProject) root.createProject()
                            else if (root.canRemoveProject) root.removeProject()
                        }
                    }
                    ToolTip.visible: pButtonMouse.containsMouse
                    ToolTip.delay: 600
                    ToolTip.text: root.canCreateProject
                        ? qsTr("Make “%1” a project").arg(root.projectCreateTarget.split("/").pop())
                        : root.canRemoveProject
                        ? qsTr("Make “%1” an ordinary folder again").arg(root.projectRemoveTarget.split("/").pop())
                        : qsTr("Select a folder, or open one, that is not a project yet")
                }

                // Edit-Button / Exit-Button: immer sichtbar, halbtransparent wenn kein .MyOS
                Rectangle {
                    objectName: "settingsButton"
                    width: root.topRightButtonSize
                    height: root.topRightButtonSize
                    color: "transparent"
                    border.width: 0
                    visible: !root.showLeaveSettingsButton
                    opacity: root.hasSettingsDirInCwp ? 1 : 0.5
                    Image {
                        anchors.fill: parent
                        source: root.iconGear
                        fillMode: Image.PreserveAspectFit
                        sourceSize.width: width
                        sourceSize.height: height
                    }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: root.hasSettingsDirInCwp ? root.openSettingsFolder() : root.createSettingsAndEnter()
                    }
                }

                Rectangle {
                    radius: root.chipRadiusMedium
                    width: root.topRightButtonSize
                    height: root.topRightButtonSize
                    color: root.smallButtonBg
                    border.color: root.smallButtonBorder
                    visible: root.showLeaveSettingsButton
                    Text {
                        anchors.centerIn: parent
                        text: "↑"
                        color: root.smallButtonText
                        font.pixelSize: Math.round(root.topRightButtonSize * 0.75)
                        font.bold: true
                    }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: root.leaveSettingsFolder()
                    }
                }
            }

            // Zeile 2: Ordner ein-/ausblenden + X-Ray
            Row {
                width: parent.width
                spacing: root.sidePanelButtonSpacing

                Rectangle {
                    objectName: "foldersButton"
                    width: root.topRightButtonSize
                    height: root.topRightButtonSize
                    color: "transparent"
                    border.width: 0
                    Image {
                        anchors.fill: parent
                        source: root.showFolders ? root.iconFolder : root.iconFolderOff
                        fillMode: Image.PreserveAspectFit
                        sourceSize.width: width
                        sourceSize.height: height
                    }
                    Text {
                        anchors.centerIn: parent
                        visible: root.showFolders
                        text: "X"
                        color: "#e53935"
                        font.bold: true
                        font.pixelSize: Math.max(14, Math.round(root.topRightButtonSize * 0.70))
                    }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: root.showFolders = !root.showFolders
                    }
                }

                Rectangle {
                    objectName: "xrayButton"
                    width: root.topRightButtonSize
                    height: root.topRightButtonSize
                    color: "transparent"
                    border.width: 0
                    opacity: root.xrayActive ? 1.0 : 0.5  // on: the film lit
                    ToolTip.visible: xrayMouse.containsMouse
                    ToolTip.delay: 600
                    ToolTip.text: root.xrayActive
                        ? qsTr("X-ray on: files of small folders are shown while the list fits without scrolling")
                        : qsTr("X-ray off")
                    Image {
                        anchors.fill: parent
                        source: root.iconFolderXray || root.iconFolderOff
                        fillMode: Image.PreserveAspectFit
                        sourceSize.width: width
                        sourceSize.height: height
                    }
                    MouseArea {
                        id: xrayMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        onClicked: root.xrayClicked()
                    }
                }
            }

            // Zeile 3: Kacheln/Liste umschalten (Icon zeigt die Ansicht, zu der gewechselt wird)
            Row {
                width: parent.width
                spacing: root.sidePanelButtonSpacing

                Rectangle {
                    objectName: "viewButton"
                    width: root.topRightButtonSize
                    height: root.topRightButtonSize
                    color: "transparent"
                    border.width: 0
                    Image {
                        anchors.fill: parent
                        source: root.itemStyle === "largeIcon"
                            ? Qt.resolvedUrl("Theme/icons/view_list.svg")
                            : Qt.resolvedUrl("Theme/icons/view_tiles.svg")
                        fillMode: Image.PreserveAspectFit
                        sourceSize.width: width
                        sourceSize.height: height
                    }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: root.itemStyleToggleRequested()
                    }
                }

            }

            // Zeile 3b: Vorschau-Leiste ein/aus (F7)
            Row {
                width: parent.width
                spacing: root.sidePanelButtonSpacing

                Rectangle {
                    objectName: "previewButton"
                    width: root.topRightButtonSize
                    height: root.topRightButtonSize
                    radius: 6
                    color: root.previewOpen ? root.smallButtonActiveBg : "transparent"
                    border.width: root.previewOpen ? 1 : 0
                    border.color: root.smallButtonActiveBorder
                    Image {
                        anchors.fill: parent
                        anchors.margins: 2
                        source: Qt.resolvedUrl("Theme/icons/preview.svg")
                        fillMode: Image.PreserveAspectFit
                        sourceSize.width: width
                        sourceSize.height: height
                    }
                    MouseArea {
                        id: previewButtonMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        onClicked: root.previewToggleRequested()
                    }
                    ToolTip.visible: previewButtonMouse.containsMouse
                    ToolTip.delay: 500
                    ToolTip.text: qsTr("Preview (F7)")
                }
            }

            // Zeile 4: Papierkorb des Projekts – nur solange etwas darin liegt.
            Row {
                id: trashRow
                visible: root.trashCount > 0
                width: parent.width
                spacing: root.sidePanelButtonSpacing

                Rectangle {
                    objectName: "trashButton"
                    width: root.topRightButtonSize
                    height: root.topRightButtonSize
                    color: "transparent"
                    border.width: 0
                    Image {
                        anchors.fill: parent
                        source: "image://theme/user-trash-full"
                        fillMode: Image.PreserveAspectFit
                        sourceSize.width: width
                        sourceSize.height: height
                    }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: root.trashRequested()
                    }
                    ToolTip.visible: trashButtonHover.hovered
                    ToolTip.delay: 600
                    ToolTip.text: qsTr("Trash (entries: %1)").arg(root.trashCount)
                    HoverHandler { id: trashButtonHover }
                }
            }

            Text {
                id: folderSizeLabel
                width: parent.width
                // Off: "Größe –" (hover to measure); measuring: "…" until a first value arrives.
                text: !root.folderSizesActive
                    ? qsTr("Size") + " –"
                    : (root.folderSizeBytes < 0
                        ? "…"
                        : (root.folderSizeComplete ? "" : "> ") + FormatUtils.formatBytes(root.folderSizeBytes))
                color: root.smallButtonText
                opacity: root.folderSizesActive ? 1.0 : 0.5
                font.pixelSize: root.tagSectionLabelPx
                horizontalAlignment: Text.AlignHCenter
                elide: Text.ElideRight
                MouseArea {
                    anchors.fill: parent
                    hoverEnabled: true
                    onContainsMouseChanged: {
                        if (containsMouse && !root.folderSizesActive) sidebarSizeHoverTimer.restart()
                        else sidebarSizeHoverTimer.stop()
                    }
                    onClicked: root.folderSizesRequested()
                }
                Timer {
                    id: sidebarSizeHoverTimer
                    interval: root.folderSizesHoverDelayMs
                    onTriggered: root.folderSizesRequested()
                }
            }

            Rectangle {
                width: parent.width
                height: Math.max(80, parent.height - (3 * root.topRightButtonSize) - root.sidePanelButtonSpacing - (2 * root.sidePanelInnerMargin) - 20
                    - folderSizeLabel.height - root.sidePanelInnerMargin
                    - (trashRow.visible ? root.topRightButtonSize + root.sidePanelInnerMargin : 0))
                radius: 0
                border.width: 0
                color: "transparent"
                // Always there: at least the pale tag to name (ghostFolderTag).
                visible: true

                Column {
                    anchors.fill: parent
                    spacing: 6

                    Flickable {
                        id: tagsFlick
                        width: parent.width
                        height: parent.height
                        contentWidth: width
                        contentHeight: tagsColumn.height
                        clip: true

                        Column {
                            id: tagsColumn
                            width: parent.width
                            spacing: 4

                            Text {
                                width: parent.width
                                text: (root.uiLanguage ? "" : "") + qsTr("This folder")
                                color: root.smallButtonText
                                font.pixelSize: root.tagSectionLabelPx
                                elide: Text.ElideRight
                            }

                            readonly property bool hasSelectedTags: root.selectedTags && root.selectedTags.length > 0

                            Repeater {
                                model: root.folderTags ? root.folderTags : []
                                delegate: Rectangle {
                                    property int deleteZonePx: 15
                                    property bool chipHovered: false
                                    x: root.tagChipMargin
                                    width: Math.max(20, tagsColumn.width - (2 * root.tagChipMargin))
                                    height: root.tagChipHeightPx
                                    radius: root.tagChipRightRadius
                                    readonly property string tagValue: modelData
                                    readonly property bool selected: root.selectedTags && root.selectedTags.indexOf(tagValue) !== -1
                                    readonly property bool dimmed: tagsColumn.hasSelectedTags && !selected
                                    readonly property color customTagColor: {
                                        var map = root.folderTagColors || ({})
                                        var raw = map[tagValue]
                                        return raw ? Qt.color(raw) : "transparent"
                                    }
                                    // A color never equals the string "transparent"; test its alpha instead.
                                    readonly property color baseTagColor: customTagColor.a > 0 ? customTagColor : Qt.color("#ffd54f")
                                    color: selected
                                        ? Qt.rgba(baseTagColor.r, baseTagColor.g, baseTagColor.b, 1.0)
                                        : Qt.rgba(baseTagColor.r, baseTagColor.g, baseTagColor.b, 1.0)
                                    opacity: dimmed ? 0.75 : 1.0
                                    border.width: 1
                                    border.color: selected
                                        ? Qt.rgba(0, 0, 0, TagChipStyle.CHIP_BORDER_HOVER_ALPHA)
                                        : Qt.rgba(0, 0, 0, TagChipStyle.CHIP_BORDER_IDLE_ALPHA)

                                    // Square left edge, rounded right edge.
                                    topLeftRadius: 0
                                    bottomLeftRadius: 0

                                    Text {
                                        anchors.verticalCenter: parent.verticalCenter
                                        anchors.left: parent.left
                                        anchors.leftMargin: root.tagChipPadH
                                        anchors.right: removeXBtn.left
                                        anchors.rightMargin: parent.chipHovered ? 2 : 6
                                        text: (selected ? "✓ " : "  ") + "#" + tagValue
                                        color: TagChipStyle.textColorForBg(parent.color)
                                        font.pixelSize: root.tagChipFontPx
                                        elide: Text.ElideNone
                                        horizontalAlignment: Text.AlignRight
                                    }
                                    Text {
                                        id: removeXBtn
                                        anchors.right: parent.right
                                        anchors.rightMargin: 2
                                        anchors.verticalCenter: parent.verticalCenter
                                        width: parent.chipHovered ? parent.deleteZonePx : 0
                                        text: "×"
                                        color: "#e53935"
                                        font.pixelSize: Math.round(root.tagChipFontPx * 1.2)
                                        font.bold: true
                                        horizontalAlignment: Text.AlignHCenter
                                        opacity: parent.chipHovered ? 1.0 : 0.0
                                        visible: width > 0
                                        Behavior on width { NumberAnimation { duration: 90 } }
                                        Behavior on opacity { NumberAnimation { duration: 90 } }
                                    }
                                    MouseArea {
                                        anchors.fill: parent
                                        acceptedButtons: Qt.LeftButton | Qt.RightButton
                                        hoverEnabled: true
                                        onEntered: {
                                            parent.border.width = 2
                                            parent.chipHovered = true
                                        }
                                        onExited: {
                                            parent.border.width = 1
                                            parent.chipHovered = false
                                        }
                                        onClicked: function(mouse) {
                                            var inDeleteZone = mouse.button === Qt.LeftButton
                                                && Number(mouse.x || 0) >= (parent.width - parent.deleteZonePx)
                                            if (inDeleteZone) {
                                                root.removeFolderTagRequested(parent.tagValue)
                                                return
                                            }
                                            if (mouse.button === Qt.RightButton) {
                                                var p = mapToItem(root, mouse.x, mouse.y)
                                                root.folderTagColorTarget = parent.tagValue
                                                folderTagColorMenu.x = p.x
                                                folderTagColorMenu.y = p.y
                                                folderTagColorMenu.open()
                                                return
                                            }
                                            root.tagToggled(parent.tagValue)
                                        }
                                    }
                                }
                            }

                            // A new folder tag: a pale tag without a name. A click names it (the field
                            // with its suggestions); Enter makes it a tag, and a pale one stands again.
                            Rectangle {
                                id: ghostTag
                                objectName: "ghostFolderTag"
                                property bool editing: false
                                x: root.tagChipMargin
                                width: Math.max(20, tagsColumn.width - (2 * root.tagChipMargin))
                                height: editing ? root.tagInputHeightPx : root.tagChipHeightPx
                                radius: root.tagChipRightRadius
                                topLeftRadius: 0
                                bottomLeftRadius: 0
                                color: editing ? Qt.rgba(1, 1, 1, 0.10) : Qt.color("#ffd54f")
                                opacity: editing ? 1.0 : 0.3
                                border.width: 1
                                border.color: editing
                                    ? Qt.rgba(root.smallButtonBorder.r, root.smallButtonBorder.g, root.smallButtonBorder.b, 0.45)
                                    : Qt.rgba(0, 0, 0, TagChipStyle.CHIP_BORDER_IDLE_ALPHA)
                                z: 20

                                Text {
                                    visible: !ghostTag.editing
                                    anchors.verticalCenter: parent.verticalCenter
                                    anchors.right: parent.right
                                    anchors.rightMargin: 6
                                    text: "#"
                                    color: TagChipStyle.textColorForBg(Qt.color("#ffd54f"))
                                    font.pixelSize: root.tagChipFontPx
                                }
                                MouseArea {
                                    visible: !ghostTag.editing
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    onClicked: {
                                        ghostTag.editing = true
                                        newFolderTagInput.forceActiveFocus()
                                    }
                                    ToolTip.visible: containsMouse
                                    ToolTip.delay: 600
                                    ToolTip.text: qsTr("New folder tag")
                                }

                                TextField {
                                    id: newFolderTagInput
                                    objectName: "newFolderTagInput"
                                    property bool suppressCompletion: false
                                    visible: ghostTag.editing
                                    anchors.fill: parent
                                    anchors.leftMargin: 8
                                    anchors.rightMargin: 8
                                    topPadding: 0
                                    bottomPadding: 0
                                    leftPadding: 0
                                    rightPadding: 0
                                    font.pixelSize: root.tagChipFontPx
                                    clip: true
                                    selectByMouse: true
                                    placeholderText: (root.uiLanguage ? "" : "") + qsTr("New folder tag ...")
                                    color: root.text
                                    background: Item {}
                                    onTextEdited: suppressCompletion = false
                                    onAccepted: {
                                        var value = String(text || "").trim()
                                        if (value.length > 0) {
                                            root.addFolderTagRequested(value)
                                            text = ""
                                        }
                                        suppressCompletion = true
                                        focus = false
                                        ghostTag.editing = false
                                    }
                                    onActiveFocusChanged: if (!activeFocus && text.length === 0) ghostTag.editing = false
                                }

                                Rectangle {
                                    id: tagSuggestionDropdown
                                    anchors.left: parent.left
                                    anchors.right: parent.right
                                    anchors.top: parent.bottom
                                    anchors.topMargin: 2
                                    z: 30
                                    radius: root.tagChipRadius
                                    color: Qt.rgba(root.smallButtonBg.r, root.smallButtonBg.g, root.smallButtonBg.b, 0.96)
                                    border.color: root.smallButtonBorder
                                    clip: true

                                    property var completionModel: {
                                        var src = root.tagSuggestions || []
                                        var needle = String(newFolderTagInput.text || "").trim().toLowerCase()
                                        var out = []
                                        for (var i = 0; i < src.length; i++) {
                                            var candidate = String(src[i] || "").trim()
                                            if (!candidate.length) continue
                                            var lower = candidate.toLowerCase()
                                            if (needle.length === 0 || lower.indexOf(needle) === 0) {
                                                out.push(candidate)
                                            }
                                            if (out.length >= 8) break
                                        }
                                        return out
                                    }
                                    visible: newFolderTagInput.activeFocus
                                        && !newFolderTagInput.suppressCompletion
                                        && completionModel.length > 0
                                    height: Math.min(8, completionModel.length) * Math.max(root.tagChipMinHeight, root.tagChipHeightPx - 2) + 2

                                    Column {
                                        id: completionColumn
                                        anchors.fill: parent
                                        anchors.margins: 1
                                        spacing: 0

                                        Repeater {
                                            model: tagSuggestionDropdown.completionModel
                                            delegate: Rectangle {
                                                x: root.tagChipMargin
                                                width: Math.max(20, completionColumn.width - (2 * root.tagChipMargin))
                                                height: Math.max(root.tagChipMinHeight, root.tagChipHeightPx - 2)
                                                radius: root.tagChipRightRadius
                                                readonly property string tagValue: String(modelData || "")
                                                readonly property color suggestionColor: {
                                                    var c = root.contentTagColor(tagValue)
                                                    if (c) return Qt.color(c)
                                                    var d = root.folderTagColors || ({})
                                                    c = d[tagValue]
                                                    if (c) return Qt.color(c)
                                                    return Qt.color("#ffd54f")
                                                }
                                                color: completionHover.containsMouse
                                                    ? Qt.rgba(suggestionColor.r, suggestionColor.g, suggestionColor.b, 0.85)
                                                    : Qt.rgba(suggestionColor.r, suggestionColor.g, suggestionColor.b, 1.0)
                                                border.width: completionHover.containsMouse ? 2 : 1
                                                border.color: completionHover.containsMouse
                                                    ? Qt.rgba(0, 0, 0, TagChipStyle.CHIP_BORDER_HOVER_ALPHA)
                                                    : Qt.rgba(0, 0, 0, TagChipStyle.CHIP_BORDER_IDLE_ALPHA)

                                                // Square left edge, rounded right edge.
                                                topLeftRadius: 0
                                                bottomLeftRadius: 0

                                                Text {
                                                    anchors.verticalCenter: parent.verticalCenter
                                                    anchors.left: parent.left
                                                    anchors.leftMargin: root.tagChipPadH
                                                    anchors.right: parent.right
                                                    anchors.rightMargin: root.tagChipPadH
                                                    text: "+ #" + tagValue
                                                    color: TagChipStyle.textColorForBg(parent.color)
                                                    font.pixelSize: root.tagChipFontPx
                                                    elide: Text.ElideRight
                                                    horizontalAlignment: Text.AlignRight
                                                }

                                                MouseArea {
                                                    id: completionHover
                                                    anchors.fill: parent
                                                    hoverEnabled: true
                                                    onClicked: {
                                                        // Reset the input first: adding the tag changes the
                                                        // suggestions and destroys this delegate, after which
                                                        // its ids no longer resolve.
                                                        var suggestion = String(modelData || "").trim()
                                                        newFolderTagInput.text = ""
                                                        newFolderTagInput.suppressCompletion = true
                                                        newFolderTagInput.focus = false
                                                        if (suggestion.length > 0) {
                                                            root.addFolderTagRequested(suggestion)
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }

                            Item {
                                id: subfolderTagsSection
                                width: parent.width
                                // Room below for the highlight boxes of both sections.
                                height: subfolderTagsColumn.height + 12
                                visible: root.subfolderTags && root.subfolderTags.length > 0

                                Column {
                                    id: subfolderTagsColumn
                                    width: parent.width
                                    spacing: 4

                                    Text {
                                        width: parent.width
                                        text: (root.uiLanguage ? "" : "") + qsTr("Subfolders")
                                        color: root.smallButtonText
                                        font.pixelSize: root.tagSectionLabelPx
                                        elide: Text.ElideRight
                                    }

                                    Repeater {
                                        model: root.subfolderTags ? root.subfolderTags : []
                                        delegate: contentTagChip
                                    }
                                }

                                Rectangle {
                                    x: -6
                                    y: -6
                                    width: parent.width + 12
                                    height: subfolderTagsColumn.height + 12
                                    color: Qt.rgba(1, 1, 1, 0.20)
                                    radius: root.tagChipRadius
                                    z: 6
                                }
                            }

                            Item {
                                id: fileTagsSection
                                width: parent.width
                                height: fileTagsSectionColumn.height

                                Column {
                                    id: fileTagsSectionColumn
                                    width: parent.width
                                    spacing: 4

                                    Text {
                                        width: parent.width
                                        text: (root.uiLanguage ? "" : "") + qsTr("File tags")
                                        color: root.smallButtonText
                                        font.pixelSize: root.tagSectionLabelPx
                                        elide: Text.ElideRight
                                        visible: root.fileTags && root.fileTags.length > 0
                                    }

                                    Item {
                                        id: fileTagsListSurface
                                        width: parent.width
                                        height: fileTagsListColumn.height

                                        Column {
                                            id: fileTagsListColumn
                                            width: parent.width
                                            spacing: 4

                                            Repeater {
                                                model: root.fileTags ? root.fileTags : []
                                                delegate: contentTagChip
                                            }

                                            Rectangle {
                                                id: indexingPseudoTag
                                                x: root.tagChipMargin
                                                width: Math.max(20, tagsColumn.width - (2 * root.tagChipMargin))
                                                height: root.tagChipHeightPx
                                                radius: root.tagChipRightRadius
                                                visible: root.isTagIndexing
                                                color: "#ffd54f"
                                                border.width: 1
                                                border.color: Qt.rgba(0, 0, 0, TagChipStyle.CHIP_BORDER_IDLE_ALPHA)
                                                opacity: 0.45

                                                // Square left edge, rounded right edge.
                                                topLeftRadius: 0
                                                bottomLeftRadius: 0

                                                Text {
                                                    anchors.verticalCenter: parent.verticalCenter
                                                    anchors.left: parent.left
                                                    anchors.leftMargin: root.tagChipPadH
                                                    anchors.right: parent.right
                                                    anchors.rightMargin: root.tagChipPadH
                                                    text: (root.uiLanguage ? "" : "") + qsTr("… parsing tags")
                                                    color: root.textMuted
                                                    font.pixelSize: root.tagChipFontPx
                                                    elide: Text.ElideRight
                                                    horizontalAlignment: Text.AlignRight
                                                }

                                                SequentialAnimation on opacity {
                                                    running: indexingPseudoTag.visible
                                                    loops: Animation.Infinite
                                                    NumberAnimation { from: 0.20; to: 0.65; duration: 450 }
                                                    NumberAnimation { from: 0.65; to: 0.20; duration: 450 }
                                                }
                                            }
                                        }
                                    }
                                }

                                Rectangle {
                                    x: -6
                                    y: -6
                                    width: parent.width + 12
                                    height: parent.height + 12
                                    color: Qt.rgba(1, 1, 1, 0.20)
                                    radius: root.tagChipRadius
                                    visible: (root.fileTags && root.fileTags.length > 0) || root.isTagIndexing
                                    z: 6
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    /// Chip of a tag of the listed folder's contents (subfolders and files): click filters.
    Component {
        id: contentTagChip
        Rectangle {
            x: root.tagChipMargin
            width: Math.max(20, tagsColumn.width - (2 * root.tagChipMargin))
            height: root.tagChipHeightPx
            radius: root.tagChipRightRadius
            readonly property string tagValue: modelData
            readonly property bool selected: root.selectedTags && root.selectedTags.indexOf(tagValue) !== -1
            readonly property bool dimmed: tagsColumn.hasSelectedTags && !selected
            readonly property color customTagColor: {
                var raw = root.contentTagColor(tagValue)
                return raw ? Qt.color(raw) : "transparent"
            }
            // A color never equals the string "transparent"; test its alpha instead.
            readonly property color baseTagColor: customTagColor.a > 0 ? customTagColor : Qt.color("#ffd54f")
            color: selected
                ? Qt.rgba(baseTagColor.r, baseTagColor.g, baseTagColor.b, 1.0)
                : Qt.rgba(baseTagColor.r, baseTagColor.g, baseTagColor.b, 1.0)
            opacity: dimmed ? 0.75 : 1.0
            border.width: 1
            border.color: selected
                ? Qt.rgba(0, 0, 0, TagChipStyle.CHIP_BORDER_HOVER_ALPHA)
                : Qt.rgba(0, 0, 0, TagChipStyle.CHIP_BORDER_IDLE_ALPHA)

            // Square left edge, rounded right edge.
            topLeftRadius: 0
            bottomLeftRadius: 0

            Text {
                anchors.verticalCenter: parent.verticalCenter
                anchors.left: parent.left
                anchors.leftMargin: root.tagChipPadH
                anchors.right: parent.right
                anchors.rightMargin: root.tagChipPadH
                text: (selected ? "✓  " : "    ") + "#" + tagValue
                color: TagChipStyle.textColorForBg(parent.color)
                font.pixelSize: root.tagChipFontPx
                elide: Text.ElideNone
                horizontalAlignment: Text.AlignRight
            }
            MouseArea {
                anchors.fill: parent
                hoverEnabled: true
                onEntered: parent.border.width = 2
                onExited: parent.border.width = 1
                onClicked: root.tagToggled(parent.tagValue)
            }
        }
    }

    /// Color of a content tag (registry), or "" for the default yellow.
    function contentTagColor(tag) {
        var file = root.fileTagColors || ({})
        var sub = root.subfolderTagColors || ({})
        return file[tag] || sub[tag] || ""
    }

    Rectangle {
        id: filesPanelSurface
        anchors.left: aclPanel.visible ? aclPanel.right : parent.left
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        anchors.right: sidePanel.left
        anchors.leftMargin: aclPanel.visible ? root.filesPanelFrameMarginRight : root.filesPanelFrameMargin
        anchors.topMargin: root.filesPanelFrameMargin
        anchors.bottomMargin: root.filesPanelFrameMargin
        anchors.rightMargin: root.filesPanelFrameMarginRight
        radius: 12
        objectName: "filesCenter"
        color: root.filesCenterColor
        border.width: 0
    }

    PreviewPane {
        id: previewPane
        visible: root.previewOpen
        anchors.top: filesPanelSurface.top
        anchors.bottom: filesPanelSurface.bottom
        anchors.right: filesPanelSurface.right
        anchors.topMargin: root.filesPanelContentPadding
        anchors.bottomMargin: root.filesPanelContentPadding
        width: Math.min(root.previewWidth, Math.max(minWidth, filesPanelSurface.width * 0.7))
        maxWidth: Math.max(minWidth, filesPanelSurface.width * 0.7)
        preview: root.preview
        loading: root.previewLoading
        textColor: root.text
        mutedColor: root.textMuted
        lineColor: root.pillBorder
        baseFont: root.baseFont
        onWidthEdited: function(width) { root.previewWidthEdited(width) }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.leftMargin: (aclPanel.visible ? aclPanel.anchors.leftMargin + aclPanel.width + root.filesPanelFrameMarginRight
                                              : root.filesPanelFrameMargin) + root.filesPanelContentPadding
        anchors.topMargin: root.filesPanelFrameMargin + root.filesPanelContentPadding
        anchors.bottomMargin: root.filesPanelFrameMargin + root.filesPanelContentPadding
        anchors.rightMargin: sidePanel.width + root.filesPanelFrameMarginRight + root.filesPanelContentPadding
                             + (previewPane.visible ? previewPane.width : 0)
        spacing: 8

        // Filter while typing: narrows the shown folder to the names holding every typed word.
        Rectangle {
            id: nameFilterBar
            objectName: "nameFilterBar"
            Layout.fillWidth: true
            Layout.preferredHeight: visible ? root.compactButtonHeight + 4 : 0
            visible: root.nameFilterOpen
            radius: height / 2
            color: root.panelAlt
            border.width: nameFilterField.activeFocus ? 2 : 1
            border.color: root.pillBorder

            Text {
                id: nameFilterIcon
                anchors.left: parent.left
                anchors.leftMargin: 12
                anchors.verticalCenter: parent.verticalCenter
                text: "\u2315"
                color: root.textMuted
                font.pixelSize: root.baseFont
            }
            TextField {
                id: nameFilterField
                objectName: "nameFilterField"
                anchors.left: nameFilterIcon.right
                anchors.right: nameFilterClose.left
                anchors.leftMargin: 6
                anchors.verticalCenter: parent.verticalCenter
                background: null
                color: root.text
                font.pixelSize: root.baseFont
                placeholderText: qsTr("Filter this folder")
                placeholderTextColor: root.textMuted
                onTextEdited: root.nameFilterEdited(text)
                Keys.onPressed: function(event) {
                    if (event.key === Qt.Key_Escape) {
                        root.closeNameFilter()
                        event.accepted = true
                    } else if (event.key === Qt.Key_Down || event.key === Qt.Key_Return
                               || event.key === Qt.Key_Enter) {
                        filesGrid.forceActiveFocus()
                        root.moveKeyCursor(0, false)
                        event.accepted = true
                    }
                }
            }
            Text {
                id: nameFilterClose
                anchors.right: parent.right
                anchors.rightMargin: 12
                anchors.verticalCenter: parent.verticalCenter
                text: "\u2715"
                color: root.textMuted
                font.pixelSize: root.baseFont
                MouseArea {
                    anchors.fill: parent
                    anchors.margins: -6
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root.closeNameFilter()
                }
                ToolTip.visible: closeHover.hovered
                ToolTip.text: qsTr("Show all (Esc)")
                HoverHandler { id: closeHover }
            }
        }

        // List view header: column titles aligned with the row cells; right-click selects columns.
        Item {
            id: listHeader
            Layout.fillWidth: true
            Layout.preferredHeight: visible ? Math.round(root.listDetailFontPx * 1.8) : 0
            visible: root.itemStyle !== "largeIcon"

            Text {
                anchors.left: parent.left
                anchors.leftMargin: 12 + root.iconSizeSmall + root.listLayout.nameX
                anchors.verticalCenter: parent.verticalCenter
                text: qsTr("Name") + root.sortArrow("name")
                color: root.textMuted
                font.pixelSize: root.listDetailFontPx
                font.bold: true
                MouseArea {
                    anchors.fill: parent
                    anchors.margins: -4
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root.sortRequested("name")
                }
            }
            Item {
                // Same geometry as the row cells (FolderItem: 6 px inset + column x).
                x: 6
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                Repeater {
                    model: root.listLayout.columns
                    delegate: Text {
                        readonly property bool isSize: modelData.id === "size"
                        x: modelData.x
                        anchors.verticalCenter: parent.verticalCenter
                        width: modelData.width
                        horizontalAlignment: modelData.align === "right" ? Text.AlignRight : Text.AlignLeft
                        // "… " in front: the size head is right-aligned, so the title itself stays put.
                        text: (isSize && root.folderSizesMeasuring ? "… " : "")
                            + root.listColumnTitle(modelData.id)
                            + root.sortArrow(modelData.id)
                        color: root.textMuted
                        // Size head dimmed while folder sizes are off: hovering it measures them.
                        opacity: isSize && !root.folderSizesActive ? 0.5 : 1.0
                        font.pixelSize: root.listDetailFontPx
                        font.bold: true
                        elide: modelData.align === "right" ? Text.ElideLeft : Text.ElideRight
                        MouseArea {
                            anchors.fill: parent
                            hoverEnabled: parent.isSize
                            cursorShape: Qt.PointingHandCursor
                            onContainsMouseChanged: {
                                if (parent.isSize && containsMouse && !root.folderSizesActive) sizeHeadHoverTimer.restart()
                                else sizeHeadHoverTimer.stop()
                            }
                            onClicked: {
                                // Without hover (touch, quick click) the click also starts measuring.
                                if (parent.isSize) root.folderSizesRequested()
                                root.sortRequested(modelData.id)
                            }
                        }
                        Timer {
                            id: sizeHeadHoverTimer
                            interval: root.folderSizesHoverDelayMs
                            onTriggered: root.folderSizesRequested()
                        }
                    }
                }
            }
            Rectangle {
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.rightMargin: root.gridSpacing
                anchors.bottom: parent.bottom
                height: 1
                color: root.itemBorderColor
            }
            MouseArea {
                anchors.fill: parent
                acceptedButtons: Qt.RightButton
                onClicked: function(mouse) {
                    listColumnsMenu.popup()
                }
            }
            Menu {
                id: listColumnsMenu
                Repeater {
                    model: FormatUtils.LIST_COLUMNS
                    delegate: MenuItem {
                        text: root.listColumnTitle(modelData.id)
                        checkable: true
                        checked: root.listColumns.indexOf(modelData.id) !== -1
                        onTriggered: root.toggleListColumn(modelData.id)
                    }
                }
            }
        }

        GridView {
            id: filesGrid
            objectName: "filesGrid"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            // The mouse drags files and draws the selection box; the list scrolls by wheel and touch.
            acceptedButtons: Qt.NoButton
            model: root.itemsModel
            // The keys of the list (handleListKey); a click into the list gives it the focus.
            keyNavigationEnabled: false
            Keys.onPressed: function(event) {
                if (root.handleListKey(event.key, event.text, event.modifiers)) event.accepted = true
            }
            cellWidth: root.itemStyle === "largeIcon"
                ? (Math.max(120, root.iconSizeLarge + 36) + root.gridSpacing)
                : width
            cellHeight: root.itemStyle === "largeIcon"
                ? (root.largeButtonHeight + root.gridSpacing)
                : (root.compactButtonHeight + 4)
            delegate: FolderItem {
                readonly property string itemPath: (model.path && model.path.length > 0) ? model.path : ""
                readonly property bool isFolder: !!(model.isDir)
                readonly property bool isVirtual: !!(model.isVirtual)
                stripExtension: !model.isDir
                readonly property bool selected: root.selectedPaths && itemPath.length > 0 && root.selectedPaths.indexOf(itemPath) !== -1
                width: filesGrid.cellWidth - root.gridSpacing
                height: filesGrid.cellHeight - (root.itemStyle === "largeIcon" ? root.gridSpacing : 4)
                label: {
                    var baseName = String(model.name || "")
                    var group = String(model.filterGroup || "")
                    if (group.length > 0) {
                        return "[" + group + "] " + baseName
                    }
                    if (model.filterActive && model.originPath) {
                        var origin = String(model.originPath || "")
                        return baseName + "  •  " + origin
                    }
                    return baseName
                }
                style: root.itemStyle
                // List rows are clickable across their full width, like in any file manager.
                hitAreaFullButton: root.itemStyle !== "largeIcon"
                compactHeight: root.compactButtonHeight
                largeHeight: root.largeButtonHeight
                largePadding: root.largeButtonPadding
                iconSmall: root.iconSizeSmall
                iconLarge: root.iconSizeLarge
                iconSource: "image://theme/" + (model.iconName ? model.iconName : (model.isDir ? "folder" : "text-x-generic"))
                iconSourceHover: model.isDir
                    ? (root.iconFolder || "image://theme/folder-open")
                    : ("image://theme/" + (model.iconName ? model.iconName : "text-x-generic") + "#active")
                batchSource: model.isDir && model.batch ? model.batch : ""
                projectBadge: model.isDir && !!model.isProject
                xrayVia: model.xrayVia ? model.xrayVia : ""
                xrayFolderSource: root.iconFolder
                labelBackground: model.isDir && model.projectColor ? model.projectColor : "transparent"
                batchText: model.isDir && model.batchText ? model.batchText : ""
                thumbnailSource: model.thumb ? model.thumb : ""
                fillColor: selected ? root.fileSelectionFill : root.itemFillColor
                strokeColor: selected ? root.fileSelectionBorder : root.itemBorderColor
                textColor: root.text
                // A virtual folder (files grouped by date, nothing on disk): faint; an embryo
                // (a template folder not born yet): pale, as in the folder rows.
                // Being made (seiton render): there at once, pale, a spinner on its icon.
                opacity: model.isVirtual || model.renderPending ? 0.55 : (model.isEmbryo ? root.embryoOpacity : 1.0)
                busy: !!model.renderPending
                nameNote: model.isDir ? "" : (model.renderPending ? qsTr("being made – please wait") : root.builtNote(model))
                textSize: root.baseFont
                detailColumns: {
                    if (root.itemStyle === "largeIcon") return []
                    var cells = []
                    for (var c = 0; c < root.listLayout.columns.length; c++) {
                        var col = root.listLayout.columns[c]
                        cells.push({ text: FormatUtils.listCellText(col.id, model, root.folderSizesActive),
                            width: col.width, align: col.align, x: col.x })
                    }
                    return cells
                }
                nameOffsetX: root.itemStyle === "largeIcon" ? 0 : root.listLayout.nameX
                nameColumnWidth: root.itemStyle === "largeIcon" ? 0 : root.listNameColumnWidth
                largeIconAlignLeft: false
                // Drags are run by the panel (fileDragHandler), not by the delegate:
                // a list refresh mid-drag would destroy a delegate-owned drag.
                dragEnabled: false
                readonly property bool canDrag: root.allowDrags
                    && (!model.isEmbryo)
                    && (!model.isVirtual)
                    && itemPath.length > 0
                onActivate: function(ctrlPressed, shiftPressed) {
                    root.keyCursorPath = itemPath
                    filesGrid.forceActiveFocus()
                    root.itemActivated(itemPath, ctrlPressed, shiftPressed)
                }
                onContextMenuRequested: function(mouseX, mouseY, _ctrlPressed) {
                    if (!selected || !root.selectedPaths || root.selectedPaths.length === 0) {
                        root.itemActivated(itemPath, false, false)
                    }
                    var mapped = mapToItem(selectionOverlay, mouseX, mouseY)
                    root.openItemContextMenu(itemPath, model.isDir, selected, mapped.x, mapped.y)
                }
                onDoubleActivate: {
                    if (model.isDir) {
                        var fullPath = (itemPath && itemPath.length > 0) ? itemPath : ""
                        if (fullPath.length > 0) root.navigationRequested(fullPath, "double", "filesPanel")
                        root.folderActivated(model.name)
                    } else {
                        if (itemPath && itemPath.length > 0) {
                            root.openRequested(itemPath)
                        } else {
                            root.fileActivated(model.name)
                        }
                    }
                }
            }
            // File drags start here and outlive the delegates: the hover preview may
            // rebuild the list while a file is held, and the drag must survive that.
            // The handler belongs to the GridView, an ancestor of the rows: on the overlay
            // above them it took every press, so clicks and double-clicks never reached
            // the rows. A Flickable hands its children to its contentItem, so the handler's own
            // positions scroll with the list: only the scene positions are safe to use.
            DragHandler {
                id: fileDragHandler
                target: null
                acceptedButtons: Qt.LeftButton
                enabled: root.allowDrags
                onActiveChanged: {
                    if (active) {
                        root.beginFileDrag(centroid.scenePressPosition)
                    } else {
                        root.endFileDrag(true)
                    }
                }
                onCentroidChanged: {
                    if (active) root.moveFileDrag(centroid.scenePosition)
                }
                onCanceled: root.endFileDrag(false)
            }
            // More when the end comes near - also when what is there does not fill the view
            // (a big panel showed only the first chunk, with nothing to scroll). The host stops
            // giving when all are there, so the view stops growing and asking.
            function askForMoreIfNear() {
                if ((contentY + height + root.prefetchThreshold) >= contentHeight) {
                    root.requestMore()
                }
            }
            onContentYChanged: {
                if (contentHeight <= height) return
                askForMoreIfNear()
            }
            onContentHeightChanged: Qt.callLater(askForMoreIfNear)
            onHeightChanged: Qt.callLater(askForMoreIfNear)
            onCountChanged: Qt.callLater(askForMoreIfNear)  // tiles: a chunk may fill only the last row
        }

        // Resting the pointer on the size column (not only its head) asks for folder sizes.
        // A HoverHandler only watches: clicks, selection and drags still reach the rows.
        Item {
            parent: filesGrid
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            x: root.sizeColumn ? 6 + root.sizeColumn.x : 0
            width: root.sizeColumn ? root.sizeColumn.width : 0
            visible: root.itemStyle !== "largeIcon" && root.sizeColumn !== null && !root.folderSizesActive
            HoverHandler {
                id: sizeColumnHover
                onHoveredChanged: {
                    if (hovered) sizeColumnHoverTimer.restart()
                    else sizeColumnHoverTimer.stop()
                }
            }
            Timer {
                id: sizeColumnHoverTimer
                interval: root.folderSizesHoverDelayMs
                onTriggered: root.folderSizesRequested()
            }
        }

        Item {
            id: selectionOverlay
            parent: filesGrid
            anchors.fill: parent
            z: 20

            property bool marqueeActive: false
            property real startX: 0
            property real startY: 0
            property real endX: 0
            property real endY: 0
            property bool additiveSelection: false

            function rectX() { return Math.min(startX, endX) }
            function rectY() { return Math.min(startY, endY) }
            function rectW() { return Math.abs(endX - startX) }
            function rectH() { return Math.abs(endY - startY) }

            function intersects(aX, aY, aW, aH, bX, bY, bW, bH) {
                return aX < (bX + bW) && (aX + aW) > bX && aY < (bY + bH) && (aY + aH) > bY
            }

            function openContextMenu(mouseX, mouseY) {
                filesContextMenu.x = mouseX
                filesContextMenu.y = mouseY
                filesContextMenu.open()
            }

            function collectSelectionPaths() {
                var selected = []
                var rx = rectX()
                var ry = rectY()
                var rw = rectW()
                var rh = rectH()
                var count = filesGrid.count || 0
                for (var i = 0; i < count; i++) {
                    var item = filesGrid.itemAtIndex(i)
                    if (!item || !item.itemPath || item.itemPath.length === 0) {
                        continue
                    }
                    var ix = item.x - filesGrid.contentX
                    var iy = item.y - filesGrid.contentY
                    if (intersects(rx, ry, rw, rh, ix, iy, item.width, item.height)) {
                        selected.push(item.itemPath)
                    }
                }
                return selected
            }

            DropArea {
                anchors.fill: parent
                onDropped: function(drop) {
                    var payload = DropUtils.payloadText(drop)
                    if (payload.length === 0) return
                    var contentX = filesGrid.contentX || 0
                    var contentY = filesGrid.contentY || 0
                    var idx = filesGrid.indexAt(drop.x + contentX, drop.y + contentY)
                    var item = idx >= 0 ? filesGrid.itemAtIndex(idx) : null
                    // Into a folder dropped on (embryos too: the backend births them on move);
                    // a virtual folder (a year group of a sorted folder) is none yet - the drop
                    // goes into the sorted folder, which files it.
                    var targetDir = (item && item.isFolder && !item.isVirtual && item.itemPath && item.itemPath.length > 0)
                        ? item.itemPath
                        : root.currentPath
                    if (!targetDir || targetDir.length === 0) return
                    root.moveEntriesRequested(payload, targetDir)
                    drop.acceptProposedAction()
                }
            }

            MouseArea {
                id: selectionArea
                anchors.fill: parent
                acceptedButtons: Qt.LeftButton | Qt.RightButton
                hoverEnabled: false
                preventStealing: true

                onPressed: function(mouse) {
                    var idx = filesGrid.indexAt(mouse.x + filesGrid.contentX, mouse.y + filesGrid.contentY)
                    if (idx >= 0) {
                        var item = filesGrid.itemAtIndex(idx)
                        if (item && typeof item.hitAcceptsPoint === "function") {
                            var itemLocalX = mouse.x + filesGrid.contentX - item.x
                            var itemLocalY = mouse.y + filesGrid.contentY - item.y
                            if (!item.hitAcceptsPoint(itemLocalX, itemLocalY)) {
                                idx = -1
                            }
                        }
                    }
                    if (mouse.button === Qt.RightButton) {
                        if (idx >= 0) {
                            mouse.accepted = false
                            return
                        }
                        selectionOverlay.openContextMenu(mouse.x, mouse.y)
                        mouse.accepted = true
                        return
                    }
                    if (idx >= 0) {
                        mouse.accepted = false
                        return
                    }
                    selectionOverlay.additiveSelection = (mouse.modifiers & Qt.ControlModifier) !== 0
                    selectionOverlay.marqueeActive = true
                    selectionOverlay.startX = mouse.x
                    selectionOverlay.startY = mouse.y
                    selectionOverlay.endX = mouse.x
                    selectionOverlay.endY = mouse.y
                    filesGrid.interactive = false
                }

                onPositionChanged: function(mouse) {
                    if (!selectionOverlay.marqueeActive) {
                        return
                    }
                    selectionOverlay.endX = mouse.x
                    selectionOverlay.endY = mouse.y
                }

                onReleased: {
                    if (!selectionOverlay.marqueeActive) {
                        return
                    }
                    filesGrid.interactive = true
                    var moved = selectionOverlay.rectW() > 6 || selectionOverlay.rectH() > 6
                    if (moved) {
                        var paths = selectionOverlay.collectSelectionPaths()
                        root.selectionBoxApplied(paths, selectionOverlay.additiveSelection)
                    } else if (!selectionOverlay.additiveSelection) {
                        // Plain click on empty area clears selection and resets CTD to CWD.
                        root.selectionBoxApplied([], false)
                        root.emptyAreaClicked()
                    }
                    selectionOverlay.marqueeActive = false
                }

                onDoubleClicked: function(mouse) {
                    var idx = filesGrid.indexAt(mouse.x + filesGrid.contentX, mouse.y + filesGrid.contentY)
                    if (idx >= 0) {
                        mouse.accepted = false
                        return
                    }
                    mouse.accepted = true
                }

                onCanceled: {
                    filesGrid.interactive = true
                    selectionOverlay.marqueeActive = false
                }
            }

            Rectangle {
                visible: selectionOverlay.marqueeActive && (selectionOverlay.rectW() > 1 || selectionOverlay.rectH() > 1)
                x: selectionOverlay.rectX()
                y: selectionOverlay.rectY()
                width: selectionOverlay.rectW()
                height: selectionOverlay.rectH()
                color: root.selectionBoxFill
                border.color: root.selectionBoxBorder
                border.width: 1
                radius: 3
            }
        }
    }

    Rectangle {
        objectName: "renderBusy"
        visible: root.busyText !== ""
        z: 50
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 16
        width: busyRow.implicitWidth + 28
        height: busyRow.implicitHeight + 14
        radius: height / 2
        color: root.panelAlt
        border.color: root.pillBorder
        border.width: 1
        Row {
            id: busyRow
            anchors.centerIn: parent
            spacing: 10
            BusyIndicator {
                running: parent.parent.visible
                width: 22
                height: 22
                anchors.verticalCenter: parent.verticalCenter
            }
            Text {
                text: root.busyText
                color: root.text
                font.pixelSize: root.baseFont
                anchors.verticalCenter: parent.verticalCenter
            }
        }
    }

    Menu {
        id: filesContextMenu

        MenuItem {
            text: qsTr("Create Note")
            onTriggered: root.createNoteRequested()
        }
        MenuItem {
            text: qsTr("New Folder")
            enabled: root.currentPath.length > 0
            onTriggered: root.createFolderRequested(root.currentPath)
        }
        MenuSeparator {}
        MenuItem {
            objectName: "pasteItem"
            text: qsTr("Paste")
            onTriggered: root.pasteRequested(false)
        }
        MenuItem {
            text: qsTr("Paste the same again")
            onTriggered: root.pasteRequested(true)
        }
        MenuItem {
            text: qsTr("Undo")
            onTriggered: root.undoRequested()
        }
        MenuSeparator {}
        MenuItem {
            text: qsTr("Move into New Folder")
            enabled: root.selectedPaths && root.selectedPaths.length > 1
            onTriggered: root.moveSelectedIntoNewFolderRequested(root.selectedPaths)
        }
    }

    Menu {
        id: itemContextMenu

        MenuItem {
            text: qsTr("Open")
            enabled: (!root.contextTargetIsDir && root.contextTargetFileSelection.length === 1)
            onTriggered: root.openRequested(root.contextTargetFileSelection[0])
        }
        MenuItem {
            text: qsTr("Open with ...")
            enabled: (!root.contextTargetIsDir && root.contextTargetFileSelection.length === 1)
            onTriggered: root.openWithRequested(root.contextTargetFileSelection[0])
        }
        Menu {
            id: renderPrintMenu
            title: qsTr("Print")
            // The PDF beside the note, and the printers (the same PDF, made apart).
            enabled: root.renderOffersIn("print").length > 0
            Repeater {
                model: root.renderOffersIn("print")
                delegate: MenuItem {
                    objectName: "renderPrintItem"
                    text: root.renderFormatName(modelData)
                    onTriggered: root.renderRequested(root.contextTargetPath, modelData)
                }
            }
            Repeater {
                model: root.renderOffersIn("print").length > 0 ? root.printers : []
                delegate: MenuItem {
                    objectName: "renderPrintItem"
                    text: modelData.label
                    onTriggered: root.printRequested(root.contextTargetPath, modelData.name)
                }
            }
        }
        Menu {
            id: renderMenu
            title: qsTr("Edit further as")
            enabled: root.renderOffersIn("text").length > 0
            Repeater {
                model: root.renderOffersIn("text")
                delegate: MenuItem {
                    objectName: "renderTextItem"
                    text: root.renderFormatName(modelData)
                    onTriggered: root.renderRequested(root.contextTargetPath, modelData)
                }
            }
        }
        Menu {
            id: renderTransformMenu
            title: qsTr("Turn into")
            enabled: root.renderOffersIn("transform").length > 0
            Repeater {
                model: root.renderOffersIn("transform")
                delegate: MenuItem {
                    objectName: "renderTransformItem"
                    text: root.renderFormatName(modelData)
                    onTriggered: root.renderRequested(root.contextTargetPath, modelData)
                }
            }
        }
        MenuItem {
            objectName: "renderAgainItem"
            text: root.contextRenderAgainSource.length > 0
                ? qsTr("Make again from “%1”").arg(root.contextRenderAgainSource.split("/").pop())
                : qsTr("Make again")
            enabled: root.contextRenderAgainSource.length > 0
            onTriggered: root.renderRequested(root.contextRenderAgainSource, root.contextRenderAgainFormat)
        }
        MenuSeparator {}
        MenuItem {
            objectName: "projectMenuItem"
            // The P button's two actions, for the folder clicked.
            text: root.contextProjectAction === "remove"
                ? qsTr("Make “%1” an ordinary folder again").arg(root.contextTargetPath.split("/").pop())
                : root.contextProjectAction === "create"
                ? qsTr("Make “%1” a project").arg(root.contextTargetPath.split("/").pop())
                : qsTr("Make a project")
            enabled: root.contextProjectAction.length > 0
            onTriggered: {
                if (root.contextProjectAction === "create") root.createProjectAtRequested(root.contextTargetPath)
                else if (root.contextProjectAction === "remove") root.removeProjectAtRequested(root.contextTargetPath)
            }
        }
        MenuSeparator {}
        MenuItem {
            text: qsTr("Select all")
            enabled: root.itemsModel && root.itemsModel.count > 0
            onTriggered: root.selectAllRequested()
        }
        MenuSeparator {}
        MenuItem {
            objectName: "copyItem"
            text: qsTr("Copy")
            enabled: root.contextTargetRealSelection.length > 0
            onTriggered: root.copyRequested(false)
        }
        MenuItem {
            objectName: "cutItem"
            text: qsTr("Cut")
            enabled: root.contextTargetRealSelection.length > 0
            onTriggered: root.copyRequested(true)
        }
        MenuItem {
            text: qsTr("Paste")
            onTriggered: root.pasteRequested(false)
        }
        MenuItem {
            text: qsTr("Duplicate")
            enabled: root.contextTargetRealSelection.length > 0
            onTriggered: root.duplicateRequested()
        }
        MenuSeparator {}
        MenuItem {
            text: qsTr("Rename")
            // One file or folder; several files go to batch rename (files only).
            enabled: (root.contextTargetSelection.length === 1 && !root.contextTargetIsEmbryo)
                     || (root.contextTargetFileSelection.length > 1)
            onTriggered: {
                if (root.contextTargetFileSelection.length > 1) {
                    root.renameRequested(root.contextTargetFileSelection)
                    return
                }
                root.renameRequested([root.contextTargetPath])
            }
        }
        MenuItem {
            text: qsTr("Delete")
            // Files and folders (folders with their contents, always confirmed).
            enabled: root.contextTargetRealSelection.length > 0
            onTriggered: root.deleteRequested(root.contextTargetRealSelection)
        }
        MenuSeparator {}
        MenuItem {
            text: qsTr("Move into New Folder")
            enabled: root.contextTargetSelection.length > 1
            onTriggered: root.moveSelectedIntoNewFolderRequested(root.contextTargetRealSelection)  // no suggestions (F10)
        }
        MenuSeparator {}
        MenuItem {
            objectName: "propertiesItem"
            text: qsTr("Properties")
            enabled: root.contextTargetPath.length > 0 && !root.contextTargetIsEmbryo
            onTriggered: root.propertiesRequested(root.contextTargetPath)
        }
    }

    Menu {
        id: folderTagColorMenu

        function applyColor(hexColor) {
            if (!root.folderTagColorTarget || root.folderTagColorTarget.length === 0) {
                return
            }
            root.folderTagColorRequested(root.folderTagColorTarget, hexColor)
        }

        MenuItem { text: qsTr("Color: Red"); onTriggered: folderTagColorMenu.applyColor("#d64f4f") }
        MenuItem { text: qsTr("Color: Orange"); onTriggered: folderTagColorMenu.applyColor("#d68b39") }
        MenuItem { text: qsTr("Color: Yellow"); onTriggered: folderTagColorMenu.applyColor("#c9b332") }
        MenuItem { text: qsTr("Color: Green"); onTriggered: folderTagColorMenu.applyColor("#4ea35a") }
        MenuItem { text: qsTr("Color: Cyan"); onTriggered: folderTagColorMenu.applyColor("#3ca2a6") }
        MenuItem { text: qsTr("Color: Blue"); onTriggered: folderTagColorMenu.applyColor("#4c72d9") }
        MenuItem { text: qsTr("Color: Violet"); onTriggered: folderTagColorMenu.applyColor("#8a58cf") }
        MenuItem { text: qsTr("Color: Gray"); onTriggered: folderTagColorMenu.applyColor("#7b7f89") }
    }

    Menu {
        id: aclWhoMenu
        objectName: "aclWhoMenu"
        Repeater {
            model: root.aclWhoChoices
            delegate: MenuItem {
                text: modelData
                onTriggered: root.aclIdentityChosen(modelData)
            }
        }
    }

    Shortcut {
        sequences: [StandardKey.New]
        onActivated: root.createNoteRequested()
    }

    // Drag source while a file is held. Lives in the window overlay so it is drawn
    // above all panels and is independent of the (rebuildable) file list.
    Item {
        id: fileDragProxy
        parent: Overlay.overlay
        z: 1000
        visible: Drag.active
        /// Read by drop targets via drop.source.dragPayload (see FolderBrowser.dropPayloadText).
        property string dragPayload: ""
        property alias ghostSource: fileDragGhost.source
        Image {
            id: fileDragGhost
            anchors.fill: parent
            opacity: 0.85
        }
        Drag.dragType: Drag.Internal
        Drag.supportedActions: Qt.MoveAction
        Drag.mimeData: ({ "text/plain": fileDragProxy.dragPayload })
    }

    // The same drag once it left the window (handOutFileDrag): the desktop's own, with the files
    // as every file manager gives them.
    Item {
        id: fileDragOut
        property var uris: []
        Drag.dragType: Drag.Automatic
        Drag.supportedActions: Qt.CopyAction | Qt.MoveAction
        Drag.proposedAction: Qt.MoveAction
        Drag.mimeData: ({ "text/uri-list": fileDragOut.uris.join("\r\n") + "\r\n" })
    }
}
