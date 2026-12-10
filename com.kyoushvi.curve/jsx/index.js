(function (thisObj) {// ----- EXTENDSCRIPT INCLUDES ------ //"object"!=typeof JSON&&(JSON={}),function(){"use strict";var rx_one=/^[\],:{}\s]*$/,rx_two=/\\(?:["\\\/bfnrt]|u[0-9a-fA-F]{4})/g,rx_three=/"[^"\\\n\r]*"|true|false|null|-?\d+(?:\.\d*)?(?:[eE][+\-]?\d+)?/g,rx_four=/(?:^|:|,)(?:\s*\[)+/g,rx_escapable=/[\\\"\u0000-\u001f\u007f-\u009f\u00ad\u0600-\u0604\u070f\u17b4\u17b5\u200c-\u200f\u2028-\u202f\u2060-\u206f\ufeff\ufff0-\uffff]/g,rx_dangerous=/[\u0000\u00ad\u0600-\u0604\u070f\u17b4\u17b5\u200c-\u200f\u2028-\u202f\u2060-\u206f\ufeff\ufff0-\uffff]/g,gap,indent,meta,rep;function f(t){return t<10?"0"+t:t}function this_value(){return this.valueOf()}function quote(t){return rx_escapable.lastIndex=0,rx_escapable.test(t)?'"'+t.replace(rx_escapable,function(t){var e=meta[t];return"string"==typeof e?e:"\\u"+("0000"+t.charCodeAt(0).toString(16)).slice(-4)})+'"':'"'+t+'"'}function str(t,e){var r,n,o,u,f,a=gap,i=e[t];switch(i&&"object"==typeof i&&"function"==typeof i.toJSON&&(i=i.toJSON(t)),"function"==typeof rep&&(i=rep.call(e,t,i)),typeof i){case"string":return quote(i);case"number":return isFinite(i)?String(i):"null";case"boolean":case"null":return String(i);case"object":if(!i)return"null";if(gap+=indent,f=[],"[object Array]"===Object.prototype.toString.apply(i)){for(u=i.length,r=0;r<u;r+=1)f[r]=str(r,i)||"null";return o=0===f.length?"[]":gap?"[\n"+gap+f.join(",\n"+gap)+"\n"+a+"]":"["+f.join(",")+"]",gap=a,o}if(rep&&"object"==typeof rep)for(u=rep.length,r=0;r<u;r+=1)"string"==typeof rep[r]&&(o=str(n=rep[r],i))&&f.push(quote(n)+(gap?": ":":")+o);else for(n in i)Object.prototype.hasOwnProperty.call(i,n)&&(o=str(n,i))&&f.push(quote(n)+(gap?": ":":")+o);return o=0===f.length?"{}":gap?"{\n"+gap+f.join(",\n"+gap)+"\n"+a+"}":"{"+f.join(",")+"}",gap=a,o}}"function"!=typeof Date.prototype.toJSON&&(Date.prototype.toJSON=function(){return isFinite(this.valueOf())?this.getUTCFullYear()+"-"+f(this.getUTCMonth()+1)+"-"+f(this.getUTCDate())+"T"+f(this.getUTCHours())+":"+f(this.getUTCMinutes())+":"+f(this.getUTCSeconds())+"Z":null},Boolean.prototype.toJSON=this_value,Number.prototype.toJSON=this_value,String.prototype.toJSON=this_value),"function"!=typeof JSON.stringify&&(meta={"\b":"\\b","\t":"\\t","\n":"\\n","\f":"\\f","\r":"\\r",'"':'\\"',"\\":"\\\\"},JSON.stringify=function(t,e,r){var n;if(gap="",indent="","number"==typeof r)for(n=0;n<r;n+=1)indent+=" ";else"string"==typeof r&&(indent=r);if(rep=e,e&&"function"!=typeof e&&("object"!=typeof e||"number"!=typeof e.length))throw new Error("JSON.stringify");return str("",{"":t})}),"function"!=typeof JSON.parse&&(JSON.parse=function(text,reviver){var j;function walk(t,e){var r,n,o=t[e];if(o&&"object"==typeof o)for(r in o)Object.prototype.hasOwnProperty.call(o,r)&&(void 0!==(n=walk(o,r))?o[r]=n:delete o[r]);return reviver.call(t,e,o)}if(text=String(text),rx_dangerous.lastIndex=0,rx_dangerous.test(text)&&(text=text.replace(rx_dangerous,function(t){return"\\u"+("0000"+t.charCodeAt(0).toString(16)).slice(-4)})),rx_one.test(text.replace(rx_two,"@").replace(rx_three,"]").replace(rx_four,"")))return j=eval("("+text+")"),"function"==typeof reviver?walk({"":j},""):j;throw new SyntaxError("JSON.parse")})}();// ---------------------------------- //// ----- EXTENDSCRIPT PONYFILLS -----function __objectFreeze(obj) { return obj; }// ---------------------------------- ///**
 * Every CEP manifest setting lives here.
 * `CSXS/manifest.xml` is generated automatically by vite-cep-plugin into `dist/cep/CSXS/`
 * on every `npm run dev` / `npm run build` — do not edit the manifest by hand.
 */
var config = {
  id: "com.kyoushvi.curve"};

var ns = config.id;

/**
 * Detect the selected keyframes in After Effects.
 *
 * ES3 note: this file compiles to ExtendScript (ES3) → do not use
 * Array.prototype.indexOf/map/filter/forEach, Object.keys, spread, for...of.
 */

/**
 * Get the active comp. While the panel has focus, activeItem is sometimes not a comp →
 * (only on Apply) try to activate the last composition viewer.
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
var sortNumbersAsc = function sortNumbersAsc(arr) {
  var copy = [];
  for (var i = 0; i < arr.length; i++) copy.push(arr[i]);
  copy.sort(function (a, b) {
    return a - b;
  });
  return copy;
};
var layerOf = function layerOf(prop) {
  try {
    return prop.propertyGroup(prop.propertyDepth);
  } catch (e) {
    return null;
  }
};
var propLabel = function propLabel(prop) {
  var layer = layerOf(prop);
  return (layer ? layer.name + " > " : "") + prop.name;
};

/** Comp frame duration; falls back to 1/30 s when the value is invalid. */
var compFrameDuration = function compFrameDuration(comp) {
  var fd = 0;
  try {
    fd = comp.frameDuration;
  } catch (e) {}
  return typeof fd === "number" && isFinite(fd) && fd > 0 ? fd : 1 / 30;
};

/**
 * Collect every property (on every layer) that has selected keyframes.
 * Properties without selected keyframes are ignored.
 */
var collectSelection = function collectSelection(comp) {
  var result = [];
  var frameDuration = compFrameDuration(comp);
  var selected = comp.selectedProperties;
  for (var i = 0; i < selected.length; i++) {
    var p = selected[i];
    if (!p || p.propertyType !== PropertyType.PROPERTY) continue;
    var prop = p;
    if (!prop.canVaryOverTime || prop.numKeys < 1) continue;
    var raw = prop.selectedKeys;
    if (!raw || raw.length === 0) continue;
    var keys = sortNumbersAsc(raw);
    var segments = [];
    for (var k = 0; k < keys.length - 1; k++) {
      if (keys[k + 1] === keys[k] + 1) segments.push(keys[k]);
    }
    result.push({
      prop: prop,
      label: propLabel(prop),
      keys: keys,
      segments: segments,
      frameDuration: frameDuration
    });
  }
  return result;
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
 * Inverse of bezierToSegmentEase (used by tests and a future "read curve from keyframes" feature).
 */
var segmentEaseToBezier = function segmentEaseToBezier(ease, delta, duration) {
  var x1 = ease.out.influence / 100;
  var x2 = 1 - ease["in"].influence / 100;
  var avg = delta / duration;
  var y1 = avg === 0 ? 0 : ease.out.speed * x1 / avg;
  var y2 = avg === 0 ? 1 : 1 - ease["in"].speed * (1 - x2) / avg;
  return {
    x1: x1,
    y1: y1,
    x2: x2,
    y2: y2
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
var num = function num(v) {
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
    if (Math.abs(num(v[d])) > eps) return false;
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
    var oa = num(outTan ? outTan[d] : 0);
    var ib = num(inTan ? inTan[d] : 0);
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

/** Result of reading the selected keyframes' easing back into a curve (Pick). */

/** Token in the expression template that the host replaces. */
var EXPR_SEGMENTS_TOKEN = "__KC_SEGS__";
/** Marker on the first expression line, so re-applying may overwrite our own expressions. */
var EXPR_MARKER = "// KyoushviCurve";

/**
 * EXPRESSION mode: the curve is driven by an expression, keyframes stay few (e.g. just 2).
 *
 * Steps per property:
 *  1. Keyframes of the selected segments switch to LINEAR (temporal) interpolation,
 *     so valueAtTime() inside the expression = a linear interpolation that can be "remapped".
 *  2. Install the expression from the panel; the __KC_SEGS__ token is replaced by the segment list.
 *
 * Existing expressions NOT created by KyoushviCurve are never overwritten.
 */
var supportsExpressionMode = function supportsExpressionMode(prop) {
  var t = prop.propertyValueType;
  return t === PropertyValueType.OneD || t === PropertyValueType.TwoD || t === PropertyValueType.ThreeD || t === PropertyValueType.TwoD_SPATIAL || t === PropertyValueType.ThreeD_SPATIAL || t === PropertyValueType.COLOR || t === PropertyValueType.SHAPE;
};
var linearizeSegment = function linearizeSegment(prop, k1) {
  var k2 = k1 + 1;
  prop.setInterpolationTypeAtKey(k1, prop.keyInInterpolationType(k1), KeyframeInterpolationType.LINEAR);
  prop.setInterpolationTypeAtKey(k2, KeyframeInterpolationType.LINEAR, prop.keyOutInterpolationType(k2));
};
var applyExpressionMode = function applyExpressionMode(sel, template) {
  var warnings = [];
  var info = [];
  var prop = sel.prop;
  if (!prop.canSetExpression || !supportsExpressionMode(prop)) {
    warnings.push(sel.label + ": skipped (this property does not support curve expressions)");
    return {
      segments: 0,
      warnings: warnings,
      info: info
    };
  }
  var existing = prop.expression;
  if (existing && existing.length > 0 && existing.indexOf(EXPR_MARKER) !== 0) {
    warnings.push(sel.label + ": skipped (it already has another expression - remove it first to replace it)");
    return {
      segments: 0,
      warnings: warnings,
      info: info
    };
  }
  for (var i = 0; i < sel.segments.length; i++) {
    linearizeSegment(prop, sel.segments[i]);
  }

  // All keyframes selected → the expression applies to every segment (survives moved/added keys).
  var allSelected = sel.keys.length === prop.numKeys;
  var segsLiteral = allSelected ? "null" : "[" + sel.segments.join(", ") + "]";

  // split/join rather than replace(), so "$" characters in the template are not interpreted.
  prop.expression = template.split(EXPR_SEGMENTS_TOKEN).join(segsLiteral);
  try {
    prop.expressionEnabled = true;
  } catch (e) {}
  var err = "";
  try {
    err = prop.expressionError;
  } catch (e) {}
  if (err && err.length > 0) {
    warnings.push(sel.label + ": expression error - " + err);
  }
  if (!allSelected) {
    info.push(sel.label + ": expression locked to segments starting at key " + sel.segments.join(", ") + " - Apply again if you add keyframes before them");
  }
  return {
    segments: sel.segments.length,
    warnings: warnings,
    info: info
  };
};

function _typeof(o) { "@babel/helpers - typeof"; return _typeof = "function" == typeof Symbol && "symbol" == typeof Symbol.iterator ? function (o) { return typeof o; } : function (o) { return o && "function" == typeof Symbol && o.constructor === Symbol && o !== Symbol.prototype ? "symbol" : typeof o; }, _typeof(o); }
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
var finite = function finite(v) {
  return typeof v === "number" && isFinite(v);
};
var knotsError = function knotsError(list, name) {
  if (!(list instanceof Array)) return name + " is not an array";
  var knots = list;
  if (knots.length < 2) return name + " needs at least 2 knots (start and end)";
  if (knots.length > MAX_KNOTS) return name + " has too many knots (" + knots.length + ")";
  for (var i = 0; i < knots.length; i++) {
    var k = knots[i];
    if (!k || _typeof(k) !== "object") return name + "[" + i + "] is not an object";
    if (!finite(k.x) || !finite(k.y) || !finite(k.inSlope) || !finite(k.outSlope) || !finite(k.inInfluence) || !finite(k.outInfluence)) {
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
  if (!plan || _typeof(plan) !== "object") return MSG_BAKE_MISSING;
  var kind = plan.kind;
  var reason = null;
  if (plan.kind === "bezier") {
    var b = plan.bezier;
    if (!b || !finite(b.x1) || !finite(b.y1) || !finite(b.x2) || !finite(b.y2)) {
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
        if (!s || !finite(s.x) || !finite(s.y)) {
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
 * PICK: read the easing of the selected keyframes back into a cubic-bezier, so an existing
 * animation can be edited in the panel and applied again (the inverse of Bake for Bézier).
 *
 * The first property (in selection order) with a pair of consecutive selected keyframes is read:
 * its first segment k -> k+1, from the out ease of k and the in ease of k+1.
 *  - 1D / spatial (Position, Anchor Point) / Color: the single ease vs. the value change (path length
 *    for spatial properties).
 *  - Multi-dimensional non-spatial (Scale ...): the dimension that changes the most.
 *  - LINEAR sides read as a straight line; HOLD cannot be expressed as a curve.
 *
 * ES3 note: this file compiles to ExtendScript -> for-loops only, ASCII strings.
 */

var fail = function fail(message) {
  return {
    status: "error",
    message: message,
    bezier: null,
    source: ""
  };
};
var easeAt = function easeAt(list, d) {
  return list && list[d] ? list[d] : list[0];
};
var readSelectedEase = function readSelectedEase() {
  try {
    var comp = getActiveComp(true);
    if (!comp) return fail("No active composition. Open a composition, then select 2 keyframes.");
    var sel = collectSelection(comp);
    if (sel.length === 0) return fail("No keyframes selected. Select 2 consecutive keyframes to pick their curve.");
    var reason = "Select 2 CONSECUTIVE keyframes on the same property to pick their curve.";
    for (var i = 0; i < sel.length; i++) {
      var s = sel[i];
      if (s.segments.length === 0) continue;
      if (!isBakeable(s.prop)) {
        reason = s.label + ": this property type has no speed / influence easing to read.";
        continue;
      }
      var prop = s.prop;
      var k1 = s.segments[0];
      var k2 = k1 + 1;
      var outType = prop.keyOutInterpolationType(k1);
      var inType = prop.keyInInterpolationType(k2);
      if (outType === KeyframeInterpolationType.HOLD) {
        reason = s.label + ": keyframe " + k1 + " is a HOLD keyframe (no curve to read).";
        continue;
      }
      var snap = readSegment(prop, k1);
      if (snap.still) {
        reason = s.label + ": keyframes " + k1 + " and " + k2 + " have the same value (no curve to read).";
        continue;
      }
      // The dimension that changes the most (one ease for spatial / Color).
      var d = 0;
      for (var j = 1; j < snap.deltas.length; j++) {
        if (Math.abs(snap.deltas[j]) > Math.abs(snap.deltas[d])) d = j;
      }
      var outE = easeAt(prop.keyOutTemporalEase(k1), d);
      var inE = easeAt(prop.keyInTemporalEase(k2), d);
      var outLinear = outType === KeyframeInterpolationType.LINEAR;
      var inLinear = inType === KeyframeInterpolationType.LINEAR;
      var b = void 0;
      if (outLinear && inLinear) {
        b = {
          x1: 0,
          y1: 0,
          x2: 1,
          y2: 1
        };
      } else {
        b = segmentEaseToBezier({
          out: {
            speed: outE.speed,
            influence: outE.influence
          },
          "in": {
            speed: inE.speed,
            influence: inE.influence
          }
        }, snap.deltas[d], snap.duration);
        if (outLinear) {
          b.x1 = 1 / 3;
          b.y1 = 1 / 3;
        }
        if (inLinear) {
          b.x2 = 2 / 3;
          b.y2 = 2 / 3;
        }
      }
      if (!isFinite(b.x1) || !isFinite(b.y1) || !isFinite(b.x2) || !isFinite(b.y2)) {
        reason = s.label + ": the keyframe easing could not be read.";
        continue;
      }
      return {
        status: "ok",
        message: "",
        bezier: b,
        source: s.label + " (keys " + k1 + "-" + k2 + ")"
      };
    }
    return fail(reason);
  } catch (e) {
    return fail("Could not read the keyframes: " + String(e));
  }
};

/**
 * Public ExtendScript API of the KyoushviCurve panel.
 * Called from the panel via evalTS("getSelectionInfo") / evalTS("applyCurve", request).
 *
 * Every function ALWAYS returns a result object (never throws),
 * so the panel can show a clear status.
 */

var MSG_NO_COMP = "No active composition. Open a composition, then select keyframes in the timeline.";
var MSG_NO_KEYS = "No keyframes selected. Select at least 2 consecutive keyframes in the timeline.";
var MSG_NO_SEGMENTS = "The selected keyframes do not form a segment. Select at least 2 CONSECUTIVE keyframes on the same property.";
var errorResult = function errorResult(message, details) {
  return {
    status: "error",
    message: message,
    propertiesApplied: 0,
    segmentsApplied: 0,
    details: details || []
  };
};

/**
 * Dispatch Bake by plan kind (already validated by bakePlanError):
 *  bezier → 2 exact keyframes (P1); knots → a keyframe at every knot (Elastic/Bounce);
 *  hold → a HOLD keyframe per jump (Steps).
 */
var bakeWithPlan = function bakeWithPlan(sel, plan) {
  if (plan.kind === "knots") {
    return bakeKnots(sel, {
      knots: plan.knots,
      spatialKnots: plan.spatialKnots
    });
  }
  if (plan.kind === "hold") return bakeHold(sel, plan.steps);
  return bakeBezier(sel, plan.bezier);
};
var getSelectionInfo = function getSelectionInfo() {
  var info = {
    hasComp: false,
    compName: "",
    properties: 0,
    keyframes: 0,
    segments: 0
  };
  try {
    var comp = getActiveComp();
    if (!comp) return info;
    info.hasComp = true;
    info.compName = comp.name;
    var sel = collectSelection(comp);
    for (var i = 0; i < sel.length; i++) {
      info.properties++;
      info.keyframes += sel[i].keys.length;
      info.segments += sel[i].segments.length;
    }
  } catch (e) {}
  return info;
};
var applyCurve = function applyCurve(req) {
  try {
    var comp = getActiveComp(true);
    if (!comp) return errorResult(MSG_NO_COMP);
    var selection = collectSelection(comp);
    if (selection.length === 0) return errorResult(MSG_NO_KEYS);
    var targets = [];
    var warnings = [];
    var info = [];
    for (var i = 0; i < selection.length; i++) {
      if (selection[i].segments.length > 0) targets.push(selection[i]);else info.push(selection[i].label + ": only 1 keyframe / not consecutive - skipped");
    }
    if (targets.length === 0) return errorResult(MSG_NO_SEGMENTS, info);
    if (req.mode !== "bake" && req.mode !== "expression") {
      return errorResult("Unknown mode: " + String(req.mode) + ".");
    }
    if (req.mode === "expression" && (!req.expression || req.expression.length === 0)) {
      return errorResult("Empty expression - the engine did not produce an expression.");
    }
    // The Bake plan is validated BEFORE the undo group opens → an error leaves no trace in AE.
    var planError = req.mode === "bake" ? bakePlanError(req.bake) : null;
    if (planError) return errorResult(planError);
    var propsDone = 0;
    var segsDone = 0;
    var undoName = "KyoushviCurve: " + (req.mode === "bake" ? "Bake " : "Expression ") + req.label;
    app.beginUndoGroup(undoName);
    try {
      for (var _i = 0; _i < targets.length; _i++) {
        var outcome = void 0;
        try {
          outcome = req.mode === "bake" && req.bake ? bakeWithPlan(targets[_i], req.bake) : applyExpressionMode(targets[_i], req.expression);
        } catch (err) {
          // One failing property must not stop the others.
          outcome = {
            segments: 0,
            warnings: [targets[_i].label + ": failed - " + String(err)],
            info: []
          };
        }
        if (outcome.segments > 0) {
          propsDone++;
          segsDone += outcome.segments;
        }
        for (var w = 0; w < outcome.warnings.length; w++) warnings.push(outcome.warnings[w]);
        for (var n = 0; n < outcome.info.length; n++) info.push(outcome.info[n]);
      }
    } finally {
      app.endUndoGroup();
    }
    var details = [];
    for (var _i2 = 0; _i2 < warnings.length; _i2++) details.push(warnings[_i2]);
    for (var _i3 = 0; _i3 < info.length; _i3++) details.push(info[_i3]);
    if (segsDone === 0) {
      return errorResult("Nothing could be applied.", details);
    }
    var modeLabel = req.mode === "bake" ? "Bake" : "Expression";
    var message = modeLabel + " done: " + segsDone + " segment(s) on " + propsDone + " property(ies).";
    return {
      status: warnings.length > 0 ? "warning" : "success",
      message: message,
      propertiesApplied: propsDone,
      segmentsApplied: segsDone,
      details: details
    };
  } catch (err) {
    return errorResult("Unexpected error in After Effects: " + String(err));
  }
};

var aeft = /*#__PURE__*/__objectFreeze({
  __proto__: null,
  applyCurve: applyCurve,
  getSelectionInfo: getSelectionInfo,
  readSelectedEase: readSelectedEase
});

var host = typeof $ !== "undefined" ? $ : window;
host[ns] = aeft;
})(this);