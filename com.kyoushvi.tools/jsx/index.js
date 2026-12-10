(function (thisObj) {// ----- EXTENDSCRIPT INCLUDES ------ //"object"!=typeof JSON&&(JSON={}),function(){"use strict";var rx_one=/^[\],:{}\s]*$/,rx_two=/\\(?:["\\\/bfnrt]|u[0-9a-fA-F]{4})/g,rx_three=/"[^"\\\n\r]*"|true|false|null|-?\d+(?:\.\d*)?(?:[eE][+\-]?\d+)?/g,rx_four=/(?:^|:|,)(?:\s*\[)+/g,rx_escapable=/[\\\"\u0000-\u001f\u007f-\u009f\u00ad\u0600-\u0604\u070f\u17b4\u17b5\u200c-\u200f\u2028-\u202f\u2060-\u206f\ufeff\ufff0-\uffff]/g,rx_dangerous=/[\u0000\u00ad\u0600-\u0604\u070f\u17b4\u17b5\u200c-\u200f\u2028-\u202f\u2060-\u206f\ufeff\ufff0-\uffff]/g,gap,indent,meta,rep;function f(t){return t<10?"0"+t:t}function this_value(){return this.valueOf()}function quote(t){return rx_escapable.lastIndex=0,rx_escapable.test(t)?'"'+t.replace(rx_escapable,function(t){var e=meta[t];return"string"==typeof e?e:"\\u"+("0000"+t.charCodeAt(0).toString(16)).slice(-4)})+'"':'"'+t+'"'}function str(t,e){var r,n,o,u,f,a=gap,i=e[t];switch(i&&"object"==typeof i&&"function"==typeof i.toJSON&&(i=i.toJSON(t)),"function"==typeof rep&&(i=rep.call(e,t,i)),typeof i){case"string":return quote(i);case"number":return isFinite(i)?String(i):"null";case"boolean":case"null":return String(i);case"object":if(!i)return"null";if(gap+=indent,f=[],"[object Array]"===Object.prototype.toString.apply(i)){for(u=i.length,r=0;r<u;r+=1)f[r]=str(r,i)||"null";return o=0===f.length?"[]":gap?"[\n"+gap+f.join(",\n"+gap)+"\n"+a+"]":"["+f.join(",")+"]",gap=a,o}if(rep&&"object"==typeof rep)for(u=rep.length,r=0;r<u;r+=1)"string"==typeof rep[r]&&(o=str(n=rep[r],i))&&f.push(quote(n)+(gap?": ":":")+o);else for(n in i)Object.prototype.hasOwnProperty.call(i,n)&&(o=str(n,i))&&f.push(quote(n)+(gap?": ":":")+o);return o=0===f.length?"{}":gap?"{\n"+gap+f.join(",\n"+gap)+"\n"+a+"}":"{"+f.join(",")+"}",gap=a,o}}"function"!=typeof Date.prototype.toJSON&&(Date.prototype.toJSON=function(){return isFinite(this.valueOf())?this.getUTCFullYear()+"-"+f(this.getUTCMonth()+1)+"-"+f(this.getUTCDate())+"T"+f(this.getUTCHours())+":"+f(this.getUTCMinutes())+":"+f(this.getUTCSeconds())+"Z":null},Boolean.prototype.toJSON=this_value,Number.prototype.toJSON=this_value,String.prototype.toJSON=this_value),"function"!=typeof JSON.stringify&&(meta={"\b":"\\b","\t":"\\t","\n":"\\n","\f":"\\f","\r":"\\r",'"':'\\"',"\\":"\\\\"},JSON.stringify=function(t,e,r){var n;if(gap="",indent="","number"==typeof r)for(n=0;n<r;n+=1)indent+=" ";else"string"==typeof r&&(indent=r);if(rep=e,e&&"function"!=typeof e&&("object"!=typeof e||"number"!=typeof e.length))throw new Error("JSON.stringify");return str("",{"":t})}),"function"!=typeof JSON.parse&&(JSON.parse=function(text,reviver){var j;function walk(t,e){var r,n,o=t[e];if(o&&"object"==typeof o)for(r in o)Object.prototype.hasOwnProperty.call(o,r)&&(void 0!==(n=walk(o,r))?o[r]=n:delete o[r]);return reviver.call(t,e,o)}if(text=String(text),rx_dangerous.lastIndex=0,rx_dangerous.test(text)&&(text=text.replace(rx_dangerous,function(t){return"\\u"+("0000"+t.charCodeAt(0).toString(16)).slice(-4)})),rx_one.test(text.replace(rx_two,"@").replace(rx_three,"]").replace(rx_four,"")))return j=eval("("+text+")"),"function"==typeof reviver?walk({"":j},""):j;throw new SyntaxError("JSON.parse")})}();// ---------------------------------- //// ----- EXTENDSCRIPT PONYFILLS -----function __objectFreeze(obj) { return obj; }// ---------------------------------- ///**
 * Every CEP manifest setting lives here.
 * `CSXS/manifest.xml` is generated automatically by vite-cep-plugin into `dist/cep/CSXS/`
 * on every `npm run dev` / `npm run build` — do not edit the manifest by hand.
 */
var config = {
  id: "com.kyoushvi.tools"};

var ns = config.id;

function _typeof$5(o) { "@babel/helpers - typeof"; return _typeof$5 = "function" == typeof Symbol && "symbol" == typeof Symbol.iterator ? function (o) { return typeof o; } : function (o) { return o && "function" == typeof Symbol && o.constructor === Symbol && o !== Symbol.prototype ? "symbol" : typeof o; }, _typeof$5(o); }
/**
 * Helpers shared by the host actions: active comp, results, undo groups, lookups, selection.
 *
 * ES3 note: this file compiles to ExtendScript (ES3) → do not use
 * Array.prototype.indexOf/map/filter/forEach, Object.keys, spread, for...of.
 */

var MSG_NO_COMP$1 = "No active composition. Open a composition first.";
var MSG_NO_SELECTION = "No layer selected. Select one or more layers in the timeline.";

/**
 * Get the active comp. While the panel has focus, activeItem is sometimes not a comp →
 * (only for actions) try to activate the last composition viewer.
 * `allowActivate` = false for passive checks (panel hover) so AE's focus does not change.
 */
var getActiveComp$2 = function getActiveComp(allowActivate) {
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

/** Comp frame duration; falls back to 1/30 s when the value is invalid. */
var frameDurationOf$1 = function frameDurationOf(comp) {
  var fd = 0;
  try {
    fd = comp.frameDuration;
  } catch (e) {}
  return typeof fd === "number" && isFinite(fd) && fd > 0 ? fd : 1 / 30;
};
var result = function result(status, message, count, details) {
  return {
    status: status,
    message: message,
    count: count,
    details: details
  };
};
var errorResult$1 = function errorResult(message, details) {
  return result("error", message, 0, details || []);
};
var errorText$1 = function errorText(e) {
  if (e && _typeof$5(e) === "object" && "message" in e) return String(e.message);
  return String(e);
};

/**
 * Run `fn` inside ONE undo group labelled "KyoushviTools: <label>". An exception inside `fn` becomes
 * an error result (the undo group still closes, so Ctrl+Z reverts whatever was done).
 */
var runUndo = function runUndo(label, fn) {
  app.beginUndoGroup("KyoushviTools: " + label);
  try {
    return fn();
  } catch (e) {
    return errorResult$1("Something went wrong: " + errorText$1(e));
  } finally {
    app.endUndoGroup();
  }
};
var finite$3 = function finite(v) {
  return typeof v === "number" && isFinite(v);
};

/** A composition by id (project item id). */
var findComp$1 = function findComp(id) {
  if (!finite$3(id) || !app.project) return null;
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

/** A layer of `comp` by its id (AE 22+ layer ids; stable when layers move). */
var findLayer$1 = function findLayer(comp, id) {
  if (!finite$3(id)) return null;
  for (var i = 1; i <= comp.numLayers; i++) {
    var l = comp.layer(i);
    if (l.id === id) return l;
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

/** `base`, or `base_1`, `base_2`, … — the first name no project item has. */
var uniqueItemName = function uniqueItemName(base) {
  var used = {};
  for (var i = 1; i <= app.project.numItems; i++) used[app.project.item(i).name] = true;
  if (!used[base]) return base;
  var n = 1;
  while (used[base + "_" + n]) n++;
  return base + "_" + n;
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

/** "<prefix> 1", "<prefix> 2", … — the first one no layer of `comp` has (AE-style numbering). */
var numberedLayerName = function numberedLayerName(comp, prefix) {
  var used = {};
  for (var i = 1; i <= comp.numLayers; i++) used[comp.layer(i).name] = true;
  var n = 1;
  while (used[prefix + " " + n]) n++;
  return prefix + " " + n;
};

/**
 * New precomps inherit the comp's resolution (Half / Quarter while working) → set the precomp itself
 * to Full. Switching the open comp to Full and back instead made its viewer render twice per click.
 */
var fullResolution = function fullResolution(pc) {
  try {
    pc.resolutionFactor = [1, 1];
  } catch (e) {}
};

/** A layer's timing (stretch only exists on AV layers; 100 otherwise). */
var timingOf = function timingOf(layer) {
  var stretch = 100;
  try {
    var s = layer.stretch;
    if (finite$3(s)) stretch = s;
  } catch (e) {}
  return {
    startTime: layer.startTime,
    inPoint: layer.inPoint,
    outPoint: layer.outPoint,
    stretch: stretch
  };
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
 * Trim a layer to [inPoint, outPoint) by setting only In and Out, like After Effects does itself —
 * new nulls / solids / cameras need nothing else, and moving their startTime first is what made the
 * Out point overshoot. A layer with source time gets its startTime from the caller. The order keeps
 * In < Out at every step.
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
var plural$1 = function plural(n, one, many) {
  return n + " " + (n === 1 ? one : many);
};

function _typeof$4(o) { "@babel/helpers - typeof"; return _typeof$4 = "function" == typeof Symbol && "symbol" == typeof Symbol.iterator ? function (o) { return typeof o; } : function (o) { return o && "function" == typeof Symbol && o.constructor === Symbol && o !== Symbol.prototype ? "symbol" : typeof o; }, _typeof$4(o); }

/** AE label colour "Purple" (the default label of adjustment layers in the UI). */
var ADJUSTMENT_LABEL = 5;
var getSelectionInfo = function getSelectionInfo() {
  var info = {
    hasComp: false,
    compName: "",
    selected: 0
  };
  try {
    var comp = getActiveComp$2();
    if (!comp) return info;
    info.hasComp = true;
    info.compName = comp.name;
    info.selected = comp.selectedLayers.length;
  } catch (e) {}
  return info;
};
var HEX = "0123456789ABCDEF";
var toHex = function toHex(n) {
  var s = "";
  for (var i = 0; i < 6; i++) {
    s = HEX.charAt(n % 16) + s;
    n = Math.floor(n / 16);
  }
  return "#" + s;
};

/** AE's colour picker, starting at `hex` ("#RRGGBB"). Returns the chosen "#RRGGBB" or null (cancel). */
var pickColor = function pickColor(hex) {
  try {
    var start = parseInt(String(hex).replace("#", ""), 16);
    if (!finite$3(start)) start = 0xffffff;
    var picked = $.colorPicker(start);
    if (typeof picked !== "number" || picked < 0) return null;
    return toHex(picked);
  } catch (e) {
    return null;
  }
};

// ---------------------------------------------------------------------------------------------
// Null / Adjustment / Solid

var KIND_LABEL = {
  "null": "Null Control",
  adjustment: "Adjustment Layer",
  solid: "Solid"
};
var validColor = function validColor(c) {
  if (!(c instanceof Array) || c.length !== 3) return false;
  for (var i = 0; i < 3; i++) if (!finite$3(c[i]) || c[i] < 0 || c[i] > 1) return false;
  return true;
};
var createLayersError = function createLayersError(req) {
  if (!req || _typeof$4(req) !== "object") return "The request is missing.";
  if (req.kind !== "null" && req.kind !== "adjustment" && req.kind !== "solid") {
    return "Unknown layer type.";
  }
  if (typeof req.autoParent !== "boolean") return "Invalid Auto Parent value.";
  if (req.kind === "solid" && !validColor(req.color)) return "Invalid solid colour.";
  return null;
};
var addLayer = function addLayer(comp, req) {
  var kind = req.kind;
  if (kind === "null") return comp.layers.addNull(comp.duration);
  if (kind === "adjustment") {
    var adj = comp.layers.addSolid([1, 1, 1], "Adjustment Layer", comp.width, comp.height, comp.pixelAspect, comp.duration);
    adj.adjustmentLayer = true;
    adj.label = ADJUSTMENT_LABEL;
    return adj;
  }
  var name = (req.colorName ? req.colorName + " " : "") + "Solid";
  return comp.layers.addSolid(req.color, name, comp.width, comp.height, comp.pixelAspect, comp.duration);
};
var compCenter = function compCenter(comp, threeD) {
  return threeD ? [comp.width / 2, comp.height / 2, 0] : [comp.width / 2, comp.height / 2];
};
var transform = function transform(layer, name) {
  return layer.property("ADBE Transform Group").property(name);
};

/** A new null matches its target: 3D state, and the transform of a null target (else comp centre). */
var matchNull = function matchNull(comp, nul, target) {
  var threeD = false;
  try {
    threeD = !!target.threeDLayer;
  } catch (e) {}
  if (threeD) nul.threeDLayer = true;
  var pos = transform(nul, "ADBE Position");
  var anchor = transform(nul, "ADBE Anchor Point");
  if (target.nullLayer) {
    try {
      pos.setValue(transform(target, "ADBE Position").value);
      anchor.setValue(transform(target, "ADBE Anchor Point").value);
      return;
    } catch (e) {}
  }
  pos.setValue(compCenter(comp, threeD));
};

/**
 * Auto Parent: target → child of the new null. The null takes the target's previous parent, so an
 * existing parent chain keeps working.
 */
var parentTo = function parentTo(nul, target) {
  if (target.locked) return target.name + ": locked, not parented.";
  try {
    var prev = target.parent;
    if (prev) nul.parent = prev;
    target.parent = nul;
    return null;
  } catch (e) {
    return target.name + ": could not be parented (" + errorText$1(e) + ").";
  }
};
var createLayers = function createLayers(req) {
  var err = createLayersError(req);
  if (err) return errorResult$1(err);
  var comp = getActiveComp$2(true);
  if (!comp) return errorResult$1(MSG_NO_COMP$1);
  var label = KIND_LABEL[req.kind];
  var targets = selectedByIndex(comp);
  return runUndo(label, function () {
    var made = [];
    var details = [];
    if (targets.length === 0) {
      var l = addLayer(comp, req);
      setSpan(l, 0, comp.duration);
      if (req.kind === "null") transform(l, "ADBE Position").setValue(compCenter(comp, false));
      made.push(l);
    } else {
      for (var i = 0; i < targets.length; i++) {
        var target = targets[i];
        try {
          var _l = addLayer(comp, req);
          _l.moveBefore(target);
          setSpan(_l, target.inPoint, target.outPoint);
          if (req.kind === "null") {
            matchNull(comp, _l, target);
            if (req.autoParent) {
              var note = parentTo(_l, target);
              if (note) details.push(note);
            }
          }
          made.push(_l);
        } catch (e) {
          details.push(target.name + ": " + errorText$1(e));
        }
      }
    }
    selectOnly(comp, made);
    if (made.length === 0) return errorResult$1("No " + label + " was created.", details);
    var noun = req.kind === "solid" ? "solid" : label.toLowerCase();
    var what = plural$1(made.length, noun, noun + "s");
    return result(details.length ? "warning" : "success", "Added " + what + ".", made.length, details);
  });
};

// ---------------------------------------------------------------------------------------------
// Camera Rig

var createCameraRig = function createCameraRig(req) {
  if (!req || typeof req.autoParent !== "boolean") return errorResult$1("The request is missing.");
  var comp = getActiveComp$2(true);
  if (!comp) return errorResult$1(MSG_NO_COMP$1);
  var sel = selectedByIndex(comp);
  return runUndo("Camera Rig", function () {
    var start = 0;
    var end = comp.duration;
    if (sel.length > 0) {
      start = sel[0].inPoint;
      end = sel[0].outPoint;
      for (var i = 1; i < sel.length; i++) {
        if (sel[i].inPoint < start) start = sel[i].inPoint;
        if (sel[i].outPoint > end) end = sel[i].outPoint;
      }
    }
    var cx = comp.width / 2;
    var cy = comp.height / 2;
    var cam = comp.layers.addCamera(numberedLayerName(comp, "Camera"), [cx, cy]);
    cam.autoOrient = AutoOrientType.NO_AUTO_ORIENT;
    var camPos = transform(cam, "ADBE Position");
    var z = camPos.value[2];
    camPos.setValue([cx, cy, z]);
    setSpan(cam, start, end);
    var ctrl = null;
    if (req.autoParent) {
      var nul = comp.layers.addNull(comp.duration);
      nul.name = uniqueLayerName(comp, "Camera Control");
      nul.threeDLayer = true;
      setSpan(nul, start, end);
      transform(nul, "ADBE Position").setValue([cx, cy, 0]);
      cam.parent = nul;
      // Child position is relative to the parent's anchor: anchor + offset keeps the camera exactly
      // at (cx, cy, z) in the comp.
      var a = transform(nul, "ADBE Anchor Point").value;
      camPos.setValue([a[0], a[1], (a.length > 2 ? a[2] : 0) + z]);
      ctrl = nul;
    }

    // Without a selection both were added on top (camera first) → the null is already above it.
    if (sel.length > 0) {
      var top = sel[0];
      if (ctrl) {
        ctrl.moveBefore(top);
        cam.moveAfter(ctrl);
      } else cam.moveBefore(top);
    }
    selectOnly(comp, [ctrl || cam]);
    return result("success", ctrl ? "Added a camera with a Camera Control null." : "Added a camera.", ctrl ? 2 : 1, []);
  });
};

/**
 * Tools tab: Precompose (one precomp per selected layer: the outer layer keeps the visible part, the
 * precomp keeps the whole clip as handles), Sequence (all selected layers → one precomp, one frame
 * each) and Expert Sequence (a new sequence at every layer with markers).
 *
 * ES3 note: see common.ts.
 */


/** The layer of `comp` whose source is `item` (the new precomp layer). */
var layerWithSource = function layerWithSource(comp, item, near) {
  try {
    var l = comp.layer(near);
    if (l && l.source && l.source.id === item.id) return l;
  } catch (e) {}
  for (var i = 1; i <= comp.numLayers; i++) {
    var _l = comp.layer(i);
    try {
      if (_l.source && _l.source.id === item.id) return _l;
    } catch (e) {}
  }
  return null;
};
var hasMarkers = function hasMarkers(layer) {
  try {
    return layer.property("ADBE Marker").numKeys > 0;
  } catch (e) {
    return false;
  }
};

// ---------------------------------------------------------------------------------------------
// Precompose

/** Frames of room kept around a layer that has no source length (text, shapes, solids, remapped). */
var HANDLE_FRAMES = 10;
var sourceSpan = function sourceSpan(layer, stretch) {
  try {
    var src = layer.source;
    if (!src) return 0;
    var d = src.duration;
    return finite$3(d) && d > 0 ? d * Math.abs(stretch) / 100 : 0;
  } catch (e) {
    return 0;
  }
};

/** Whole frames covering `seconds` — never shorter, a last frame lost to rounding renders black. */
var coverFrames = function coverFrames(seconds, fd) {
  return Math.max(1, Math.ceil(seconds / fd - 1e-6)) * fd;
};

/**
 * Turn a "move all attributes" precomp into one that holds the whole clip: the precomp starts where
 * the clip starts (a few frames before a layer without source length) and only the outer layer is
 * cut to the visible part. Effects that read frames around the current one (Twixtor, frame blending,
 * motion blur with a wide shutter) then find the real frames after the cut instead of an empty
 * precomp — trimming the precomp itself is what turned the end of the clip black.
 */
var keepHandles = function keepHandles(comp, pc, outer, t, fd) {
  var lo = Math.min(t.inP, t.outP);
  var hi = Math.max(t.inP, t.outP);
  var reversed = t.stretch < 0;
  var span = reversed || t.remapped ? 0 : t.span;
  var handle = span > 0 || reversed ? 0 : HANDLE_FRAMES * fd;
  var origin = span > 0 ? t.st : lo - handle;
  var length = coverFrames(span > 0 ? span : hi - lo + 2 * handle, fd);
  pc.duration = length;
  var inner = pc.layer(1);
  // Same content at the same place: precomp time 0 = comp time `origin`.
  inner.startTime = t.st - origin;
  if (span > 0) setSpan(inner, inner.startTime, inner.startTime + span);else if (!reversed) setSpan(inner, 0, length);
  try {
    // The precomp's timecode reads like the comp around it.
    pc.displayStartTime = comp.displayStartTime + origin;
  } catch (e) {}
  outer.startTime = origin;
  setSpan(outer, lo, hi);
};

/**
 * "Adjust composition duration to the time span of the selected layers": the precomp starts at the
 * layer's In point and is exactly as long as the layer (whole frames). The layer keeps its own trims
 * inside, like After Effects does — nothing exists past the cut, so effects that read later frames
 * (Twixtor, wide motion blur) can darken the last frames; the handles version avoids that.
 */
var fitToSpan = function fitToSpan(comp, pc, outer, t, fd) {
  var lo = Math.min(t.inP, t.outP);
  var hi = Math.max(t.inP, t.outP);
  pc.duration = coverFrames(hi - lo, fd);
  // Precomp time 0 = comp time lo; the layer's In / Out move along with its start.
  pc.layer(1).startTime = t.st - lo;
  try {
    pc.displayStartTime = comp.displayStartTime + lo;
  } catch (e) {}
  outer.startTime = lo;
  setSpan(outer, lo, hi);
};
var precomposeLayers = function precomposeLayers(req) {
  if (!req || req.mode !== "leave" && req.mode !== "move") return errorResult$1("Unknown mode.");
  if (req.adjustDuration !== undefined && typeof req.adjustDuration !== "boolean") {
    return errorResult$1("Invalid Adjust composition duration value.");
  }
  // Like After Effects, adjusting the duration belongs to "Move attributes" only.
  var adjust = req.mode === "move" && req.adjustDuration === true;
  var comp = getActiveComp$2(true);
  if (!comp) return errorResult$1(MSG_NO_COMP$1);
  var layers = selectedByIndex(comp);
  if (layers.length === 0) return errorResult$1(MSG_NO_SELECTION);
  var fd = frameDurationOf$1(comp);
  return runUndo("Precompose", function () {
    var made = [];
    var details = [];
    for (var i = 0; i < layers.length; i++) {
      var layer = layers[i];
      var name = layer.name;
      try {
        var idx = layer.index;
        var stretch = 100;
        var remapped = false;
        try {
          stretch = layer.stretch;
          remapped = layer.timeRemapEnabled;
        } catch (e) {}
        var timing = {
          st: layer.startTime,
          inP: layer.inPoint,
          outP: layer.outPoint,
          stretch: stretch,
          remapped: remapped,
          span: sourceSpan(layer, stretch)
        };
        var hadLinks = layer.parent !== null;
        var moveAll = req.mode === "move";
        var pc = void 0;
        try {
          pc = comp.layers.precompose([idx], uniqueItemName(name), moveAll);
        } catch (e) {
          if (moveAll) throw e;
          // Text, shape, camera and light layers have no source to leave behind.
          moveAll = true;
          pc = comp.layers.precompose([idx], uniqueItemName(name), true);
          details.push(name + ": attributes moved (this layer type cannot leave them).");
        }
        pc.frameRate = comp.frameRate;
        fullResolution(pc);
        var outer = layerWithSource(comp, pc, idx);
        if (!outer) throw new Error("the new precomp layer was not found");
        if (moveAll && adjust) fitToSpan(comp, pc, outer, timing, fd);else if (moveAll) keepHandles(comp, pc, outer, timing, fd);else if (stretch === 100 && !remapped) {
          // "Leave all attributes" already keeps the whole clip inside, starting at the layer start.
          try {
            pc.displayStartTime = comp.displayStartTime + timing.st;
          } catch (e) {}
        }
        if (moveAll && hadLinks) {
          details.push(name + ": its parent link was removed (the parent is outside the precomp).");
        }
        made.push(outer);
      } catch (e) {
        details.push(name + ": " + errorText$1(e));
      }
    }
    selectOnly(comp, made);
    if (made.length === 0) return errorResult$1("Nothing was precomposed.", details);
    return result(details.length ? "warning" : "success", "Precomposed " + plural$1(made.length, "layer", "layers") + ".", made.length, details);
  });
};

// ---------------------------------------------------------------------------------------------
// Un-precomp

var tProp = function tProp(layer, name) {
  try {
    return layer.property("ADBE Transform Group").property(name);
  } catch (e) {
    return null;
  }
};
var valueOf = function valueOf(p) {
  try {
    return p ? p.value : null;
  } catch (e) {
    return null;
  }
};
var sameNumbers = function sameNumbers(a, b) {
  if (!(a instanceof Array)) return false;
  for (var i = 0; i < b.length; i++) if (Math.abs((a[i] || 0) - b[i]) > 1e-3) return false;
  return true;
};
var isAnimated = function isAnimated(p) {
  try {
    return !!p && p.numKeys > 0;
  } catch (e) {
    return false;
  }
};

/**
 * Does the precomp layer itself change its contents? (A non-identity transform → a control null takes
 * it over; opacity, effects, masks and animated transforms cannot be carried over and are reported.)
 */
var outerTransform = function outerTransform(outer, pc, comp) {
  var notes = [];
  var anchor = tProp(outer, "ADBE Anchor Point");
  var pos = tProp(outer, "ADBE Position");
  var scale = tProp(outer, "ADBE Scale");
  var rot = tProp(outer, "ADBE Rotate Z");
  var opacity = tProp(outer, "ADBE Opacity");
  var identity = sameNumbers(valueOf(anchor), [pc.width / 2, pc.height / 2]) && sameNumbers(valueOf(pos), [comp.width / 2, comp.height / 2]);
  var s = valueOf(scale);
  if (s !== null && !sameNumbers(s, [100, 100])) identity = false;
  var r = valueOf(rot);
  if (r !== null && Math.abs(r - 0) > 1e-3) identity = false;
  if (isAnimated(anchor) || isAnimated(pos) || isAnimated(scale) || isAnimated(rot)) {
    notes.push(outer.name + ": its transform is animated - only the current values were kept.");
  }
  var o = valueOf(opacity);
  if (o !== null && Math.abs(o - 100) > 1e-3 || isAnimated(opacity)) {
    notes.push(outer.name + ": its opacity was not carried over.");
  }
  try {
    if (outer.property("ADBE Effect Parade").numProperties > 0) {
      notes.push(outer.name + ": its effects were not carried over.");
    }
  } catch (e) {}
  try {
    if (outer.property("ADBE Mask Parade").numProperties > 0) {
      notes.push(outer.name + ": its masks were not carried over.");
    }
  } catch (e) {}
  return {
    identity: identity,
    notes: notes
  };
};

/** A null with the precomp layer's transform: children keep exactly the place they had. */
var controlNull = function controlNull(comp, outer) {
  var nul = comp.layers.addNull(comp.duration);
  nul.name = uniqueLayerName(comp, outer.name + " (un-precomp)");
  try {
    if (outer.threeDLayer) nul.threeDLayer = true;
  } catch (e) {}
  var names = ["ADBE Anchor Point", "ADBE Position", "ADBE Scale", "ADBE Rotate Z"];
  for (var i = 0; i < names.length; i++) {
    var from = valueOf(tProp(outer, names[i]));
    var to = tProp(nul, names[i]);
    if (from !== null && to) {
      try {
        to.setValue(from);
      } catch (e) {}
    }
  }
  setSpan(nul, outer.inPoint, outer.outPoint);
  nul.moveBefore(outer);
  return nul;
};

/** Ids of every layer of `comp` (Layer.id: After Effects 2022+). */
var layerIds = function layerIds(comp) {
  var ids = {};
  for (var i = 1; i <= comp.numLayers; i++) {
    var id = comp.layer(i).id;
    if (id !== undefined) ids[String(id)] = true;
  }
  return ids;
};

/**
 * The layer copyToComp just made. After Effects places it like Paste — above the selected layer, not
 * always on top — so it is found by its new id (index 1 only as a fallback without ids).
 */
var newLayerOf = function newLayerOf(comp, before) {
  for (var i = 1; i <= comp.numLayers; i++) {
    var id = comp.layer(i).id;
    if (id !== undefined && !before[String(id)]) return comp.layer(i);
  }
  return comp.layer(1);
};

/** Is the item still used as a layer source anywhere in the project? */
var isUsed = function isUsed(item) {
  try {
    return item.usedIn.length > 0;
  } catch (e) {
    return true;
  }
};

/**
 * Put one precomp layer's contents back into `comp`, directly where the precomp layer was: same order,
 * same timing (precomp time + the layer's start), trimmed to the precomp layer's In / Out, parenting
 * inside the precomp kept. Returns the new layers.
 */
var unprecomposeOne = function unprecomposeOne(comp, outer, fd, notes) {
  var pc = outer.source;
  var tr = outerTransform(outer, pc, comp);
  for (var i = 0; i < tr.notes.length; i++) notes.push(tr.notes[i]);
  var ctrl = tr.identity ? null : controlNull(comp, outer);
  var offset = outer.startTime;
  var lo = outer.inPoint;
  var hi = outer.outPoint;
  var copies = [];
  // Where each copy must end up, computed from the inner layer — never read back from the copy, as
  // After Effects 2026 does not reliably move In / Out along with startTime.
  var wantIn = [];
  var wantOut = [];
  // Top inner layer first: each copy lands directly above the precomp layer, below the previous one.
  for (var _i = 1; _i <= pc.numLayers; _i++) {
    var inner = pc.layer(_i);
    var innerIn = inner.inPoint;
    var innerOut = inner.outPoint;
    var innerStart = inner.startTime;
    var before = layerIds(comp);
    inner.copyToComp(comp);
    var copy = newLayerOf(comp, before);
    copy.moveBefore(outer);
    copy.startTime = innerStart + offset;
    var a = Math.max(Math.min(innerIn, innerOut) + offset, lo);
    var b = Math.min(Math.max(innerIn, innerOut) + offset, hi);
    wantIn.push(a);
    wantOut.push(b);
    copies.push(copy);
  }
  // Parenting inside the precomp → the same links between the copies; top-level ones follow the null.
  for (var _i2 = 1; _i2 <= pc.numLayers; _i2++) {
    var parentIndex = 0;
    try {
      var p = pc.layer(_i2).parent;
      if (p) parentIndex = p.index;
    } catch (e) {}
    try {
      if (parentIndex > 0) copies[_i2 - 1].parent = copies[parentIndex - 1];else if (ctrl) copies[_i2 - 1].parent = ctrl;
    } catch (e) {
      notes.push(copies[_i2 - 1].name + ": parenting could not be restored (" + errorText$1(e) + ").");
    }
  }
  // Trim to what the precomp layer showed; a layer that was never visible goes (unless it is a parent).
  var kept = [];
  for (var _i3 = 0; _i3 < copies.length; _i3++) {
    var c = copies[_i3];
    var _a = wantIn[_i3];
    var _b = wantOut[_i3];
    if (_b - _a >= fd / 2) {
      setSpan(c, _a, _b);
      if (Math.abs(c.inPoint - _a) > fd / 2 || Math.abs(c.outPoint - _b) > fd / 2) {
        notes.push(c.name + ": After Effects placed it at " + c.inPoint + " - " + c.outPoint + " instead of " + _a + " - " + _b + ".");
      }
      kept.push(c);
      continue;
    }
    // Never visible through the precomp layer: removed, unless another copy is parented to it.
    var isParent = false;
    for (var k = 1; k <= pc.numLayers; k++) {
      try {
        var _p = pc.layer(k).parent;
        if (_p && _p.index === _i3 + 1) isParent = true;
      } catch (e) {}
    }
    if (isParent) kept.push(c);else c.remove();
  }
  if (ctrl) kept.push(ctrl);
  outer.remove();
  return kept;
};
var unprecomposeLayers = function unprecomposeLayers(req) {
  if (!req || typeof req.removeUnused !== "boolean") return errorResult$1("The request is missing.");
  var comp = getActiveComp$2(true);
  if (!comp) return errorResult$1(MSG_NO_COMP$1);
  var layers = selectedByIndex(comp);
  if (layers.length === 0) return errorResult$1(MSG_NO_SELECTION);
  var fd = frameDurationOf$1(comp);
  return runUndo("Un-precomp", function () {
    // Nothing selected while copying: a copy is placed relative to the selection.
    selectOnly(comp, []);
    var made = [];
    var details = [];
    var sources = [];
    var done = 0;
    for (var i = 0; i < layers.length; i++) {
      var layer = layers[i];
      var name = layer.name;
      var src = null;
      try {
        if (layer.source instanceof CompItem) src = layer.source;
      } catch (e) {}
      if (!src) {
        details.push(name + ": not a precomp - skipped.");
        continue;
      }
      if (src.numLayers === 0) {
        details.push(name + ": the precomp is empty - skipped.");
        continue;
      }
      var timeChanged = false;
      try {
        timeChanged = layer.stretch !== 100 || layer.timeRemapEnabled;
      } catch (e) {}
      if (timeChanged) {
        details.push(name + ": time-stretched or time-remapped - skipped (its timing cannot move out).");
        continue;
      }
      try {
        var kept = unprecomposeOne(comp, layer, fd, details);
        for (var k = 0; k < kept.length; k++) made.push(kept[k]);
        sources.push(src);
        done++;
      } catch (e) {
        details.push(name + ": " + errorText$1(e));
      }
    }
    var removed = 0;
    if (req.removeUnused) {
      for (var _i4 = 0; _i4 < sources.length; _i4++) {
        try {
          if (!isUsed(sources[_i4])) {
            sources[_i4].remove();
            removed++;
          }
        } catch (e) {}
      }
    }
    selectOnly(comp, made);
    if (done === 0) return errorResult$1("Nothing was un-precomposed.", details);
    var message = "Un-precomposed " + plural$1(done, "layer", "layers") + ".";
    if (removed > 0) message += " " + plural$1(removed, "unused precomp", "unused precomps") + " deleted.";
    return result(details.length ? "warning" : "success", message, made.length, details);
  });
};

// ---------------------------------------------------------------------------------------------
// Sequence

/**
 * Precompose `group` (bottom layer first) into one comp where every layer lasts one frame, in order.
 * Returns the new precomp layer in `comp`.
 */
var sequenceGroup = function sequenceGroup(comp, group, fd) {
  var indices = [];
  for (var i = 0; i < group.length; i++) indices.push(group[i].index);
  var targetStart = group[0].inPoint;
  var pc = comp.layers.precompose(indices, uniqueItemName(group[0].name), true);
  pc.frameRate = comp.frameRate;
  fullResolution(pc);
  var inner = [];
  for (var _i5 = 1; _i5 <= pc.numLayers; _i5++) inner.push(pc.layer(_i5));
  inner.sort(function (a, b) {
    return b.index - a.index;
  });
  for (var k = 0; k < inner.length; k++) {
    var l = inner[k];
    var trim = l.inPoint - l.startTime;
    l.startTime = k * fd - trim;
    // setSpan checks where Out lands: After Effects 2026 added the layer's startTime to a plain
    // `outPoint =` here, leaving Out far before In — every layer invisible, the sequence empty.
    setSpan(l, k * fd, (k + 1) * fd);
  }
  var dur = inner.length * fd;
  pc.duration = dur;
  var outer = layerWithSource(comp, pc, indices[indices.length - 1]);
  if (!outer) throw new Error("the new precomp layer was not found");
  outer.startTime = targetStart;
  setSpan(outer, targetStart, targetStart + dur);
  return outer;
};
var sequenceLayers = function sequenceLayers(req) {
  if (!req || typeof req.expert !== "boolean") return errorResult$1("The request is missing.");
  var comp = getActiveComp$2(true);
  if (!comp) return errorResult$1(MSG_NO_COMP$1);
  var layers = selectedByIndex(comp);
  if (layers.length === 0) return errorResult$1(MSG_NO_SELECTION);
  var fd = frameDurationOf$1(comp);
  // Bottom layer first.
  layers.reverse();
  var groups = [];
  var current = [];
  for (var i = 0; i < layers.length; i++) {
    if (req.expert && current.length > 0 && hasMarkers(layers[i])) {
      groups.push(current);
      current = [];
    }
    current.push(layers[i]);
  }
  if (current.length > 0) groups.push(current);
  return runUndo(req.expert ? "Expert Sequence" : "Sequence", function () {
    var made = [];
    var details = [];
    for (var g = 0; g < groups.length; g++) {
      try {
        made.push(sequenceGroup(comp, groups[g], fd));
      } catch (e) {
        details.push(groups[g][0].name + ": " + errorText$1(e));
      }
    }
    selectOnly(comp, made);
    if (made.length === 0) return errorResult$1("Nothing was sequenced.", details);
    var msg = req.expert ? "Made " + plural$1(made.length, "sequence", "sequences") + " from " : "Sequenced ";
    return result(details.length ? "warning" : "success", msg + plural$1(layers.length, "layer", "layers") + ".", made.length, details);
  });
};

/**
 * Data types shared by the panel (src/js) and the ExtendScript host (src/jsx).
 * Contains only `type`/`interface` declarations + constants → safe to import from both sides (ES3).
 */

/** What every host action returns. Host functions never throw. */

/** The header chip: the active comp and how many layers are selected in it. */

// ---------------------------------------------------------------------------------------------
// Layer tab

// ---------------------------------------------------------------------------------------------
// Tools tab

/** Precompose: "Leave all attributes" (leave) or "Move all attributes" (move). */

/** Un-precomp: the selected precomp layers' contents go back into the active comp. */

/** Cut: where the pieces start — the layer's first marker or the playhead. */

/** Cut: split each selected layer every `frames` frames from `from` to the end of the comp. */

/** Longest piece a Cut makes (frames). */
var CUT_MAX_FRAMES = 120;
/** Most new layers one Cut may make (a long comp at 1 frame would make thousands). */
var CUT_MAX_PIECES = 1000;

// ---------------------------------------------------------------------------------------------
// Beat tab

/** Where beat markers go: on the audio layer or on the composition. */

/**
 * Time base of detected beat times: seconds in the SOURCE file (mapped to the comp with the layer's
 * live timing when the markers are written) or seconds in the COMP (the After Effects fallback on a
 * time-remapped layer, where no simple mapping exists).
 */

/** The timing of a layer that maps source time to comp time. */

/** The audio layer the Beat tab analyses (the topmost selected layer with audio). */

/**
 * After Effects fallback: the layer's audio amplitude per comp frame (AE's "Convert Audio to
 * Keyframes", Both Channels), measured on a copy of the layer in a temporary comp.
 */

/** Beat markers are tagged with this marker parameter, so they can be replaced / cleared later. */
var BEAT_TAG_KEY = "ktools";
var BEAT_TAG_VALUE = "beat";

/** Most markers written in one go. */
var MAX_MARKERS = 10000;

/** Longest audio analysed (seconds). */
var MAX_ANALYSIS_SECONDS = 1800;

/**
 * Tools tab › Cut: split each selected layer into pieces `frames` long, from its first layer marker
 * (or the playhead) to the end of the comp. Every cut is After Effects' own Edit › Split Layer
 * (Ctrl+Shift+D) at that frame, run on the latest piece — exactly what you would do by hand, so the
 * pieces climb as a staircase (with AE's "Create Split Layers Above Original Layer" preference) and
 * keep everything a split keeps. The part before the start stays the original layer; the last piece
 * keeps the rest of the layer. With `sequence`, each layer's pieces from the start on then go through
 * the Sequence tool: one precomp, one frame per piece, in order.
 *
 * Duplicating the layer and trimming the copies instead does not work: After Effects 2026 ignores a
 * new In point on a duplicated footage layer, so every "piece" kept the whole start of the clip.
 *
 * ES3 note: see common.ts.
 */


/** Edit › Split Layer (the English menu name; the id is the fallback for other UI languages). */
var SPLIT_LAYER_COMMAND = "Split Layer";
var SPLIT_LAYER_FALLBACK_ID = 2158;
var EPS = 1e-4;

/** Time of the layer's first marker inside its span, or null. */
var firstMarker = function firstMarker(layer) {
  try {
    var m = layer.property("ADBE Marker");
    for (var k = 1; k <= m.numKeys; k++) {
      var t = m.keyTime(k);
      if (t >= layer.inPoint - EPS && t < layer.outPoint - EPS) return t;
    }
  } catch (e) {}
  return null;
};

/**
 * The cut times of one layer: `start`, `start + step`, … before `end`, inside the layer (a cut on its
 * In point would make an empty piece).
 */
var cutTimes = function cutTimes(inPoint, start, end, step) {
  var out = [];
  for (var k = 0;; k++) {
    // Multiplied, not summed: no drift over hundreds of pieces.
    var t = start + k * step;
    if (t >= end - EPS) break;
    if (t > inPoint + EPS) out.push(t);
  }
  return out;
};
var splitCommand = function splitCommand() {
  var id = 0;
  try {
    id = app.findMenuCommandId(SPLIT_LAYER_COMMAND);
  } catch (e) {}
  return id || SPLIT_LAYER_FALLBACK_ID;
};

/**
 * Split `layer` at comp time `t` with Split Layer and return the later piece. The two halves take the
 * layer's old index and the next one (the new layer goes above or below, as AE's preference says);
 * the later piece is the one that starts at `t`. Throws when the split did not happen where asked.
 */
var splitAt = function splitAt(comp, layer, t, cmd, fd) {
  var n = comp.numLayers;
  var at = layer.index;
  selectOnly(comp, [layer]);
  comp.time = t;
  app.executeCommand(cmd);
  if (comp.numLayers !== n + 1) {
    throw new Error("Split Layer did not run at " + t.toFixed(3) + " s.");
  }
  // By index: two lookups of one layer are not always the same object in ExtendScript.
  var aLater = comp.layer(at).inPoint > comp.layer(at + 1).inPoint;
  var later = comp.layer(aLater ? at : at + 1);
  var earlier = comp.layer(aLater ? at + 1 : at);
  if (Math.abs(later.inPoint - t) > fd / 2 || Math.abs(earlier.outPoint - t) > fd / 2) {
    throw new Error("After Effects split it at an unexpected time near " + t.toFixed(3) + " s.");
  }
  return later;
};
var cutLayers = function cutLayers(req) {
  if (!req || !finite$3(req.frames) || req.from !== "marker" && req.from !== "playhead") {
    return errorResult$1("The request is missing.");
  }
  var frames = Math.round(req.frames);
  if (frames < 1 || frames > CUT_MAX_FRAMES) {
    return errorResult$1("Cut every 1 to " + CUT_MAX_FRAMES + " frames.");
  }
  var comp = getActiveComp$2(true);
  if (!comp) return errorResult$1(MSG_NO_COMP$1);
  var layers = selectedByIndex(comp);
  if (layers.length === 0) return errorResult$1(MSG_NO_SELECTION);
  var fd = frameDurationOf$1(comp);
  var step = frames * fd;
  var sequence = req.sequence === true;

  // Plan everything first: nothing changes when a layer cannot be cut or the total is too large.
  var plans = [];
  var details = [];
  var total = 0;
  for (var i = 0; i < layers.length; i++) {
    var layer = layers[i];
    if (layer.locked) {
      details.push(layer.name + ": locked.");
      continue;
    }
    var at = req.from === "marker" ? firstMarker(layer) : comp.time;
    if (at === null) {
      details.push(layer.name + ": no layer marker. Add one where the cuts start.");
      continue;
    }
    // Cuts land on whole frames, up to the end of the comp.
    var start = Math.round(at / fd) * fd;
    var cuts = cutTimes(layer.inPoint, start, Math.min(layer.outPoint, comp.duration), step);
    if (cuts.length === 0) {
      details.push(layer.name + ": nothing to cut between the start and the end of the comp.");
      continue;
    }
    plans.push({
      layer: layer,
      cuts: cuts,
      keepsHead: start > layer.inPoint + EPS
    });
    total += cuts.length;
  }
  if (plans.length === 0) return errorResult$1("Nothing was cut.", details);
  if (total > CUT_MAX_PIECES) {
    return errorResult$1("That would make " + total + " new layers (at most " + CUT_MAX_PIECES + " per Cut). Cut fewer layers, a shorter stretch or more frames per piece.", details);
  }
  var cmd = splitCommand();
  return runUndo(sequence ? "Cut + Sequence" : "Cut", function () {
    var pieces = [];
    // Per cut layer: its pieces from the cut start on, earliest (bottom) first — what Sequence takes.
    var runs = [];
    var time = comp.time;
    // Split Layer acts on the comp in the front viewer.
    comp.openInViewer();
    try {
      for (var p = 0; p < plans.length; p++) {
        var plan = plans[p];
        var cur = plan.layer;
        var mine = [cur];
        try {
          for (var k = 0; k < plan.cuts.length; k++) {
            cur = splitAt(comp, cur, plan.cuts[k], cmd, fd);
            mine.push(cur);
          }
          runs.push(plan.keepsHead ? mine.slice(1) : mine);
        } catch (e) {
          details.push(plan.layer.name + ": " + errorText$1(e));
        }
        for (var _k = 0; _k < mine.length; _k++) pieces.push(mine[_k]);
      }
    } finally {
      comp.time = time;
    }
    if (runs.length === 0) {
      selectOnly(comp, pieces);
      return errorResult$1("Nothing was cut.", details);
    }
    var message = "Cut " + plural$1(runs.length, "layer", "layers") + " every " + plural$1(frames, "frame", "frames") + ": " + pieces.length + " pieces";
    if (!sequence) {
      selectOnly(comp, pieces);
      return result(details.length ? "warning" : "success", message + ".", pieces.length, details);
    }
    // Sequence each layer's pieces: one precomp, one frame per piece (the Sequence tool).
    var made = [];
    for (var r = 0; r < runs.length; r++) {
      try {
        made.push(sequenceGroup(comp, runs[r], fd));
      } catch (e) {
        details.push(runs[r][0].name + " (sequence): " + errorText$1(e));
      }
    }
    selectOnly(comp, made);
    message += ", sequenced into " + plural$1(made.length, "precomp", "precomps");
    return result(details.length ? "warning" : "success", message + ".", made.length, details);
  });
};

/**
 * Beat time mapping, shared by the host (writing markers) and the panel (preview).
 * ES3-safe: plain loops only (see tests/es3-lint.test.ts).
 *
 * A layer maps source time t (seconds into its footage) to comp time as
 *   comp = startTime + t · stretch / 100
 * (time remapping is not a simple mapping → those layers are analysed in comp time instead).
 */

var sourceToComp = function sourceToComp(t, lt) {
  return lt.startTime + t * lt.stretch / 100;
};

/** Nearest whole frame (index). A tiny bias keeps x.5 frames stable against float noise. */
var frameIndex = function frameIndex(t, frameDuration) {
  return Math.floor(t / frameDuration + 0.5 + 1e-9);
};
/**
 * Detected beat times → the comp times of the markers: mapped (source base), offset, snapped to the
 * nearest frame, kept inside [layer In, layer Out) ∩ [0, comp duration) ∩ the range, sorted, and one
 * per frame. The Out point is exclusive: a marker on the Out frame would sit after the last frame of
 * the layer.
 */
var markerTimes = function markerTimes(times, base, lt, opts) {
  var fd = opts.frameDuration;
  var layerLo = lt.inPoint < lt.outPoint ? lt.inPoint : lt.outPoint;
  var layerHi = lt.inPoint < lt.outPoint ? lt.outPoint : lt.inPoint;
  var lo = layerLo > 0 ? layerLo : 0;
  if (opts.rangeStart > lo) lo = opts.rangeStart;
  var hi = layerHi < opts.compDuration ? layerHi : opts.compDuration;
  if (opts.rangeEnd < hi) hi = opts.rangeEnd;
  // Frames whose start lies in [lo, hi): first = ceil(lo / fd), last = ceil(hi / fd) - 1.
  var firstFrame = Math.ceil(lo / fd - 1e-6);
  var lastFrame = Math.ceil(hi / fd - 1e-6) - 1;
  var frames = [];
  var dropped = 0;
  for (var i = 0; i < times.length; i++) {
    var t = times[i];
    if (typeof t !== "number" || !isFinite(t)) {
      dropped++;
      continue;
    }
    var c = (base === "source" ? sourceToComp(t, lt) : t) + opts.offset;
    var f = frameIndex(c, fd);
    if (f < firstFrame || f > lastFrame) dropped++;else frames.push(f);
  }
  frames.sort(function (a, b) {
    return a - b;
  });
  var out = [];
  var last = -Infinity;
  for (var _i = 0; _i < frames.length; _i++) {
    if (frames[_i] === last) {
      dropped++;
      continue;
    }
    last = frames[_i];
    out.push(frames[_i] * fd);
  }
  return {
    times: out,
    dropped: dropped
  };
};

/**
 * Beat marker helpers: our markers carry the parameter {ktools: "beat"}, so they can be replaced or
 * cleared without touching the user's own markers.
 *
 * ES3 note: see common.ts.
 */
var MN_MARKER = "ADBE Marker";

/** The marker property of a layer, or of the comp (AE 14+). */
var markerProperty = function markerProperty(comp, layer) {
  try {
    if (layer) return layer.property(MN_MARKER);
    return comp.markerProperty;
  } catch (e) {
    return null;
  }
};
var isBeatMarker = function isBeatMarker(mv) {
  try {
    var p = mv.getParameters();
    return !!p && p[BEAT_TAG_KEY] === BEAT_TAG_VALUE;
  } catch (e) {
    return false;
  }
};
var countBeatMarkers = function countBeatMarkers(prop) {
  if (!prop) return 0;
  var n = 0;
  try {
    for (var _k = 1; _k <= prop.numKeys; _k++) {
      if (isBeatMarker(prop.keyValue(_k))) n++;
    }
  } catch (e) {}
  return n;
};

/** Remove our beat markers (last to first, so the key indices stay valid). */
var removeBeatMarkers = function removeBeatMarkers(prop) {
  var n = 0;
  for (var _k2 = prop.numKeys; _k2 >= 1; _k2--) {
    if (isBeatMarker(prop.keyValue(_k2))) {
      prop.removeKey(_k2);
      n++;
    }
  }
  return n;
};

/** Times of the markers on `prop`, ascending. */
var markerTimesOf = function markerTimesOf(prop) {
  var out = [];
  for (var _k3 = 1; _k3 <= prop.numKeys; _k3++) out.push(prop.keyTime(_k3));
  return out;
};
var beatMarkerValue = function beatMarkerValue(comment, label) {
  var mv = new MarkerValue(comment);
  mv.label = label;
  var params = {};
  params[BEAT_TAG_KEY] = BEAT_TAG_VALUE;
  mv.setParameters(params);
  return mv;
};

/** The marker calls with MarkerValue arguments (the typings only know plain property values). */

/** Write all markers at once; fall back to one at a time when the batch call is refused. */
var writeMarkers = function writeMarkers(prop, times, values) {
  if (times.length === 0) return;
  var w = prop;
  try {
    w.setValuesAtTimes(times, values);
    return;
  } catch (e) {}
  for (var i = 0; i < times.length; i++) w.setValueAtTime(times[i], values[i]);
};

function _typeof$3(o) { "@babel/helpers - typeof"; return _typeof$3 = "function" == typeof Symbol && "symbol" == typeof Symbol.iterator ? function (o) { return typeof o; } : function (o) { return o && "function" == typeof Symbol && o.constructor === Symbol && o !== Symbol.prototype ? "symbol" : typeof o; }, _typeof$3(o); }

/** AE's menu command; the id is looked up by name (English UI) with a fallback id. */
var CONVERT_AUDIO_COMMAND = "Convert Audio to Keyframes";
var CONVERT_AUDIO_FALLBACK_ID = 0;
var TEMP_COMP_NAME = "KT Beat Analysis";
var SLIDER_MN = "ADBE Slider Control-0001";
var emptyTiming = function emptyTiming() {
  return {
    startTime: 0,
    inPoint: 0,
    outPoint: 0,
    stretch: 100
  };
};
var hasAudio = function hasAudio(layer) {
  try {
    return layer instanceof AVLayer && layer.hasAudio;
  } catch (e) {
    return false;
  }
};

/** The topmost selected layer with audio; with nothing selected, the comp's only audio layer. */
var pickAudioLayer = function pickAudioLayer(comp, notes) {
  var sel = comp.selectedLayers;
  var best = null;
  var withAudio = 0;
  for (var i = 0; i < sel.length; i++) {
    if (!hasAudio(sel[i])) continue;
    withAudio++;
    if (!best || sel[i].index < best.index) best = sel[i];
  }
  if (withAudio > 1) notes.push(withAudio + " selected layers have audio - using the topmost one.");
  if (best || sel.length > 0) return best;
  var only = null;
  for (var _i = 1; _i <= comp.numLayers; _i++) {
    var l = comp.layer(_i);
    if (!hasAudio(l)) continue;
    if (only) return null;
    only = l;
  }
  if (only) notes.push("Nothing selected - using the only layer with audio.");
  return only;
};
var getAudioSource = function getAudioSource() {
  var info = {
    ok: false,
    reason: "",
    compId: 0,
    compName: "",
    frameDuration: 1 / 30,
    compDuration: 0,
    workAreaStart: 0,
    workAreaDuration: 0,
    layerId: 0,
    layerIndex: 0,
    layerName: "",
    timing: emptyTiming(),
    timeRemap: false,
    audioEnabled: false,
    source: {
      kind: "other",
      path: null,
      missing: false,
      duration: 0,
      conformed: false
    },
    beatMarkers: {
      layer: 0,
      comp: 0
    },
    details: []
  };
  try {
    var comp = getActiveComp$2(true);
    if (!comp) {
      info.reason = MSG_NO_COMP$1;
      return info;
    }
    info.compId = comp.id;
    info.compName = comp.name;
    info.frameDuration = frameDurationOf$1(comp);
    info.compDuration = comp.duration;
    info.workAreaStart = comp.workAreaStart;
    info.workAreaDuration = comp.workAreaDuration;
    info.beatMarkers.comp = countBeatMarkers(markerProperty(comp, null));
    var layer = pickAudioLayer(comp, info.details);
    if (!layer) {
      info.reason = comp.selectedLayers.length > 0 ? "The selected layers have no audio. Select a layer with audio." : "Select the layer with the music (a layer with audio).";
      return info;
    }
    info.layerId = layer.id;
    info.layerIndex = layer.index;
    info.layerName = layer.name;
    info.timing = timingOf(layer);
    info.timeRemap = !!layer.timeRemapEnabled;
    info.audioEnabled = !!layer.audioEnabled;
    info.beatMarkers.layer = countBeatMarkers(markerProperty(comp, layer));
    var src = layer.source;
    if (src instanceof CompItem) {
      info.source.kind = "comp";
      info.source.duration = src.duration;
    } else if (src instanceof FootageItem) {
      info.source.duration = src.duration;
      info.source.missing = !!src.footageMissing;
      var main = src.mainSource;
      if (main instanceof FileSource && main.file) {
        info.source.kind = "file";
        info.source.path = main.file.fsName;
        try {
          var conform = main.conformFrameRate;
          info.source.conformed = conform > 0 && Math.abs(conform - main.nativeFrameRate) > 0.001 && src.hasVideo;
        } catch (e) {}
      }
    }
    if (info.source.missing) {
      info.reason = 'The footage file of "' + layer.name + '" is missing.';
      return info;
    }
    info.ok = true;
  } catch (e) {
    info.reason = "Could not read the audio layer: " + errorText$1(e);
  }
  return info;
};

// ---------------------------------------------------------------------------------------------
// Fallback: AE's "Convert Audio to Keyframes" on a copy of the layer in a temporary comp

var findSlider = function findSlider(layer) {
  var fx = layer.property("ADBE Effect Parade");
  if (!fx) return null;
  var both = null;
  for (var i = 1; i <= fx.numProperties; i++) {
    var e = fx.property(i);
    if (e.name === "Both Channels") both = e;
  }
  // The effects are Left, Right, Both (localized names differ → fall back to the third one).
  if (!both && fx.numProperties >= 3) both = fx.property(3);
  if (!both) return null;
  return both.property(SLIDER_MN);
};
var itemIds = function itemIds() {
  var ids = {};
  for (var i = 1; i <= app.project.numItems; i++) ids[String(app.project.item(i).id)] = true;
  return ids;
};

/** Remove project items created since `before` that nothing uses any more (the null's solid, its folder). */
var removeNewUnusedItems = function removeNewUnusedItems(before) {
  for (var pass = 0; pass < 2; pass++) {
    for (var i = app.project.numItems; i >= 1; i--) {
      var it = app.project.item(i);
      if (before[String(it.id)]) continue;
      try {
        if (it instanceof FolderItem) {
          if (it.numItems === 0) it.remove();
        } else if (it instanceof FootageItem) {
          if (it.usedIn.length === 0) it.remove();
        }
      } catch (e) {}
    }
  }
};
var ampError = function ampError(message, details) {
  return {
    status: "error",
    message: message,
    details: details || [],
    frameDuration: 1 / 30,
    start: 0,
    valuesCsv: "",
    timing: emptyTiming()
  };
};
var sampleAudioAmplitude = function sampleAudioAmplitude(req) {
  if (!req || !finite$3(req.compId) || !finite$3(req.layerId)) return ampError("The request is missing.");
  var comp = findComp$1(req.compId);
  if (!comp) return ampError("The composition was not found.");
  var layer = findLayer$1(comp, req.layerId);
  if (!layer) return ampError("The audio layer was not found. Analyze again.");
  var fd = frameDurationOf$1(comp);
  var lo = Math.max(Math.min(layer.inPoint, layer.outPoint), 0);
  var hi = Math.min(Math.max(layer.inPoint, layer.outPoint), comp.duration);
  if (hi - lo < fd) return ampError("The audio layer is not inside the composition.");
  if (hi - lo > MAX_ANALYSIS_SECONDS) return ampError("The audio layer is longer than 30 minutes.");
  var cmd = 0;
  try {
    cmd = app.findMenuCommandId(CONVERT_AUDIO_COMMAND);
  } catch (e) {}
  if (!cmd) cmd = CONVERT_AUDIO_FALLBACK_ID;
  if (!cmd) {
    return ampError("After Effects' \"" + CONVERT_AUDIO_COMMAND + '" command was not found (non-English UI?).');
  }
  var keepSelection = [];
  for (var i = 0; i < comp.selectedLayers.length; i++) keepSelection.push(comp.selectedLayers[i]);
  var timing = timingOf(layer);
  var out = ampError("The audio could not be measured.");
  app.beginUndoGroup("KyoushviTools: Audio analysis");
  var before = itemIds();
  var temp = null;
  try {
    temp = app.project.items.addComp(TEMP_COMP_NAME, 64, 64, 1, comp.duration, comp.frameRate);
    layer.copyToComp(temp);
    var copy = temp.layer(1);
    copy.audioEnabled = true;
    // Duration first: start + duration may never exceed the comp (the work area begins as the whole comp).
    temp.workAreaDuration = hi - lo;
    temp.workAreaStart = lo;
    temp.openInViewer();
    selectOnly(temp, [copy]);
    app.executeCommand(cmd);

    // The command adds one layer ("Audio Amplitude") — the one that is not the copy.
    var copyId = copy.id;
    var amp = null;
    for (var _i2 = 1; _i2 <= temp.numLayers; _i2++) {
      if (temp.layer(_i2).id !== copyId) amp = temp.layer(_i2);
    }
    var slider = amp ? findSlider(amp) : null;
    if (!slider || slider.numKeys === 0) {
      out = ampError("After Effects did not produce audio keyframes for this layer.");
    } else {
      var n = slider.numKeys;
      var vals = [];
      for (var k = 1; k <= n; k++) {
        var v = slider.keyValue(k);
        vals.push(String(Math.round((finite$3(v) ? v : 0) * 10000) / 10000));
      }
      out = {
        status: "success",
        message: "Measured " + plural$1(n, "frame", "frames") + " of audio.",
        details: [],
        frameDuration: fd,
        start: slider.keyTime(1),
        valuesCsv: vals.join(","),
        timing: timing
      };
    }
  } catch (e) {
    out = ampError("The audio could not be measured: " + errorText$1(e));
  } finally {
    try {
      if (temp) temp.remove();
    } catch (e) {}
    removeNewUnusedItems(before);
    try {
      comp.openInViewer();
      selectOnly(comp, keepSelection);
    } catch (e) {}
    app.endUndoGroup();
  }
  return out;
};

// ---------------------------------------------------------------------------------------------
// Beat markers

var TARGETS = {
  layer: true,
  comp: true
};
var beatRequestError = function beatRequestError(req) {
  if (!req || _typeof$3(req) !== "object") return "The request is missing.";
  if (!finite$3(req.compId) || !finite$3(req.layerId)) return "Unknown audio layer.";
  if (!TARGETS[req.target]) return "Unknown marker target.";
  if (req.timeBase !== "source" && req.timeBase !== "comp") return "Unknown time base.";
  if (!(req.times instanceof Array)) return "No beat times.";
  if (req.times.length > MAX_MARKERS) return "Too many beats (at most " + MAX_MARKERS + ").";
  for (var i = 0; i < req.times.length; i++) {
    if (!finite$3(req.times[i])) return "Invalid beat time.";
    if (i > 0 && req.times[i] < req.times[i - 1]) return "Beat times are not in order.";
  }
  if (!finite$3(req.offset) || Math.abs(req.offset) > 10) return "Invalid offset.";
  if (typeof req.comment !== "string" || req.comment.length > 200) return "Invalid comment.";
  if (typeof req.numbered !== "boolean" || typeof req.replace !== "boolean") return "Invalid options.";
  if (typeof req.workAreaOnly !== "boolean") return "Invalid options.";
  if (req.bpm !== null && (!finite$3(req.bpm) || req.bpm <= 0 || req.bpm > 1000)) return "Invalid BPM.";
  if (!finite$3(req.label) || req.label < 0 || req.label > 16 || Math.floor(req.label) !== req.label) {
    return "Invalid label colour.";
  }
  return null;
};
var markerComment = function markerComment(req, i) {
  var c = req.comment;
  if (req.numbered) c = c ? c + " " + (i + 1) : String(i + 1);
  if (i === 0 && req.bpm !== null) c = (c ? c + " - " : "") + req.bpm.toFixed(1) + " BPM";
  return c;
};

/** Index of the time in `sorted` nearest to `t` (sorted ascending, non-empty). */
var nearest = function nearest(sorted, t, from) {
  var i = from;
  while (i + 1 < sorted.length && sorted[i + 1] <= t) i++;
  if (i + 1 < sorted.length && Math.abs(sorted[i + 1] - t) < Math.abs(sorted[i] - t)) return i + 1;
  return i;
};
var writeBeatMarkers = function writeBeatMarkers(req) {
  var err = beatRequestError(req);
  if (err) return errorResult$1(err);
  var comp = findComp$1(req.compId);
  if (!comp) return errorResult$1("The composition was not found. Analyze again.");
  var layer = findLayer$1(comp, req.layerId);
  if (!layer) return errorResult$1("The audio layer was not found. Analyze again.");
  var prop = markerProperty(comp, req.target === "layer" ? layer : null);
  if (!prop) return errorResult$1("Markers are not available here.");
  var fd = frameDurationOf$1(comp);
  var where = req.target === "layer" ? '"' + layer.name + '"' : "the composition";
  var mapped = markerTimes(req.times, req.timeBase, timingOf(layer), {
    frameDuration: fd,
    compDuration: comp.duration,
    offset: req.offset,
    rangeStart: req.workAreaOnly ? comp.workAreaStart : -Infinity,
    rangeEnd: req.workAreaOnly ? comp.workAreaStart + comp.workAreaDuration : Infinity
  });
  if (mapped.times.length === 0 && !req.replace) {
    return result("warning", "No beat falls inside the layer" + (req.workAreaOnly ? " and the work area." : "."), 0, []);
  }
  return runUndo("Beat markers", function () {
    var details = [];
    var removed = req.replace ? removeBeatMarkers(prop) : 0;
    if (removed > 0) details.push("Replaced " + plural$1(removed, "earlier beat marker", "earlier beat markers") + ".");

    // Never overwrite the user's own markers: skip beats on (or within half a frame of) one.
    var existing = markerTimesOf(prop);
    var times = [];
    var values = [];
    var skipped = 0;
    var j = 0;
    for (var i = 0; i < mapped.times.length; i++) {
      var t = mapped.times[i];
      if (existing.length > 0) {
        j = nearest(existing, t, j);
        if (Math.abs(existing[j] - t) < fd / 2) {
          skipped++;
          continue;
        }
      }
      times.push(t);
      values.push(beatMarkerValue(markerComment(req, times.length - 1), req.label));
    }
    writeMarkers(prop, times, values);
    if (skipped > 0) details.push(plural$1(skipped, "beat was", "beats were") + " skipped: a marker is already there.");
    if (mapped.dropped > 0) details.push(plural$1(mapped.dropped, "beat is", "beats are") + " outside the layer" + (req.workAreaOnly ? " / work area" : "") + ".");
    if (times.length === 0) return result("warning", "No beat marker was added to " + where + ".", 0, details);
    return result(skipped > 0 ? "warning" : "success", "Added " + plural$1(times.length, "beat marker", "beat markers") + " to " + where + ".", times.length, details);
  });
};
var clearBeatMarkers = function clearBeatMarkers(req) {
  if (!req || !TARGETS[req.target] || !finite$3(req.compId)) return errorResult$1("The request is missing.");
  var comp = findComp$1(req.compId);
  if (!comp) return errorResult$1("The composition was not found. Analyze again.");
  var layer = null;
  if (req.target === "layer") {
    layer = findLayer$1(comp, req.layerId);
    if (!layer) return errorResult$1("The audio layer was not found. Analyze again.");
  }
  var prop = markerProperty(comp, layer);
  if (!prop) return errorResult$1("Markers are not available here.");
  var where = layer ? '"' + layer.name + '"' : "the composition";
  if (countBeatMarkers(prop) === 0) return result("warning", "No beat markers on " + where + ".", 0, []);
  return runUndo("Clear beat markers", function () {
    var n = removeBeatMarkers(prop);
    return result("success", "Removed " + plural$1(n, "beat marker", "beat markers") + " from " + where + ".", n, []);
  });
};

/**
 * Data types shared by the panel (src/js) and the ExtendScript host (src/jsx).
 * Contains only `type`/`interface` declarations + string constants → safe to import from both sides.
 */

/** Curve direction for the physics engines: out = effect at the end (default), in = at the start, inOut = both. */

/** Cubic Bézier ala CSS: P0=(0,0), P1=(x1,y1), P2=(x2,y2), P3=(1,1). */

/** Spring (mass 1): tension = stiffness k, friction = damping c, strength = initial velocity (% of ω0·2). */

/** Physical bounce (constant gravity): strength = first bounce height (% of distance), restitution = bounce coefficient. */

/** Jump position, identical to CSS `steps(n, jump-*)`. */

/**
 * One knot produced by curve fitting (Bake mode for non-Bézier engines).
 * Normalized segment coordinates: x = time progress 0–1, y = value progress (may be < 0 / > 1).
 * The first knot is always x = 0 (start keyframe), the last x = 1 (end keyframe).
 *
 * Between knot i and i+1 the curve is a cubic Bézier exactly like AE's Value Graph:
 *   P1 = (x_i + outInfluence_i · Δx,   y_i + outSlope_i · outInfluence_i · Δx)
 *   P2 = (x_i+1 − inInfluence_i+1 · Δx, y_i+1 − inSlope_i+1 · inInfluence_i+1 · Δx)
 * with Δx = x_i+1 − x_i.
 */

/** Value jump for baking the Steps engine: from time x (0–1) on, value = level y (0–1). */

/**
 * Bake plan computed by the panel and executed by the host:
 *  - bezier: exact conversion to a 2-keyframe temporal ease (Priority 1).
 *  - knots : insert keyframes at interior knots + temporal ease per piece (Elastic, Bounce).
 *            `spatialKnots` = knots + y=0 / y=1 crossings, used for single-ease properties.
 *  - hold  : insert a HOLD keyframe at every jump (Steps).
 */

// ---------------------------------------------------------------------------------------------
// Text animation

/** What the Range Selector counts (AE "Based On"). */

/** Order in which the units animate. "random" = the selector's Randomize Order. */

/** Range Selector shapes (AE Advanced > Shape). */

/** Which part of the layer's life an animation covers. */

/** In, Out, or both on the same layer. */

/**
 * The "hidden" state of a unit: the values the Text Animator adds while the unit is fully selected.
 * A missing field = the property is not animated. Units: opacity % (0 = invisible), position px
 * offset, depth px (Z, negative = towards the camera), scale % (100 = unchanged), rotation / skew
 * degrees, tracking 1/1000 em, blur / streak px, fill colour RGB 0–1.
 * Depth and Rotation X / Y need After Effects' Per-character 3D (switched on when they are used).
 */

/** A curve from the easing engines (same params as KyoushviCurve). */

/**
 * One text animation (the content of a preset). Always written as an In animation; Out is its mirror
 * in time.
 */

/** A Wiggly Selector intersected with the Range Selector: a fixed random amount per unit. */

/** One Offset animation of a selector: from → to over [startTime, startTime + duration]. */

/** Everything the host needs to build one Text Animator. */

/** Where the animation is placed: In starts / Out ends at the layer edges or at the playhead. */

/** Animator name prefixes: re-applying replaces only animators whose name starts with these. */
var ANIMATOR_PREFIX = {
  "in": "KT In",
  out: "KT Out"
};

/**
 * Active comp + the keyframe-segment shape the Bake functions work on.
 *
 * ES3 note: this file compiles to ExtendScript (ES3) → do not use
 * Array.prototype.indexOf/map/filter/forEach, Object.keys, spread, for...of.
 */

/**
 * Get the active comp. While the panel has focus, activeItem is sometimes not a comp →
 * (only on Apply) try to activate the last composition viewer.
 * `allowActivate` = false for passive checks (panel hover) so AE's focus does not change.
 */
var getActiveComp$1 = function getActiveComp(allowActivate) {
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

/** Comp frame duration; falls back to 1/30 s when the value is invalid. */
var compFrameDuration = function compFrameDuration(comp) {
  var fd = 0;
  try {
    fd = comp.frameDuration;
  } catch (e) {}
  return typeof fd === "number" && isFinite(fd) && fd > 0 ? fd : 1 / 30;
};

function _typeof$2(o) { "@babel/helpers - typeof"; return _typeof$2 = "function" == typeof Symbol && "symbol" == typeof Symbol.iterator ? function (o) { return typeof o; } : function (o) { return o && "function" == typeof Symbol && o.constructor === Symbol && o !== Symbol.prototype ? "symbol" : typeof o; }, _typeof$2(o); }
/**
 * Validate the Bake plan from the panel BEFORE the undo group is opened.
 * Data arrives as JSON (evalTS), so NaN/Infinity may have turned into null → check for finite numbers.
 * Returns an error message or null when valid.
 */

/** Sanity limits (panel fitter: max 400 knots + crossings; steps max 100). */
var MAX_KNOTS = 5000;
var MAX_STEPS = 1000;
/** End-knot tolerance: first x = 0, last x = 1. */
var END_EPS = 1e-9;
var MSG_BAKE_MISSING = "Bake plan is missing (bake = null). Recompute the curve in the panel and Apply again.";
var finite$2 = function finite(v) {
  return typeof v === "number" && isFinite(v);
};
var knotsError = function knotsError(list, name) {
  if (!(list instanceof Array)) return name + " is not an array";
  var knots = list;
  if (knots.length < 2) return name + " needs at least 2 knots (start and end)";
  if (knots.length > MAX_KNOTS) return name + " has too many knots (" + knots.length + ")";
  for (var i = 0; i < knots.length; i++) {
    var k = knots[i];
    if (!k || _typeof$2(k) !== "object") return name + "[" + i + "] is not an object";
    if (!finite$2(k.x) || !finite$2(k.y) || !finite$2(k.inSlope) || !finite$2(k.outSlope) || !finite$2(k.inInfluence) || !finite$2(k.outInfluence)) {
      return name + "[" + i + "] contains an invalid number";
    }
    if (i > 0 && !(k.x > knots[i - 1].x)) return name + " must be sorted by ascending x";
  }
  if (Math.abs(knots[0].x) > END_EPS) return name + ": the first knot must be x = 0";
  if (Math.abs(knots[knots.length - 1].x - 1) > END_EPS) {
    return name + ": the last knot must be x = 1";
  }
  return null;
};
var bakePlanError = function bakePlanError(plan) {
  if (!plan || _typeof$2(plan) !== "object") return MSG_BAKE_MISSING;
  var kind = plan.kind;
  var reason = null;
  if (plan.kind === "bezier") {
    var b = plan.bezier;
    if (!b || !finite$2(b.x1) || !finite$2(b.y1) || !finite$2(b.x2) || !finite$2(b.y2)) {
      reason = "invalid Bezier parameters";
    }
  } else if (plan.kind === "knots") {
    reason = knotsError(plan.knots, "knots") || knotsError(plan.spatialKnots, "spatialKnots");
  } else if (plan.kind === "hold") {
    var steps = plan.steps;
    if (!(steps instanceof Array)) {
      reason = "steps is not an array";
    } else if (steps.length > MAX_STEPS) {
      reason = "too many steps (" + steps.length + ")";
    } else {
      for (var i = 0; i < steps.length; i++) {
        var s = steps[i];
        if (!s || !finite$2(s.x) || !finite$2(s.y)) {
          reason = "steps[" + i + "] contains an invalid number";
          break;
        }
      }
    }
  } else {
    return "Unknown Bake plan kind: " + String(kind) + ".";
  }
  return reason ? "Invalid Bake plan: " + reason + "." : null;
};

/**
 * Cubic Bézier (x1, y1, x2, y2) → After Effects Temporal Ease (speed + influence) conversion.
 *
 * Used by:
 *  - the ExtendScript host (Bake mode) → MUST stay ES3-safe: no Array.indexOf,
 *    Number.isFinite, Math.hypot, spread, etc.
 *  - the panel (live influence readout) and unit tests.
 *
 * ── Why is this exact? ─────────────────────────────────────────────────────────
 * In AE's Value Graph, the segment between two keyframes is a cubic Bézier in
 * (time, value) space. Outgoing handle of keyframe A:
 *     time  = tA + influence% · Δt
 *     value = vA + speed · influence% · Δt
 * Incoming handle of keyframe B:
 *     time  = tB − influence% · Δt
 *     value = vB − speed · influence% · Δt
 *
 * A CSS curve puts its control points at (x1·Δt, y1·Δv) and (x2·Δt, y2·Δv).
 * Equating both:
 *     out.influence = x1 · 100               out.speed = y1 · Δv / (x1 · Δt)
 *     in.influence  = (1 − x2) · 100         in.speed  = (1 − y2) · Δv / ((1 − x2) · Δt)
 *
 * Example: AE Easy Ease = influence 33.33%, speed 0 → cubic-bezier(0.333, 0, 0.667, 1).
 * Example: bezier(0.25, 0.1, 0.25, 1) on Opacity 0→100 over 1 second:
 *     out = 25% @ 0.1·100/(0.25·1) = 40 %/s
 *     in  = 75% @ 0·…               = 0 %/s
 */

/** Influence limits accepted by After Effects (in percent). */
var MIN_INFLUENCE = 0.1;
var MAX_INFLUENCE = 100;
var clamp = function clamp(v, lo, hi) {
  return v < lo ? lo : v > hi ? hi : v;
};

/** Influence (percent) from Bézier parameters, clamped to AE's range. */
var bezierInfluence = function bezierInfluence(b) {
  return {
    out: clamp(b.x1 * 100, MIN_INFLUENCE, MAX_INFLUENCE),
    "in": clamp((1 - b.x2) * 100, MIN_INFLUENCE, MAX_INFLUENCE)
  };
};

/**
 * Compute the ease of one segment for ONE dimension.
 * @param b        curve parameters
 * @param delta    value change (vB − vA). For spatial properties: path length (≥ 0).
 * @param duration segment duration in seconds (tB − tA), must be > 0.
 *
 * If x1 = 0 (vertical handle), influence is forced to 0.1% and the speed is computed from
 * the clamped influence, so the handle tip still sits at height y1·Δv.
 */
var bezierToSegmentEase = function bezierToSegmentEase(b, delta, duration) {
  var inf = bezierInfluence(b);
  var safeDuration = duration > 0 ? duration : 1e-6;
  var outSpeed = b.y1 * delta / (inf.out / 100 * safeDuration);
  var inSpeed = (1 - b.y2) * delta / (inf["in"] / 100 * safeDuration);
  return {
    out: {
      speed: outSpeed,
      influence: inf.out
    },
    "in": {
      speed: inSpeed,
      influence: inf["in"]
    }
  };
};

/**
 * Spatial path length (cubic Bézier from AE keyframe positions + tangents).
 * p0 = value of keyframe A, p3 = value of keyframe B,
 * outTangent = keyOutSpatialTangent(A), inTangent = keyInSpatialTangent(B) (relative).
 */
var spatialArcLength = function spatialArcLength(p0, outTangent, inTangent, p3, steps) {
  var n = 64;
  var dims = Math.min(p0.length, p3.length);
  var length = 0;
  var prev = [];
  for (var d = 0; d < dims; d++) prev.push(p0[d]);
  for (var i = 1; i <= n; i++) {
    var t = i / n;
    var u = 1 - t;
    var sq = 0;
    var cur = [];
    for (var _d = 0; _d < dims; _d++) {
      var a = p0[_d];
      var b = p0[_d] + (outTangent[_d] || 0);
      var c = p3[_d] + (inTangent[_d] || 0);
      var e = p3[_d];
      var v = u * u * u * a + 3 * u * u * t * b + 3 * u * t * t * c + t * t * t * e;
      cur.push(v);
      sq += (v - prev[_d]) * (v - prev[_d]);
    }
    length += Math.sqrt(sq);
    prev = cur;
  }
  return length;
};

/**
 * BAKE mode: Bézier curve → keyframe Temporal Ease (speed + influence).
 * The result is plain AE keyframes (no expression), editable again in the Graph Editor.
 *
 * Concrete example — Opacity 0 → 100 over 1 second, curve bezier(0.25, 0.1, 0.25, 1):
 *   Key 1 (out): influence 25%,  speed 0.1·100 / (0.25·1) = 40 %/second
 *   Key 2 (in) : influence 75%,  speed 0 %/second
 */

var isArray = function isArray(v) {
  return v instanceof Array;
};

/** Value types that can be baked with a numeric temporal ease. */
var isBakeable = function isBakeable(prop) {
  var t = prop.propertyValueType;
  return t === PropertyValueType.OneD || t === PropertyValueType.TwoD || t === PropertyValueType.ThreeD || t === PropertyValueType.TwoD_SPATIAL || t === PropertyValueType.ThreeD_SPATIAL || t === PropertyValueType.COLOR;
};

/** Result for properties that cannot be baked (Path/Mask, text, etc.), for every Bake kind. */
var notBakeable = function notBakeable(sel) {
  var reason = sel.prop.propertyValueType === PropertyValueType.SHAPE ? "Path/Mask cannot be baked yet - use Expression mode" : "this property type does not support easing";
  return {
    segments: 0,
    warnings: [sel.label + ": skipped (" + reason + ")"],
    info: []
  };
};

/**
 * Compute Δ per ease dimension.
 * - 1D                          → [v2 − v1]
 * - Non-spatial multi-dimension → one Δ per dimension (Scale [x, y, z], etc.)
 * - Spatial (Position, Anchor Point) → AE uses ONE ease for the speed
 *   along the path, so Δ = motion path length (including tangent curvature).
 */
var computeDeltas = function computeDeltas(prop, k1, k2, easeDims) {
  var v1 = prop.keyValue(k1);
  var v2 = prop.keyValue(k2);
  if (!isArray(v1) || !isArray(v2)) {
    return [v2 - v1];
  }
  if (easeDims === 1) {
    if (prop.isSpatial) {
      var outTan = prop.keyOutSpatialTangent(k1);
      var inTan = prop.keyInSpatialTangent(k2);
      return [spatialArcLength(v1, outTan, inTan, v2)];
    }
    var sq = 0;
    for (var d = 0; d < Math.min(v1.length, v2.length); d++) {
      sq += (v2[d] - v1[d]) * (v2[d] - v1[d]);
    }
    return [Math.sqrt(sq)];
  }
  var deltas = [];
  for (var _d = 0; _d < easeDims; _d++) {
    deltas.push((v2[_d] || 0) - (v1[_d] || 0));
  }
  return deltas;
};
var buildEases = function buildEases(b, deltas, duration, clampNegative) {
  var outs = [];
  var ins = [];
  var clamped = false;
  for (var d = 0; d < deltas.length; d++) {
    var e = bezierToSegmentEase(b, deltas[d], duration);
    var outSpeed = e.out.speed;
    var inSpeed = e["in"].speed;
    if (clampNegative) {
      if (outSpeed < 0) {
        outSpeed = 0;
        clamped = true;
      }
      if (inSpeed < 0) {
        inSpeed = 0;
        clamped = true;
      }
    }
    outs.push(new KeyframeEase(outSpeed, e.out.influence));
    ins.push(new KeyframeEase(inSpeed, e["in"].influence));
  }
  return {
    outs: outs,
    ins: ins,
    clamped: clamped
  };
};
/**
 * setTemporalEaseAtKey wrapper: the types-for-adobe signature uses a tuple
 * [1|2|3 elements], while the number of dimensions is only known at runtime.
 */
var setEase = function setEase(prop, k, inEase, outEase) {
  prop.setTemporalEaseAtKey.call(prop, k, inEase, outEase);
};
var inEaseOf = function inEaseOf(prop, k) {
  return prop.keyInTemporalEase(k);
};
var outEaseOf = function outEaseOf(prop, k) {
  return prop.keyOutTemporalEase(k);
};

/** Turn off auto-bezier & continuous so a keyframe's in/out eases may differ. */
var unlockKey = function unlockKey(prop, k) {
  try {
    prop.setTemporalAutoBezierAtKey(k, false);
    prop.setTemporalContinuousAtKey(k, false);
  } catch (e) {}
};
var applySegment = function applySegment(prop, k1, k2, b) {
  var duration = prop.keyTime(k2) - prop.keyTime(k1);
  var easeDims = prop.keyOutTemporalEase(k1).length;
  var deltas = computeDeltas(prop, k1, k2, easeDims);
  var spatialLike = easeDims === 1 && isArray(prop.keyValue(k1));
  unlockKey(prop, k1);
  unlockKey(prop, k2);
  prop.setInterpolationTypeAtKey(k1, prop.keyInInterpolationType(k1), KeyframeInterpolationType.BEZIER);
  prop.setInterpolationTypeAtKey(k2, KeyframeInterpolationType.BEZIER, prop.keyOutInterpolationType(k2));

  // Spatial property: speed = magnitude along the path → must not be negative.
  var eases = buildEases(b, deltas, duration, spatialLike);
  var note = eases.clamped ? "overshoot/anticipation clipped (spatial properties cannot have negative speed - use Expression mode)" : null;
  try {
    setEase(prop, k1, inEaseOf(prop, k1), eases.outs);
    setEase(prop, k2, eases.ins, outEaseOf(prop, k2));
  } catch (err) {
    // Fallback: some property types reject negative speed → clamp and retry.
    eases = buildEases(b, deltas, duration, true);
    setEase(prop, k1, inEaseOf(prop, k1), eases.outs);
    setEase(prop, k2, eases.ins, outEaseOf(prop, k2));
    note = "AE rejected negative speed, overshoot clipped";
  }
  return note;
};
var bakeBezier = function bakeBezier(sel, b) {
  var warnings = [];
  var prop = sel.prop;
  if (!isBakeable(prop)) return notBakeable(sel);
  var done = 0;
  for (var _i = 0; _i < sel.segments.length; _i++) {
    var k1 = sel.segments[_i];
    try {
      var note = applySegment(prop, k1, k1 + 1, b);
      if (note) warnings.push(sel.label + " (key " + k1 + "->" + (k1 + 1) + "): " + note);
      done++;
    } catch (err) {
      warnings.push(sel.label + " (key " + k1 + "->" + (k1 + 1) + "): failed - " + String(err));
    }
  }
  return {
    segments: done,
    warnings: warnings,
    info: []
  };
};

/**
 * Spatial path math (Position / Anchor Point) for knot & hold Bake.
 *
 * Used by the ExtendScript host → MUST be ES3-safe: only for-loops, Math.sqrt/abs/floor,
 * no Array.map/indexOf, Math.hypot, Number.isFinite, spread, destructuring, class.
 *
 * ── AE model ───────────────────────────────────────────────────────────────────
 * The motion path between keyframes A and B is a spatial cubic Bézier:
 *     P0 = A,  P1 = A + outTangent(A),  P2 = B + inTangent(B),  P3 = B
 * The temporal ease of a spatial property drives the ARC LENGTH travelled (not u),
 * so the curve's value progress y (0–1) = arc-length fraction s/L.
 *
 * Concrete example: A = (0, 0), B = (100, 0), outTan = (50, 0), inTan = (−50, 0)
 *   → a straight path along x, but u is not uniform: x(u) = 150u − 150u² + 100u³.
 *   y = 0.25 → point (25, 0) (a quarter of the arc length), whereas C(0.25) = (29.69, 0).
 *
 * Outside [0, 1] (overshoot) values are extrapolated along the CHORD B − A, exactly like the
 * P1 expression template (`add(kcA.value, mul(sub(kcB.value, kcA.value), kcE))`).
 */

/** Tangents whose |components| are all ≤ this (relative to the path scale) count as zero. */
var ZERO_TANGENT_REL = 1e-9;

/** Default number of intervals in the arc-length table (spec: ≥ 256). */
var ARC_TABLE_SAMPLES = 256;

// 5-point Gauss–Legendre on [−1, 1]: exact for polynomials of degree ≤ 9.
var GL_X = [-0.906179845938664, -0.5384693101056831, 0, 0.5384693101056831, 0.906179845938664];
var GL_W = [0.23692688505618908, 0.47862867049936647, 0.5688888888888889, 0.47862867049936647, 0.23692688505618908];
var num$1 = function num(v) {
  return typeof v === "number" && isFinite(v) ? v : 0;
};
var vecLength = function vecLength(v) {
  var sq = 0;
  for (var d = 0; d < v.length; d++) sq += v[d] * v[d];
  return Math.sqrt(sq);
};
var vecDistance = function vecDistance(a, b) {
  var sq = 0;
  var dims = Math.min(a.length, b.length);
  for (var d = 0; d < dims; d++) sq += (b[d] - a[d]) * (b[d] - a[d]);
  return Math.sqrt(sq);
};

/** Zero vector of length `dims`. */
var zeroVector = function zeroVector(dims) {
  var out = [];
  for (var d = 0; d < dims; d++) out.push(0);
  return out;
};
var isZeroVector = function isZeroVector(v, eps) {
  for (var d = 0; d < v.length; d++) {
    if (Math.abs(num$1(v[d])) > eps) return false;
  }
  return true;
};

/** |C'(u)| — rate of arc length with respect to the parameter u. */
var speedAt = function speedAt(path, u) {
  var m = 1 - u;
  var a = 3 * m * m;
  var b = 6 * m * u;
  var c = 3 * u * u;
  var sq = 0;
  for (var d = 0; d < path.dims; d++) {
    var v = a * (path.p1[d] - path.p0[d]) + b * (path.p2[d] - path.p1[d]) + c * (path.p3[d] - path.p2[d]);
    sq += v * v;
  }
  return Math.sqrt(sq);
};

/** Arc length between u = a and u = b (5-point Gauss–Legendre, used on small intervals). */
var lengthBetween = function lengthBetween(path, a, b) {
  var half = (b - a) / 2;
  var mid = (a + b) / 2;
  var sum = 0;
  for (var i = 0; i < GL_X.length; i++) sum += GL_W[i] * speedAt(path, mid + half * GL_X[i]);
  return sum * half;
};

/** Point C(u) on the spatial cubic Bézier (u clamped to [0, 1]). */
var pathPoint = function pathPoint(path, u) {
  var t = u < 0 ? 0 : u > 1 ? 1 : u;
  var m = 1 - t;
  var a = m * m * m;
  var b = 3 * m * m * t;
  var c = 3 * m * t * t;
  var e = t * t * t;
  var out = [];
  for (var d = 0; d < path.dims; d++) {
    out.push(a * path.p0[d] + b * path.p1[d] + c * path.p2[d] + e * path.p3[d]);
  }
  return out;
};

/**
 * Build the spatial path of one AE segment + its arc-length table.
 * @param a      value of keyframe A
 * @param outTan keyOutSpatialTangent(A) (relative to A)
 * @param inTan  keyInSpatialTangent(B) (relative to B)
 * @param b      value of keyframe B
 * @param samples number of table intervals (default & minimum 256)
 */
var makeSpatialPath = function makeSpatialPath(a, outTan, inTan, b, samples) {
  var dims = Math.min(a.length, b.length);
  var p0 = [];
  var p1 = [];
  var p2 = [];
  var p3 = [];
  var outT = [];
  var inT = [];
  for (var d = 0; d < dims; d++) {
    var oa = num$1(outTan ? outTan[d] : 0);
    var ib = num$1(inTan ? inTan[d] : 0);
    outT.push(oa);
    inT.push(ib);
    p0.push(a[d]);
    p1.push(a[d] + oa);
    p2.push(b[d] + ib);
    p3.push(b[d]);
  }
  var chord = vecDistance(p0, p3);
  // Scaled tolerance: a 1e-9 px tangent on a 1000 px path still counts as zero (float residue).
  var eps = ZERO_TANGENT_REL * (1 + chord + vecLength(outT) + vecLength(inT));
  var straight = isZeroVector(outT, eps) && isZeroVector(inT, eps);
  var n = ARC_TABLE_SAMPLES;
  var path = {
    p0: p0,
    p1: p1,
    p2: p2,
    p3: p3,
    dims: dims,
    straight: straight,
    length: chord,
    chord: chord,
    n: n,
    cum: []
  };
  if (straight) {
    // Straight path: arc length = chord, no table needed (progress = linear interpolation).
    path.cum = [0, chord];
    path.n = 1;
    return path;
  }
  var cum = [0];
  var total = 0;
  for (var i = 1; i <= n; i++) {
    total += lengthBetween(path, (i - 1) / n, i / n);
    cum.push(total);
  }
  path.cum = cum;
  path.length = total;
  return path;
};

/**
 * Parameter u whose arc length s(u) = f·L (f clamped to [0, 1]).
 * Find the table interval (binary search), then Newton with a bisection safeguard until
 * |s(u) − f·L| ≤ 1e-12·L. Precision is tested in tests/spatial.test.ts.
 */
var paramAtFraction = function paramAtFraction(path, f) {
  if (!(f > 0)) return 0;
  if (f >= 1) return 1;
  var target = f * path.length;
  if (path.straight) {
    // Solve 3u² − 2u³ = f by bisection (monotonically increasing on [0, 1]).
    var lo0 = 0;
    var hi0 = 1;
    for (var it = 0; it < 64; it++) {
      var mid = (lo0 + hi0) / 2;
      if (3 * mid * mid - 2 * mid * mid * mid < f) lo0 = mid;else hi0 = mid;
    }
    return (lo0 + hi0) / 2;
  }
  var n = path.n;
  var cum = path.cum;
  var a = 0;
  var b = n;
  while (b - a > 1) {
    var m = Math.floor((a + b) / 2);
    if (cum[m] <= target) a = m;else b = m;
  }
  var i = a;
  var lo = i / n;
  var hi = (i + 1) / n;
  var segLen = cum[i + 1] - cum[i];
  var u = segLen > 0 ? lo + (target - cum[i]) / segLen * (hi - lo) : lo;
  var tol = 1e-12 * (path.length > 1 ? path.length : 1);
  for (var _it = 0; _it < 60; _it++) {
    var err = cum[i] + lengthBetween(path, i / n, u) - target;
    if (Math.abs(err) <= tol) break;
    if (err > 0) hi = u;else lo = u;
    var sp = speedAt(path, u);
    var next = sp > 0 ? u - err / sp : (lo + hi) / 2;
    if (!(next > lo && next < hi)) next = (lo + hi) / 2;
    if (hi - lo <= 1e-16) break;
    u = next;
  }
  return u;
};

/**
 * Point on the path for progress y (arc-length fraction).
 *   y ∈ [0, 1] → C(u(y))
 *   y > 1      → B + (y − 1)(B − A)   (chord extrapolation, same as the expression)
 *   y < 0      → A + y(B − A)
 */
var pathPointAt = function pathPointAt(path, y) {
  var out = [];
  if (y > 1 || y < 0 || path.straight) {
    var base = y > 1 ? path.p3 : path.p0;
    var k = y > 1 ? y - 1 : y;
    for (var d = 0; d < path.dims; d++) out.push(base[d] + k * (path.p3[d] - path.p0[d]));
    return out;
  }
  return pathPoint(path, paramAtFraction(path, y));
};

/** Blossom (polar form) of the cubic Bézier: f(a, b, c), symmetric; f(u, u, u) = C(u). */
var blossom = function blossom(path, a, b, c) {
  var out = [];
  for (var d = 0; d < path.dims; d++) {
    var q0 = path.p0[d] + a * (path.p1[d] - path.p0[d]);
    var q1 = path.p1[d] + a * (path.p2[d] - path.p1[d]);
    var q2 = path.p2[d] + a * (path.p3[d] - path.p2[d]);
    var r0 = q0 + b * (q1 - q0);
    var r1 = q1 + b * (q2 - q1);
    out.push(r0 + c * (r1 - r0));
  }
  return out;
};

/**
 * De Casteljau sub-curve from u0 to u1 (u0 > u1 allowed → reversed direction).
 * Returns [Q0, Q1, Q2, Q3] with Q0 = C(u0), Q3 = C(u1).
 * For keyframes: outTangent(start) = Q1 − Q0, inTangent(end) = Q2 − Q3.
 */
var subCurve = function subCurve(path, u0, u1) {
  return [blossom(path, u0, u0, u0), blossom(path, u0, u0, u1), blossom(path, u0, u1, u1), blossom(path, u1, u1, u1)];
};

/** Component-wise a − b (length = min). */
var vecSub = function vecSub(a, b) {
  var out = [];
  var dims = Math.min(a.length, b.length);
  for (var d = 0; d < dims; d++) out.push(a[d] - b[d]);
  return out;
};

/**
 * Shared parts of multi-keyframe Bake (knots = Elastic/Bounce, hold = Steps).
 *
 * Key rules:
 *  - All segment data (times, values, eases, interpolation types, spatial tangents) is read BEFORE
 *    keyframes are inserted → `readSegment`. addKey can shift later indices and (in AE) the
 *    neighbours' auto-bezier, so old values must not be re-read after inserting.
 *  - Interior keyframes are inserted in ascending time: the j-th new key must get index k1 + j.
 *
 * ES3 note: this file compiles to ExtendScript → for-loops only, no Array.map/indexOf etc.
 */

/** Data of one segment (k1 → k1+1), read before anything changes. */

var copyValue = function copyValue(v) {
  if (!isArray(v)) return v;
  var out = [];
  for (var d = 0; d < v.length; d++) out.push(v[d]);
  return out;
};
var tangentOf = function tangentOf(raw, dims) {
  var out = [];
  var arr = isArray(raw) ? raw : [];
  for (var d = 0; d < dims; d++) {
    var _v = arr[d];
    out.push(typeof _v === "number" && isFinite(_v) ? _v : 0);
  }
  return out;
};
var segLabel = function segLabel(sel, k1) {
  return sel.label + " (key " + k1 + "->" + (k1 + 1) + ")";
};
var clampInfluence = function clampInfluence(percent) {
  return percent < MIN_INFLUENCE ? MIN_INFLUENCE : percent > MAX_INFLUENCE ? MAX_INFLUENCE : percent;
};

/** Read everything needed to bake segment k1 → k1+1 (before inserting anything). */
var readSegment = function readSegment(prop, k1) {
  var k2 = k1 + 1;
  var tA = prop.keyTime(k1);
  var tB = prop.keyTime(k2);
  var duration = tB - tA;
  if (!(duration > 0)) throw new Error("invalid segment duration (" + duration + " seconds)");
  var vA = copyValue(prop.keyValue(k1));
  var vB = copyValue(prop.keyValue(k2));
  var easeDims = prop.keyOutTemporalEase(k1).length;
  var arr = isArray(vA) && isArray(vB);
  var spatial = arr && easeDims === 1 && prop.isSpatial;
  var snap = {
    k1: k1,
    tA: tA,
    tB: tB,
    duration: duration,
    vA: vA,
    vB: vB,
    easeDims: easeDims,
    spatial: spatial,
    magnitudeEase: arr && easeDims === 1,
    deltas: [],
    still: false,
    oldInType: prop.keyInInterpolationType(k1),
    oldOutType: prop.keyOutInterpolationType(k2),
    oldInEase: inEaseOf(prop, k1),
    oldOutEase: outEaseOf(prop, k2),
    inTanA: [],
    outTanA: [],
    inTanB: [],
    outTanB: [],
    path: null
  };
  if (!arr) {
    var d = vB - vA;
    snap.deltas = [d];
    snap.still = d === 0;
    return snap;
  }
  var a = vA;
  var b = vB;
  var dims = a.length < b.length ? a.length : b.length;
  var same = true;
  var sq = 0;
  for (var _d = 0; _d < dims; _d++) {
    if (a[_d] !== b[_d]) same = false;
    sq += (b[_d] - a[_d]) * (b[_d] - a[_d]);
  }
  if (spatial) {
    snap.inTanA = tangentOf(prop.keyInSpatialTangent(k1), dims);
    snap.outTanA = tangentOf(prop.keyOutSpatialTangent(k1), dims);
    snap.inTanB = tangentOf(prop.keyInSpatialTangent(k2), dims);
    snap.outTanB = tangentOf(prop.keyOutSpatialTangent(k2), dims);
    var path = makeSpatialPath(a, snap.outTanA, snap.inTanB, b);
    snap.path = path;
    snap.deltas = [path.length];
    // A = B but the tangents form a loop → there is still motion (arc length > 0).
    snap.still = !(path.length > 0);
    return snap;
  }
  if (easeDims === 1) {
    snap.deltas = [Math.sqrt(sq)];
  } else {
    for (var _d2 = 0; _d2 < easeDims; _d2++) snap.deltas.push((b[_d2] || 0) - (a[_d2] || 0));
  }
  snap.still = same;
  return snap;
};

/**
 * Keyframe value for progress y (0 = value A, 1 = value B, may lie outside [0, 1]).
 * Non-spatial: vA + y·(vB − vA) per component. Spatial: the point on the motion path at
 * arc-length fraction y (chord extrapolation outside [0, 1]).
 */
var valueAtProgress = function valueAtProgress(snap, y) {
  // Exact ends (avoid a 1-ulp difference from vA + 1·(vB − vA)).
  if (y === 0) return copyValue(snap.vA);
  if (y === 1) return copyValue(snap.vB);
  if (!isArray(snap.vA)) {
    var _a = snap.vA;
    return _a + y * (snap.vB - _a);
  }
  if (snap.path) return pathPointAt(snap.path, y);
  var a = snap.vA;
  var b = snap.vB;
  var out = [];
  var dims = a.length < b.length ? a.length : b.length;
  for (var d = 0; d < dims; d++) out.push(a[d] + y * (b[d] - a[d]));
  return out;
};

/**
 * Insert interior keyframes (times MUST ascend and lie inside (tA, tB)).
 * Key j (0-based) must get index k1 + 1 + j; if AE returns another index
 * (e.g. a keyframe already exists at that time), stop BEFORE overwriting any value.
 */
var insertKeys = function insertKeys(prop, k1, times, values) {
  for (var j = 0; j < times.length; j++) {
    var expected = k1 + 1 + j;
    var k = prop.addKey(times[j]);
    if (k !== expected) {
      var msg = "addKey(" + times[j] + ") returned index " + k + ", expected " + expected;
      throw new Error(msg + " - aborted");
    }
    prop.setValueAtKey.call(prop, k, values[j]);
  }
};

/** setSpatialTangentsAtKey wrapper (the built-in type uses a 2/3-element tuple). */

var setSpatialTangents = function setSpatialTangents(prop, k, inTan, outTan) {
  prop.setSpatialTangentsAtKey.call(prop, k, inTan, outTan);
};

/** Turn off spatial auto-bezier & continuous so AE does not recompute the tangents we set. */
var unlockSpatial = function unlockSpatial(prop, k) {
  try {
    prop.setSpatialAutoBezierAtKey(k, false);
  } catch (e) {}
  try {
    prop.setSpatialContinuousAtKey(k, false);
  } catch (e) {}
};

/** Zero tangent matching the dimension count of the segment's spatial value. */
var zeroTangent = function zeroTangent(snap) {
  return zeroVector(snap.path ? snap.path.dims : 0);
};

/** Result of one multi-keyframe Bake segment. */

var failedReport = function failedReport(sel, k1, err) {
  return {
    applied: false,
    added: 0,
    warnings: [segLabel(sel, k1) + ": failed - " + String(err)],
    info: []
  };
};

/**
 * Merge segment reports into a ModeOutcome. `reportsDesc` is in DESCENDING index order (processing
 * order); messages are shown ascending for readability. First info line: "<label>: +N keyframe(s) (<kind>)".
 */
var collectReports = function collectReports(sel, reportsDesc, kind) {
  var warnings = [];
  var info = [];
  var done = 0;
  var added = 0;
  for (var _i = reportsDesc.length - 1; _i >= 0; _i--) {
    var r = reportsDesc[_i];
    if (r.applied) done++;
    added += r.added;
    for (var w = 0; w < r.warnings.length; w++) warnings.push(r.warnings[w]);
    for (var n = 0; n < r.info.length; n++) info.push(r.info[n]);
  }
  if (done > 0) info.unshift(sel.label + ": +" + added + " keyframe(s) (" + kind + ")");
  return {
    segments: done,
    warnings: warnings,
    info: info
  };
};

/**
 * BAKE mode for the Steps engine: `hold` plan → a HOLD keyframe at every jump.
 *
 * Jump times are snapped to the NEXT frame (ceil), because AE only renders on frames:
 * the CSS steps() value at frame f = the last level whose x ≤ x_f, so the first frame that
 * shows a new level is ceil(τ / fd). The Bake result equals steps() sampled per frame
 * (except a jump at x = 0, see below).
 *
 * Concrete example — Opacity 0 → 100, keys at 0 s and 1 s, 30 fps, steps(4, end):
 *   jump x = 0.25 → τ = 0.25 s = frame 7.5 → HOLD key at frame 8 (0.2667 s) value 25;
 *   x = 0.5 → frame 15 (exact) value 50; x = 0.75 → frame 22.5 → frame 23 value 75.
 *
 * Rules:
 *  - x ≤ 0 (jump start/both): the original keyframe is not changed → the jump moves to the first
 *    frame after tA (info).
 *  - Snapped time ≥ tB → skipped (info: steps closer together than 1 frame).
 *  - Several steps landing on the same frame → the LAST one wins (highest x level).
 *  - Interpolation: k1 (old in, HOLD), interior (HOLD, HOLD), kB (HOLD, old out).
 *  - Spatial: value = point on the motion path (arc-length fraction), new keyframe tangents 0.
 */

/** Floating-point tolerance when dividing time by the frame duration (in frames). */
var FRAME_EPS = 1e-6;
/** Time tolerance (seconds) when comparing against tA / tB. */
var TIME_EPS = 1e-9;
/** Copy + sort steps by x (stable: equal x → original order). */
var sortSteps = function sortSteps(steps) {
  var idx = [];
  for (var i = 0; i < steps.length; i++) idx.push(i);
  idx.sort(function (a, b) {
    return steps[a].x !== steps[b].x ? steps[a].x - steps[b].x : a - b;
  });
  var out = [];
  for (var _i = 0; _i < idx.length; _i++) out.push({
    x: steps[idx[_i]].x,
    y: steps[idx[_i]].y
  });
  return out;
};

/**
 * HOLD keyframe schedule for one segment [tA, tB] (pure, no AE → tested directly).
 * @param fd duration of one frame (seconds)
 */
var scheduleHoldKeys = function scheduleHoldKeys(steps, tA, tB, fd) {
  var D = tB - tA;
  var sched = {
    keys: [],
    shiftedStart: false,
    skipped: 0,
    merged: 0
  };
  var sorted = sortSteps(steps);
  // First frame strictly after tA (tA itself may not sit exactly on a frame).
  var firstFrameAfterA = Math.floor(tA / fd + FRAME_EPS) + 1;
  for (var i = 0; i < sorted.length; i++) {
    var s = sorted[i];
    var tau = tA + s.x * D;
    if (s.x <= 0) {
      sched.shiftedStart = true;
      tau = tA;
    }
    var f = Math.ceil(tau / fd - FRAME_EPS);
    if (f * fd <= tA + TIME_EPS) f = firstFrameAfterA;
    var t = f * fd;
    if (t >= tB - TIME_EPS) {
      sched.skipped++;
      continue;
    }
    var n = sched.keys.length;
    if (n > 0 && Math.abs(sched.keys[n - 1].time - t) < fd / 2) {
      sched.keys[n - 1].y = s.y;
      sched.merged++;
      continue;
    }
    sched.keys.push({
      time: t,
      y: s.y
    });
  }
  return sched;
};
var bakeHoldSegment = function bakeHoldSegment(sel, k1, steps) {
  var prop = sel.prop;
  var where = segLabel(sel, k1);
  var report = {
    applied: false,
    added: 0,
    warnings: [],
    info: []
  };
  var snap = readSegment(prop, k1);
  if (snap.still) {
    report.info.push(where + ": start value = end value, skipped");
    return report;
  }
  var fd = sel.frameDuration > 0 ? sel.frameDuration : 1 / 30;
  var sched = scheduleHoldKeys(steps, snap.tA, snap.tB, fd);
  var times = [];
  var values = [];
  for (var i = 0; i < sched.keys.length; i++) {
    times.push(sched.keys[i].time);
    values.push(valueAtProgress(snap, sched.keys[i].y));
  }
  insertKeys(prop, k1, times, values);
  report.added = times.length;
  var last = times.length + 1;
  var HOLD = KeyframeInterpolationType.HOLD;
  for (var j = 0; j <= last; j++) {
    var key = k1 + j;
    unlockKey(prop, key);
    prop.setInterpolationTypeAtKey(key, j === 0 ? snap.oldInType : HOLD, j === last ? snap.oldOutType : HOLD);
  }
  if (snap.spatial) {
    // New keyframes get a straight motion path (tangent 0); values stay on the old path.
    var zero = zeroTangent(snap);
    for (var _j = 1; _j < last; _j++) {
      unlockSpatial(prop, k1 + _j);
      setSpatialTangents(prop, k1 + _j, zero, zero);
    }
  }
  if (sched.shiftedStart) {
    report.info.push(where + ": start jump moved 1 frame later (the original keyframe is unchanged)");
  }
  if (sched.merged > 0) {
    var n = sched.merged;
    report.info.push(where + ": " + n + " step(s) merged (same frame, the last one wins)");
  }
  if (sched.skipped > 0) {
    var _n = sched.skipped;
    report.info.push(where + ": " + _n + " step(s) skipped (closer than 1 frame before the end)");
  }
  report.applied = true;
  return report;
};

/**
 * Bake a hold plan onto one property. Segments are processed from the HIGHEST index (insertions
 * shift later indices); one failing segment does not stop the others.
 */
var bakeHold = function bakeHold(sel, steps) {
  if (!isBakeable(sel.prop)) return notBakeable(sel);
  var reports = [];
  for (var i = sel.segments.length - 1; i >= 0; i--) {
    var k1 = sel.segments[i];
    try {
      reports.push(bakeHoldSegment(sel, k1, steps));
    } catch (err) {
      reports.push(failedReport(sel, k1, err));
    }
  }
  return collectReports(sel, reports, "hold");
};

/**
 * BAKE mode for non-Bézier engines (Elastic, Bounce): `knots` plan from the panel →
 * an interior keyframe at every knot + a temporal ease per piece.
 *
 * Between knots j and j+1 AE's Value Graph curve is a cubic Bézier in (time, value) with handles
 *   out knot j : (t_j + outInfluence·Δt, v_j + speed·outInfluence·Δt)
 *   in  knot j+1: (t_j+1 − inInfluence·Δt, v_j+1 − speed·inInfluence·Δt)
 * Since value = vA + y·Δ and time = tA + x·D, the normalized slope dy/dx becomes
 *   speed = slope · Δ / D        influence = fraction · 100
 *
 * Concrete example — Opacity 0 → 100 over 2 seconds, Bounce knot at the first impact
 * (x = 1/2.75, y = 1, inSlope = 5.5, outSlope = −2.75, influence 1/3):
 *   new key at t = 0.7273 s, value 100; in: 5.5·100/2 = 275 %/s @ 33.3%;
 *   out: −2.75·100/2 = −137.5 %/s @ 33.3%.
 *
 * Spatial properties (Position): one ease = rate along the motion path, so
 *   speed = |slope| · scale / D, scale = L (arc length A→B) for pieces inside [0, 1]
 *   or |B − A| (chord) for overshoot pieces. Each piece's motion path = a de Casteljau
 *   sub-curve of the original path, so positions stay EXACTLY on the old path.
 */

/**
 * Keyframes closer than this (seconds) are not inserted: 10 µs is far below
 * 1 frame (41.7 ms @ 24 fps), and AE may treat the two times as the same keyframe.
 */
var MIN_KEY_GAP = 1e-5;

/** Lower bound of knot influence (fraction) - same as the panel fitter. */
var MIN_KNOT_INFLUENCE = 0.001;

/** y tolerance for deciding whether a piece lies inside / outside [0, 1]. */
var Y_EPS = 1e-9;
var clampFraction = function clampFraction(v) {
  return v < MIN_KNOT_INFLUENCE ? MIN_KNOT_INFLUENCE : v > 1 ? 1 : v;
};
var copyKnot = function copyKnot(k) {
  return {
    x: k.x,
    y: k.y,
    inSlope: k.inSlope,
    outSlope: k.outSlope,
    inInfluence: k.inInfluence,
    outInfluence: k.outInfluence
  };
};

/**
 * Copy the knots, force the ends to x = 0 / 1, and drop interior knots that are too close
 * (< MIN_KEY_GAP seconds from the previous knot or the end keyframe). When something is dropped,
 * the neighbours' influences are rescaled so the handle length in SECONDS stays the same (the
 * curve barely changes because the dropped pieces are extremely short).
 */
var prepareKnots = function prepareKnots(knots, duration) {
  var n = knots.length;
  var list = [copyKnot(knots[0])];
  var origIndex = [0];
  list[0].x = 0;
  var dropped = 0;
  for (var j = 1; j < n; j++) {
    var isLast = j === n - 1;
    var k = copyKnot(knots[j]);
    if (isLast) k.x = 1;
    var prev = list[list.length - 1];
    if (!isLast) {
      var tooCloseToPrev = (k.x - prev.x) * duration < MIN_KEY_GAP;
      var tooCloseToEnd = (1 - k.x) * duration < MIN_KEY_GAP;
      if (tooCloseToPrev || tooCloseToEnd) {
        dropped++;
        continue;
      }
    }
    var p = origIndex[origIndex.length - 1];
    if (j - p > 1) {
      // The merged piece [x_p, x_j] replaces [x_p, x_p+1] … [x_j−1, x_j].
      var span = k.x - prev.x;
      var firstPiece = knots[p + 1].x - knots[p].x;
      var lastPiece = knots[j].x - knots[j - 1].x;
      if (span > 0) {
        prev.outInfluence = clampFraction(prev.outInfluence * firstPiece / span);
        k.inInfluence = clampFraction(k.inInfluence * lastPiece / span);
      }
    }
    list.push(k);
    origIndex.push(j);
  }
  return {
    list: list,
    dropped: dropped
  };
};
/**
 * Motion path + speed scale of each knot piece j → j+1 (spatial properties).
 *  - Straight path (original tangents ≈ 0): all tangents 0, scale = |B − A|.
 *  - Piece inside [0, 1]: de Casteljau sub-curve [u_j, u_j+1] of the original path (reversed
 *    when moving backwards), scale = L.
 *  - Overshoot piece (entirely ≥ 1 or ≤ 0): chord line, tangent 0, scale = |B − A|.
 *  - Piece that CROSSES 0/1 (plan without crossings): straight line between the keyframes,
 *    scale = distance / |Δy| → `approx` = true (warning).
 */
var spatialPieces = function spatialPieces(snap, knots, positions) {
  var path = snap.path;
  var zero = zeroTangent(snap);
  var pieces = [];
  var approx = false;
  // Cache the parameter u per knot (shared by two pieces).
  var us = [];
  var uOf = function uOf(j) {
    if (us[j] === undefined) {
      var y = knots[j].y;
      us[j] = paramAtFraction(path, y < 0 ? 0 : y > 1 ? 1 : y);
    }
    return us[j];
  };
  for (var j = 0; j < knots.length - 1; j++) {
    var ya = knots[j].y;
    var yb = knots[j + 1].y;
    var lo = ya < yb ? ya : yb;
    var hi = ya < yb ? yb : ya;
    if (path.straight) {
      pieces.push({
        scale: path.chord,
        outTan: zero,
        inTan: zero
      });
    } else if (lo >= -Y_EPS && hi <= 1 + Y_EPS) {
      var q = subCurve(path, uOf(j), uOf(j + 1));
      pieces.push({
        scale: path.length,
        outTan: vecSub(q[1], q[0]),
        inTan: vecSub(q[2], q[3])
      });
    } else if (lo >= 1 - Y_EPS || hi <= Y_EPS) {
      pieces.push({
        scale: path.chord,
        outTan: zero,
        inTan: zero
      });
    } else {
      approx = true;
      var dy = hi - lo;
      var dist = vecDistance(positions[j], positions[j + 1]);
      pieces.push({
        scale: dy > 0 ? dist / dy : path.chord,
        outTan: zero,
        inTan: zero
      });
    }
  }
  return {
    pieces: pieces,
    approx: approx
  };
};
var signOf = function signOf(v) {
  return v > 0 ? 1 : v < 0 ? -1 : 0;
};

/** Ease of one knot side from the normalized slope (dy/dx) and influence (fraction). */
var knotEase = function knotEase(snap, slope, influence, scale, pieceDir) {
  var inf = clampInfluence(influence * 100);
  var out = [];
  if (snap.magnitudeEase) {
    // Distance only moves forward within a piece → speed = |slope|·scale/D (≥ 0). A slope that
    // points against the piece's own direction cannot be expressed → 0 (flipping it would
    // push the handle the wrong way).
    var along = pieceDir === 0 || slope * pieceDir >= 0;
    var s = along ? Math.abs(slope) * scale / snap.duration : 0;
    out.push(new KeyframeEase(s, inf));
    return out;
  }
  for (var d = 0; d < snap.easeDims; d++) {
    var _s = slope * snap.deltas[d] / snap.duration;
    out.push(new KeyframeEase(_s === 0 ? 0 : _s, inf)); // avoid −0
  }
  return out;
};
var clampNegativeSpeeds = function clampNegativeSpeeds(list) {
  var out = [];
  var changed = false;
  for (var d = 0; d < list.length; d++) {
    var e = list[d];
    if (e.speed < 0) changed = true;
    out.push(new KeyframeEase(e.speed < 0 ? 0 : e.speed, e.influence));
  }
  return {
    list: out,
    changed: changed
  };
};

/**
 * setTemporalEaseAtKey with a fallback: if AE rejects it (negative speed), negative speeds on the
 * sides WE computed are clamped to 0 and it is retried. Returns true if anything was clamped.
 */
var setEaseWithFallback = function setEaseWithFallback(prop, k, inEase, outEase, ownIn, ownOut) {
  try {
    setEase(prop, k, inEase, outEase);
    return false;
  } catch (err) {
    var ci = ownIn ? clampNegativeSpeeds(inEase) : {
      list: inEase,
      changed: false
    };
    var co = ownOut ? clampNegativeSpeeds(outEase) : {
      list: outEase,
      changed: false
    };
    if (!ci.changed && !co.changed) throw err;
    setEase(prop, k, ci.list, co.list);
    return true;
  }
};
var bakeKnotSegment = function bakeKnotSegment(sel, k1, plan) {
  var prop = sel.prop;
  var where = segLabel(sel, k1);
  var report = {
    applied: false,
    added: 0,
    warnings: [],
    info: []
  };
  var snap = readSegment(prop, k1);
  if (snap.still) {
    report.info.push(where + ": start value = end value, skipped");
    return report;
  }
  var D = snap.duration;
  // Single-ease properties (spatial AND Color) need spatialKnots: no piece reverses direction.
  var prep = prepareKnots(snap.magnitudeEase ? plan.spatialKnots : plan.knots, D);
  var knots = prep.list;
  var last = knots.length - 1;

  // 1. Keyframe values & times (pure computation, AE not touched yet).
  var positions = [snap.vA];
  var times = [];
  var values = [];
  for (var j = 1; j < last; j++) {
    var v = valueAtProgress(snap, knots[j].y);
    times.push(snap.tA + knots[j].x * D);
    values.push(v);
    positions.push(v);
  }
  positions.push(snap.vB);
  var pieces = null;
  if (snap.spatial) {
    var sp = spatialPieces(snap, knots, positions);
    pieces = sp.pieces;
    if (sp.approx) {
      report.warnings.push(where + ": a curve piece crosses the path end - simplified to a straight line");
    }
  }

  // 2. Ease of every knot. Outer sides (in k1, out kB) = old eases owned by neighbouring segments.
  var ins = [];
  var outs = [];
  for (var _j = 0; _j <= last; _j++) {
    var k = knots[_j];
    ins.push(_j === 0 ? snap.oldInEase : knotEase(snap, k.inSlope, k.inInfluence, pieces ? pieces[_j - 1].scale : snap.deltas[0], signOf(k.y - knots[_j - 1].y)));
    outs.push(_j === last ? snap.oldOutEase : knotEase(snap, k.outSlope, k.outInfluence, pieces ? pieces[_j].scale : snap.deltas[0], signOf(knots[_j + 1].y - k.y)));
  }

  // 3. Insert interior keyframes → the segment becomes k1 .. k1 + last.
  insertKeys(prop, k1, times, values);
  report.added = times.length;

  // 4. Interpolation: k1 (old in, BEZIER), interior (BEZIER, BEZIER), kB (BEZIER, old out).
  var BEZ = KeyframeInterpolationType.BEZIER;
  for (var _j2 = 0; _j2 <= last; _j2++) {
    var key = k1 + _j2;
    unlockKey(prop, key);
    prop.setInterpolationTypeAtKey(key, _j2 === 0 ? snap.oldInType : BEZ, _j2 === last ? snap.oldOutType : BEZ);
  }

  // 5. Spatial tangents: sub-curve / zero; A's in and B's out are kept.
  if (pieces) {
    for (var _j3 = 0; _j3 <= last; _j3++) {
      var _key = k1 + _j3;
      unlockSpatial(prop, _key);
      setSpatialTangents(prop, _key, _j3 === 0 ? snap.inTanA : pieces[_j3 - 1].inTan, _j3 === last ? snap.outTanB : pieces[_j3].outTan);
    }
  }

  // 6. Temporal ease.
  var clamped = false;
  for (var _j4 = 0; _j4 <= last; _j4++) {
    if (setEaseWithFallback(prop, k1 + _j4, ins[_j4], outs[_j4], _j4 > 0, _j4 < last)) clamped = true;
  }
  if (clamped) report.warnings.push(where + ": AE rejected negative speed, overshoot clipped");
  if (prep.dropped > 0) {
    report.info.push(where + ": " + prep.dropped + " knot(s) too close together (< 0.01 ms) merged");
  }
  report.applied = true;
  return report;
};

/**
 * Bake a knots plan onto one property. Segments are processed from the HIGHEST index so
 * insertions do not shift the indices of segments not yet processed. One failing segment does
 * not stop the others.
 */
var bakeKnots = function bakeKnots(sel, plan) {
  if (!isBakeable(sel.prop)) return notBakeable(sel);
  var reports = [];
  for (var i = sel.segments.length - 1; i >= 0; i--) {
    var k1 = sel.segments[i];
    try {
      reports.push(bakeKnotSegment(sel, k1, plan));
    } catch (err) {
      reports.push(failedReport(sel, k1, err));
    }
  }
  return collectReports(sel, reports, "knot");
};

/**
 * Build / remove KyoushviText Text Animators on a text layer.
 *
 * AE invalidates property objects after addProperty / remove on the same layer ("Object is invalid"),
 * so every step re-fetches what it needs from the layer by matchName / index instead of holding
 * references across additions.
 *
 * ES3 note: this file compiles to ExtendScript (ES3) → no Array.prototype.map/filter/forEach/indexOf,
 * Object.keys, spread, for...of; string literals ASCII only.
 */

var MN_TEXT = "ADBE Text Properties";
var MN_DOCUMENT = "ADBE Text Document";
var MN_ANIMATORS = "ADBE Text Animators";
var MN_ANIMATOR = "ADBE Text Animator";
var MN_ANIMATOR_PROPS = "ADBE Text Animator Properties";
var MN_SELECTORS = "ADBE Text Selectors";
var MN_SELECTOR = "ADBE Text Selector";
var MN_START = "ADBE Text Percent Start";
var MN_END = "ADBE Text Percent End";
var MN_OFFSET = "ADBE Text Percent Offset";
var MN_ADVANCED = "ADBE Text Range Advanced";
var MN_UNITS = "ADBE Text Range Units";
var MN_BASED_ON = "ADBE Text Range Type2";
var MN_SHAPE = "ADBE Text Range Shape";
var MN_EASE_HIGH = "ADBE Text Levels Max Ease";
var MN_EASE_LOW = "ADBE Text Levels Min Ease";
var MN_RANDOMIZE = "ADBE Text Randomize Order";
var MN_SEED = "ADBE Text Random Seed";

/**
 * Wiggly Selector (Scatter) and its properties: [matchName, English name]. The name is a fallback in
 * case a matchName differs between versions (spike/kt-spike.jsx prints the real ones).
 */
var MN_WIGGLY = "ADBE Text Wiggly Selector";
var W_MODE = ["ADBE Text Selector Mode", "Mode"];
var W_MAX = ["ADBE Text Wiggly Max Amount", "Max Amount"];
var W_MIN = ["ADBE Text Wiggly Min Amount", "Min Amount"];
var W_BASED_ON = ["ADBE Text Range Type2", "Based On"];
var W_FREQ = ["ADBE Text Temporal Freq", "Wiggles/Second"];
var W_CORRELATION = ["ADBE Text Character Correlation", "Correlation"];
var W_LOCK = ["ADBE Text Wiggly Lock Dim", "Lock Dimensions"];
var W_SEED = ["ADBE Text Wiggly Random Seed", "Random Seed"];
/** Selector Mode popup: Add 1, Subtract 2, Intersect 3, Min 4, Max 5, Difference 6. */
var MODE_INTERSECT = 3;

/**
 * The After Effects properties an animator gets, in order: each with the TextProps keys it carries.
 * Position + Depth share Position 3D, Blur + Streak share Blur.
 */
var AE_PROPS = [{
  match: "ADBE Text Opacity",
  keys: ["opacity"]
}, {
  match: "ADBE Text Position 3D",
  keys: ["position", "depth"]
}, {
  match: "ADBE Text Scale 3D",
  keys: ["scale"]
}, {
  match: "ADBE Text Rotation",
  keys: ["rotation"]
}, {
  match: "ADBE Text Rotation X",
  keys: ["rotationX"]
}, {
  match: "ADBE Text Rotation Y",
  keys: ["rotationY"]
}, {
  match: "ADBE Text Tracking Amount",
  keys: ["tracking"]
}, {
  match: "ADBE Text Blur",
  keys: ["blur", "streak"]
}, {
  match: "ADBE Text Skew",
  keys: ["skew"]
}, {
  match: "ADBE Text Fill Color",
  keys: ["fillColor"]
}];

/** Do these properties need Per-character 3D (Depth, Rotation X / Y)? */
var needsPerChar3D = function needsPerChar3D(props) {
  return props.depth !== undefined && props.depth !== 0 || props.rotationX !== undefined && props.rotationX !== 0 || props.rotationY !== undefined && props.rotationY !== 0;
};

/**
 * Switch on Per-character 3D (and 3D) for a text layer — Rotation X / Y only exist with it, and Depth
 * needs it to move units in Z. Returns a warning, or null.
 */
var enablePerChar3D = function enablePerChar3D(layer) {
  try {
    var l = layer;
    if (!l.threeDPerChar) l.threeDPerChar = true;
    if (!l.threeDLayer) l.threeDLayer = true;
    return null;
  } catch (e) {
    return layer.name + ": Per-character 3D could not be switched on (" + String(e) + ")";
  }
};

/** A child of a group by matchName, or by its English name as a fallback. */
var childOf = function childOf(group, names) {
  for (var i = 1; i <= group.numProperties; i++) {
    var p = group.property(i);
    if (p.matchName === names[0] || p.name === names[1]) return p;
  }
  return null;
};

/** AE popup values (1-based) of the Range Selector's Advanced group. */
var UNITS_PERCENT = 1;
var BASED_ON_VALUE = {
  chars: 1,
  charsNoSpace: 2,
  words: 3,
  lines: 4
};
var SHAPE_VALUE = {
  square: 1,
  rampUp: 2,
  rampDown: 3,
  triangle: 4,
  round: 5,
  smooth: 6
};
var isTextLayer = function isTextLayer(layer) {
  try {
    if (typeof TextLayer !== "undefined" && layer instanceof TextLayer) return true;
  } catch (e) {}
  return false;
};
var animatorsOf = function animatorsOf(layer) {
  return layer.property(MN_TEXT).property(MN_ANIMATORS);
};
var startsWith = function startsWith(s, prefix) {
  return s.substring(0, prefix.length) === prefix;
};

/** Is this animator ours for one of the prefixes ("KT In", "KT Out")? */
var isOurs = function isOurs(name, prefixes) {
  for (var i = 0; i < prefixes.length; i++) {
    if (name === prefixes[i] || startsWith(name, prefixes[i] + ":")) return true;
  }
  return false;
};
var countAnimators = function countAnimators(layer, prefixes) {
  var n = 0;
  var group = animatorsOf(layer);
  for (var i = 1; i <= group.numProperties; i++) {
    if (isOurs(group.property(i).name, prefixes)) n++;
  }
  return n;
};

/** Remove our animators (last first, re-fetching the group each time). Returns how many. */
var removeAnimators = function removeAnimators(layer, prefixes) {
  var removed = 0;
  for (var i = animatorsOf(layer).numProperties; i >= 1; i--) {
    var p = animatorsOf(layer).property(i);
    if (isOurs(p.name, prefixes)) {
      p.remove();
      removed++;
    }
  }
  return removed;
};

/** Set a value, trying the given shapes in order (3D vs 2D arrays, RGBA vs RGB). */
var setFirst = function setFirst(prop, values) {
  var last = null;
  for (var i = 0; i < values.length; i++) {
    try {
      prop.setValue.call(prop, values[i]);
      return;
    } catch (e) {
      last = e;
    }
  }
  throw last;
};

/** Value shapes to try for one After Effects property (3D vs 2D arrays, RGBA vs RGB). */
var aeValues = function aeValues(match, props) {
  if (match === "ADBE Text Position 3D") {
    var p = props.position || [0, 0];
    var z = props.depth || 0;
    return z !== 0 ? [[p[0], p[1], z]] : [[p[0], p[1], 0], [p[0], p[1]]];
  }
  if (match === "ADBE Text Blur") {
    var b = props.blur || 0;
    var sx = b + (props.streak || 0);
    return [[sx, b], sx];
  }
  if (match === "ADBE Text Rotation X") return [props.rotationX];
  if (match === "ADBE Text Rotation Y") return [props.rotationY];
  for (var i = 0; i < AE_PROPS.length; i++) {
    if (AE_PROPS[i].match === match) return propValues(AE_PROPS[i].keys[0], props);
  }
  return [];
};
var propValues = function propValues(key, props) {
  switch (key) {
    case "position":
      {
        var p = props.position;
        return [[p[0], p[1], 0], [p[0], p[1]]];
      }
    case "scale":
      {
        var s = props.scale;
        return [[s, s, s], [s, s]];
      }
    case "blur":
      {
        var b = props.blur;
        return [[b, b], b];
      }
    case "fillColor":
      {
        var c = props.fillColor;
        return [[c[0], c[1], c[2], 1], [c[0], c[1], c[2]]];
      }
    default:
      return [props[key]];
  }
};

/** Key two Offset values and ease the segment with the Bake plan from the panel. */
var keySweep = function keySweep(offset, label, t1, t2, from, to, plan, frameDuration) {
  offset().setValueAtTime(t1, from);
  offset().setValueAtTime(t2, to);
  var prop = offset();
  var k1 = prop.nearestKeyIndex(t1);
  var sel = {
    prop: prop,
    label: label,
    keys: [k1, k1 + 1],
    segments: [k1],
    frameDuration: frameDuration
  };
  if (plan.kind === "knots") {
    return bakeKnots(sel, {
      knots: plan.knots,
      spatialKnots: plan.spatialKnots
    });
  }
  if (plan.kind === "hold") return bakeHold(sel, plan.steps);
  if (isLinearBezier(plan.bezier)) {
    // A straight line: true LINEAR keys (constant speed, a flat Speed graph) instead of a Bezier
    // ease whose handles would be clamped to the minimum influence.
    prop.setInterpolationTypeAtKey(k1, prop.keyInInterpolationType(k1), KeyframeInterpolationType.LINEAR);
    prop.setInterpolationTypeAtKey(k1 + 1, KeyframeInterpolationType.LINEAR, prop.keyOutInterpolationType(k1 + 1));
    return {
      segments: 1,
      warnings: [],
      info: []
    };
  }
  return bakeBezier(sel, plan.bezier);
};

/** Is this Bezier the straight line (both handles on the diagonal)? */
var isLinearBezier = function isLinearBezier(b) {
  return Math.abs(b.x1 - b.y1) < 1e-9 && Math.abs(b.x2 - b.y2) < 1e-9;
};

/** Whole frames (from the phase start) of an animator's first and last Offset key; at least 1 apart. */
var sweepFrames = function sweepFrames(b, fd) {
  var first = Math.round(b.sweep.startTime / fd);
  var last = Math.round((b.sweep.startTime + b.sweep.duration) / fd);
  if (last <= first) last = first + 1;
  return {
    first: first,
    last: last
  };
};
/**
 * Add one animator described by `b` to `layer`. Keys are snapped to whole frames (at least one frame
 * apart). Returns warnings; throws when the animator itself cannot be built.
 */
var buildAnimator = function buildAnimator(layer, b, timing) {
  var warnings = [];
  var label = layer.name + " > " + b.name;
  var created = animatorsOf(layer).addProperty(MN_ANIMATOR);
  var index = created.propertyIndex;
  created.name = b.name;
  var anim = function anim() {
    return animatorsOf(layer).property(index);
  };
  for (var i = 0; i < AE_PROPS.length; i++) {
    var entry = AE_PROPS[i];
    var used = false;
    for (var k = 0; k < entry.keys.length; k++) if (b.props[entry.keys[k]] !== undefined) used = true;
    if (!used) continue;
    var match = entry.match;
    try {
      anim().property(MN_ANIMATOR_PROPS).addProperty(match);
      setFirst(anim().property(MN_ANIMATOR_PROPS).property(match), aeValues(match, b.props));
    } catch (e) {
      warnings.push(label + ": " + entry.keys.join(" / ") + " skipped (" + String(e) + ")");
    }
  }

  // A new animator may or may not come with a Range Selector; never end up with two (two Add
  // selectors would select everything).
  if (anim().property(MN_SELECTORS).numProperties === 0) {
    anim().property(MN_SELECTORS).addProperty(MN_SELECTOR);
  }
  var selector = function selector() {
    return anim().property(MN_SELECTORS).property(1);
  };
  var adv = function adv(name) {
    return selector().property(MN_ADVANCED).property(name);
  };
  adv(MN_UNITS).setValue(UNITS_PERCENT);
  adv(MN_BASED_ON).setValue(BASED_ON_VALUE[b.basedOn]);
  adv(MN_SHAPE).setValue(SHAPE_VALUE[b.shape]);
  adv(MN_EASE_HIGH).setValue(b.easeHigh);
  adv(MN_EASE_LOW).setValue(b.easeLow);
  adv(MN_RANDOMIZE).setValue(b.randomize ? 1 : 0);
  if (b.randomize) adv(MN_SEED).setValue(b.seed);
  selector().property(MN_START).setValue(b.start);
  selector().property(MN_END).setValue(b.end);
  var fd = timing.frameDuration;
  var frames = sweepFrames(b, fd);
  var f1 = frames.first;
  var f2 = frames.last;
  var outcome = keySweep(function () {
    return selector().property(MN_OFFSET);
  }, label, timing.phaseStart + f1 * fd, timing.phaseStart + f2 * fd, b.sweep.from, b.sweep.to, b.sweep.plan, fd);
  for (var _i = 0; _i < outcome.warnings.length; _i++) warnings.push(outcome.warnings[_i]);

  // Scatter: a Wiggly Selector after the Range Selector, intersected with it — every unit keeps a
  // fixed random share (Min −amount … Max +amount, 0 wiggles per second, no correlation).
  if (b.wiggly) {
    try {
      anim().property(MN_SELECTORS).addProperty(MN_WIGGLY);
      var at = anim().property(MN_SELECTORS).numProperties;
      var wig = function wig() {
        return anim().property(MN_SELECTORS).property(at);
      };
      var set = function set(names, value) {
        var p = childOf(wig(), names);
        if (p) p.setValue(value);else warnings.push(label + ": Wiggly " + names[1] + " not found");
      };
      set(W_MODE, MODE_INTERSECT);
      set(W_MAX, b.wiggly.amount);
      set(W_MIN, -b.wiggly.amount);
      set(W_BASED_ON, BASED_ON_VALUE[b.basedOn]);
      set(W_FREQ, 0);
      set(W_CORRELATION, 0);
      set(W_LOCK, 0);
      set(W_SEED, b.wiggly.seed);
    } catch (e) {
      warnings.push(label + ": Scatter skipped (" + String(e) + ")");
    }
  }
  return warnings;
};

function _typeof$1(o) { "@babel/helpers - typeof"; return _typeof$1 = "function" == typeof Symbol && "symbol" == typeof Symbol.iterator ? function (o) { return typeof o; } : function (o) { return o && "function" == typeof Symbol && o.constructor === Symbol && o !== Symbol.prototype ? "symbol" : typeof o; }, _typeof$1(o); }
var MSG_NO_COMP = "No active composition. Open a composition and select a text layer.";
var MSG_NO_TEXT = "No text layer selected. Select one or more text layers in the timeline.";
var ALL_PREFIXES = [ANIMATOR_PREFIX["in"], ANIMATOR_PREFIX.out];
var errorResult = function errorResult(message, details) {
  return {
    status: "error",
    message: message,
    layersApplied: 0,
    details: details || []
  };
};
var collectText = function collectText(comp) {
  var text = [];
  var other = 0;
  var sel = comp.selectedLayers;
  for (var i = 0; i < sel.length; i++) {
    if (isTextLayer(sel[i])) text.push(sel[i]);else other++;
  }
  return {
    text: text,
    other: other
  };
};
var getTextSelectionInfo = function getTextSelectionInfo() {
  var info = {
    hasComp: false,
    compName: "",
    textLayers: 0,
    otherLayers: 0,
    sampleText: null,
    fontFamily: null,
    ktAnimators: 0
  };
  try {
    var comp = getActiveComp$1();
    if (!comp) return info;
    info.hasComp = true;
    info.compName = comp.name;
    var sel = collectText(comp);
    info.textLayers = sel.text.length;
    info.otherLayers = sel.other;
    for (var i = 0; i < sel.text.length; i++) {
      try {
        info.ktAnimators += countAnimators(sel.text[i], ALL_PREFIXES);
      } catch (e) {}
    }
    if (sel.text.length > 0) {
      try {
        var doc = sel.text[0].property(MN_TEXT).property(MN_DOCUMENT).value;
        info.sampleText = String(doc.text);
        var family = doc.fontFamily;
        info.fontFamily = family ? String(family) : doc.font ? String(doc.font) : null;
      } catch (e) {}
    }
  } catch (e) {}
  return info;
};

// ---------------------------------------------------------------------------------------------
// Request validation (before the undo group opens → an invalid request leaves nothing in AE)

var finite$1 = function finite(v) {
  return typeof v === "number" && isFinite(v);
};
var MAX_ANIMATORS = 8;
var animatorError = function animatorError(a, where) {
  if (!a || _typeof$1(a) !== "object") return where + " is not an object";
  if (typeof a.name !== "string" || a.name.length === 0) return where + ": name missing";
  if (!a.props || _typeof$1(a.props) !== "object") return where + ": props missing";
  if (a.wiggly && (!finite$1(a.wiggly.amount) || !finite$1(a.wiggly.seed))) {
    return where + ": invalid scatter";
  }
  if (!finite$1(a.start) || !finite$1(a.end) || !finite$1(a.easeHigh) || !finite$1(a.easeLow)) {
    return where + ": invalid selector numbers";
  }
  if (!finite$1(a.seed)) return where + ": invalid seed";
  var s = a.sweep;
  if (!s || !finite$1(s.from) || !finite$1(s.to) || !finite$1(s.startTime) || !finite$1(s.duration)) {
    return where + ": invalid sweep";
  }
  if (s.duration <= 0 || s.startTime < 0) return where + ": sweep has no duration";
  return bakePlanError(s.plan);
};
var requestError = function requestError(req) {
  if (!req || _typeof$1(req) !== "object") return "The request is missing.";
  if (!(req.phases instanceof Array) || req.phases.length === 0) return "Nothing to apply (no phase).";
  if (req.anchor !== "layer" && req.anchor !== "playhead") return "Unknown anchor.";
  for (var i = 0; i < req.phases.length; i++) {
    var p = req.phases[i];
    if (!p || p.phase !== "in" && p.phase !== "out") return "Unknown phase.";
    if (!finite$1(p.length) || p.length <= 0) return "Phase " + p.phase + " has no length.";
    if (!(p.animators instanceof Array) || p.animators.length === 0) {
      return "Phase " + p.phase + " has no animators.";
    }
    if (p.animators.length > MAX_ANIMATORS) return "Too many animators.";
    for (var k = 0; k < p.animators.length; k++) {
      var err = animatorError(p.animators[k], p.phase + " animator " + (k + 1));
      if (err) return "Invalid request: " + err + ".";
    }
  }
  return null;
};

// ---------------------------------------------------------------------------------------------
// Apply / remove

var hasPhase = function hasPhase(req, phase) {
  for (var i = 0; i < req.phases.length; i++) if (req.phases[i].phase === phase) return true;
  return false;
};

/** Frames of a phase (at least 1). */
/**
 * Frames of a phase: the last snapped key of any of its animators (at least 1). Taken from the keys
 * themselves, so an Out never ends past its intended frame through separate rounding.
 */
var phaseFrames = function phaseFrames(p, fd) {
  var frames = 1;
  for (var i = 0; i < p.animators.length; i++) {
    var last = sweepFrames(p.animators[i], fd).last;
    if (last > frames) frames = last;
  }
  return frames;
};

/**
 * Comp time where a phase starts:
 *  In  → the layer's In point, or the playhead;
 *  Out → ends on the layer's LAST frame (Out point − 1 frame: the Out point itself is never rendered,
 *        so the fully hidden state would never be seen), or at the playhead when only Out is applied.
 */
var phaseStart = function phaseStart(req, p, layer, comp, fd) {
  var playhead = req.anchor === "playhead";
  if (p.phase === "in") return playhead ? comp.time : layer.inPoint;
  var end = playhead && !hasPhase(req, "in") ? comp.time : layer.outPoint - fd;
  return end - phaseFrames(p, fd) * fd;
};
var applyToLayer = function applyToLayer(req, layer, comp, fd) {
  var warnings = [];
  var inEnd = -Infinity;
  var outStart = Infinity;
  // Depth / Rotation X / Y only exist with Per-character 3D → switched on before any animator.
  var threeD = false;
  for (var i = 0; i < req.phases.length; i++) {
    for (var k = 0; k < req.phases[i].animators.length; k++) {
      if (needsPerChar3D(req.phases[i].animators[k].props)) threeD = true;
    }
  }
  if (threeD) {
    var w = enablePerChar3D(layer);
    if (w) warnings.push(w);
  }
  for (var _i = 0; _i < req.phases.length; _i++) {
    var p = req.phases[_i];
    removeAnimators(layer, [ANIMATOR_PREFIX[p.phase]]);
    var start = phaseStart(req, p, layer, comp, fd);
    if (p.phase === "in") inEnd = start + phaseFrames(p, fd) * fd;else outStart = start;
    for (var _k = 0; _k < p.animators.length; _k++) {
      var _w = buildAnimator(layer, p.animators[_k], {
        phaseStart: start,
        frameDuration: fd
      });
      for (var j = 0; j < _w.length; j++) warnings.push(_w[j]);
    }
  }
  if (inEnd > outStart + fd / 2) {
    warnings.push(layer.name + ": the In and Out animations overlap - the layer is shorter than both.");
  }
  return warnings;
};
var applyTextAnimation = function applyTextAnimation(req) {
  try {
    var comp = getActiveComp$1(true);
    if (!comp) return errorResult(MSG_NO_COMP);
    var sel = collectText(comp);
    if (sel.text.length === 0) return errorResult(MSG_NO_TEXT);
    var invalid = requestError(req);
    if (invalid) return errorResult(invalid);
    var fd = compFrameDuration(comp);
    var warnings = [];
    var info = [];
    if (sel.other > 0) info.push(sel.other + " selected layer(s) are not text layers - skipped.");
    var done = 0;
    app.beginUndoGroup("KyoushviTools Text: " + String(req.label));
    try {
      for (var i = 0; i < sel.text.length; i++) {
        var layer = sel.text[i];
        try {
          var w = applyToLayer(req, layer, comp, fd);
          for (var j = 0; j < w.length; j++) warnings.push(w[j]);
          done++;
        } catch (err) {
          // One failing layer must not stop the others.
          warnings.push(layer.name + ": failed - " + String(err));
        }
      }
    } finally {
      app.endUndoGroup();
    }
    var details = [];
    for (var _i2 = 0; _i2 < warnings.length; _i2++) details.push(warnings[_i2]);
    for (var _i3 = 0; _i3 < info.length; _i3++) details.push(info[_i3]);
    if (done === 0) return errorResult("Nothing could be applied.", details);
    return {
      status: warnings.length > 0 ? "warning" : "success",
      message: String(req.label) + " applied to " + done + " text layer(s).",
      layersApplied: done,
      details: details
    };
  } catch (err) {
    return errorResult("Unexpected error in After Effects: " + String(err));
  }
};
var removeTextAnimation = function removeTextAnimation() {
  try {
    var comp = getActiveComp$1(true);
    if (!comp) return errorResult(MSG_NO_COMP);
    var sel = collectText(comp);
    if (sel.text.length === 0) return errorResult(MSG_NO_TEXT);
    var removed = 0;
    var layers = 0;
    var warnings = [];
    app.beginUndoGroup("KyoushviTools Text: Remove");
    try {
      for (var i = 0; i < sel.text.length; i++) {
        try {
          var n = removeAnimators(sel.text[i], ALL_PREFIXES);
          if (n > 0) layers++;
          removed += n;
        } catch (err) {
          warnings.push(sel.text[i].name + ": failed - " + String(err));
        }
      }
    } finally {
      app.endUndoGroup();
    }
    if (removed === 0) {
      return {
        status: warnings.length > 0 ? "error" : "warning",
        message: "No KT In / KT Out animators on the selected layer(s).",
        layersApplied: 0,
        details: warnings
      };
    }
    return {
      status: warnings.length > 0 ? "warning" : "success",
      message: "Removed " + removed + " animator(s) from " + layers + " layer(s).",
      layersApplied: layers,
      details: warnings
    };
  } catch (err) {
    return errorResult("Unexpected error in After Effects: " + String(err));
  }
};

function _typeof(o) { "@babel/helpers - typeof"; return _typeof = "function" == typeof Symbol && "symbol" == typeof Symbol.iterator ? function (o) { return typeof o; } : function (o) { return o && "function" == typeof Symbol && o.constructor === Symbol && o !== Symbol.prototype ? "symbol" : typeof o; }, _typeof(o); }
/**
 * Helpers shared by the host functions: errors, lookups, comp facts.
 *
 * ES3 note: this file compiles to ExtendScript (ES3) → do not use
 * Array.prototype.indexOf/map/filter/forEach, Object.keys, spread, for...of.
 */

var errorText = function errorText(e) {
  if (e && _typeof(e) === "object" && "message" in e) return String(e.message);
  return String(e);
};
var finite = function finite(v) {
  return typeof v === "number" && isFinite(v);
};
var plural = function plural(n, one, many) {
  return n + " " + (n === 1 ? one : many);
};

/** app.version ("26.3x87"), "" when unknown. */
var appVersion = function appVersion() {
  try {
    return String(app.version);
  } catch (e) {
    return "";
  }
};

/** Comp frame duration; falls back to 1/30 s when the value is invalid. */
var frameDurationOf = function frameDurationOf(comp) {
  var fd = 0;
  try {
    fd = comp.frameDuration;
  } catch (e) {}
  return finite(fd) && fd > 0 ? fd : 1 / 30;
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

/** Every composition in the project, in project item order. */
var allComps = function allComps() {
  var out = [];
  if (!app.project) return out;
  for (var i = 1; i <= app.project.numItems; i++) {
    var it = app.project.item(i);
    if (it instanceof CompItem) out.push(it);
  }
  return out;
};

/**
 * How many compositions carry each name. Keys get a prefix: a comp called "constructor" or
 * "__proto__" would otherwise read a built-in of the object.
 */
var nameCounts = function nameCounts() {
  var counts = {};
  var comps = allComps();
  for (var i = 0; i < comps.length; i++) {
    var key = "n:" + comps[i].name;
    counts[key] = (counts[key] || 0) + 1;
  }
  return counts;
};
var countOf = function countOf(counts, name) {
  return counts["n:" + name] || 0;
};

/**
 * The active comp. While the panel has focus, activeItem is sometimes not a comp → try to activate the
 * last composition viewer (only from a button press: it moves After Effects' focus).
 */
var getActiveComp = function getActiveComp() {
  if (!app.project) return null;
  var item = app.project.activeItem;
  if (item && item instanceof CompItem) return item;
  try {
    if (app.activeViewer && app.activeViewer.type === ViewerType.VIEWER_COMPOSITION) {
      app.activeViewer.setActive();
      item = app.project.activeItem;
      if (item && item instanceof CompItem) return item;
    }
  } catch (e) {}
  return null;
};

/** A layer of `comp` by its id (stable when layers move). */
var findLayer = function findLayer(comp, id) {
  if (!finite(id)) return null;
  for (var i = 1; i <= comp.numLayers; i++) {
    var l = comp.layer(i);
    if (l.id === id) return l;
  }
  return null;
};

/**
 * The open project: its state for the header chip, and Save / Save As.
 *
 * ES3 note: see common.ts.
 */


/**
 * Unsaved changes. Project.dirty exists since After Effects 24.5; where it is missing the answer is
 * "maybe" (true), so the panel asks to save rather than render an older saved state.
 */
var isDirty = function isDirty() {
  try {
    var d = app.project.dirty;
    return typeof d === "boolean" ? d : true;
  } catch (e) {
    return true;
  }
};
var projectInfo = function projectInfo() {
  var info = {
    open: false,
    path: null,
    name: "Untitled",
    dirty: false,
    rendering: false,
    aeVersion: appVersion()
  };
  var p = app.project;
  if (!p) return info;
  info.open = true;
  try {
    var f = p.file;
    if (f) {
      info.path = f.fsName;
      info.name = File.decode(f.name);
    }
  } catch (e) {}
  info.dirty = isDirty();
  try {
    info.rendering = !!p.renderQueue.rendering;
  } catch (e) {}
  return info;
};
var getProjectInfo = function getProjectInfo() {
  return projectInfo();
};

/**
 * Save the project. A project that was never saved opens After Effects' Save As dialog (the user may
 * cancel it — reported as a warning, nothing else happens).
 */
var saveProject = function saveProject() {
  if (!app.project) {
    return {
      status: "error",
      message: "No project is open.",
      details: [],
      project: projectInfo()
    };
  }
  try {
    if (!app.project.file) {
      var saved = app.project.saveWithDialog();
      if (!saved || !app.project.file) {
        return {
          status: "warning",
          message: "The project was not saved.",
          details: [],
          project: projectInfo()
        };
      }
    } else {
      app.project.save();
    }
  } catch (e) {
    return {
      status: "error",
      message: "The project could not be saved: " + errorText(e),
      details: [],
      project: projectInfo()
    };
  }
  return {
    status: "success",
    message: "Project saved.",
    details: [],
    project: projectInfo()
  };
};

/**
 * Clip identity, shared by the panel and the host.
 *
 * ES3 note: compiled to ExtendScript too — see src/jsx/aeft/common.ts.
 */

/** "c<compId>" for a comp clip, "l<parentId>:<layerId>" for a layer clip. */
var clipKey = function clipKey(ref) {
  if (typeof ref.parentId === "number" && typeof ref.layerId === "number") {
    return "l" + ref.parentId + ":" + ref.layerId;
  }
  return "c" + ref.compId;
};

/**
 * The clip list. Add selected takes, in this order:
 *  1. the layers selected in the timeline of the active comp, when the Project panel selection is
 *     empty or only that comp (opening a comp selects it there). A layer must be a precomp; the clip
 *     is the part of the precomp the layer shows (its In / Out) — exactly the cut, without the other
 *     layers of the comp;
 *  2. otherwise the compositions selected in the Project panel (a folder brings every comp inside
 *     it, sub-folders included).
 * getPanelState re-reads the clips already in the list (renamed, retimed or deleted).
 *
 * ES3 note: see common.ts.
 */

/** "Clips / PV 2" — the Project panel folders above `item`, "" at the root. */
var folderPath = function folderPath(item) {
  var parts = [];
  try {
    var f = item.parentFolder;
    var root = app.project.rootFolder;
    while (f && f !== root && f.id !== root.id) {
      parts.unshift(f.name);
      f = f.parentFolder;
    }
  } catch (e) {}
  return parts.join(" / ");
};
var num = function num(v, fallback) {
  return finite(v) ? v : fallback;
};
var compInfo = function compInfo(comp, counts) {
  var duration = num(comp.duration, 0);
  var waStart = 0;
  var waDur = duration;
  try {
    waStart = num(comp.workAreaStart, 0);
    waDur = num(comp.workAreaDuration, duration);
  } catch (e) {}
  return {
    id: comp.id,
    name: comp.name,
    folder: folderPath(comp),
    width: num(comp.width, 0),
    height: num(comp.height, 0),
    frameRate: num(comp.frameRate, 0),
    duration: duration,
    workAreaStart: waStart,
    workAreaDuration: waDur,
    duplicateName: countOf(counts, comp.name) > 1
  };
};
var withKey = function withKey(info, ref, layer) {
  var clip = info;
  clip.key = clipKey(ref);
  clip.layer = layer;
  return clip;
};

/**
 * The part of its precomp that `layer` shows, in precomp time, or why it cannot be a clip.
 * Precomp time = (comp time - startTime) * 100 / stretch.
 */
var layerRange = function layerRange(parent, layer) {
  var av = layer;
  var src = null;
  try {
    src = av.source;
  } catch (e) {}
  if (!(src instanceof CompItem)) {
    return "not a precomp. Precompose it first (KyoushviTools > Precompose), then add the layer.";
  }
  var remapped = false;
  var stretch = 100;
  try {
    remapped = av.timeRemapEnabled;
    stretch = av.stretch;
  } catch (e) {}
  if (remapped) {
    return "Time Remapping is on. Add its precomp from the Project panel instead.";
  }
  if (!finite(stretch) || stretch <= 0) {
    return "it plays reversed (negative stretch). Add its precomp from the Project panel instead.";
  }
  var k = 100 / stretch;
  var start = (layer.inPoint - layer.startTime) * k;
  var end = (layer.outPoint - layer.startTime) * k;
  if (start < 0) start = 0;
  if (end > src.duration) end = src.duration;
  if (end - start < frameDurationOf(src) / 2) return "it shows no part of its precomp.";
  return {
    parentId: parent.id,
    parentName: parent.name,
    layerId: layer.id,
    layerIndex: layer.index,
    layerName: layer.name,
    inPoint: layer.inPoint,
    start: start,
    duration: end - start
  };
};

/** Add `item` (a comp, or every comp inside a folder) to `out`, each comp once. */
var _collect = function collect(item, out, seen) {
  if (item instanceof CompItem) {
    if (!seen["c" + item.id]) {
      seen["c" + item.id] = true;
      out.push(item);
    }
    return;
  }
  if (item instanceof FolderItem) {
    for (var i = 1; i <= item.numItems; i++) _collect(item.item(i), out, seen);
  }
};
var selectedResult = function selectedResult(source, clips, message, details) {
  var status = "success";
  if (clips.length === 0 || details.length > 0) status = "warning";
  return {
    status: status,
    message: message,
    details: details,
    source: source,
    clips: clips,
    project: projectInfo()
  };
};
var fromLayers = function fromLayers(comp, layers) {
  // Timeline order: by In point, then by layer number.
  layers.sort(function (a, b) {
    return a.inPoint - b.inPoint || a.index - b.index;
  });
  var counts = nameCounts();
  var clips = [];
  var details = [];
  for (var i = 0; i < layers.length; i++) {
    var layer = layers[i];
    var range = layerRange(comp, layer);
    if (typeof range === "string") {
      details.push(layer.index + ". " + layer.name + ": " + range);
      continue;
    }
    var src = layer.source;
    var info = compInfo(src, counts);
    clips.push(withKey(info, {
      compId: src.id,
      parentId: comp.id,
      layerId: layer.id
    }, range));
  }
  var message = "None of the selected layers is a precomp.";
  if (clips.length > 0) {
    message = plural(clips.length, "layer", "layers") + " of " + comp.name + " selected.";
  }
  return selectedResult("layers", clips, message, details);
};
var fromProject = function fromProject(comps) {
  var counts = nameCounts();
  var clips = [];
  var details = [];
  for (var i = 0; i < comps.length; i++) {
    var info = compInfo(comps[i], counts);
    clips.push(withKey(info, {
      compId: comps[i].id
    }, null));
  }
  return selectedResult("project", clips, plural(clips.length, "composition", "compositions") + " selected.", details);
};
var getSelectedClips = function getSelectedClips() {
  if (!app.project) return selectedResult("none", [], "No project is open.", []);
  var comps = [];
  var seen = {};
  var sel = app.project.selection;
  for (var i = 0; i < sel.length; i++) _collect(sel[i], comps, seen);
  var active = getActiveComp();
  var layers = [];
  if (active) {
    var picked = active.selectedLayers;
    for (var _i = 0; _i < picked.length; _i++) layers.push(picked[_i]);
  }
  // Opening a comp selects it in the Project panel: that alone does not count as a Project choice.
  var onlyActive = comps.length === 0;
  if (comps.length === 1 && active && comps[0].id === active.id) onlyActive = true;
  if (active && layers.length > 0 && onlyActive) return fromLayers(active, layers);
  if (comps.length > 0) return fromProject(comps);
  return selectedResult("none", [], "Select the clip layers in the timeline, or compositions (or their folder) in the Project panel.", []);
};

/** One clip of the list as it is now, or null when its comp / layer is gone. */
var resolve = function resolve(ref, counts) {
  if (typeof ref.parentId === "number" && typeof ref.layerId === "number") {
    var parent = findComp(ref.parentId);
    var layer = parent ? findLayer(parent, ref.layerId) : null;
    if (!parent || !layer) return null;
    var range = layerRange(parent, layer);
    if (typeof range === "string") return null;
    var src = layer.source;
    return withKey(compInfo(src, counts), ref, range);
  }
  var comp = findComp(ref.compId);
  return comp ? withKey(compInfo(comp, counts), ref, null) : null;
};

/** The project and the clips of the panel's list as they are now. */
var getPanelState = function getPanelState(refs) {
  var state = {
    project: projectInfo(),
    clips: [],
    missing: []
  };
  if (!app.project || !(refs instanceof Array)) return state;
  var counts = nameCounts();
  for (var i = 0; i < refs.length; i++) {
    if (!refs[i]) continue;
    var clip = resolve(refs[i], counts);
    if (clip) state.clips.push(clip);else state.missing.push(clipKey(refs[i]));
  }
  return state;
};
/** For prepareRender: the comp and the time range of one clip, or why it cannot render. */
var clipSpan = function clipSpan(ref, span) {
  if (typeof ref.parentId === "number" && typeof ref.layerId === "number") {
    var parent = findComp(ref.parentId);
    var layer = parent ? findLayer(parent, ref.layerId) : null;
    if (!parent || !layer) return "its layer was deleted.";
    var range = layerRange(parent, layer);
    if (typeof range === "string") return range;
    var src = layer.source;
    return {
      comp: src,
      start: range.start,
      duration: range.duration
    };
  }
  var comp = findComp(ref.compId);
  if (!comp) return "it was deleted from the project.";
  if (span === "comp") return {
    comp: comp,
    start: 0,
    duration: comp.duration
  };
  var start = 0;
  var duration = comp.duration;
  try {
    start = comp.workAreaStart;
    duration = comp.workAreaDuration;
  } catch (e) {}
  return {
    comp: comp,
    start: start,
    duration: duration
  };
};

/**
 * Background render, host side:
 *  - listTemplates: the Render Settings and Output Module templates, and what each Output Module
 *    template writes (extension, image sequence or movie). Read from a temporary Render Queue item
 *    that is removed again — the only way scripting exposes them;
 *  - prepareRender: save the project if allowed, then one aerender job per comp (frame range in the
 *    numbers aerender expects).
 *
 * aerender runs After Effects' own Scripts/Startup/commandLineRenderer.jsx. Its -s / -e handling:
 *   start = -comp.displayStartTime + (s - project.displayStartFrame) * frameDuration
 *   end   = -comp.displayStartTime + (e + 1 - project.displayStartFrame) * frameDuration
 * so the frame numbers below are the exact inverse of that.
 *
 * ES3 note: see common.ts.
 */

/** Templates After Effects keeps for itself ("_HIDDEN X-Factor …"). */
var visible = function visible(list) {
  var out = [];
  for (var i = 0; i < list.length; i++) {
    var name = String(list[i]);
    if (name && name.indexOf("_HIDDEN") !== 0) out.push(name);
  }
  return out;
};
var PROBE_NAME = "kyoushvi-render-probe";

/** Extension, sequence placeholder and format of the template currently applied to `om`. */
var describe = function describe(om, name) {
  var file = "";
  try {
    if (om.file) file = File.decode(om.file.name);
  } catch (e) {}
  var format = "";
  try {
    var s = om.getSettings(GetSettingsFormat.STRING);
    if (s && typeof s["Format"] === "string") format = s["Format"];
  } catch (e) {}
  // The frame-number placeholder of a sequence, "[#####]".
  var open = file.indexOf("[#");
  var close = open >= 0 ? file.indexOf("]", open) : -1;
  var placeholder = close > open ? file.substring(open, close + 1) : "";
  var dot = file.lastIndexOf(".");
  var extension = dot > 0 ? file.substring(dot + 1).toLowerCase() : "";
  var sequence = placeholder !== "" || format.toLowerCase().indexOf("sequence") >= 0;
  // No nested ?: here — see the "nested conditional" rule in tests/es3-lint.test.ts.
  var digits = "";
  if (sequence) digits = placeholder || "[#####]";
  return {
    name: name,
    extension: extension,
    sequence: sequence,
    digits: digits,
    format: format
  };
};
var firstComp = function firstComp() {
  for (var i = 1; i <= app.project.numItems; i++) {
    var it = app.project.item(i);
    if (it instanceof CompItem) return it;
  }
  return null;
};
var listTemplates = function listTemplates() {
  var list = {
    status: "error",
    message: "",
    details: [],
    aeVersion: appVersion(),
    renderSettings: [],
    outputModules: []
  };
  if (!app.project) {
    list.message = "No project is open.";
    return list;
  }
  var rq = app.project.renderQueue;
  if (rq.rendering) {
    list.message = "After Effects is rendering. Read the templates again when it is done.";
    return list;
  }
  var comp = firstComp();
  var tempComp = null;
  var item = null;
  try {
    if (!comp) {
      tempComp = app.project.items.addComp(PROBE_NAME, 16, 16, 1, 1, 24);
      comp = tempComp;
    }
    item = rq.items.add(comp);
    list.renderSettings = visible(item.templates);
    var om = item.outputModule(1);
    // A file name for After Effects to give each format's extension (a new item may have none yet).
    try {
      om.file = new File(Folder.temp.fsName + "/" + PROBE_NAME + ".mov");
    } catch (e) {}
    var names = visible(om.templates);
    for (var i = 0; i < names.length; i++) {
      try {
        om.applyTemplate(names[i]);
        list.outputModules.push(describe(om, names[i]));
      } catch (e) {
        list.details.push(names[i] + ": " + errorText(e));
      }
    }
  } catch (e) {
    list.message = "Could not read the render templates: " + errorText(e);
    return list;
  } finally {
    try {
      if (item) item.remove();
    } catch (e) {}
    try {
      if (tempComp) tempComp.remove();
    } catch (e) {}
  }
  if (list.outputModules.length === 0) {
    list.message = "After Effects has no Output Module templates.";
    return list;
  }
  list.status = list.details.length ? "warning" : "success";
  list.message = plural(list.outputModules.length, "output template", "output templates") + " found.";
  return list;
};

// ---------------------------------------------------------------------------------------------
// Prepare

var failed = function failed(code, message, details) {
  return {
    status: "error",
    message: message,
    details: details || [],
    code: code,
    projectPath: "",
    projectName: "",
    appFolder: "",
    jobs: []
  };
};
var displayStartFrame = function displayStartFrame() {
  try {
    var f = app.project.displayStartFrame;
    return finite(f) ? f : 0;
  } catch (e) {
    return 0;
  }
};

/**
 * One job for `comp` over [start, start + duration) (seconds, 0-based comp time), or a reason
 * (string) why it cannot be rendered.
 */
var jobFor = function jobFor(key, comp, start, duration, dsf) {
  var fd = frameDurationOf(comp);
  if (!finite(start) || !finite(duration)) return "its time span could not be read.";
  var frames = Math.round(duration / fd);
  if (frames < 1) return "it has no frames to render (empty work area or layer).";
  var dst = 0;
  try {
    dst = comp.displayStartTime;
  } catch (e) {}
  if (!finite(dst)) dst = 0;
  var startFrame = Math.round((start + dst) / fd) + dsf;
  return {
    key: key,
    byName: true,
    compId: comp.id,
    name: comp.name,
    startFrame: startFrame,
    endFrame: startFrame + frames - 1,
    frames: frames,
    start: Math.round(start / fd) * fd,
    duration: frames * fd,
    frameRate: finite(comp.frameRate) ? comp.frameRate : 1 / fd
  };
};

/** Output modules of a queued Render Queue item for `comp` (aerender renders that item), or 0. */
var queuedModules = function queuedModules(comp) {
  try {
    var rq = app.project.renderQueue;
    for (var i = 1; i <= rq.numItems; i++) {
      var it = rq.item(i);
      if (it.comp.id !== comp.id) continue;
      if (it.status === RQItemStatus.QUEUED || it.status === RQItemStatus.NEEDS_OUTPUT) {
        return it.numOutputModules;
      }
    }
  } catch (e) {}
  return 0;
};
var prepareRender = function prepareRender(req) {
  if (!req || !(req.clips instanceof Array) || req.span !== "workArea" && req.span !== "comp") {
    return failed("noJobs", "The render request is missing.");
  }
  if (!app.project) return failed("unsaved", "No project is open.");
  if (app.project.renderQueue.rendering) {
    return failed("rendering", "After Effects is rendering its own Render Queue. Try again when it is done.");
  }
  if (!app.project.file) {
    return failed("unsaved", "Save the project first: the background render opens the saved project file.");
  }
  var saved = false;
  if (isDirty()) {
    if (!req.save) return failed("dirty", "The project has unsaved changes.");
    try {
      app.project.save();
      saved = true;
    } catch (e) {
      return failed("dirty", "The project could not be saved: " + errorText(e));
    }
  }
  var counts = nameCounts();
  var dsf = displayStartFrame();
  var jobs = [];
  var details = [];
  for (var i = 0; i < req.clips.length; i++) {
    var ref = req.clips[i];
    if (!ref) continue;
    var span = clipSpan(ref, req.span);
    if (typeof span === "string") {
      details.push("A clip of the list: " + span);
      continue;
    }
    var comp = span.comp;
    var job = jobFor(clipKey(ref), comp, span.start, span.duration, dsf);
    if (typeof job === "string") {
      details.push(comp.name + ": " + job);
      continue;
    }
    // aerender -comp needs a unique ASCII name; other clips render from prepared Render Queue items.
    job.byName = countOf(counts, comp.name) === 1 && !/[^\x20-\x7e]/.test(comp.name);
    var modules = queuedModules(comp);
    if (modules > 1) {
      details.push(comp.name + ": it is queued in the Render Queue with " + modules + " output modules. aerender renders that item, so the extra modules render too.");
    }
    jobs.push(job);
  }
  var file = app.project.file;
  var appFolder = "";
  try {
    appFolder = Folder.appPackage.fsName;
  } catch (e) {}
  if (jobs.length === 0) {
    return failed("noJobs", "Nothing to render.", details);
  }
  return {
    status: details.length ? "warning" : "success",
    message: (saved ? "Project saved. " : "") + "Rendering " + plural(jobs.length, "clip", "clips") + " in the background.",
    details: details,
    code: "ok",
    projectPath: file.fsName,
    projectName: File.decode(file.name),
    appFolder: appFolder,
    jobs: jobs
  };
};

/**
 * Public ExtendScript API of the KyoushviTools panel, called from the panel with
 * evalTS("<name>", request). One namespace for every tab:
 *  - Layer / Tools / Beat (./tools)
 *  - Text animation (./text/api)
 *  - Background render (./render/api)
 *
 * Every action ALWAYS returns a result object (never throws), validates its request before opening
 * one undo group, and keeps going when one layer fails (noted in `details`).
 */

var aeft = /*#__PURE__*/__objectFreeze({
  __proto__: null,
  applyTextAnimation: applyTextAnimation,
  clearBeatMarkers: clearBeatMarkers,
  createCameraRig: createCameraRig,
  createLayers: createLayers,
  cutLayers: cutLayers,
  getAudioSource: getAudioSource,
  getPanelState: getPanelState,
  getProjectInfo: getProjectInfo,
  getSelectedClips: getSelectedClips,
  getSelectionInfo: getSelectionInfo,
  getTextSelectionInfo: getTextSelectionInfo,
  listTemplates: listTemplates,
  pickColor: pickColor,
  precomposeLayers: precomposeLayers,
  prepareRender: prepareRender,
  removeTextAnimation: removeTextAnimation,
  sampleAudioAmplitude: sampleAudioAmplitude,
  saveProject: saveProject,
  sequenceLayers: sequenceLayers,
  unprecomposeLayers: unprecomposeLayers,
  writeBeatMarkers: writeBeatMarkers
});

var host = typeof $ !== "undefined" ? $ : window;
host[ns] = aeft;
})(this);