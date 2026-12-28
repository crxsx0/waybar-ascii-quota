//@ pragma Env QT_QPA_PLATFORMTHEME=

// The panel. It quits when it closes, so nothing stays in memory.
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

ShellRoot {
    id: root

    readonly property string bin: Quickshell.env("ASCII_QUOTA_BIN") || "ascii-quota"
    readonly property string output: Quickshell.env("ASCII_QUOTA_OUTPUT") || ""
    property var quota: ({ providers: [], style: {}, show: "used" })
    readonly property var look: quota.style || {}
    readonly property var providers: quota.providers || []
    readonly property var active: providers.filter(p => p.enabled)
    property bool configuring: false
    property bool loading: false

    // Animations: "animations": false in the style turns them all off
    readonly property bool animate: look.animations ?? true
    property bool open: false
    property real presence: 1 // the card sliding into place
    property real intro: 0 // the rows appearing one after another
    property var drawn: ({}) // what each bar shows, so a refresh continues from there

    NumberAnimation {
        id: arrive
        target: root
        property: "presence"
        from: 0
        to: 1
        duration: 260
        easing.type: Easing.OutCubic
    }

    NumberAnimation {
        id: introduce
        target: root
        property: "intro"
        from: 0
        to: 1
        duration: 550
    }

    function playIntro() {
        if (animate)
            introduce.restart();
        else
            intro = 1;
    }

    // How visible the row number `index` is, from 0 to 1
    function reveal(index) {
        const rows = configuring ? providers.length : active.length;
        return Math.max(0, Math.min(1, intro * (rows + 1) - index));
    }

    // The compositor fades the window, glass included. Fading the card here
    // would leave its blur behind for a moment
    function close() {
        open = false;
        quit.start();
    }

    onConfiguringChanged: playIntro()
    property real now: Date.now() / 1000

    function load(text) {
        try {
            const data = JSON.parse(text);
            root.quota = data.fatal ? Object.assign({}, root.quota, { fatal: data.fatal }) : data;
        } catch (error) {
            root.quota = Object.assign({}, root.quota, { fatal: "Could not read ascii-quota." });
        }
        root.now = Date.now() / 1000;
        if (!root.open && !quit.running) {
            if (root.animate)
                arrive.start();
            root.playIntro();
            root.open = true;
        }
    }

    function refresh(force) {
        if (reader.running)
            return;
        reader.command = [bin, "refresh"].concat(force ? ["--force"] : []);
        slow.start();
        reader.running = true;
    }

    function edit(args) {
        if (editor.running)
            return;
        editor.command = [bin].concat(args);
        editor.running = true;
    }

    function toggleShow() {
        edit(["show", quota.show === "remaining" ? "used" : "remaining"]);
    }

    function countdown(when) {
        if (!when)
            return "";
        const minutes = Math.max(0, Math.ceil((when - now) / 60));
        if (minutes >= 1440)
            return Math.floor(minutes / 1440) + "d " + Math.floor(minutes % 1440 / 60) + "h";
        return minutes >= 60 ? Math.floor(minutes / 60) + "h " + minutes % 60 + "m" : minutes + "m";
    }

    function ago(when) {
        const minutes = Math.floor((now - when) / 60);
        return minutes < 1 ? "just now" : countdown(now + minutes * 60) + " ago";
    }

    // Cached numbers first, so the panel never opens empty
    Process {
        id: cached
        command: [root.bin, "state"]
        running: true
        stdout: StdioCollector {
            onStreamFinished: {
                root.load(text);
                root.refresh(false);
            }
        }
    }

    Process {
        id: reader
        stdout: StdioCollector { onStreamFinished: root.load(text) }
        onExited: {
            slow.stop();
            root.loading = false;
        }
    }

    Process {
        id: editor
        stdout: StdioCollector { onStreamFinished: root.load(text) }
        // A provider that was just enabled has no numbers yet
        onExited: root.refresh(false)
    }

    IpcHandler {
        target: "quota"
        function close(): void { root.close(); }
    }

    // Leaves time to answer the call: a failed call would open the panel again
    Timer {
        id: quit
        interval: 50
        onTriggered: Qt.quit()
    }

    // Only a read that takes a while shows the spinner
    Timer {
        id: slow
        interval: 250
        onTriggered: root.loading = true
    }

    // Keeps the numbers fresh while the panel stays open. The script decides what is due
    Timer {
        interval: 60000
        running: true
        repeat: true
        onTriggered: root.refresh(false)
    }

    Timer {
        interval: 15000
        running: true
        repeat: true
        onTriggered: root.now = Date.now() / 1000
    }

    component Label: Text {
        color: root.look.text || "#e1e1e1"
        font.family: root.look.font || "monospace"
        font.pixelSize: root.look.font_size || 14
        textFormat: Text.PlainText
    }

    component Action: Label {
        id: action
        signal clicked
        color: mouse.containsMouse ? (root.look.text || "#e1e1e1") : (root.look.dim || "#7a7a7a")
        Behavior on color {
            enabled: root.animate
            ColorAnimation { duration: 140 }
        }
        MouseArea {
            id: mouse
            anchors.fill: parent
            anchors.margins: -4
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: action.clicked()
        }
    }

    FontLoader {
        id: icons
        source: "file://" + Quickshell.shellDir + "/../icons/icons.otf" // relative paths cannot leave this folder
    }

    // The provider's logo, or its name when there is no logo for it
    component Logo: Label {
        required property var provider
        text: provider.icon || provider.name
        font.family: provider.icon ? icons.name : (root.look.font || "monospace")
        font.pixelSize: provider.icon ? (root.look.icon_size || 22) : (root.look.font_size || 14)
        font.bold: !provider.icon
    }

    component QuotaRow: Item {
        id: row
        required property var modelData
        required property string provider
        readonly property string key: provider + "/" + modelData.label
        readonly property bool known: modelData.used !== null
        readonly property real value: known ? (root.quota.show === "remaining" ? 100 - modelData.used : modelData.used) : 0
        readonly property int length: root.look.bar_length || 16
        property real shown: 0 // moves towards value
        // Any use at all fills at least one character
        readonly property int filled: shown > 0 ? Math.max(1, Math.round(shown / 100 * length)) : 0
        readonly property bool moving: grow.running && filled > 0

        onShownChanged: root.drawn[key] = shown
        Component.onCompleted: {
            const before = root.drawn[key] ?? 0;
            if (root.animate && before !== value) {
                grow.from = before;
                grow.start();
            } else {
                shown = value;
            }
        }

        NumberAnimation {
            id: grow
            target: row
            property: "shown"
            to: row.value
            duration: 800
            easing.type: Easing.OutCubic
        }

        width: parent ? parent.width : 0
        height: name.height + 8

        Label {
            id: name
            width: metrics.advanceWidth * 14
            anchors.verticalCenter: parent.verticalCenter
            text: row.modelData.label
            color: root.look.muted || "#aaaaaa"
            elide: Text.ElideRight
        }
        Row {
            anchors.left: name.right
            anchors.verticalCenter: parent.verticalCenter
            Label { text: "["; color: root.look.muted || "#aaaaaa" }
            Label { text: (root.look.bar_full || "#").repeat(row.filled - (row.moving ? 1 : 0)) + (row.moving ? ">" : "") }
            Label { text: (root.look.bar_empty || "-").repeat(row.length - row.filled); color: root.look.dim || "#7a7a7a" }
            Label { text: "]"; color: root.look.muted || "#aaaaaa" }
            Label { text: (row.known ? Math.round(row.shown) + "%" : "--").padStart(5) }
        }
        Label {
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            text: root.countdown(row.modelData.resets)
            color: root.look.dim || "#7a7a7a"
        }
    }

    PanelWindow {
        id: panel

        visible: root.open
        screen: Quickshell.screens.find(s => s.name === root.output) || Quickshell.screens[0]
        color: "transparent"
        anchors { top: true; bottom: true; left: true; right: true }
        exclusiveZone: 0 // stays below the bar, so its button can close the panel
        WlrLayershell.namespace: "widget-quota"
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive

        TextMetrics {
            id: metrics
            font.family: root.look.font || "monospace"
            font.pixelSize: root.look.font_size || 14
            text: "0"
        }

        // Clicking anywhere else closes it
        MouseArea {
            anchors.fill: parent
            onClicked: root.close()
        }

        Item {
            id: card
            anchors { top: parent.top; right: parent.right }
            anchors.topMargin: root.look.margin_top ?? 10
            anchors.rightMargin: root.look.margin_right ?? 14
            width: root.look.width || 470
            height: content.height + 48
            visible: root.look.font !== undefined || !!root.quota.fatal
            focus: true
            transform: [
                Scale {
                    origin.x: card.width
                    xScale: 0.96 + 0.04 * root.presence
                    yScale: xScale
                },
                Translate { y: -16 * (1 - root.presence) }
            ]

            Behavior on height {
                enabled: root.animate && root.presence === 1
                NumberAnimation { duration: 200; easing.type: Easing.OutCubic }
            }

            Keys.onEscapePressed: root.close()
            Keys.onPressed: event => {
                if (event.key === Qt.Key_Q)
                    root.close();
                else if (event.key === Qt.Key_R)
                    root.refresh(true);
                else if (event.key === Qt.Key_C)
                    root.configuring = !root.configuring;
                else if (event.key === Qt.Key_U)
                    root.toggleShow();
            }

            Rectangle {
                anchors.fill: parent
                radius: root.look.radius ?? 22
                color: Qt.alpha(root.look.background || "#080808", root.look.tint ?? 0.45)
                border.width: 1
                border.color: root.look.border || "#40ffffff"
            }

            // Light reflected on the top left corner
            Canvas {
                id: sheen
                readonly property real strength: root.look.sheen ?? 0.12
                readonly property real corner: Math.max(0, (root.look.radius ?? 22) - 1)
                anchors.fill: parent
                anchors.margins: 1
                onStrengthChanged: requestPaint()
                onCornerChanged: requestPaint()
                onPaint: {
                    const ctx = getContext("2d");
                    ctx.reset();
                    const light = ctx.createLinearGradient(0, 0, width * 0.6, height);
                    light.addColorStop(0, Qt.rgba(1, 1, 1, strength));
                    light.addColorStop(0.6, Qt.rgba(1, 1, 1, 0));
                    ctx.fillStyle = light;
                    ctx.roundedRect(0, 0, width, height, corner, corner);
                    ctx.fill();
                }
            }

            // Keeps clicks on the card from closing it
            MouseArea { anchors.fill: parent }

            Column {
                id: content
                x: 28
                y: 24
                width: parent.width - 56
                spacing: 18

                Item {
                    width: parent.width
                    height: title.height
                    Label {
                        id: title
                        text: root.configuring ? "[ quota / config ]" : "[ quota ]"
                        color: root.look.dim || "#7a7a7a"
                    }
                    Label {
                        anchors.right: parent.right
                        id: status
                        property int frame: 0
                        text: root.loading ? "reading " + "|/-\\"[frame] : (root.quota.show || "used")
                        Timer {
                            interval: 110
                            running: root.loading && root.animate
                            repeat: true
                            onTriggered: status.frame = (status.frame + 1) % 4
                        }
                        color: root.look.dim || "#7a7a7a"
                    }
                }

                Label {
                    visible: !!root.quota.fatal
                    width: parent.width
                    wrapMode: Text.Wrap
                    text: "! " + (root.quota.fatal || "")
                }

                Repeater {
                    model: root.configuring ? [] : root.active
                    Column {
                        id: section
                        required property var modelData
                        required property int index
                        width: content.width
                        spacing: 2
                        opacity: root.reveal(index)
                        x: 14 * (1 - opacity)

                        Item {
                            width: parent.width
                            height: heading.height + 4
                            Logo {
                                id: heading
                                provider: section.modelData
                                opacity: section.modelData.windows.length ? 1 : 0.45
                            }
                            Label {
                                anchors.right: parent.right
                                anchors.verticalCenter: parent.verticalCenter
                                text: section.modelData.plan
                                color: root.look.dim || "#7a7a7a"
                            }
                        }
                        Repeater {
                            model: section.modelData.windows
                            QuotaRow { provider: section.modelData.id }
                        }
                        Label {
                            visible: !!section.modelData.error
                            width: parent.width
                            wrapMode: Text.Wrap
                            color: root.look.muted || "#aaaaaa"
                            text: "! " + (section.modelData.error || "")
                                + (section.modelData.updated ? " (numbers from " + root.ago(section.modelData.updated) + ")" : "")
                        }
                        Label {
                            visible: !section.modelData.error && !section.modelData.windows.length
                            text: root.loading ? "..." : "no data yet"
                            color: root.look.dim || "#7a7a7a"
                        }
                    }
                }

                Label {
                    visible: !root.configuring && !root.active.length && !root.quota.fatal
                    text: "no providers enabled"
                    color: root.look.muted || "#aaaaaa"
                }

                Column {
                    visible: root.configuring
                    width: parent.width
                    spacing: 10
                    Repeater {
                        model: root.configuring ? root.providers : []
                        Item {
                            id: option
                            required property var modelData
                            required property int index
                            width: content.width
                            height: check.height
                            opacity: root.reveal(index)
                            x: 14 * (1 - opacity)
                            Row {
                                id: check
                                spacing: 10
                                opacity: option.modelData.enabled ? 1 : choose.containsMouse ? 0.6 : 0.3
                                Behavior on opacity {
                                    enabled: root.animate
                                    NumberAnimation { duration: 140 }
                                }
                                Label {
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: option.modelData.enabled ? "[x]" : "[ ]"
                                }
                                Logo { provider: option.modelData }
                                Label {
                                    anchors.verticalCenter: parent.verticalCenter
                                    visible: !!option.modelData.icon
                                    text: option.modelData.name
                                }
                            }
                            MouseArea {
                                id: choose
                                anchors.fill: check
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: root.edit([option.modelData.enabled ? "disable" : "enable", option.modelData.id])
                            }
                            Row {
                                anchors.right: parent.right
                                anchors.verticalCenter: parent.verticalCenter
                                spacing: 12
                                Action { text: "[up]"; onClicked: root.edit(["move", option.modelData.id, "up"]) }
                                Action { text: "[down]"; onClicked: root.edit(["move", option.modelData.id, "down"]) }
                            }
                        }
                    }
                }

                Row {
                    spacing: 16
                    Action { text: "[r]efresh"; onClicked: root.refresh(true) }
                    Action { text: "[u]sed/left"; onClicked: root.toggleShow() }
                    Action { text: root.configuring ? "[c] back" : "[c]onfig"; onClicked: root.configuring = !root.configuring }
                }
            }
        }
    }
}
