/* Draws the maps on a canvas inside Leaflet. All shapes are whole pixels at zoom 18, measured from OL.origin. */
const OL = (() => {
  const store = Object.create(null),
    waiting = Object.create(null),
    scripts = new WeakMap();
  let origin;
  const from = document.currentScript.src;
  const base = from ? new URL("../data/", from).href : "data/";
  const release = document.documentElement.dataset.release;
  const failedLoads = new Map();
  let active = false;
  function showReleaseStatus() {
    const status = release && document.getElementById("release-status");
    if (!status) return;
    status.toggleAttribute("data-failed", failedLoads.size > 0);
    status.hidden = active && !failedLoads.size;
    if (failedLoads.size) {
      status.querySelector("span").textContent = [...failedLoads.values()].includes("version")
        ? "The data version doesn’t match this page. To load the matching figures,"
        : "Some data couldn’t load. Check your connection or";
    }
  }
  function releaseStarting() {
    active = true;
    showReleaseStatus();
  }
  const releaseReady = releaseStarting;
  function finish(request, error, value, kind = "load") {
    if (waiting[request.name] !== request) return;
    delete waiting[request.name];
    clearTimeout(request.timer);
    if (error) {
      request.script.remove();
      failedLoads.set(request.name, kind);
    } else {
      failedLoads.delete(request.name);
    }
    showReleaseStatus();
    request.listeners.forEach((w) => (error ? w.fail(error) : w.done(value)));
  }
  function data(name, value, version) {
    const request = scripts.get(document.currentScript);
    // Only the expected script may register a hosted release. Bundles remain self-contained.
    if (request && waiting[request.name] !== request) return;
    if ((release && (!request || version !== release)) || (request && request.name !== name)) {
      if (request)
        finish(
          request,
          new Error(`Wrong data release or registration: ${request.name}`),
          undefined,
          release && version && version !== release ? "version" : "load",
        );
      return;
    }
    store[name] = value;
    if (value?.origin) origin = value.origin;
    if (request) finish(request, null, value);
  }
  function load(name, folder = "") {
    if (Object.hasOwn(store, name)) return Promise.resolve(store[name]);
    return new Promise((done, fail) => {
      if (waiting[name]) return waiting[name].listeners.push({ done, fail });
      const script = document.createElement("script");
      const request = { name, script, listeners: [{ done, fail }] };
      waiting[name] = request;
      scripts.set(script, request);
      const error = () => finish(request, new Error(`Could not load ${name}. Reload the page to get the current release.`));
      script.src = `${base}${folder}${name}.js`;
      script.onerror = error;
      script.onload = error; // A successful HTTP response must also register the expected data.
      request.timer = setTimeout(error, 30000);
      document.head.append(script);
    });
  }

  // ---------- geometry ----------
  const digits = Object.fromEntries(
    [..."ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"].map((c, i) => [c, i]),
  );
  function decode(text) {
    let x = 0,
      y = 0;
    return text
      ? text.split(" ").map((part) => {
          const points = [];
          let value = 0,
            shift = 0,
            first = null;
          for (const c of part) {
            const d = digits[c];
            value += (d & 31) * 2 ** shift;
            if (d & 32) {
              shift += 5;
              continue;
            }
            const n = value % 2 ? -(value - 1) / 2 : value / 2;
            value = shift = 0;
            if (first === null) first = n;
            else {
              x += first;
              y += n;
              points.push([x, y]);
              first = null;
            }
          }
          return points;
        })
      : [];
  }
  function path(lines, closed) {
    const p = new Path2D();
    for (const line of lines) {
      line.forEach(([x, y], i) => (i ? p.lineTo(x, y) : p.moveTo(x, y)));
      if (closed) p.closePath();
    }
    return p;
  }
  function bounds(lines) {
    let a = Infinity,
      b = Infinity,
      c = -Infinity,
      d = -Infinity;
    for (const line of lines)
      for (const [x, y] of line) {
        a = Math.min(a, x);
        b = Math.min(b, y);
        c = Math.max(c, x);
        d = Math.max(d, y);
      }
    return [a, b, c, d];
  }
  function contains(shape, x, y) {
    const [a, b, c, d] = shape.box;
    if (x < a || x > c || y < b || y > d) return false;
    let inside = false;
    for (const ring of shape.rings) {
      for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
        const [xi, yi] = ring[i],
          [xj, yj] = ring[j];
        if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
      }
    }
    return inside;
  }
  const prepare = (item) => {
    item.rings = decode(item.g);
    item.path = path(item.rings, true);
    item.box = bounds(item.rings);
  };
  const toLatLng = (x, y) => L.CRS.EPSG3857.pointToLatLng(L.point(x + origin[0], y + origin[1]), 18);
  const toLocal = (latlng) => {
    const p = L.CRS.EPSG3857.latLngToPoint(latlng, 18);
    return [p.x - origin[0], p.y - origin[1]];
  };
  const boxBounds = ([a, b, c, d]) => L.latLngBounds(toLatLng(a, b), toLatLng(c, d));

  // ---------- drawing ----------
  const COLOURS = {
    land: "#eceeec",
    cityLand: "#f3f4f3",
    water: "#c9dae1",
    park: "#d3dfca",
    parkText: "#48633f",
    ink: "#22282c",
    soft: "#4d575c",
    bands: ["#ecd98c", "#7fb3b5", "#235a78"],
  };
  const mix = (hex, t) =>
    "#" +
    [1, 3, 5]
      .map((i) =>
        Math.round(parseInt(hex.slice(i, i + 2), 16) * (1 - t) + 255 * t)
          .toString(16)
          .padStart(2, "0"),
      )
      .join("");
  const STREETS_FROM = 13.6; // the zoom at which the city map starts to show streets
  const geo = {};
  const once = (key, text, closed) => (geo[key] = geo[key] || path(decode(text), closed));

  const Layer = L.Renderer.extend({
    options: { padding: 0.3 },
    initialize(view, namesOnly) {
      this.view = view;
      this.namesOnly = namesOnly;
      L.Renderer.prototype.initialize.call(this, namesOnly ? { pane: "names" } : {});
    },
    _initContainer() {
      this._container = document.createElement("canvas");
      this._ctx = this._container.getContext("2d");
    },
    _destroyContainer() {
      this._container.remove();
      delete this._container;
      delete this._ctx;
    },
    _updatePaths() {},
    _update() {
      if (this._map._animatingZoom && this._bounds) return;
      L.Renderer.prototype._update.call(this);
      const b = this._bounds,
        size = b.getSize(),
        ratio = Math.min(window.devicePixelRatio || 1, 2),
        c = this._container;
      L.DomUtil.setPosition(c, b.min);
      c.width = ratio * size.x;
      c.height = ratio * size.y;
      c.style.width = `${size.x}px`;
      c.style.height = `${size.y}px`;
      const zoom = this._map.getZoom(),
        scale = 2 ** (zoom - 18),
        corner = this._map.getPixelOrigin(),
        [ox, oy] = origin;
      const dx = ox * scale - corner.x - b.min.x,
        dy = oy * scale - corner.y - b.min.y;
      draw(this._ctx, this.view, { zoom, scale, ratio, dx, dy, w: size.x, h: size.y }, this.namesOnly);
      this.fire("update");
    },
    redraw() {
      if (this._map) this._update();
    },
  });

  function draw(ctx, view, m, namesOnly) {
    if (namesOnly) {
      ctx.setTransform(m.ratio, 0, 0, m.ratio, 0, 0);
      ctx.clearRect(0, 0, m.w, m.h);
      return labels(ctx, view, m, view.kind !== "city" || m.zoom >= STREETS_FROM);
    }
    const { core, path: from } = view.at,
      st = store[`${from}streets`],
      S = m.scale;
    const near = view.kind !== "city" || m.zoom >= STREETS_FROM;
    ctx.setTransform(m.ratio, 0, 0, m.ratio, 0, 0);
    ctx.fillStyle = COLOURS.water;
    ctx.fillRect(0, 0, m.w, m.h);
    ctx.setTransform(m.ratio * S, 0, 0, m.ratio * S, m.ratio * m.dx, m.ratio * m.dy);
    ctx.lineJoin = ctx.lineCap = "round";
    const fill = (p, c) => {
      ctx.fillStyle = c;
      ctx.fill(p, "evenodd");
    };
    const line = (p, c, px, alpha = 1) => {
      ctx.globalAlpha = alpha;
      ctx.strokeStyle = c;
      ctx.lineWidth = px / S;
      ctx.stroke(p);
      ctx.globalAlpha = 1;
    };
    const visible = ([a, b, c, d]) => c * S + m.dx > 0 && a * S + m.dx < m.w && d * S + m.dy > 0 && b * S + m.dy < m.h;
    fill(once(`${from}land`, core.land, true), view.kind === "city" ? COLOURS.cityLand : COLOURS.land);

    if (view.kind === "city" && !near) {
      if (view.fine)
        core.areas.forEach((a) => {
          const c = view.colour(a);
          fill(a.path, c);
          line(a.path, c, 0.6);
        });
      if (view.fine) core.areas.forEach((a) => line(a.path, "#fff", 0.6, 0.75));
      else
        core.wards.forEach((w) => {
          fill(w.path, view.colour(w));
          line(w.path, "#fff", 1.3);
        });
    }
    if (near && view.colour) {
      (view.fine === false ? core.wards : core.areas)
        .filter((a) => visible(a.box))
        .forEach((a) => {
          const c = view.kind === "area" ? mix(view.colour(a), 0.35) : view.colour(a);
          fill(a.path, c);
          line(a.path, "#fff", 1);
        });
    }
    const chosen = (view.selected || []).map((s) => ({ ...s, area: core.areas[s.i] }));
    if (st && near) {
      const tint = view.colour ? 0.55 : 1;
      if (view.kind !== "city") {
        ctx.globalAlpha = tint;
        fill(once(`${from}parks`, st.parks, true), COLOURS.park);
        ctx.globalAlpha = 1;
      }
      fill(once(`${from}lakes`, st.water, true), COLOURS.water);
      if (!view.colour) chosen.forEach((s) => fill(s.area.path, mix(s.colour, 0.74)));
      const z = m.zoom,
        wide = Math.max(0.4, 2 ** ((z - 15.5) * 0.8));
      if (z >= 14) line(once(`${from}minor`, st.minor), "#fff", 5 * wide, 0.8);
      line(once(`${from}mid`, st.mid), "#fff", 9 * wide);
      line(once(`${from}main`, st.main), "#fff", 13 * wide);
      if (z >= 16.4) {
        core.areas.forEach((a, i) => {
          if (visible(a.box) && !chosen.some((s) => s.i === i)) {
            const homes = store[a.c];
            if (homes) {
              const tintHomes = view.colour && view.fine !== false;
              fill(homePath(a.c, homes), tintHomes ? mix(view.colour(a), -0.18) : "#c2c8c7");
            } else if (view.wants) view.wants(a.c);
          }
        });
      }
    } else if (!view.colour) chosen.forEach((s) => fill(s.area.path, mix(s.colour, 0.74)));
    if (view.outlined) core.areas.filter(view.outlined).forEach((a) => line(a.path, COLOURS.ink, near ? 2.5 : 1.3));
    chosen.forEach((s) => {
      if (store[s.area.c] && m.zoom >= 14) fill(homePath(s.area.c, store[s.area.c]), view.colour ? COLOURS.ink : s.colour);
      line(s.area.path, "#fff", 7, 0.9);
      line(s.area.path, view.colour ? COLOURS.ink : s.colour, 3.5);
    });
    if (view.ring) {
      line(view.ring.path, "#fff", 6);
      line(view.ring.path, COLOURS.ink, 2.5);
    }
    ctx.setTransform(m.ratio, 0, 0, m.ratio, 0, 0);
    if (!view.namesOnTop) labels(ctx, view, m, near);
  }
  const homePath = (code, text) => once(`homes-${code}`, text, true);

  function labels(ctx, view, m, near) {
    const { core } = view.at,
      st = store[`${view.at.path}streets`],
      taken = [],
      S = m.scale;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.lineJoin = "round";
    const put = (
      text,
      x,
      y,
      { size = 15, weight = 500, colour = COLOURS.soft, halo = "#fff", angle = 0, room = 0, gap = 5 } = {},
    ) => {
      const px = x * S + m.dx,
        py = y * S + m.dy;
      if (px < 0 || py < 0 || px > m.w || py > m.h) return false;
      ctx.font = `${weight} ${size}px Cabin, sans-serif`;
      const w = ctx.measureText(text).width;
      if (room && room * S < w * 0.92) return false;
      const r = (angle * Math.PI) / 180,
        hw = (Math.abs(Math.cos(r)) * w + Math.abs(Math.sin(r)) * size) / 2 + gap,
        hh = (Math.abs(Math.sin(r)) * w + Math.abs(Math.cos(r)) * size) / 2 + gap;
      const box = [px - hw, py - hh, px + hw, py + hh];
      if (taken.some((t) => box[0] < t[2] && box[2] > t[0] && box[1] < t[3] && box[3] > t[1])) return false;
      taken.push(box);
      ctx.save();
      ctx.translate(px, py);
      ctx.rotate(r);
      ctx.strokeStyle = halo;
      ctx.lineWidth = 4;
      ctx.strokeText(text, 0, 0);
      ctx.fillStyle = colour;
      ctx.fillText(text, 0, 0);
      ctx.restore();
      return true;
    };
    if (view.kind === "city" && !near) {
      const first = [
        "City centre",
        "Speke",
        "Anfield",
        "Childwall",
        "Croxteth",
        "Walton",
        "Allerton",
        "Garston",
        "Toxteth",
        "West Derby",
        "Wavertree",
        "Woolton",
        "Kirkdale",
        "Norris Green",
        "Aigburth",
        "Southport",
        "Bootle",
        "Formby",
        "Maghull",
        "Crosby",
        "Ainsdale",
        "Netherton",
        "Churchtown",
        "Hightown",
      ];
      const most = m.zoom < 11.2 ? 6 : m.zoom < 12.2 ? 9 : 99;
      const order = [...core.places]
        .sort((a, b) => (first.indexOf(a[0]) + 1 || 99) - (first.indexOf(b[0]) + 1 || 99))
        .slice(0, most);
      order.forEach(([t, x, y]) => put(t, x, y, { size: m.zoom < 11 ? 14 : 16, weight: 600, colour: COLOURS.ink, gap: 7 }));
      return;
    }
    if (!st) return;
    (view.names || []).forEach((name) => {
      const options = st.labels.filter((l) => st.names[l[0]] === name);
      const home = view.selected ? core.areas[view.selected[0].i].box : [0, 0, 0, 0],
        cx = (home[0] + home[2]) / 2,
        cy = (home[1] + home[3]) / 2;
      options.sort((a, b) => Math.hypot(a[2] - cx, a[3] - cy) - Math.hypot(b[2] - cx, b[3] - cy));
      for (const size of [16, 14, 12])
        if (options.some((l) => put(name, l[2], l[3], { size, weight: 700, colour: COLOURS.ink, angle: l[4], room: l[5] })))
          break;
    });
    const z = m.zoom,
      seen = {};
    st.marks.forEach(([t, kind, x, y]) => {
      if (kind === "station" ? z < 15.2 : kind === "hospital" ? z < 15.5 : z < 14) return;
      put(
        kind === "station" ? `${t} station` : t,
        x,
        y,
        kind === "park"
          ? { colour: COLOURS.parkText, halo: view.colour ? "#fff" : COLOURS.park }
          : { halo: view.colour ? "#fff" : COLOURS.land },
      );
    });
    const allow = z >= 16.4 ? 2 : z >= 15 ? 1 : 0;
    st.labels.forEach(([n, kind, x, y, angle, room]) => {
      if (kind > allow || (view.names || []).includes(st.names[n])) return;
      const spots = (seen[n] = seen[n] || []);
      if (spots.some((s) => Math.hypot(s[0] - x, s[1] - y) * S < 420)) return;
      if (put(st.names[n], x, y, { size: kind === 2 ? 12.5 : 14, angle, room, gap: 9 })) spots.push([x, y]);
    });
  }

  // A still map for the share picture.
  function picture(view, [a, b, c, d], w, h, ratio = 2) {
    const canvas = document.createElement("canvas"),
      scale = Math.min((w - 60) / (c - a), (h - 40) / (d - b), 2 ** -1.75);
    canvas.width = w * ratio;
    canvas.height = h * ratio;
    draw(canvas.getContext("2d"), view, {
      zoom: 18 + Math.log2(scale),
      scale,
      ratio,
      dx: w / 2 - ((a + c) / 2) * scale,
      dy: h / 2 - ((b + d) / 2) * scale,
      w,
      h,
    });
    return canvas;
  }

  function create(el, view, { box, pad = [20, 20], padLeft = 0, low = 0, max = 17, wheel = false } = {}) {
    const map = L.map(el, {
      zoomControl: false,
      attributionControl: false,
      zoomSnap: 0.25,
      zoomDelta: 0.75,
      minZoom: 10,
      maxZoom: 18,
      scrollWheelZoom: wheel,
      dragging: !L.Browser.mobile,
      maxBounds: boxBounds(view.at.core.box).pad(0.6),
      maxBoundsViscosity: 0.8,
      // A quick second tap can start a zoom just before a card link removes the map.
      // Finish mobile zooms synchronously so Leaflet never moves a removed pane.
      zoomAnimation: !L.Browser.mobile && !matchMedia("(prefers-reduced-motion: reduce)").matches,
    });
    L.control.zoom({ position: "topright", zoomInTitle: "Zoom in", zoomOutTitle: "Zoom out" }).addTo(map);
    L.control
      .attribution({ position: "bottomleft", prefix: false })
      .addAttribution('© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors')
      .addAttribution(`<a href="${sectionUrl("sources")}">Map credits</a>`)
      .addTo(map);
    const fit = () =>
      map.fitBounds(boxBounds(box()), {
        paddingTopLeft: [pad[0] + (innerWidth > 760 ? padLeft : 0), pad[1]],
        paddingBottomRight: [pad[0], pad[1] + low],
        maxZoom: max,
        animate: false,
      });
    fit();
    let queued = false;
    view.wants = (code) =>
      load(code, "homes/").then(
        () => {
          if (!queued) {
            queued = true;
            setTimeout(() => {
              queued = false;
              layer.redraw();
            }, 60);
          }
        },
        () => {},
      );
    const layer = new Layer(view).addTo(map);
    if (view.namesOnTop) {
      const pane = map.createPane("names"); // place names, over any circles
      pane.style.zIndex = 450;
      pane.style.pointerEvents = "none";
      const names = new Layer(view, true).addTo(map);
      layer.on("update", () => names.redraw());
    }
    map.on("click", () => map.scrollWheelZoom.enable());
    map.on("mouseout", () => {
      if (!wheel) map.scrollWheelZoom.disable();
    });
    return { map, layer, fit };
  }

  return {
    data,
    load,
    store,
    releaseStarting,
    releaseReady,
    prepare,
    contains,
    toLocal,
    toLatLng,
    bounds,
    create,
    picture,
    COLOURS,
    STREETS_FROM,
  };
})();
