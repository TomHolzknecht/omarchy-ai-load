pragma ComponentBehavior: Bound

import QtQuick
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "io.github.tomholzknecht.loaded-models"
  // Fills the bar's thickness and takes one icon slot along it, on every edge.
  implicitWidth: vertical ? barSize : button.implicitWidth
  implicitHeight: vertical ? button.implicitHeight : barSize

  property bool popupOpen: false
  property var snapshot: null
  property bool failed: false
  readonly property var models: snapshot && Array.isArray(snapshot.models) ? snapshot.models : []
  readonly property var gpu: snapshot && snapshot.gpu ? snapshot.gpu : null

  readonly property int modelMemory: models.reduce(function(sum, model) { return sum + model.vram }, 0)

  function close() { popupOpen = false }
  function gigabytes(mib) { return Commons.I18n.formatNumber(mib / 1024, 1) }

  function apply(text) {
    try {
      snapshot = JSON.parse(text)
      failed = false
    } catch (e) {
      failed = true
    }
  }

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  Process {
    id: reader
    command: ["/usr/bin/python3", "-I", decodeURIComponent(String(Qt.resolvedUrl("models.py")).replace("file://", ""))]
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: root.apply(text)
    }
  }

  // Only reads while the card is open.
  Timer {
    interval: 2000
    repeat: true
    triggeredOnStart: true
    running: root.popupOpen
    onTriggered: if (!reader.running) reader.running = true
  }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "󰘚"
    tooltipText: strings.t("title")
    onPressed: function(mouseButton) { root.popupOpen = !root.popupOpen }
  }

  component PlainText: Text {
    textFormat: Text.PlainText
    color: Commons.Color.popups.text
    font.family: Style.font.family
    font.pixelSize: Style.font.body
    // Set explicitly so that model names follow the card in right-to-left languages.
    horizontalAlignment: Text.AlignLeft
    wrapMode: elide === Text.ElideNone ? Text.Wrap : Text.NoWrap
  }

  PopupCard {
    id: popup
    anchorItem: root
    bar: root.bar
    owner: root
    open: root.popupOpen
    contentWidth: popup.fittedContentWidth(Style.space(380))
    contentHeight: popup.fittedContentHeight(column.implicitHeight)

    Column {
      id: column
      width: parent.width
      spacing: Style.space(10)

      PlainText {
        width: parent.width
        text: strings.t("title")
        font.pixelSize: Style.font.subtitle
        font.bold: true
      }

      Column {
        width: parent.width
        spacing: Style.space(5)
        visible: root.snapshot !== null

        PlainText {
          width: parent.width
          text: root.gpu ? strings.t("usage").arg(root.gigabytes(root.gpu.used)).arg(root.gigabytes(root.gpu.total)) : strings.t("missing")
        }
        Rectangle {
          visible: root.gpu !== null
          width: parent.width
          height: Style.space(5)
          radius: height / 2
          color: Util.alpha(Commons.Color.popups.text, 0.15)
          // Everything in use, with the models' share drawn over it.
          Rectangle {
            anchors.left: parent.left
            width: root.gpu ? parent.width * Math.min(1, root.gpu.used / Math.max(1, root.gpu.total)) : 0
            height: parent.height
            radius: parent.radius
            color: Util.alpha(Commons.Color.popups.text, 0.45)
          }
          Rectangle {
            anchors.left: parent.left
            width: root.gpu ? parent.width * Math.min(1, root.modelMemory / Math.max(1, root.gpu.total)) : 0
            height: parent.height
            radius: parent.radius
            color: Commons.Color.accent
          }
        }
        PlainText {
          width: parent.width
          visible: root.gpu !== null
          opacity: 0.65
          font.pixelSize: Style.font.caption
          text: root.gpu ? strings.t("legend").arg(root.gigabytes(root.modelMemory))
            .arg(root.gigabytes(Math.max(0, root.gpu.used - root.modelMemory)))
            .arg(root.gigabytes(Math.max(0, root.gpu.total - root.gpu.used))) : ""
        }
      }

      PlainText {
        width: parent.width
        visible: root.failed || root.models.length === 0
        text: root.failed ? strings.t("error") : root.snapshot === null ? strings.t("loading") : strings.t("none")
      }

      Repeater {
        model: root.models

        Item {
          id: entry
          required property var modelData
          readonly property string where: modelData.where
          readonly property bool onGpu: where === "gpu" || where === "split"
          readonly property real memory: where === "cpu" ? modelData.ram : modelData.vram
          width: column.width
          height: labels.implicitHeight

          Column {
            id: labels
            anchors.left: parent.left
            anchors.right: place.left
            anchors.rightMargin: Style.space(12)
            spacing: Style.space(1)

            PlainText {
              width: parent.width
              elide: Text.ElideRight
              text: entry.modelData.name || strings.t("other")
            }
            PlainText {
              width: parent.width
              elide: Text.ElideRight
              opacity: 0.65
              font.pixelSize: Style.font.caption
              text: entry.modelData.app
            }
          }

          Column {
            id: place
            anchors.right: parent.right
            spacing: Style.space(1)

            PlainText {
              anchors.right: parent.right
              font.bold: true
              color: entry.onGpu ? Commons.Color.accent : Commons.Color.popups.text
              text: entry.where === "gpu" ? "GPU" : entry.where === "cpu" ? "CPU" : entry.where === "split" ? "GPU + CPU" : strings.t("unclear")
            }
            PlainText {
              anchors.right: parent.right
              visible: entry.memory > 0
              opacity: 0.65
              font.pixelSize: Style.font.caption
              text: entry.where === "split"
                ? strings.t("size.split").arg(root.gigabytes(entry.modelData.vram)).arg(root.gigabytes(entry.modelData.ram))
                : strings.t("size").arg(root.gigabytes(entry.memory))
            }
          }
        }
      }
    }
  }
}
