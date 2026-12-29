import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "../js/FormatUtils.js" as FormatUtils

// Properties of one file or folder ("Designdocument File browser.md", step 2): at the top
// what SEITON says (project, tags, who may do what), below what the file system says,
// folded the owner and the Linux rights (changeable by the owner, never as root).
Dialog {
    id: root
    objectName: "propertiesDialog"
    required property var window
    property string path: ""
    property var props: ({})
    property var contents: null   // {bytes, files, folders, complete} of a folder
    property string modeError: ""
    property bool linuxOpen: false
    property bool appsOpen: false
    property var apps: []
    property string appError: ""
    /// Something in the rights changed (the listing's ACL panel recomputes).
    signal aclChanged()

    readonly property var rightWords: ({
        "read": qsTr("read"),
        "write": qsTr("write"),
        "execute": qsTr("execute"),
        "change": qsTr("change rights"),
        "delete": qsTr("delete")
    })

    title: props.name || ""
    modal: true
    focus: true
    anchors.centerIn: Overlay.overlay
    width: Math.max(500, Math.round(window.width * 0.36))
    height: Math.min(implicitHeight, Math.round(window.height * 0.9))
    Overlay.modal: Rectangle { color: "black"; opacity: 0.38 }
    background: Rectangle {
        radius: 16
        color: window.dialogPanelBg
        border.color: window.dialogPanelBorder
        border.width: 2
    }
    closePolicy: Popup.CloseOnEscape
    standardButtons: Dialog.Close

    function openFor(entryPath) {
        if (!window.hasBackend()) return false
        var found = backend.entryProperties(entryPath)
        if (!found || !found.ok) {
            window.showReport(found && found.reason === "permission"
                ? qsTr("You may not look at this here.")
                : qsTr("This is no longer there."))
            return false
        }
        path = entryPath
        props = found
        contents = null
        modeError = ""
        linuxOpen = false
        appsOpen = false
        apps = []
        appError = ""
        if (found.isDir) backend.requestPropertiesSize(entryPath)
        open()
        return true
    }

    function reload() {
        var found = backend.entryProperties(path)
        if (found && found.ok) props = found
    }

    onClosed: if (window.hasBackend()) backend.cancelPropertiesSize()

    Connections {
        target: root.window.hasBackend() ? backend : null
        function onPropertiesSizeReady(donePath, found) {
            if (donePath === root.path) root.contents = found
        }
    }

    function typeText() {
        if (props.isLink) return qsTr("Link")
        if (props.isDir) return props.project && props.project.root === props.path
            ? qsTr("Project") : qsTr("Folder")
        return props.mime || ""
    }

    function sizeText() {
        if (!props.isDir) return FormatUtils.formatBytes(props.size)
        if (!contents) return qsTr("counting …")
        var text = qsTr("%1 – %2 files, %3 folders")
            .arg(FormatUtils.formatBytes(contents.bytes)).arg(contents.files).arg(contents.folders)
        return contents.complete ? text : qsTr("at least %1").arg(text)
    }

    function dateText(iso) {
        if (!iso) return qsTr("not known")
        return Qt.formatDateTime(new Date(iso), Qt.locale().dateTimeFormat(Locale.ShortFormat))
    }

    function rightsText(rights) {
        var words = []
        for (var i = 0; i < (rights || []).length; i++) words.push(rightWords[rights[i]] || rights[i])
        return words.length ? words.join(", ") : qsTr("nothing")
    }

    function showApps() {
        appsOpen = !appsOpen
        if (appsOpen) apps = (backend.appsForEntry(path).apps || [])
    }

    function makeDefault(appId) {
        var done = backend.setDefaultApp(path, appId)
        appError = done.ok ? "" : qsTr("Could not make it the default.")
        reload()
        apps = (backend.appsForEntry(path).apps || [])
    }

    // The nine bits: who 0..2 (owner, group, others), what 0..2 (read, write, execute).
    function bit(who, what) {
        return 1 << ((2 - who) * 3 + (2 - what))
    }

    function toggleBit(who, what) {
        var mode = props.mode ^ bit(who, what)
        var done = backend.setLinuxMode(path, mode)
        if (done.ok) {
            modeError = ""
            reload()
            return
        }
        modeError = done.reason === "not_owner" ? qsTr("Only the owner may change this.")
            : done.reason === "permission" ? qsTr("The rights of this project do not allow it.")
            : done.reason === "no_linux_rights" ? qsTr("This drive has no Linux rights.")
            : qsTr("Could not change the rights.")
        reload()
    }

    contentItem: ScrollView {
        id: scroller
        clip: true
        contentWidth: availableWidth
        implicitHeight: body.implicitHeight

        ColumnLayout {
            id: body
            width: scroller.availableWidth
            spacing: 10

            // --- what SEITON says ----------------------------------------------------
            GridLayout {
                objectName: "seitonPart"
                Layout.fillWidth: true
                columns: 2
                columnSpacing: 14
                rowSpacing: 6
                visible: !!root.props.project || (root.props.tags || []).length > 0
                         || !!(root.props.acl && root.props.acl.hasAcls)

                Label { text: qsTr("Project"); color: window.dialogTextMuted; visible: !!root.props.project }
                Label {
                    objectName: "projectName"
                    visible: !!root.props.project
                    text: root.props.project ? root.props.project.name : ""
                    color: window.dialogTextStrong
                    font.bold: true
                }
                Label { text: qsTr("Tags"); color: window.dialogTextMuted; visible: (root.props.tags || []).length > 0 }
                Label {
                    visible: (root.props.tags || []).length > 0
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    text: (root.props.tags || []).join(", ")
                    color: window.dialogTextStrong
                }
                Label {
                    text: qsTr("You may")
                    color: window.dialogTextMuted
                    visible: !!(root.props.acl && root.props.acl.hasAcls)
                }
                Label {
                    objectName: "mineText"
                    visible: !!(root.props.acl && root.props.acl.hasAcls)
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    text: root.props.acl && root.props.acl.hasAcls ? root.rightsText(root.props.acl.mine) : ""
                    color: window.dialogTextStrong
                }
            }

            Label {
                visible: !!(root.props.acl && root.props.acl.hasAcls)
                text: qsTr("Who may do what here")
                color: window.dialogTextMuted
            }
            Repeater {
                objectName: "principals"
                model: root.props.acl && root.props.acl.hasAcls ? root.props.acl.principals : []
                delegate: RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    Label {
                        text: modelData.kind === "role" ? qsTr("%1 (group)").arg(modelData.name) : modelData.name
                        color: window.dialogTextStrong
                        font.bold: modelData.kind === "role"
                        Layout.preferredWidth: Math.round(body.width * 0.36)
                        elide: Text.ElideRight
                    }
                    Label {
                        Layout.fillWidth: true
                        wrapMode: Text.WordWrap
                        text: root.rightsText(modelData.rights)
                        color: window.dialogTextStrong
                    }
                    Button {
                        // Groups have rights per folder; persons belong to groups (whole project).
                        visible: root.props.acl.canEdit && (modelData.kind === "user" || root.props.isDir)
                        text: qsTr("Change …")
                        onClicked: {
                            if (modelData.kind === "role")
                                window.openAclRoleDialog(root.path, modelData.key, modelData.name, modelData.rights)
                            else
                                window.openAclPersonDialog(root.path, modelData.key)
                        }
                    }
                }
            }
            Label {
                visible: !!(root.props.acl && root.props.acl.hasAcls) && (root.props.acl.principals || []).length === 0
                text: qsTr("Nobody has rights here.")
                color: window.dialogTextMuted
            }

            Rectangle {
                Layout.fillWidth: true
                height: 1
                color: window.dialogPanelBorder
                visible: !!root.props.project || !!(root.props.acl && root.props.acl.hasAcls)
            }

            // --- what the file system says --------------------------------------------
            GridLayout {
                Layout.fillWidth: true
                columns: 2
                columnSpacing: 14
                rowSpacing: 6

                Label { text: qsTr("Type"); color: window.dialogTextMuted }
                Label { objectName: "typeText"; text: root.typeText(); color: window.dialogTextStrong }
                Label { text: qsTr("Points to"); color: window.dialogTextMuted; visible: !!root.props.isLink }
                Label {
                    visible: !!root.props.isLink
                    Layout.fillWidth: true
                    wrapMode: Text.WrapAnywhere
                    text: root.props.linkTarget || ""
                    color: window.dialogTextStrong
                }
                Label { text: qsTr("Size"); color: window.dialogTextMuted; visible: !root.props.isLink }
                Label {
                    objectName: "sizeText"
                    visible: !root.props.isLink
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    text: root.sizeText()
                    color: window.dialogTextStrong
                }
                Label { text: qsTr("Created"); color: window.dialogTextMuted }
                Label { text: root.dateText(root.props.created); color: window.dialogTextStrong }
                Label { text: qsTr("Modified"); color: window.dialogTextMuted }
                Label { text: root.dateText(root.props.modified); color: window.dialogTextStrong }
                Label { text: qsTr("Location"); color: window.dialogTextMuted }
                Label {
                    Layout.fillWidth: true
                    wrapMode: Text.WrapAnywhere
                    text: root.props.location || ""
                    color: window.dialogTextStrong
                }
                Label {
                    text: qsTr("Opens with")
                    color: window.dialogTextMuted
                    visible: !root.props.isDir && !root.props.isLink
                }
                RowLayout {
                    visible: !root.props.isDir && !root.props.isLink
                    spacing: 8
                    Label {
                        objectName: "defaultApp"
                        text: root.props.defaultApp && root.props.defaultApp.name
                            ? root.props.defaultApp.name : qsTr("no program set")
                        color: window.dialogTextStrong
                    }
                    Button {
                        objectName: "changeApp"
                        text: root.appsOpen ? qsTr("Done") : qsTr("Change …")
                        onClicked: root.showApps()
                    }
                }
            }
            // The programs for this kind, as every file browser sees them; the default
            // set here holds for all of them (xdg-mime).
            AppList {
                objectName: "propertiesApps"
                visible: root.appsOpen
                Layout.fillWidth: true
                window: root.window
                apps: root.apps
                actionText: qsTr("Make default")
                onAction: function(appId) { root.makeDefault(appId) }
            }
            Label {
                visible: root.appsOpen
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: qsTr("The default holds for all %1 files, in every file browser.").arg(root.props.mime || "")
                color: window.dialogTextMuted
                font.pixelSize: Math.round(window.baseFont * 0.9)
            }
            Label {
                objectName: "appError"
                visible: root.appError !== ""
                text: root.appError
                color: window.dialogTextStrong
            }

            // --- owner and Linux rights, folded ----------------------------------------
            Button {
                objectName: "linuxToggle"
                flat: true
                text: (root.linuxOpen ? "▾ " : "▸ ") + qsTr("Owner and Linux rights")
                onClicked: root.linuxOpen = !root.linuxOpen
            }
            ColumnLayout {
                visible: root.linuxOpen
                Layout.fillWidth: true
                spacing: 6
                Label {
                    text: qsTr("Owner: %1   Group: %2").arg(root.props.owner || "").arg(root.props.group || "")
                    color: window.dialogTextStrong
                }
                Label {
                    objectName: "noLinuxRights"
                    visible: root.props.linuxRights === false || !!root.props.isLink
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    text: root.props.isLink ? qsTr("A link has no rights of its own.")
                                            : qsTr("This drive has no Linux rights.")
                    color: window.dialogTextMuted
                }
                GridLayout {
                    objectName: "modeTable"
                    visible: root.props.linuxRights !== false && !root.props.isLink
                    columns: 4
                    columnSpacing: 12
                    rowSpacing: 0
                    Label { Layout.row: 0; Layout.column: 1; text: qsTr("read"); color: window.dialogTextMuted }
                    Label { Layout.row: 0; Layout.column: 2; text: qsTr("write"); color: window.dialogTextMuted }
                    Label {
                        Layout.row: 0
                        Layout.column: 3
                        text: root.props.isDir ? qsTr("enter") : qsTr("run")
                        color: window.dialogTextMuted
                    }
                    Repeater {
                        model: [qsTr("Owner"), qsTr("Group"), qsTr("Others")]
                        delegate: Label {
                            Layout.row: index + 1
                            Layout.column: 0
                            Layout.minimumWidth: 90
                            text: modelData
                            color: window.dialogTextStrong
                        }
                    }
                    Repeater {
                        model: 9
                        delegate: CheckBox {
                            readonly property int who: Math.floor(index / 3)
                            readonly property int what: index % 3
                            Layout.row: who + 1
                            Layout.column: what + 1
                            // set once: objectName as a binding stays empty in a delegate
                            Component.onCompleted: objectName = "modeBit_" + who + "_" + what
                            checked: ((root.props.mode || 0) & root.bit(who, what)) !== 0
                            enabled: !!root.props.isOwner
                            onClicked: root.toggleBit(who, what)
                        }
                    }
                }
                Label {
                    visible: !root.props.isOwner && root.props.linuxRights !== false && !root.props.isLink
                    text: qsTr("Only the owner may change this.")
                    color: window.dialogTextMuted
                }
                Label {
                    objectName: "modeError"
                    visible: root.modeError !== ""
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    text: root.modeError
                    color: window.dialogTextStrong
                }
            }
        }
    }
}
