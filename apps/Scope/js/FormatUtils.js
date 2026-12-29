.pragma library

/// Human-readable byte size with the locale's decimal separator, e.g. "1,5 MB".
function formatBytes(bytes) {
    var value = Number(bytes)
    if (!isFinite(value) || value < 0) return ""
    var units = ["B", "KB", "MB", "GB", "TB"]
    var unit = 0
    while (value >= 1024 && unit < units.length - 1) {
        value /= 1024
        unit += 1
    }
    var text = (unit === 0 || value >= 10) ? String(Math.round(value)) : value.toFixed(1)
    return text.replace(".", Qt.locale().decimalPoint) + " " + units[unit]
}

/// Size in whole KB with the locale's thousands separator, e.g. "4.403 KB". One unit for
/// all rows lets the digit count act as a bar: big folders stand out without reading.
/// Rounded up, so a non-empty file never shows "0 KB".
function formatKilobytes(bytes) {
    var value = Number(bytes)
    if (!isFinite(value) || value < 0) return ""
    return Math.ceil(value / 1024).toLocaleString(Qt.locale(), "f", 0) + " KB"
}

function _known(bytes) {
    return bytes !== undefined && bytes !== null && Number(bytes) >= 0
}

/// Size column text for a list entry (negative = not measured yet). Folders: "–" while
/// sizes are off (not asked for), "" while measuring, "> x" while only a lower bound is
/// known (pass 1), "x" when complete.
function entrySizeText(isDir, isEmbryo, sizeBytes, folderSizeBytes, folderSizeComplete, folderSizesActive) {
    if (!isDir) {
        return _known(sizeBytes) ? formatKilobytes(sizeBytes) : ""
    }
    if (isEmbryo) {
        return ""
    }
    if (!folderSizesActive) {
        return "–"
    }
    if (!_known(folderSizeBytes)) {
        return ""
    }
    var text = formatKilobytes(folderSizeBytes)
    return folderSizeComplete ? text : "> " + text
}

/// Local date and time in the locale's short format, e.g. "20.10.26 09:24".
function formatModified(ts) {
    var value = Number(ts)
    if (!isFinite(value) || value < 0) return ""
    // QML enums are not visible in .pragma library scripts; 1 == Locale.ShortFormat.
    var locale = Qt.locale()
    return new Date(value * 1000).toLocaleString(locale, locale.dateTimeFormat(1))
}

/// List view columns, in display order. side: "left" of the name for what the system
/// sets (permissions, owner, group; as in ls -l), "right" for the rest. Width in
/// multiples of the font size; text left-aligned, numbers right-aligned. Titles are
/// translated in QML (FilesPanel.listColumnTitle).
var LIST_COLUMNS = [
    { id: "permissions", widthEm: 10, align: "left", side: "left" },
    { id: "owner", widthEm: 6, align: "left", side: "left" },
    { id: "group", widthEm: 6, align: "left", side: "left" },
    { id: "modified", widthEm: 8, align: "left", side: "right" },
    { id: "size", widthEm: 7, align: "right", side: "right" },
    { id: "type", widthEm: 13, align: "left", side: "right" },
    { id: "tags", widthEm: 9, align: "left", side: "right" },
    { id: "accessed", widthEm: 8, align: "left", side: "right" }
]

/// Gap between list columns, in multiples of the font size.
var LIST_COLUMN_GAP_EM = 1.2

/// Visible columns as [{id, width, align, side}] in display order.
function visibleListColumns(enabledIds, fontPx) {
    var out = []
    for (var i = 0; i < LIST_COLUMNS.length; i++) {
        var col = LIST_COLUMNS[i]
        if (enabledIds && enabledIds.indexOf(col.id) !== -1) {
            out.push({ id: col.id, width: Math.round(col.widthEm * fontPx), align: col.align, side: col.side })
        }
    }
    return out
}

/// Width taken by the columns on one side of the name, gaps included.
function sideWidth(columns, side, fontPx) {
    var gap = Math.round(LIST_COLUMN_GAP_EM * fontPx)
    var total = 0
    for (var i = 0; columns && i < columns.length; i++) {
        if (columns[i].side === side) total += columns[i].width + gap
    }
    return total
}

/// Row geometry shared by header, rows and hover areas: the name starts at nameX, left
/// columns come before it, right columns follow the name block of nameWidth.
/// Returns { nameX, columns: [{id, width, align, side, x}] } with x from the row start.
function placeListColumns(columns, fontPx, nameWidth) {
    var gap = Math.round(LIST_COLUMN_GAP_EM * fontPx)
    var placed = []
    var x = 0
    for (var i = 0; columns && i < columns.length; i++) {
        if (columns[i].side !== "left") continue
        placed.push(_withX(columns[i], x))
        x += columns[i].width + gap
    }
    var nameX = x
    x = nameX + nameWidth
    for (var j = 0; columns && j < columns.length; j++) {
        if (columns[j].side === "left") continue
        placed.push(_withX(columns[j], x))
        x += columns[j].width + gap
    }
    return { nameX: nameX, columns: placed }
}

function _withX(col, x) {
    return { id: col.id, width: col.width, align: col.align, side: col.side, x: x }
}

/// "#a #b" for the tags column. Rows carry it as tagsText: in a ListModel an array
/// role becomes a nested model, not a JS array.
function tagsText(tags) {
    var parts = []
    for (var i = 0; tags && i < tags.length; i++) parts.push("#" + tags[i])
    return parts.join(" ")
}

/// What a row of the FilesPanel's list model starts with: a ListModel exposes to delegates
/// only the roles present when it was first filled (dynamicRoles too), so every row carries
/// every role the panel reads. A first listing of files alone (x-ray, folders hidden) left
/// later folders without isEmbryo and isProject: no pale folders, no P for a whole session.
var _LIST_ROLE_DEFAULTS = {
    sizeBytes: -1, folderSizeBytes: -1, folderSizeComplete: false, modifiedTs: -1, accessedTs: -1,
    typeName: "", permissions: "", owner: "", group: "",
    isEmbryo: false, isProject: false, isVirtual: false, projectColor: "", xrayVia: "",
    thumb: "", batch: "", batchText: "", iconName: "",
    originPath: "", filterGroup: "", filterActive: false,
    builtFrom: "", builtSource: "", builtFormat: "", builtStale: false, builtLost: false,
    renderPending: false
}

function listRow(entry) {
    var row = {}
    for (var key in entry) row[key] = entry[key]
    for (var role in _LIST_ROLE_DEFAULTS) {
        if (row[role] === undefined || row[role] === null) row[role] = _LIST_ROLE_DEFAULTS[role]
    }
    row.tagsText = tagsText(entry.tags)
    return row
}

/// ls -l mode grouped for reading: file type (d folder, - file, l link), then the rights
/// of owner, group and others, e.g. "drwxr-xr-x" -> "d rwx r-x r-x".
function formatPermissions(mode) {
    var text = String(mode || "")
    if (text.length !== 10) return text
    return text[0] + " " + text.slice(1, 4) + " " + text.slice(4, 7) + " " + text.slice(7, 10)
}

/// Cell text of one list row for a column id.
function listCellText(id, row, folderSizesActive) {
    if (id === "size") {
        return entrySizeText(row.isDir, row.isEmbryo, row.sizeBytes, row.folderSizeBytes,
            row.folderSizeComplete, folderSizesActive)
    }
    if (row.isEmbryo) return ""
    if (id === "modified") return formatModified(row.modifiedTs)
    if (id === "accessed") return formatModified(row.accessedTs)
    if (id === "type") return String(row.typeName || "")
    if (id === "tags") return String(row.tagsText || "")
    if (id === "permissions") return formatPermissions(row.permissions)
    if (id === "owner") return String(row.owner || "")
    if (id === "group") return String(row.group || "")
    return ""
}

/// Lower case without accents, so "Über" and "uber" read alike.
function _plainText(text) {
    var plain = String(text || "").toLowerCase()
    return plain.normalize ? plain.normalize("NFD").replace(/[\u0300-\u036f]/g, "") : plain
}

/// Filter while typing: true when the name holds every typed word, in any order, with case
/// and accents ignored. Nothing typed shows everything.
function nameMatchesFilter(name, typed) {
    var words = _plainText(typed).split(/\s+/).filter(function(w) { return w.length > 0 })
    if (words.length === 0) return true
    var plain = _plainText(name)
    for (var i = 0; i < words.length; i++) {
        if (plain.indexOf(words[i]) === -1) return false
    }
    return true
}
