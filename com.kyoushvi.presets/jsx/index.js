(function (thisObj) {// ----- EXTENDSCRIPT INCLUDES ------ //"object"!=typeof JSON&&(JSON={}),function(){"use strict";var rx_one=/^[\],:{}\s]*$/,rx_two=/\\(?:["\\\/bfnrt]|u[0-9a-fA-F]{4})/g,rx_three=/"[^"\\\n\r]*"|true|false|null|-?\d+(?:\.\d*)?(?:[eE][+\-]?\d+)?/g,rx_four=/(?:^|:|,)(?:\s*\[)+/g,rx_escapable=/[\\\"\u0000-\u001f\u007f-\u009f\u00ad\u0600-\u0604\u070f\u17b4\u17b5\u200c-\u200f\u2028-\u202f\u2060-\u206f\ufeff\ufff0-\uffff]/g,rx_dangerous=/[\u0000\u00ad\u0600-\u0604\u070f\u17b4\u17b5\u200c-\u200f\u2028-\u202f\u2060-\u206f\ufeff\ufff0-\uffff]/g,gap,indent,meta,rep;function f(t){return t<10?"0"+t:t}function this_value(){return this.valueOf()}function quote(t){return rx_escapable.lastIndex=0,rx_escapable.test(t)?'"'+t.replace(rx_escapable,function(t){var e=meta[t];return"string"==typeof e?e:"\\u"+("0000"+t.charCodeAt(0).toString(16)).slice(-4)})+'"':'"'+t+'"'}function str(t,e){var r,n,o,u,f,a=gap,i=e[t];switch(i&&"object"==typeof i&&"function"==typeof i.toJSON&&(i=i.toJSON(t)),"function"==typeof rep&&(i=rep.call(e,t,i)),typeof i){case"string":return quote(i);case"number":return isFinite(i)?String(i):"null";case"boolean":case"null":return String(i);case"object":if(!i)return"null";if(gap+=indent,f=[],"[object Array]"===Object.prototype.toString.apply(i)){for(u=i.length,r=0;r<u;r+=1)f[r]=str(r,i)||"null";return o=0===f.length?"[]":gap?"[\n"+gap+f.join(",\n"+gap)+"\n"+a+"]":"["+f.join(",")+"]",gap=a,o}if(rep&&"object"==typeof rep)for(u=rep.length,r=0;r<u;r+=1)"string"==typeof rep[r]&&(o=str(n=rep[r],i))&&f.push(quote(n)+(gap?": ":":")+o);else for(n in i)Object.prototype.hasOwnProperty.call(i,n)&&(o=str(n,i))&&f.push(quote(n)+(gap?": ":":")+o);return o=0===f.length?"{}":gap?"{\n"+gap+f.join(",\n"+gap)+"\n"+a+"}":"{"+f.join(",")+"}",gap=a,o}}"function"!=typeof Date.prototype.toJSON&&(Date.prototype.toJSON=function(){return isFinite(this.valueOf())?this.getUTCFullYear()+"-"+f(this.getUTCMonth()+1)+"-"+f(this.getUTCDate())+"T"+f(this.getUTCHours())+":"+f(this.getUTCMinutes())+":"+f(this.getUTCSeconds())+"Z":null},Boolean.prototype.toJSON=this_value,Number.prototype.toJSON=this_value,String.prototype.toJSON=this_value),"function"!=typeof JSON.stringify&&(meta={"\b":"\\b","\t":"\\t","\n":"\\n","\f":"\\f","\r":"\\r",'"':'\\"',"\\":"\\\\"},JSON.stringify=function(t,e,r){var n;if(gap="",indent="","number"==typeof r)for(n=0;n<r;n+=1)indent+=" ";else"string"==typeof r&&(indent=r);if(rep=e,e&&"function"!=typeof e&&("object"!=typeof e||"number"!=typeof e.length))throw new Error("JSON.stringify");return str("",{"":t})}),"function"!=typeof JSON.parse&&(JSON.parse=function(text,reviver){var j;function walk(t,e){var r,n,o=t[e];if(o&&"object"==typeof o)for(r in o)Object.prototype.hasOwnProperty.call(o,r)&&(void 0!==(n=walk(o,r))?o[r]=n:delete o[r]);return reviver.call(t,e,o)}if(text=String(text),rx_dangerous.lastIndex=0,rx_dangerous.test(text)&&(text=text.replace(rx_dangerous,function(t){return"\\u"+("0000"+t.charCodeAt(0).toString(16)).slice(-4)})),rx_one.test(text.replace(rx_two,"@").replace(rx_three,"]").replace(rx_four,"")))return j=eval("("+text+")"),"function"==typeof reviver?walk({"":j},""):j;throw new SyntaxError("JSON.parse")})}();// ---------------------------------- //// ----- EXTENDSCRIPT PONYFILLS -----function __objectFreeze(obj) { return obj; }// ---------------------------------- ///**
 * Every CEP manifest setting lives here.
 * `CSXS/manifest.xml` is generated automatically by vite-cep-plugin into `dist/cep/CSXS/`
 * on every `npm run dev` / `npm run build` — do not edit the manifest by hand.
 */
var config = {
  id: "com.kyoushvi.presets"};

var ns = config.id;

/**
 * Data types shared by the panel (src/js) and the ExtendScript host (src/jsx).
 * Contains only `type`/`interface` declarations + constants → safe to import from both sides (ES3).
 */

/** What every host action returns. Host functions never throw. */

/** Undo group label prefix of every host action. */
var UNDO_PREFIX = "KyoushviPresets: ";

/** The menu command that writes an .ffx (Animation > Save Animation Preset...). */
var SAVE_COMMAND_NAMES = ["Save Animation Preset...", "Save Animation Preset\u2026"];

/**
 * Command id used when the name lookup fails (non-English After Effects). Command ids do not change
 * with the UI language; 0 = unknown (fill in from spike/kpresets-spike.jsx).
 */
var SAVE_COMMAND_FALLBACK_ID = 0;

/** AE label colour "Purple" — the UI's default for adjustment layers. */
var ADJUSTMENT_LABEL = 5;

function _typeof$1(o) { "@babel/helpers - typeof"; return _typeof$1 = "function" == typeof Symbol && "symbol" == typeof Symbol.iterator ? function (o) { return typeof o; } : function (o) { return o && "function" == typeof Symbol && o.constructor === Symbol && o !== Symbol.prototype ? "symbol" : typeof o; }, _typeof$1(o); }
var MSG_NO_COMP = "No active composition. Open a composition first.";

/**
 * Get the active comp. While the panel has focus, activeItem is sometimes not a comp →
 * (only for actions) try to activate the last composition viewer.
 * `allowActivate` = false for passive checks (panel hover) so AE's focus does not change.
 */
var getActiveComp = function getActiveComp(allowActivate) {
  if (!app.project) return null;
  var item = app.project.activeItem;
  if (item && item instanceof CompItem) return item;
  if (!allowActivate) return null;
  try {
    if (app.activeViewer && app.activeViewer.type === ViewerType.VIEWER_COMPOSITION) {
      app.activeViewer.setActive();
      item = app.project.activeItem;
      if (item && item instanceof CompItem) return item;
    }
  } catch (e) {}
  return null;
};
var result = function result(status, message, count, details) {
  return {
    status: status,
    message: message,
    count: count,
    details: details
  };
};
var errorResult = function errorResult(message, details) {
  return result("error", message, 0, []);
};
var errorText = function errorText(e) {
  if (e && _typeof$1(e) === "object" && "message" in e) return String(e.message);
  return String(e);
};

/**
 * Run `fn` inside ONE undo group labelled "KyoushviPresets: <label>". An exception inside `fn` becomes
 * an error result (the undo group still closes, so Ctrl+Z reverts whatever was done).
 */
var runUndo = function runUndo(label, fn) {
  app.beginUndoGroup(UNDO_PREFIX + label);
  try {
    return fn();
  } catch (e) {
    return errorResult("Something went wrong: " + errorText(e));
  } finally {
    app.endUndoGroup();
  }
};
var finite = function finite(v) {
  return typeof v === "number" && isFinite(v);
};

/** A composition by id (project item id). */
var findComp = function findComp(id) {
  if (!finite(id) || !app.project) return null;
  try {
    var item = app.project.itemByID(id);
    if (item && item instanceof CompItem) return item;
  } catch (e) {}
  for (var i = 1; i <= app.project.numItems; i++) {
    var it = app.project.item(i);
    if (it instanceof CompItem && it.id === id) return it;
  }
  return null;
};

/** The selected layers of `comp`, in timeline order (index ascending). */
var selectedByIndex = function selectedByIndex(comp) {
  var sel = comp.selectedLayers;
  var out = [];
  for (var i = 0; i < sel.length; i++) out.push(sel[i]);
  out.sort(function (a, b) {
    return a.index - b.index;
  });
  return out;
};

/** Deselect every layer of `comp`, then select `layers`. */
var selectOnly = function selectOnly(comp, layers) {
  try {
    for (var i = 1; i <= comp.numLayers; i++) {
      var l = comp.layer(i);
      if (l.selected) l.selected = false;
    }
    for (var _i = 0; _i < layers.length; _i++) layers[_i].selected = true;
  } catch (e) {}
};

/** `base`, or `base 2`, `base 3`, … — the first name no layer of `comp` has. */
var uniqueLayerName = function uniqueLayerName(comp, base) {
  var used = {};
  for (var i = 1; i <= comp.numLayers; i++) used[comp.layer(i).name] = true;
  if (!used[base]) return base;
  var n = 2;
  while (used[base + " " + n]) n++;
  return base + " " + n;
};
var SPAN_EPS = 1e-4;

/**
 * Set a layer's In or Out point and check where it landed. After Effects 2026 was seen placing the Out
 * of a new null one In-point too late (Out = In + Out) after its startTime had been moved; a setter
 * that lands off by a constant like that is corrected once, anything else is left at the plain value.
 */
var settleTime = function settleTime(layer, key, want) {
  var l = layer;
  l[key] = want;
  var err = l[key] - want;
  if (Math.abs(err) <= SPAN_EPS) return;
  l[key] = want - err;
  if (Math.abs(l[key] - want) > Math.abs(err)) l[key] = want;
};

/**
 * Trim a new solid / adjustment layer to [inPoint, outPoint) by setting only In and Out, like After
 * Effects does itself — moving its startTime first is what made the Out point overshoot. The order
 * keeps In < Out at every step.
 */
var setSpan = function setSpan(layer, inPoint, outPoint) {
  if (inPoint < layer.outPoint) {
    settleTime(layer, "inPoint", inPoint);
    settleTime(layer, "outPoint", outPoint);
  } else {
    settleTime(layer, "outPoint", outPoint);
    settleTime(layer, "inPoint", inPoint);
  }
};
var plural = function plural(n, one, many) {
  return n + " " + (n === 1 ? one : many);
};

/**
 * What the panel needs to know about After Effects: the active comp and selection (header chip, apply
 * hints, save), and the installed effects (missing-plugin warnings).
 *
 * ES3 note: see common.ts.
 */


/** Documents/Adobe/After Effects <year>/User Presets — where AE's "Save Animation Preset" opens. */
var userPresetsDir = function userPresetsDir() {
  var year = "";
  try {
    var major = parseInt(String(app.version).split(".")[0], 10);
    if (major >= 22) year = String(2000 + major);
  } catch (e) {}
  try {
    return Folder.myDocuments.fsName + "/Adobe/After Effects " + year + "/User Presets";
  } catch (e) {
    return "";
  }
};
var kindOf = function kindOf(l) {
  try {
    if (l instanceof TextLayer) return "text";
    if (l instanceof ShapeLayer) return "shape";
    if (l instanceof CameraLayer) return "camera";
    if (l instanceof LightLayer) return "light";
    if (l.nullLayer) return "null";
    if (l.adjustmentLayer) return "adjustment";
  } catch (e) {}
  return "av";
};
var getContext = function getContext() {
  var ctx = {
    hasComp: false,
    compId: 0,
    compName: "",
    frameDuration: 1 / 30,
    time: 0,
    duration: 0,
    workAreaStart: 0,
    workAreaDuration: 0,
    selectedLayers: 0,
    span: null,
    layerKinds: "",
    selectedProps: 0,
    selectedEffects: [],
    aeVersion: "",
    userPresetsDir: ""
  };
  try {
    ctx.aeVersion = String(app.version);
    ctx.userPresetsDir = userPresetsDir();
    var comp = getActiveComp();
    if (!comp) return ctx;
    ctx.hasComp = true;
    ctx.compId = comp.id;
    ctx.compName = comp.name;
    ctx.frameDuration = comp.frameDuration;
    ctx.time = comp.time;
    ctx.duration = comp.duration;
    ctx.workAreaStart = comp.workAreaStart;
    ctx.workAreaDuration = comp.workAreaDuration;
    var sel = comp.selectedLayers;
    ctx.selectedLayers = sel.length;
    var kinds = {};
    var order = [];
    for (var i = 0; i < sel.length; i++) {
      var l = sel[i];
      if (!ctx.span) ctx.span = [l.inPoint, l.outPoint];else {
        if (l.inPoint < ctx.span[0]) ctx.span[0] = l.inPoint;
        if (l.outPoint > ctx.span[1]) ctx.span[1] = l.outPoint;
      }
      var k = kindOf(l);
      if (!kinds[k]) {
        kinds[k] = 0;
        order.push(k);
      }
      kinds[k]++;
    }
    var parts = [];
    for (var _i = 0; _i < order.length; _i++) parts.push(order[_i] + ":" + kinds[order[_i]]);
    ctx.layerKinds = parts.join(",");
    var props = comp.selectedProperties;
    ctx.selectedProps = props.length;
    for (var _i2 = 0; _i2 < props.length && ctx.selectedEffects.length < 8; _i2++) {
      try {
        var p = props[_i2];
        if (p.isEffect) ctx.selectedEffects.push(p.name);
      } catch (e) {}
    }
  } catch (e) {}
  return ctx;
};

/** "KPFX1" then one "matchName \t displayName \t category" line per installed effect. */
var listInstalledEffects = function listInstalledEffects() {
  var clean = function clean(s) {
    return String(s).replace(/[\t\r\n]+/g, " ");
  };
  var lines = ["KPFX1"];
  try {
    var fx = app.effects;
    for (var i = 0; i < fx.length; i++) {
      lines.push(clean(fx[i].matchName) + "\t" + clean(fx[i].displayName) + "\t" + clean(fx[i].category));
    }
  } catch (e) {}
  return lines.join("\n");
};

function _typeof(o) { "@babel/helpers - typeof"; return _typeof = "function" == typeof Symbol && "symbol" == typeof Symbol.iterator ? function (o) { return typeof o; } : function (o) { return o && "function" == typeof Symbol && o.constructor === Symbol && o !== Symbol.prototype ? "symbol" : typeof o; }, _typeof(o); }
var applyError = function applyError(message, details) {
  return {
    status: "error",
    message: message,
    count: 0,
    details: details || [],
    layerIds: []
  };
};
var applyRequestError = function applyRequestError(req) {
  if (!req || _typeof(req) !== "object") return "The request is missing.";
  if (typeof req.path !== "string" || req.path === "") return "No preset file.";
  if (req.mode !== "layers" && req.mode !== "adjustment") return "Unknown apply mode.";
  if (req.keyframesAt !== "playhead" && req.keyframesAt !== "inPoint") return "Unknown keyframe start.";
  if (typeof req.name !== "string") return "The preset has no name.";
  return null;
};
var isCameraOrLight = function isCameraOrLight(l) {
  try {
    return l instanceof CameraLayer || l instanceof LightLayer;
  } catch (e) {
    return false;
  }
};

/** Apply to one layer only (selected alone), optionally with the playhead at its In point. */
var applyTo = function applyTo(comp, layer, file, atInPoint) {
  selectOnly(comp, [layer]);
  if (atInPoint) comp.time = layer.inPoint;
  layer.applyPreset(file);
};
var applyPresetFile = function applyPresetFile(req) {
  var err = applyRequestError(req);
  if (err) return applyError(err);
  var file = new File(req.path);
  if (!file.exists) return applyError("The preset file was not found: " + req.path);
  var comp = getActiveComp(true);
  if (!comp) return applyError(MSG_NO_COMP);
  var targets = selectedByIndex(comp);
  if (req.mode === "layers" && targets.length === 0) {
    var r = applyError("No layer selected. Select layers, or apply to a new adjustment layer.");
    r.code = "noSelection";
    return r;
  }
  var name = req.name || "Preset";
  var atInPoint = req.keyframesAt === "inPoint";
  var ids = [];
  var details = [];
  var res = runUndo("Apply " + name, function () {
    var time = comp.time;
    var suppressed = false;
    try {
      app.beginSuppressDialogs();
      suppressed = true;
    } catch (e) {}
    try {
      if (req.mode === "layers") {
        for (var i = 0; i < targets.length; i++) {
          var l = targets[i];
          if (isCameraOrLight(l)) {
            details.push(l.name + ": cameras and lights take no effects - skipped.");
            continue;
          }
          try {
            applyTo(comp, l, file, atInPoint);
            ids.push(l.id);
          } catch (e) {
            details.push(l.name + ": " + errorText(e));
          }
        }
        selectOnly(comp, targets);
      } else {
        var adj = comp.layers.addSolid([1, 1, 1], uniqueLayerName(comp, name), comp.width, comp.height, comp.pixelAspect, comp.duration);
        adj.adjustmentLayer = true;
        adj.label = ADJUSTMENT_LABEL;
        if (targets.length > 0) {
          var start = targets[0].inPoint;
          var end = targets[0].outPoint;
          for (var _i = 1; _i < targets.length; _i++) {
            if (targets[_i].inPoint < start) start = targets[_i].inPoint;
            if (targets[_i].outPoint > end) end = targets[_i].outPoint;
          }
          adj.moveBefore(targets[0]);
          setSpan(adj, start, end);
        } else setSpan(adj, 0, comp.duration);
        try {
          applyTo(comp, adj, file, atInPoint);
          ids.push(adj.id);
        } catch (e) {
          details.push(errorText(e));
        }
        selectOnly(comp, [adj]);
      }
    } finally {
      try {
        comp.time = time;
      } catch (e) {}
      if (suppressed) {
        try {
          app.endSuppressDialogs(false);
        } catch (e) {}
      }
    }
    if (ids.length === 0) {
      return {
        status: "error",
        message: '"' + name + '" could not be applied.',
        count: 0,
        details: details
      };
    }
    var where = req.mode === "adjustment" ? "a new adjustment layer" : plural(ids.length, "layer", "layers");
    return {
      status: details.length > 0 ? "warning" : "success",
      message: 'Applied "' + name + '" to ' + where + ".",
      count: ids.length,
      details: details
    };
  });
  return {
    status: res.status,
    message: res.message,
    count: res.count,
    details: res.details,
    layerIds: res.status === "error" ? [] : ids
  };
};

/**
 * "Save selection as preset": there is no scripting API that writes an .ffx, so the panel runs AE's
 * own "Save Animation Preset..." command (its save dialog) and then picks the new file up. Before
 * that, the comp frame at the playhead is rendered to a PNG for the thumbnail. Also: frame captures
 * for animated thumbnails.
 *
 * ES3 note: see common.ts.
 */

var MSG_NO_PROPS = "Select the effects or properties to save first (in the Timeline or the Effect Controls panel).";

/** The layer a selected property belongs to. */
var layerOf = function layerOf(p) {
  try {
    return p.propertyGroup(p.propertyDepth);
  } catch (e) {
    return null;
  }
};
var prepareSave = function prepareSave(stillPath) {
  var ctx = {
    ok: false,
    reason: "",
    compId: 0,
    compName: "",
    suggestedName: "",
    stillRequested: false,
    time: 0,
    span: [0, 0],
    frameDuration: 1 / 30
  };
  var comp = getActiveComp(true);
  if (!comp) {
    ctx.reason = MSG_NO_COMP;
    return ctx;
  }
  ctx.compId = comp.id;
  ctx.compName = comp.name;
  ctx.time = comp.time;
  ctx.frameDuration = comp.frameDuration;
  ctx.span = [comp.time, Math.min(comp.duration, comp.time + 2)];
  var props = comp.selectedProperties;
  if (!props || props.length === 0) {
    ctx.reason = MSG_NO_PROPS;
    return ctx;
  }
  var names = [];
  var spanSet = false;
  for (var i = 0; i < props.length; i++) {
    var p = props[i];
    try {
      if (p.isEffect && names.length < 3) names.push(p.name);
    } catch (e) {}
    var l = layerOf(p);
    if (l) {
      if (!spanSet) {
        ctx.span = [l.inPoint, l.outPoint];
        spanSet = true;
      } else {
        if (l.inPoint < ctx.span[0]) ctx.span[0] = l.inPoint;
        if (l.outPoint > ctx.span[1]) ctx.span[1] = l.outPoint;
      }
      if (names.length === 0 && i === props.length - 1) names.push(l.name);
    }
  }
  ctx.suggestedName = names.join(" + ");
  if (stillPath) {
    try {
      comp.saveFrameToPng(comp.time, new File(stillPath));
      ctx.stillRequested = true;
    } catch (e) {}
  }
  ctx.ok = true;
  return ctx;
};
var saveCommandId = function saveCommandId() {
  for (var i = 0; i < SAVE_COMMAND_NAMES.length; i++) {
    try {
      var id = app.findMenuCommandId(SAVE_COMMAND_NAMES[i]);
      if (id) return id;
    } catch (e) {}
  }
  return SAVE_COMMAND_FALLBACK_ID;
};
var runSaveCommand = function runSaveCommand() {
  var id = saveCommandId();
  if (!id) {
    return {
      status: "error",
      message: 'After Effects\' "Save Animation Preset..." command was not found (non-English UI?).',
      commandId: 0,
      elapsedMs: 0
    };
  }
  getActiveComp(true);
  var start = new Date().getTime();
  try {
    app.executeCommand(id);
  } catch (e) {
    return {
      status: "error",
      message: "The save command failed: " + errorText(e),
      commandId: id,
      elapsedMs: 0
    };
  }
  return {
    status: "success",
    message: "",
    commandId: id,
    elapsedMs: new Date().getTime() - start
  };
};
var captureFrames = function captureFrames(req) {
  var out = {
    status: "error",
    message: "",
    requested: 0,
    details: []
  };
  if (!req || !(req.times instanceof Array) || !(req.files instanceof Array) || req.times.length !== req.files.length) {
    out.message = "The request is missing.";
    return out;
  }
  var comp = findComp(req.compId);
  if (!comp) {
    out.message = "The composition was not found.";
    return out;
  }
  for (var i = 0; i < req.times.length && i < 64; i++) {
    try {
      comp.saveFrameToPng(req.times[i], new File(req.files[i]));
      out.requested++;
    } catch (e) {
      out.details.push("Frame " + (i + 1) + ": " + errorText(e));
    }
  }
  out.status = out.requested === 0 ? "error" : out.details.length ? "warning" : "success";
  out.message = out.requested === 0 ? "No frame could be rendered." : "";
  return out;
};

/**
 * Public ExtendScript API of the KyoushviPresets panel, called with evalTS("<name>", request).
 * Every function returns a result object (never throws).
 */

var aeft = /*#__PURE__*/__objectFreeze({
  __proto__: null,
  applyPresetFile: applyPresetFile,
  captureFrames: captureFrames,
  getContext: getContext,
  listInstalledEffects: listInstalledEffects,
  prepareSave: prepareSave,
  runSaveCommand: runSaveCommand
});

var host = typeof $ !== "undefined" ? $ : window;
host[ns] = aeft;
})(this);