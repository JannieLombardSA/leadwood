// Leadwood panel widget for KDE Plasma 6.
// Runs the panel reader every few seconds and shows its text. All words
// come from the reader (the app's words file); colours come from the
// Plasma theme. Leadwood fills in the reader and opener commands
// and the update interval when it installs the widget.
import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.components as PlasmaComponents
import org.kde.plasma.plasma5support as Plasma5Support
import org.kde.kirigami as Kirigami

PlasmoidItem {
    id: root

    // The text on the panel, e.g. "46 °C · 37 %"; empty until the
    // first reading arrives.
    property string shown: ""
    // "good", "warning" or "critical": colours the text.
    property string level: "good"
    // Shell commands, filled in at install time: one prints a reading
    // as JSON, the other opens Leadwood.
    readonly property string readerCommand: @READER@
    readonly property string openerCommand: @OPENER@

    // On a panel, show the small (compact) view rather than a popup.
    preferredRepresentation: compactRepresentation
    toolTipMainText: "Leadwood"
    toolTipSubText: ""

    /**
     * Choose the text colour for the current level.
     * Status colours come from the Plasma theme, so they match the
     * desktop, light or dark.
     * @returns {color} the theme's colour for the level
     */
    function levelColour() {
        if (root.level === "critical") {
            return Kirigami.Theme.negativeTextColor;
        }
        if (root.level === "warning") {
            return Kirigami.Theme.neutralTextColor;
        }
        return Kirigami.Theme.textColor;
    }

    // Runs shell commands. Plasma's "executable" engine runs a command
    // when it is connected as a source and reports its output once,
    // in onNewData; disconnecting lets the same command run again.
    Plasma5Support.DataSource {
        id: runner
        engine: "executable"
        connectedSources: []
        onNewData: function (source, data) {
            disconnectSource(source);
            if (source === root.readerCommand) {
                root.showReading(data);
            }
        }
    }

    /**
     * Show one reading. If the reader failed, show a dash and put its
     * error in the tooltip, so the problem can be seen by hovering.
     * @param {object} data - the engine's result: "stdout" holds the
     *     reader's JSON, "stderr" any error it printed
     */
    function showReading(data) {
        try {
            const reading = JSON.parse(data["stdout"]);
            root.shown = reading.text;
            root.level = reading.level;
            root.toolTipMainText = reading.title;
            root.toolTipSubText = reading.tooltip;
        } catch (error) {
            root.shown = "–";
            root.level = "good";
            root.toolTipSubText = (data["stderr"] || String(error)).trim();
        }
    }

    // Starts a reading at once, then every interval (milliseconds).
    Timer {
        interval: @INTERVAL@
        running: true
        repeat: true
        triggeredOnStart: true
        onTriggered: runner.connectSource(root.readerCommand)
    }

    // The icon and figures, used both on a panel and on the desktop.
    // The app's icon is always shown, so the widget can never be an
    // invisible gap; the figures follow it once they have been read.
    component Figures: RowLayout {
        spacing: Kirigami.Units.smallSpacing

        Kirigami.Icon {
            source: "io.github.jannielombardsa.Leadwood"
            fallback: "video-display"
            Layout.preferredWidth: Kirigami.Units.iconSizes.small
            Layout.preferredHeight: Kirigami.Units.iconSizes.small
        }

        PlasmaComponents.Label {
            text: root.shown
            visible: root.shown !== ""
            color: root.levelColour()
        }
    }

    // Plasma sizes a widget from these Layout values, so they must be
    // set explicitly; without them the widget is drawn zero pixels wide.
    compactRepresentation: MouseArea {
        readonly property int padding: Kirigami.Units.smallSpacing
        implicitWidth: figures.implicitWidth + padding * 2
        implicitHeight: figures.implicitHeight
        Layout.minimumWidth: implicitWidth
        Layout.preferredWidth: implicitWidth
        Layout.minimumHeight: implicitHeight
        hoverEnabled: true
        onClicked: runner.connectSource(root.openerCommand)

        Figures {
            id: figures
            anchors.centerIn: parent
        }
    }

    fullRepresentation: MouseArea {
        implicitWidth: figures.implicitWidth
        implicitHeight: figures.implicitHeight
        Layout.minimumWidth: implicitWidth
        Layout.minimumHeight: implicitHeight
        Layout.preferredWidth: implicitWidth
        Layout.preferredHeight: implicitHeight
        onClicked: runner.connectSource(root.openerCommand)

        Figures {
            id: figures
            anchors.centerIn: parent
        }
    }
}
