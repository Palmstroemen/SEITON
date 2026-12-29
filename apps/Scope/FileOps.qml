import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "./Dialogs" 1.0
import "js/PathUtils.js" as PathUtils

// Copy, cut, paste, duplicate and undo for one Scope window
// ("Designdocument File browser.md", step 1).
//
// - Ctrl+C copies the selection into SEITON's Clipboard folder, Ctrl+X moves it there.
// - Ctrl+V pastes the newest batch, each further Ctrl+V the one before; Shift+Ctrl+V the
//   same batch again. A new Ctrl+C or Ctrl+X starts at the newest again. Files another
//   program put on the system clipboard come first.
// - Ctrl+Z takes back the last step of this window (at most 20).
// A bar at the bottom shows the progress of what takes longer than a moment, with Cancel.
Item {
    id: root
    objectName: "fileOps"
    required property var window
    property var api: null           // the backend (null in tests without one)

    // Ctrl+V walks back through the Clipboard: the batch the next Ctrl+V takes, and the
    // one the last paste took (Shift+Ctrl+V takes it again).
    property int clipPointer: 0
    property int lastPasteIndex: -1
    property var undoSteps: []
    readonly property int undoLimit: 20

    property int job: 0
    property string jobKind: ""
    property int filesDone: 0
    property int filesTotal: 0
    property real bytesDone: 0
    property real bytesTotal: 0
    property bool barShown: false
    // What a paste does once the conflict dialog is answered.
    property var pendingPaste: null

    anchors.left: parent ? parent.left : undefined
    anchors.right: parent ? parent.right : undefined
    anchors.bottom: parent ? parent.bottom : undefined
    height: barShown ? bar.implicitHeight + 16 : 0
    z: 900

    function ready() { return api !== null && typeof api.startTransfer === "function" }
    function clipDir() { return window.resolveClipboardPath() }

    function selection() {
        var picked = window.selectedEntryPaths || []
        return picked.filter(function(p) { return String(p || "").length > 0 })
    }

    function report(text) { window.showReport(text) }

    // --- the steps -------------------------------------------------------------------------

    function copySelection(cut) {
        var sources = selection()
        if (sources.length === 0 || !ready() || job !== 0) return false
        var dir = clipDir()
        if (dir.length === 0) return false
        clipPointer = 0
        lastPasteIndex = -1
        start(cut ? "clip_cut" : "clip_copy", { "sources": sources, "clipDir": dir })
        return true
    }

    function paste(again) {
        if (!ready() || job !== 0) return false
        var target = window.filesCreateTarget(window.currentFilesPath())
        if (target.length === 0) return false
        var foreign = api.foreignClipboard()
        if (!again && foreign && foreign.paths && foreign.paths.length > 0) {
            return askThenRun({ "kind": foreign.cut ? "move" : "copy", "sources": foreign.paths, "target": target })
        }
        var batches = api.clipBatches(clipDir()) || []
        var index = again ? lastPasteIndex : clipPointer
        if (again && index < 0) index = 0
        if (index < 0 || index >= batches.length) {
            report(batches.length === 0 ? qsTr("The Clipboard is empty.")
                                        : qsTr("Nothing older in the Clipboard."))
            return false
        }
        return askThenRun({ "kind": "paste", "index": index, "cut": batches[index].cut,
                            "sources": batches[index].paths, "target": target, "again": again })
    }

    /// A drop with Ctrl held: copy instead of move.
    function copyTo(sources, target) {
        if (!ready() || job !== 0 || !sources || sources.length === 0 || !target) return false
        return askThenRun({ "kind": "copy", "sources": sources, "target": target })
    }

    function duplicateSelection() {
        var sources = selection()
        if (sources.length === 0 || !ready() || job !== 0) return false
        start("duplicate", { "sources": sources })
        return true
    }

    function askThenRun(spec) {
        var names = api.transferConflicts(spec.sources, spec.target) || []
        if (names.length === 0) {
            run(spec, "keep_both")
            return true
        }
        pendingPaste = spec
        conflictDialog.names = names
        conflictDialog.open()
        return true
    }

    function run(spec, policy) {
        var args = { "target": spec.target, "onConflict": policy, "sources": spec.sources }
        if (spec.kind === "paste") {
            args.clipDir = clipDir()
            args.index = spec.index
            lastPasteIndex = spec.index
            // A copied batch stays in the Clipboard, so the next Ctrl+V takes the one before;
            // a cut one leaves it, and the one before moves up into its place.
            if (!spec.again && !spec.cut) clipPointer = spec.index + 1
        }
        start(spec.kind, args)
    }

    function start(kind, args) {
        filesDone = 0; filesTotal = 0; bytesDone = 0; bytesTotal = 0
        jobKind = kind
        job = api.startTransfer(kind, args)
        if (job !== 0) barTimer.restart()
    }

    function cancel() {
        if (job !== 0 && ready()) api.cancelTransfer(job)
    }

    function pushUndo(step) {
        if (!step || !step.steps || step.steps.length === 0) return
        var next = undoSteps.slice(0)
        next.push(step)
        if (next.length > undoLimit) next = next.slice(next.length - undoLimit)
        undoSteps = next
    }

    function undo() {
        if (!ready() || job !== 0) return false
        if (undoSteps.length === 0) {
            report(qsTr("Nothing to undo."))
            return false
        }
        var next = undoSteps.slice(0)
        var step = next.pop()
        undoSteps = next
        var result = api.undoStep(step)
        window.refreshAfterStructureChange()
        if (result && result.failed && result.failed.length > 0) {
            report(qsTr("Could not undo everything: %1 of %2 step(s) stayed.")
                   .arg(result.failed.length).arg(result.failed.length + result.done.length))
        }
        return true
    }

    function finished(id, result) {
        if (id !== job) return
        job = 0
        barTimer.stop()
        barShown = false
        if (!result) return
        pushUndo(result.undo)
        if (result.done && result.done.length > 0) {
            if (result.kind === "move" || result.job === "clip_cut")
                window.followPlace(PathUtils.placeAfterMove(window.cwp, result.done))
            window.refreshAfterStructureChange()
        }
        var lines = []
        if (result.cancelled) lines.push(qsTr("Cancelled. Done before that: %1").arg((result.done || []).length))
        var errors = result.errors || []
        for (var i = 0; i < errors.length; i++) {
            var name = String(errors[i].source || "").split("/").pop()
            lines.push("- " + (name.length > 0 ? name + ": " : "") + window._moveReasonText(errors[i].reason))
        }
        var leftOut = result.left_out || []
        if (leftOut.length > 0)
            lines.push(qsTr("Left out, no right to read: %1").arg(leftOut.length))
        if (lines.length > 0) report(lines.join("\n"))
    }

    Connections {
        target: root.api
        ignoreUnknownSignals: true
        function onTransferProgress(id, files, filesAll, bytes, bytesAll) {
            if (id !== root.job) return
            root.filesDone = files; root.filesTotal = filesAll
            root.bytesDone = bytes; root.bytesTotal = bytesAll
        }
        function onTransferDone(id, result) { root.finished(id, result) }
    }

    // What ends within a moment shows no bar.
    Timer { id: barTimer; interval: 800; onTriggered: root.barShown = root.job !== 0 }

    TransferConflictDialog {
        id: conflictDialog
        window: root.window
        onChosen: function(policy) {
            var spec = root.pendingPaste
            root.pendingPaste = null
            if (spec && policy.length > 0) root.run(spec, policy)
        }
    }

    Rectangle {
        id: bar
        objectName: "transferBar"
        visible: root.barShown
        anchors.fill: parent
        anchors.margins: 8
        implicitHeight: barRow.implicitHeight + 12
        radius: 8
        color: root.window.dialogPanelBg
        border.color: root.window.dialogPanelBorder
        RowLayout {
            id: barRow
            anchors.fill: parent
            anchors.margins: 6
            spacing: 10
            Label {
                color: root.window.dialogTextStrong
                text: (root.jobKind === "clip_cut" || root.jobKind === "move" ? qsTr("Moving") : qsTr("Copying"))
                      + "  " + root.filesDone + " / " + root.filesTotal
            }
            ProgressBar {
                Layout.fillWidth: true
                from: 0
                to: Math.max(1, root.bytesTotal)
                value: root.bytesDone
                indeterminate: root.bytesTotal <= 0
            }
            Button {
                objectName: "transferCancel"
                text: qsTr("Cancel")
                onClicked: root.cancel()
            }
        }
    }
}
