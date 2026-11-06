import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const NODE_TYPE = "LoraPromptPlot";
const ROWS_KEY = "loraPromptRows";
const ROW_HEIGHT = 28;
const MARGIN = 10;

/** Fetch the current LoRA names from ComfyUI's built-in model-only loader. */
async function fetchLoraChoices() {
  const response = await api.fetchApi("/object_info/LoraLoaderModelOnly");
  if (!response.ok) {
    throw new Error(`Could not load LoRA list (${response.status})`);
  }
  const info = await response.json();
  const names = info?.LoraLoaderModelOnly?.input?.required?.lora_name?.[0];
  if (!Array.isArray(names)) {
    throw new Error("ComfyUI did not return the LoRA list");
  }
  return ["None", ...names];
}

/** Return the dynamic row widgets in their displayed order. */
function loraWidgets(node) {
  return (node.widgets || []).filter((widget) => widget.loraPromptRole === "lora");
}

/** Copy the current row values into node properties for workflow persistence. */
function syncProperties(node) {
  node.properties = node.properties || {};
  node.properties[ROWS_KEY] = loraWidgets(node).map((widget) => ({ ...widget.value }));
}

/** Mark the graph dirty after a row setting changes. */
function markChanged(node) {
  syncProperties(node);
  node.graph?.change?.();
  node.setDirtyCanvas(true, true);
}

/** Resize the node to fit its current dynamic rows. */
function resize(node) {
  const [minWidth, minHeight] = node.computeSize();
  node.setSize([Math.max(node.size[0], minWidth), minHeight]);
  node.setDirtyCanvas(true, true);
}

/** Use the final path component as the compact label displayed in a row. */
function shortName(name) {
  if (!name || name === "None") return "Choose a LoRA...";
  return String(name).replace(/\\/g, "/").split("/").pop();
}

/** Draw the on/off switch used at the left of each LoRA row. */
function drawToggle(ctx, x, y, height, enabled) {
  const width = 32;
  const toggleHeight = 16;
  const top = y + (height - toggleHeight) / 2;
  ctx.beginPath();
  ctx.roundRect(x, top, width, toggleHeight, toggleHeight / 2);
  ctx.fillStyle = enabled ? "#3d8c5a" : "#414141";
  ctx.fill();
  ctx.beginPath();
  ctx.arc(enabled ? x + width - 8 : x + 8, top + toggleHeight / 2, 6, 0, Math.PI * 2);
  ctx.fillStyle = enabled ? "#d8f5e4" : "#aaa";
  ctx.fill();
}

/** Open ComfyUI's native context menu and update the row when a LoRA is chosen. */
function loraNameMenu(widget, event) {
  fetchLoraChoices()
    .then((choices) => {
      new LiteGraph.ContextMenu(choices, {
        event,
        title: "Choose a LoRA",
        scale: Math.max(1, app.canvas?.ds?.scale || 1),
        className: "dark",
        callback(value) {
          if (typeof value !== "string") return;
          widget.value = { ...widget.value, lora: value };
          markChanged(widget.node);
        },
      });
    })
    .catch((error) => {
      console.error("[Auto LoRA Prompt Plot] Failed to load LoRA list", error);
      alert(error.message);
    });
}

/** Create one compact row widget with a toggle, picker label, and remove affordance. */
function makeLoraWidget(node, name, value = {}) {
  const widget = {
    name,
    type: "H3_LORA",
    value: {
      on: value.on !== false,
      lora: typeof value.lora === "string" ? value.lora : "None",
    },
    serialize: true,
    options: { serialize: true },
    loraPromptRole: "lora",
    hitAreas: {},

    /** Reserve one compact line in the node's widget layout. */
    computeSize() {
      return [node.size[0], ROW_HEIGHT];
    },

    /** Paint the row and record the mouse regions for its three controls. */
    draw(ctx, _node, width, y, height) {
      const left = MARGIN;
      const right = width - MARGIN;
      const centerY = y + height / 2;

      ctx.save();
      ctx.beginPath();
      ctx.roundRect(left, y + 1, right - left, height - 2, 6);
      ctx.fillStyle = this.value.on ? "#2b2b2b" : "#232323";
      ctx.fill();

      const toggleX = left + 8;
      drawToggle(ctx, toggleX, y, height, this.value.on);
      this.hitAreas.toggle = [toggleX, toggleX + 32];

      const removeX = right - 26;
      ctx.fillStyle = "#999";
      ctx.font = "16px sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("×", removeX + 8, centerY);
      this.hitAreas.remove = [removeX, right];

      const nameX = toggleX + 44;
      const maxNameWidth = removeX - nameX - 10;
      let label = shortName(this.value.lora);
      ctx.font = "12px sans-serif";
      while (label.length > 4 && ctx.measureText(`${label}…`).width > maxNameWidth) {
        label = label.slice(0, -1);
      }
      if (label !== shortName(this.value.lora)) label += "…";
      ctx.textAlign = "left";
      ctx.fillStyle = this.value.on ? "#e8e8e8" : "#777";
      ctx.fillText(label, nameX, centerY);
      ctx.fillStyle = "#888";
      ctx.fillText("▾", removeX - 10, centerY);
      this.hitAreas.name = [nameX - 4, removeX - 12];
      ctx.restore();
    },

    /** Handle enable/disable, removal, and LoRA selection clicks. */
    mouse(event, pos) {
      if (event.type !== "pointerdown") return false;
      const hit = (area) => pos[0] >= area[0] && pos[0] <= area[1];

      if (hit(this.hitAreas.toggle)) {
        this.value = { ...this.value, on: !this.value.on };
        markChanged(node);
        return true;
      }
      if (hit(this.hitAreas.remove)) {
        node.widgets = node.widgets.filter((entry) => entry !== this);
        node.widgets
          .filter((entry) => entry.loraPromptRole === "lora")
          .forEach((entry, index) => {
            entry.name = `lora_${index + 1}`;
          });
        markChanged(node);
        resize(node);
        return true;
      }
      if (hit(this.hitAreas.name)) {
        loraNameMenu(this, event);
        return true;
      }
      return false;
    },

    /** Save both the selected LoRA and its enabled state in the workflow. */
    serializeValue() {
      return { ...this.value };
    },
  };
  widget.node = node;
  return widget;
}

/** Insert a new LoRA row above the persistent add-row button. */
function addLoraRow(node, value = {}, notify = true) {
  const widget = makeLoraWidget(node, `lora_${loraWidgets(node).length + 1}`, value);
  node.widgets = node.widgets || [];
  const addIndex = node.widgets.findIndex((entry) => entry.loraPromptRole === "add");
  if (addIndex < 0) node.widgets.push(widget);
  else node.widgets.splice(addIndex, 0, widget);
  if (notify) markChanged(node);
  resize(node);
  return widget;
}

/** Normalize either an old string value or the current row object format. */
function rowValue(value) {
  if (typeof value === "string") return { on: true, lora: value };
  if (value && typeof value === "object" && typeof value.lora === "string") {
    return { on: value.on !== false, lora: value.lora };
  }
  return null;
}

/** Restore dynamic rows from current node properties or legacy widget values. */
function extractRows(info) {
  const saved = info?.properties?.[ROWS_KEY];
  if (Array.isArray(saved)) return saved.map(rowValue).filter(Boolean);

  const named = info?.widgets_values_named;
  if (named && typeof named === "object") {
    const rows = Object.entries(named)
      .map(([name, value]) => {
        const match = /^lora_(\d+)$/.exec(name);
        const row = rowValue(value);
        return match && row ? [Number(match[1]), row] : null;
      })
      .filter(Boolean)
      .sort((a, b) => a[0] - b[0])
      .map(([, row]) => row);
    if (rows.length) return rows;
  }

  const values = info?.widgets_values;
  const widgetNames = (info?.inputs || [])
    .filter((input) => input.widget)
    .map((input) => input.name);
  if (Array.isArray(values)) {
    const rows = widgetNames
      .map((name, index) => {
        const match = /^lora_(\d+)$/.exec(name);
        const row = rowValue(values[index]);
        return match && row ? [Number(match[1]), row] : null;
      })
      .filter(Boolean)
      .sort((a, b) => a[0] - b[0])
      .map(([, row]) => row);
    if (rows.length) return rows;
  }
  return null;
}

/** Replace existing rows with the saved set without marking the graph edited. */
function restoreRows(node, rows) {
  node.widgets = (node.widgets || []).filter((widget) => widget.loraPromptRole !== "lora");
  for (const row of rows) addLoraRow(node, row, false);
  syncProperties(node);
  resize(node);
}

/** Attach dynamic row creation and workflow save/restore hooks to this node. */
app.registerExtension({
  name: "autoLora.promptPlot.dynamicRows",

  /** Patch the registered node lifecycle to manage and persist dynamic rows. */
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name !== NODE_TYPE) return;

    const onNodeCreated = nodeType.prototype.onNodeCreated;
    /** Add the persistent button that creates new LoRA rows. */
    nodeType.prototype.onNodeCreated = function () {
      onNodeCreated?.apply(this, arguments);
      this.serialize_widgets = true;
      const add = this.addWidget("button", "➕ Add LoRA", null, () => {
        addLoraRow(this);
      });
      add.loraPromptRole = "add";
      add.serialize = false;
    };

    const configure = nodeType.prototype.configure;
    /** Restore the saved dynamic rows after LiteGraph configures the node. */
    nodeType.prototype.configure = function (info) {
      const rows = extractRows(info);
      const result = configure?.apply(this, arguments);
      if (rows !== null) restoreRows(this, rows);
      return result;
    };

    const onSerialize = nodeType.prototype.onSerialize;
    /** Persist the row list separately from transient button widget values. */
    nodeType.prototype.onSerialize = function (info) {
      onSerialize?.apply(this, arguments);
      syncProperties(this);
      info.properties = info.properties || {};
      info.properties[ROWS_KEY] = loraWidgets(this).map((widget) => ({ ...widget.value }));
    };
  },
});
