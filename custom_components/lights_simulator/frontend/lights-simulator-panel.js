// Lights Simulator — sidebar panel (tabs Status, History, Time windows, Lights, Profiles, Rhythm, Entities, Backup).

const DOMAIN = "lights_simulator";
const TABS = [
  ["status", "Status"],
  ["history", "History"],
  ["windows", "Time windows"],
  ["lights", "Lights"],
  ["profiles", "Profiles"],
  ["rhythm", "Rhythm"],
  ["entities", "Entities"],
  ["backup", "Backup"],
];
const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const MODES = [["off", "Off"], ["auto", "Auto"], ["forced", "Forced"]];
const BOUNDARIES = [["sun", "Sun"], ["fixed", "Fixed time"], ["lux", "Brightness"]];
const TRIGGERS = [["alarm", "Alarm or switch"], ["people", "People"], ["either", "Either one"]];
const ALARM_STATES = [
  ["armed_away", "Armed away"],
  ["armed_night", "Armed night"],
  ["armed_home", "Armed home"],
  ["armed_vacation", "Armed vacation"],
  ["armed_custom_bypass", "Armed custom bypass"],
];
const PERIODS = [["full", "Whole window"], ["custom", "Custom"], ["off", "Off"]];
const REFS = [["start", "Start of the window"], ["end", "End of the window"], ["time", "Fixed time"]];
const PROFILES_MAX = 10;
const IF_LIT = [
  ["other", "Leave it off and try again later", "Default. A light on in broad daylight fools nobody."],
  ["anyway", "Turn it on anyway", "The sensor is for information only."],
  ["action", "Run an action instead", "For example, close the blinds in the room."],
];

const esc = (v) =>
  String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const clockTime = (iso) => {
  try {
    return new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  } catch (e) {
    return "";
  }
};
const durationText = (seconds) => {
  const min = Math.round(seconds / 60);
  if (min < 1) return "< 1 min";
  return min < 60 ? `${min} min` : `${Math.floor(min / 60)} h ${String(min % 60).padStart(2, "0")} min`;
};
const readable = (v) =>
  typeof v === "string" && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(v) ? shortDate(v) : v;
const shortDate = (iso) => {
  try {
    return new Date(iso).toLocaleString("en-GB", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
  } catch (e) {
    return iso;
  }
};

class LightsSimulatorPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._tab = "status";
    this._data = null;
    this._light = null;
    this._profile = null;
    this._preview = null;
    this._history = null;
    this._message = null;
    this._error = null;
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._load();
  }

  set narrow(v) { this._narrow = v; }
  set panel(v) { this._panel = v; }

  connectedCallback() {
    if (!this._listening) {
      this.shadowRoot.addEventListener("click", (e) => this._onClick(e));
      this.shadowRoot.addEventListener("change", (e) => this._onChange(e));
      for (const type of ["pointerover", "focusin"]) this.shadowRoot.addEventListener(type, (e) => this._showTip(e));
      for (const type of ["pointerout", "focusout"]) this.shadowRoot.addEventListener(type, () => this._hideTip());
      this._listening = true;
    }
    this._timer = setInterval(() => this._load(true), 20000);
    this._render();
  }

  disconnectedCallback() {
    clearInterval(this._timer);
  }

  async _ws(type, extra = {}) {
    return this._hass.callWS({ type: `${DOMAIN}/${type}`, ...extra });
  }

  async _load(silent = false) {
    if (!this._hass) return;
    try {
      this._data = await this._ws("state");
      this._error = null;
    } catch (err) {
      this._error = err.message || String(err);
    }
    if (this._tab === "history") {
      // At most once a minute, and not while a bar is being read
      if (!silent || Date.now() - (this._history?.loaded || 0) > 55000) await this._loadHistory();
      if (silent && this.shadowRoot.querySelector(".bar:hover, .bar:focus")) return;
    }
    const active = this.shadowRoot.activeElement;
    if (silent && active && ["INPUT", "SELECT", "TEXTAREA"].includes(active.tagName)) return;
    this._render();
  }

  _notify(text) {
    this._message = text;
    this._render();
    clearTimeout(this._messageTimer);
    this._messageTimer = setTimeout(() => {
      this._message = null;
      this._render();
    }, 4000);
  }

  async _afterReload(text) {
    this._notify(text);
    await new Promise((r) => setTimeout(r, 2500));
    await this._load();
  }

  // ------------------------------------------------------------ events

  async _onClick(e) {
    const target = e.target.closest("[data-action]");
    if (!target) return;
    const d = target.dataset;
    try {
      switch (d.action) {
        case "tab":
          this._tab = d.value;
          this._render();
          if (d.value === "history") {
            await this._loadHistory();
            this._render();
          }
          break;
        case "history-table":
          this._historyTable = !this._historyTable;
          this._render();
          break;
        case "mode":
          this._data = await this._ws("mode", { mode: d.value });
          this._render();
          break;
        case "choice":
          await this._save(d.section, d.key, d.value);
          break;
        case "toggle":
          await this._save(d.section, d.key, !this._value(d.section, d.key));
          break;
        case "day": {
          const days = new Set(this._value(d.section, "days") || []);
          const j = Number(d.value);
          days.has(j) ? days.delete(j) : days.add(j);
          await this._save(d.section, "days", [...days].sort());
          break;
        }
        case "list": {
          const list = new Set(this._value(d.section, d.key) || []);
          list.has(d.value) ? list.delete(d.value) : list.add(d.value);
          await this._save(d.section, d.key, [...list]);
          break;
        }
        case "light-open": {
          const existing = this._data.settings.lights.find((l) => l.id === d.value);
          this._light = existing
            ? JSON.parse(JSON.stringify(existing))
            : { entity_id: "", name: "", enabled: true, profile: this._data.settings.profiles[0].id, random_brightness: false, brightness_min: 40, brightness_max: 80, sensor: null, threshold: 50, if_lit: "other",
                lit_action: null, turn_off_if_lit: false, on_action: null, off_action: null, keep_on_return: false };
          this._render();
          break;
        }
        case "light-close":
          this._light = null;
          this._render();
          break;
        case "light-field":
          this._light[d.key] = d.value === "true" ? true : d.value === "false" ? false : d.value;
          this._render();
          break;
        case "light-save": {
          if (!this._light.entity_id || !this._light.name) {
            this._notify("Choose a light and give it a name.");
            return;
          }
          const res = await this._ws("light_save", { light: this._light });
          this._light = null;
          if (res.reloaded) await this._afterReload("Light saved, reloading…");
          else await this._load();
          break;
        }
        case "light-delete":
          if (!confirm(`Remove “${this._light.name}” from the simulator?`)) return;
          await this._ws("light_delete", { light_id: this._light.id });
          this._light = null;
          await this._afterReload("Light removed, reloading…");
          break;
        case "light-test":
          this._data = await this._ws("light_test", { light_id: d.value });
          this._notify("Light turned on for 2 minutes.");
          break;
        case "profile-open": {
          const existing = this._data.settings.profiles.find((p) => String(p.id) === d.value);
          const period = (from, to) => ({ mode: "full", from_ref: "start", from_offset: 0, from_time: from, to_ref: "end", to_offset: 0, to_time: to });
          this._profile = existing
            ? JSON.parse(JSON.stringify(existing))
            : { name: "", on_min: 20, on_max: 60, pause_min: 15, pause_max: 45, counts: true,
                evening: period("18:00", "22:00"), morning: period("06:00", "07:00") };
          await this._updatePreview();
          break;
        }
        case "profile-close":
          this._profile = null;
          this._render();
          break;
        case "profile-mode":
          this._profile[d.key].mode = d.value;
          await this._updatePreview();
          break;
        case "profile-save":
          if (!this._profile.name.trim()) {
            this._notify("Give the profile a name.");
            return;
          }
          this._data = await this._ws("profile_save", { profile: this._profile });
          this._profile = null;
          this._notify("Profile saved.");
          break;
        case "profile-delete":
          if (!confirm(`Delete the profile “${this._profile.name}”?`)) return;
          this._data = await this._ws("profile_delete", { profile_id: this._profile.id });
          this._profile = null;
          this._notify("Profile deleted.");
          break;
        case "backup-create": {
          const name = this.shadowRoot.getElementById("name-backup")?.value || "";
          this._data = await this._ws("backup_create", { name });
          this._notify("Backup created.");
          break;
        }
        case "backup-restore":
          if (!confirm("Replace the current configuration with this backup? The current configuration will be backed up first.")) return;
          await this._ws("backup_restore", { backup_id: d.value });
          await this._afterReload("Backup restored, reloading…");
          break;
        case "backup-delete":
          if (!confirm("Delete this backup?")) return;
          this._data = await this._ws("backup_delete", { backup_id: d.value });
          this._render();
          break;
        case "download": {
          const data = await this._ws("export", d.value ? { backup_id: d.value } : {});
          const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
          const link = document.createElement("a");
          link.href = URL.createObjectURL(blob);
          link.download = `lights_simulator_${(data.date || "").slice(0, 10)}.json`;
          link.click();
          URL.revokeObjectURL(link.href);
          break;
        }
        case "import":
          this.shadowRoot.getElementById("file")?.click();
          break;
      }
    } catch (err) {
      this._notify(`Error: ${err.message || err}`);
    }
  }

  async _onChange(e) {
    const el = e.target;
    const d = el.dataset;
    try {
      if (el.id === "file") {
        const file = el.files?.[0];
        if (!file) return;
        const data = JSON.parse(await file.text());
        el.value = "";
        if (!confirm(`Import “${file.name}”? The current configuration will be backed up first.`)) return;
        await this._ws("import", { data });
        await this._afterReload("Configuration imported, reloading…");
        return;
      }
      if (d.light) {
        let v = el.type === "checkbox" ? el.checked : el.value;
        if (v === "") v = null;
        else if (el.type === "number" || d.light === "profile") v = Number(v);
        this._light[d.light] = v;
        this._render();
        return;
      }
      if (d.profile) {
        const [part, key] = d.profile.split(".");
        const object = key ? this._profile[part] : this._profile;
        let v = el.type === "checkbox" ? el.checked : el.value;
        // A cleared number or time keeps its old value
        if (v !== "" || el.type === "text") object[key || part] = el.type === "number" ? Number(v) : el.type === "time" ? v.slice(0, 5) : v;
        await this._updatePreview();
        return;
      }
      if (d.section) {
        let v = el.value;
        if (v === "") v = null;
        else if (el.type === "number") v = Number(v);
        else if (el.type === "time") v = v.slice(0, 5);
        await this._save(d.section, d.key, v);
      }
    } catch (err) {
      this._notify(`Error: ${err.message || err}`);
    }
  }

  // Periods of the profile being edited, computed by the engine
  async _updatePreview() {
    this._render();
    const profile = JSON.stringify(this._profile);
    let preview;
    try {
      preview = await this._ws("profile_preview", { profile: JSON.parse(profile) });
    } catch (err) {
      preview = { evening: err.message || String(err), morning: "—" };
    }
    if (this._profile && JSON.stringify(this._profile) === profile) {
      this._preview = preview;
      this._render();
    }
  }

  _value(section, key) {
    const r = this._data?.settings || {};
    return section === "general" ? r[key] : (r[section] || {})[key];
  }

  async _save(section, key, value) {
    this._data = await this._ws("settings", { section, values: { [key]: value } });
    this._render();
  }

  // ------------------------------------------------------------ elements

  _entities(filter) {
    return Object.values(this._hass?.states || {})
      .filter(filter)
      .map((e) => [e.entity_id, e.attributes.friendly_name || e.entity_id])
      .sort((a, b) => a[1].localeCompare(b[1]));
  }

  _select(attrs, options, value, empty = "None") {
    const opts = [`<option value="">${esc(empty)}</option>`]
      .concat(options.map(([v, l]) => `<option value="${esc(v)}" ${v === value ? "selected" : ""}>${esc(l)}</option>`));
    if (value && !options.some(([v]) => v === value)) opts.push(`<option value="${esc(value)}" selected>${esc(value)} (not found)</option>`);
    return `<select ${attrs}>${opts.join("")}</select>`;
  }

  _segment(section, key, choice, value, label) {
    return `<div class="seg" role="group" aria-label="${esc(label)}">${choice
      .map(([v, l]) => `<button type="button" class="${v === value ? "on" : ""}" aria-pressed="${v === value}" data-action="choice" data-section="${section}" data-key="${key}" data-value="${v}">${esc(l)}</button>`)
      .join("")}</div>`;
  }

  _days(section, days) {
    return `<div class="chips" role="group" aria-label="Days">${DAYS.map((j, i) => {
      const on = (days || []).includes(i);
      return `<button type="button" class="chip ${on ? "on" : ""}" aria-pressed="${on}" data-action="day" data-section="${section}" data-value="${i}">${j}</button>`;
    }).join("")}</div>`;
  }

  _field(label, section, key, type, value, unit = "") {
    const id = `${section}-${key}`;
    return `<div class="row"><label for="${id}">${esc(label)}</label><span><input id="${id}" type="${type}" value="${esc(value ?? "")}" data-section="${section}" data-key="${key}">${unit ? ` ${esc(unit)}` : ""}</span></div>`;
  }

  _switch(label, section, key, value) {
    return `<div class="row"><span>${esc(label)}</span><button type="button" class="sw ${value ? "on" : ""}" role="switch" aria-checked="${!!value}" aria-label="${esc(label)}" data-action="toggle" data-section="${section}" data-key="${key}"><span></span></button></div>`;
  }

  _info(text) {
    return `<div class="info">${esc(text)}</div>`;
  }

  // ------------------------------------------------------------ tabs

  // Current outdoor brightness, for each time window that uses brightness as its condition
  _brightnessRows() {
    const { evening, morning } = this._data.settings;
    const row = (label, sensor, condition) => {
      const raw = this._hass.states[sensor]?.state;
      const lux = raw == null || raw.trim() === "" ? NaN : Number(raw);
      const text = !sensor
        ? "No sensor selected, the sun is used"
        : !Number.isFinite(lux)
          ? "Sensor not available, the sun is used"
          : `${lux < 10 ? Math.round(lux * 10) / 10 : Math.round(lux)} lx`;
      return `<div class="row"><span class="k">${label}</span><span>${text}${Number.isFinite(lux) ? ` <span class="k">· ${condition}</span>` : ""}</span></div>`;
    };
    return (evening.start_mode === "lux" ? row("Brightness (evening)", evening.lux_sensor, `starts below ${esc(evening.lux_threshold)} lx`) : "") +
      (morning.active && morning.end_mode === "lux" ? row("Brightness (morning)", morning.lux_sensor, `ends above ${esc(morning.lux_threshold)} lx`) : "");
  }

  _statusTab() {
    const i = this._data.snapshot;
    const pill = i.mode === "off" ? "gray" : i.active ? "orange" : "blue";
    const lights = i.lit_lights.length
      ? i.lit_lights.map((l) => `<div class="row"><span>${esc(l.name)}</span><span class="nowrap">until ${clockTime(l.end)} <span class="k">· ${l.remaining} min</span></span></div>`).join("")
      : `<p class="k">None at the moment.</p>`;
    const log = i.log.length
      ? i.log.slice(0, 12).map((j) => `<div class="row start"><span class="k clockTime">${clockTime(j.t)}</span><span>${esc(j.text)}</span></div>`).join("")
      : `<p class="k">Nothing yet.</p>`;
    const failures = Object.keys(i.failures || {});
    return `
      <section class="card">
        <h2>Status</h2>
        <div class="state"><span class="pill ${pill}">${esc(i.state)}</span></div>
        <div class="seg" role="group" aria-label="Mode">${MODES.map(([v, l]) => `<button type="button" class="${v === i.mode ? "on" : ""}" aria-pressed="${v === i.mode}" data-action="mode" data-value="${v}">${l}</button>`).join("")}</div>
        <div class="rows">
          <div class="row"><span class="k">House empty</span><span>${i.empty ? "Yes" : "No"}</span></div>
          <div class="row"><span class="k">In a time window</span><span>${i.in_window ? "Yes" : "No"}</span></div>
          <div class="row"><span class="k">Start</span><span>${esc(i.start)}</span></div>
          ${this._brightnessRows()}
          <div class="row"><span class="k">End time drawn for tonight</span><span>${esc(i.end_tonight || "—")}</span></div>
          <div class="row"><span class="k">Next action</span><span>${esc(i.next_at || "—")}</span></div>
          ${failures.length ? `<div class="row"><span class="k">Lights set aside</span><span>${esc(failures.join(", "))}</span></div>` : ""}
        </div>
      </section>
      <section class="card">
        <h2>Sun</h2>
        <div class="sun">
          ${[["sunrise", "Sunrise", i.sunrise], ["sunset", "Sunset", i.sunset]].map(([c, l, v]) => {
            const [day, tomorrow] = String(v || "—").split(" · ");
            return `<div class="sunbox ${c}"><div class="k">${l}</div><div class="big">${esc(day)}</div>${tomorrow ? `<div class="k">${esc(tomorrow)}</div>` : ""}</div>`;
          }).join("")}
        </div>
      </section>
      <section class="card"><h2>Lights turned on by the simulator</h2>${lights}</section>
      <section class="card">
        <h2>Display</h2>
        ${this._switch("Show in sidebar", "general", "show_in_sidebar", this._value("general", "show_in_sidebar") !== false)}
        <p class="k small">When hidden, the panel stays reachable from Settings → Devices &amp; services → Lights Simulator (the device's “Visit” link or the Configure button), from the Lovelace card (“Open settings” button) or at /lights-simulator.</p>
      </section>
      <section class="card"><h2>Log</h2>${log}</section>`;
  }

  _luxSensors() {
    return this._entities((e) => e.entity_id.startsWith("sensor.") && e.attributes.device_class === "illuminance");
  }

  _windowsTab() {
    const r = this._data.settings;
    const s = r.evening, m = r.morning;
    const lux = this._luxSensors();
    const i = this._data.snapshot;
    let start = "";
    if (s.start_mode === "sun") {
      start = this._field("Minutes after sunset (±)", "evening", "sunset_offset", "number", s.sunset_offset) +
        this._info(`Sunset today: ${i.sunset}`);
    } else if (s.start_mode === "fixed") {
      start = this._field("Start time", "evening", "start_time", "time", s.start_time);
    } else {
      start = `<div class="row"><label for="evening-lux">Outdoor light sensor</label>${this._select('id="evening-lux" data-section="evening" data-key="lux_sensor"', lux, s.lux_sensor, "Choose…")}</div>` +
        this._field("Start when brightness drops below", "evening", "lux_threshold", "number", s.lux_threshold, "lx") +
        this._field("For at least", "evening", "lux_duration", "number", s.lux_duration, "min") +
        this._field("Not before", "evening", "lux_not_before", "time", s.lux_not_before) +
        this._info(lux.length ? "If the sensor does not respond, the sun is used instead." : "No light sensor found: the sun is used instead.");
    }
    let end = "";
    if (m.end_mode === "sun") {
      end = this._field("Minutes after sunrise (±)", "morning", "sunrise_offset", "number", m.sunrise_offset) +
        this._info(`Sunrise today: ${i.sunrise}`);
    } else if (m.end_mode === "fixed") {
      end = this._field("End time", "morning", "end_time", "time", m.end_time);
    } else {
      end = `<div class="row"><label for="morning-lux">Outdoor light sensor</label>${this._select('id="morning-lux" data-section="morning" data-key="lux_sensor"', lux, m.lux_sensor, "Choose…")}</div>` +
        this._field("Stop when brightness rises above", "morning", "lux_threshold", "number", m.lux_threshold, "lx") +
        this._field("At the latest", "morning", "lux_latest", "time", m.lux_latest) +
        this._info(lux.length ? "If the sensor does not respond, the sun is used instead." : "No light sensor found: the sun is used instead.");
    }
    return `
      <section class="card">
        <h2>Evening window</h2>
        <p class="subtitle">Starts based on the sun, a set time or brightness; ends at a randomly drawn time.</p>
        <h3>Start</h3>${this._segment("evening", "start_mode", BOUNDARIES, s.start_mode, "Evening start")}${start}
        <h3>End</h3>
        ${this._field("Average time", "evening", "end", "time", s.end)}
        ${this._field("Variation (± min)", "evening", "variation", "number", s.variation)}
        <div class="row"><span>End time drawn for tonight</span><strong>${esc(i.end_tonight || "—")}</strong></div>
        <h3>Days</h3>${this._days("evening", s.days)}
      </section>
      <section class="card">
        <h2>Morning window</h2>
        <p class="subtitle">Starts at a randomly drawn time; ends based on the sun, a set time or brightness.</p>
        ${this._switch("Enable morning window", "morning", "active", m.active)}
        ${m.active ? `
          <h3>Start</h3>
          ${this._field("Average time", "morning", "start", "time", m.start)}
          ${this._field("Variation (± min)", "morning", "variation", "number", m.variation)}
          <div class="row"><span>Next start time drawn</span><strong>${esc(i.next_morning || "—")}</strong></div>
          ${this._info("If the drawn start is later than the end, that morning is skipped.")}
          <h3>End</h3>${this._segment("morning", "end_mode", BOUNDARIES, m.end_mode, "Morning end")}${end}
          <h3>Days</h3>${this._days("morning", m.days)}` : ""}
      </section>`;
  }

  _lights() {
    const rows = this._data.settings.lights.map((l) => {
      const state = this._hass.states[l.sensor];
      const lux = state && !isNaN(parseFloat(state.state)) ? `${Math.round(parseFloat(state.state))} lx` : "";
      const action = l.sensor ? (IF_LIT.find((s) => s[0] === l.if_lit) || IF_LIT[0])[1] : "—";
      return `<tr>
        <td><strong>${esc(l.name)}</strong><span class="ent">${esc(l.entity_id)}</span></td>
        <td><span class="tag ${l.enabled ? "yes" : "no"}">${l.enabled ? "Yes" : "No"}</span></td>
        <td>${esc(this._profileName(l.profile))}${l.random_brightness ? `<span class="ent">${esc(l.brightness_min)}–${esc(l.brightness_max)} % brightness</span>` : ""}</td>
        <td>${l.sensor ? esc(l.sensor) : "None"}${lux ? `<span class="ent">currently ${esc(lux)}</span>` : ""}</td>
        <td class="nowrap">${l.sensor ? `${esc(l.threshold)} lx` : "—"}</td>
        <td>${esc(action)}</td>
        <td class="nowrap">${l.keep_on_return ? "Keep on" : "—"}</td>
        <td class="actions"><button type="button" class="btn" data-action="light-test" data-value="${esc(l.id)}">Test</button><button type="button" class="btn" data-action="light-open" data-value="${esc(l.id)}">Edit</button></td>
      </tr>`;
    }).join("");
    return `
      <div class="intro-lights">
        <p>Each light has its own settings: a profile (tab “Profiles”), an optional light sensor and what to do when the room is already lit.</p>
        <button type="button" class="btn primary" data-action="light-open" data-value="">Add a light</button>
      </div>
      <section class="card large"><div class="scroll"><table>
        <thead><tr><th>Light</th><th>Used</th><th>Profile</th><th>Light sensor</th><th>Threshold</th><th>If the room is already lit</th><th>Coming home at night</th><th><span class="sr-only">Actions</span></th></tr></thead>
        <tbody>${rows || `<tr><td colspan="8" class="k">No lights.</td></tr>`}</tbody>
      </table></div></section>`;
  }

  _profileName(id) {
    return this._data.settings.profiles.find((p) => p.id === id)?.name ?? "—";
  }

  _range(profile, what) {
    const [min, max] = [profile[`${what}_min`], profile[`${what}_max`]];
    return min === max ? `${min} min` : `${min}–${max} min`;
  }

  _profilesTab() {
    const { profiles, lights } = this._data.settings;
    const previews = this._data.snapshot.profiles || {};
    const rows = profiles.map((p) => {
      const users = lights.filter((l) => l.profile === p.id).map((l) => l.name);
      const preview = previews[p.id] || {};
      return `<tr>
        <td><strong>${p.id} · ${esc(p.name)}</strong><span class="ent">${users.length ? esc(users.join(", ")) : "Not used"}</span></td>
        <td class="nowrap">${this._range(p, "on")}</td>
        <td class="nowrap">${this._range(p, "pause")}</td>
        <td>${esc(preview.evening || "—")}</td>
        <td>${esc(preview.morning || "—")}</td>
        <td><span class="tag ${p.counts ? "yes" : "no"}">${p.counts ? "Yes" : "No"}</span></td>
        <td class="actions"><button type="button" class="btn" data-action="profile-open" data-value="${p.id}" aria-label="Edit ${esc(p.name)}">Edit</button></td>
      </tr>`;
    }).join("");
    return `
      <div class="intro-lights">
        <p>A profile sets how long a light stays on, how long it then stays off, and when it takes part. Choose the profile of each light in the “Lights” tab.</p>
        ${profiles.length < PROFILES_MAX ? `<button type="button" class="btn primary" data-action="profile-open" data-value="">Add a profile</button>` : `<span class="k">Maximum of ${PROFILES_MAX} profiles reached</span>`}
      </div>
      <section class="card large"><div class="scroll"><table>
        <thead><tr><th>Profile</th><th>On</th><th>Pause</th><th>Evening</th><th>Morning</th><th>Counts toward the maximum</th><th><span class="sr-only">Actions</span></th></tr></thead>
        <tbody>${rows}</tbody>
      </table></div></section>`;
  }

  _periodFields(kind, title) {
    const c = this._profile[kind];
    const side = (name, label) => {
      const isTime = c[`${name}_ref`] === "time";
      const key = `${kind}.${name}`;
      return `<div class="row"><label for="p-${kind}-${name}">${label}</label><span class="point">
        <select id="p-${kind}-${name}" data-profile="${key}_ref">${REFS.map(([v, l]) => `<option value="${v}" ${v === c[`${name}_ref`] ? "selected" : ""}>${l}</option>`).join("")}</select>
        ${isTime
          ? `<input type="time" aria-label="${label}: time" data-profile="${key}_time" value="${esc(c[`${name}_time`])}">`
          : `<span class="nowrap"><input type="number" min="-720" max="720" aria-label="${label}: shift in minutes" data-profile="${key}_offset" value="${esc(c[`${name}_offset`])}"> min</span>`}
      </span></div>`;
    };
    return `<div class="dsec ${kind === "evening" ? "gray" : ""}">
      <h3>${title}</h3>
      <div class="seg" role="group" aria-label="${title}">${PERIODS.map(([v, l]) => `<button type="button" class="${v === c.mode ? "on" : ""}" aria-pressed="${v === c.mode}" data-action="profile-mode" data-key="${kind}" data-value="${v}">${l}</button>`).join("")}</div>
      ${c.mode === "custom" ? `${side("from", "From")}${side("to", "Until")}<div class="info">Negative minutes = earlier, positive = later. “Until” may be after the end of the window.</div>` : ""}
      <div class="row"><span class="k">Preview</span><strong>${esc(this._preview?.[kind] || "…")}</strong></div>
    </div>`;
  }

  _profileDialog() {
    const p = this._profile;
    const isNew = p.id === undefined;
    const title = isNew ? "Add a profile" : `Edit profile ${p.id}`;
    const used = !isNew && this._data.settings.lights.some((l) => l.profile === p.id);
    const number = (key, label) => `<div class="row"><label for="p-${key}">${label}</label><span><input id="p-${key}" type="number" min="1" max="1440" data-profile="${key}" value="${esc(p[key])}"> min</span></div>`;
    return `
      <div class="overlay">
        <div class="dialog" role="dialog" aria-modal="true" aria-label="${title}">
          <div class="dhead"><h2>${title}</h2><button type="button" class="close" aria-label="Close" data-action="profile-close">✕</button></div>
          <div class="dsec">
            <label class="field">Name<input type="text" maxlength="40" data-profile="name" value="${esc(p.name)}"></label>
            ${number("on_min", "Minimum on time")}${number("on_max", "Maximum on time")}
            ${number("pause_min", "Minimum pause")}${number("pause_max", "Maximum pause")}
            <label class="row"><span>Counts toward the maximum</span><input type="checkbox" data-profile="counts" ${p.counts ? "checked" : ""}></label>
            <div class="info">The maximum number of lights on at the same time is set in the “Rhythm” tab. Lights that do not count can always turn on.</div>
          </div>
          ${this._periodFields("evening", "Evening")}
          ${this._periodFields("morning", "Morning")}
          <div class="dfoot">
            ${isNew ? "<span></span>" : used ? `<span class="k small">In use, cannot be deleted</span>` : `<button type="button" class="btn danger" data-action="profile-delete">Delete profile</button>`}
            <span><button type="button" class="btn" data-action="profile-close">Cancel</button> <button type="button" class="btn primary" data-action="profile-save">Save</button></span>
          </div>
        </div>
      </div>`;
  }

  // Random brightness, only offered for lights that can be dimmed
  _brightnessFields(l, checkboxRow) {
    if (!l.entity_id) return "";
    const modes = this._hass.states[l.entity_id]?.attributes?.supported_color_modes || [];
    const dimmable = modes.some((m) => !["onoff", "unknown"].includes(m));
    if (!dimmable && !l.random_brightness) return `<div class="info">Random brightness is not available: this light cannot be dimmed.</div>`;
    const field = (key, label) => `<div class="row"><label for="${key}">${label}</label><span><input id="${key}" type="number" min="1" max="100" data-light="${key}" value="${esc(l[key])}"> %</span></div>`;
    return checkboxRow("random_brightness", "Random brightness each time it turns on") +
      (l.random_brightness ? field("brightness_min", "Minimum brightness") + field("brightness_max", "Maximum brightness") : "") +
      (l.random_brightness && !dimmable ? `<div class="info">This light currently reports that it cannot be dimmed; it is turned on normally.</div>` : "");
  }

  _lightDialog() {
    const l = this._light;
    const lightEntities = this._entities((e) => e.entity_id.startsWith("light."));
    const actions = this._entities((e) => /^(script|scene|automation)\./.test(e.entity_id));
    const state = this._hass.states[l.sensor];
    const lux = state && !isNaN(parseFloat(state.state)) ? parseFloat(state.state) : null;
    const profile = this._data.settings.profiles.find((p) => p.id === l.profile);
    const choice = IF_LIT.map(([v, title, detail]) => `
      <button type="button" class="opt ${l.if_lit === v ? "on" : ""}" aria-pressed="${l.if_lit === v}" data-action="light-field" data-key="if_lit" data-value="${v}">
        <span class="dot"></span><span><strong>${esc(title)}</strong><span class="ent">${esc(detail)}</span></span>
      </button>`).join("");
    const checkboxRow = (key, label) => `<label class="row"><span>${esc(label)}</span><input type="checkbox" data-light="${key}" ${l[key] ? "checked" : ""}></label>`;
    return `
      <div class="overlay">
        <div class="dialog" role="dialog" aria-modal="true" aria-label="${l.id ? "Edit light" : "Add a light"}">
          <div class="dhead"><h2>${l.id ? "Edit light" : "Add a light"}</h2><button type="button" class="close" aria-label="Close" data-action="light-close">✕</button></div>
          <div class="dsec">
            <h3>Light</h3>
            <label class="field">Light entity${this._select('data-light="entity_id"', lightEntities, l.entity_id, "Choose…")}</label>
            <label class="field">Display name (badge and log)<input type="text" data-light="name" value="${esc(l.name)}"></label>
            ${checkboxRow("enabled", "Used by the simulator")}
            <div class="row"><label for="light-profile">Profile</label><select id="light-profile" data-light="profile">${this._data.settings.profiles.map((p) => `<option value="${p.id}" ${p.id === l.profile ? "selected" : ""}>${p.id} · ${esc(p.name)}</option>`).join("")}</select></div>
            ${profile ? `<div class="info">On ${this._range(profile, "on")}, then off ${this._range(profile, "pause")}.</div>` : ""}
            ${this._brightnessFields(l, checkboxRow)}
          </div>
          <div class="dsec gray">
            <h3>Room brightness (optional)</h3>
            <label class="field">Light sensor${this._select('data-light="sensor"', this._luxSensors(), l.sensor, "None")}</label>
            ${l.sensor ? `
              <div class="row"><label for="threshold">Room counts as lit from</label><span><input id="threshold" type="number" data-light="threshold" value="${esc(l.threshold)}"> lx</span></div>
              ${lux !== null ? `<div class="row"><span>Right now</span><strong>${lux >= l.threshold ? "Lit" : "Dark"} (${Math.round(lux)} lx)</strong></div>` : ""}
              <p><strong>If the room is already lit when the light is due to turn on:</strong></p>${choice}
              ${l.if_lit === "action" ? `<label class="field">Action to run (script, scene or automation)${this._select('data-light="lit_action"', actions, l.lit_action, "Choose…")}</label>` : ""}
              ${checkboxRow("turn_off_if_lit", "Turn off early if the room becomes lit while the light is on")}` : `<div class="info">Without a sensor, the light always turns on when it is picked.</div>`}
          </div>
          <div class="dsec">
            <h3>Additional actions (optional)</h3>
            <label class="field">When the simulator turns this light on${this._select('data-light="on_action"', actions, l.on_action, "None")}</label>
            <label class="field">When the simulator turns it off${this._select('data-light="off_action"', actions, l.off_action, "None")}</label>
            ${checkboxRow("keep_on_return", "Keep on when coming home at night")}
          </div>
          <div class="dfoot">
            ${l.id ? `<button type="button" class="btn danger" data-action="light-delete">Remove light</button>` : "<span></span>"}
            <span><button type="button" class="btn" data-action="light-close">Cancel</button> <button type="button" class="btn primary" data-action="light-save">Save</button></span>
          </div>
        </div>
      </div>`;
  }

  _rhythmTab() {
    const r = this._data.settings;
    const rhythmCfg = r.rhythm;
    const own = new Set(this._data.entities.map((e) => e.entity_id));
    const rank = (id) => ["alarm_control_panel", "input_boolean", "switch", "binary_sensor"].indexOf(id.split(".")[0]);
    const alarms = this._entities((e) => rank(e.entity_id) >= 0 && !own.has(e.entity_id))
      .sort((a, b) => rank(a[0]) - rank(b[0]))
      .map(([id, name]) => [id, rank(id) ? `${name} (${id})` : name]);
    const isSwitch = rank(r.alarm || "") > 0;
    const people = this._entities((e) => e.entity_id.startsWith("person."));
    const withAlarm = r.trigger !== "people";
    const withPeople = r.trigger !== "alarm";
    return `
      <section class="card">
        <h2>Trigger (Auto mode)</h2>
        <p class="subtitle">The simulation runs during a time window while the house is empty.</p>
        <h3>The house is empty when…</h3>
        ${this._segment("general", "trigger", TRIGGERS, r.trigger, "Trigger")}
        ${withAlarm ? `
          <div class="row"><label for="alarm">Alarm or switch</label>${this._select('id="alarm" data-section="general" data-key="alarm"', alarms, r.alarm, "Choose…")}</div>
          ${isSwitch ? `<div class="k small">Counts as “away” when it is</div>${this._segment("general", "switch_away", [["on", "On"], ["off", "Off"]], r.switch_away, "Counts as away")}` : `
          <div class="k small">States that count as “away”</div>
          <div class="chips">${ALARM_STATES.map(([v, l]) => {
            const on = (r.away_states || []).includes(v);
            return `<button type="button" class="chip ${on ? "on" : ""}" aria-pressed="${on}" data-action="list" data-section="general" data-key="away_states" data-value="${v}">${l}</button>`;
          }).join("")}</div>
          <div class="info">If the alarm goes off, the simulation continues.</div>`}` : ""}
        ${withPeople ? `
          <div class="k small">People (everyone away = house empty)</div>
          <div class="chips">${people.map(([v, l]) => {
            const on = (r.people || []).includes(v);
            return `<button type="button" class="chip ${on ? "on" : ""}" aria-pressed="${on}" data-action="list" data-section="general" data-key="people" data-value="${esc(v)}">${esc(l)}</button>`;
          }).join("") || `<span class="k">No people in Home Assistant.</span>`}</div>` : ""}
        ${this._field("Delay before the house counts as empty", "general", "empty_delay", "number", r.empty_delay, "min")}
        <div class="row"><span class="k">Source temporarily unavailable</span><span>keep the previous state</span></div>
        <div class="row"><span class="k">When someone returns</span><span>turn off its lights, except “keep on” lights at night</span></div>
      </section>
      <section class="card">
        <h2>Rhythm</h2>
        <p class="subtitle">On times and pauses are set per profile in the “Profiles” tab.</p>
        ${this._field("Minimum lights on at the same time", "rhythm", "min_simultaneous", "number", rhythmCfg.min_simultaneous)}
        ${this._field("Maximum lights on at the same time", "rhythm", "max_simultaneous", "number", rhythmCfg.max_simultaneous)}
        ${this._info("0 = no minimum. All lights of the simulator that are on count toward the minimum. It can only be kept while enough lights are available: in the period of their profile, responding and in a dark room.")}
        ${this._switch("Also control lights that are already on when the simulation starts", "rhythm", "take_over", rhythmCfg.take_over)}
        ${this._info("They then follow their profile and are turned off by the simulator, also when someone returns. Lights beyond the maximum or outside the period of their profile go off within 10 minutes. Without this option, such lights are left alone until someone turns them off.")}
      </section>
      <section class="card">
        <h2>Light check</h2>
        <p class="subtitle">A light that does not respond is set aside.</p>
        ${this._field("Wait for confirmation that the light is on", "rhythm", "confirmation_s", "number", rhythmCfg.confirmation_s, "s")}
        ${this._field("Set aside an unresponsive light for", "rhythm", "cooldown_min", "number", rhythmCfg.cooldown_min, "min")}
        <div class="row"><span class="k">After a Home Assistant restart</span><span>resume the remaining time</span></div>
      </section>`;
  }

  // ------------------------------------------------------------ history

  // Real on times from Home Assistant's history, split by what the simulator turned on
  async _loadHistory() {
    if (!this._data) return;
    const lights = this._data.settings.lights;
    let sim;
    try {
      sim = await this._ws("runs");
    } catch (err) {
      this._history = { error: err.message || String(err), loaded: Date.now() };
      return;
    }
    const end = sim.now, start = end - sim.hours * 3600;
    let states = null;
    if (lights.length) {
      try {
        states = await this._hass.callWS({
          type: "history/history_during_period",
          start_time: new Date(start * 1000).toISOString(),
          end_time: new Date(end * 1000).toISOString(),
          entity_ids: lights.map((l) => l.entity_id),
          minimal_response: true,
          no_attributes: true,
        });
      } catch (err) {
        states = null; // history or recorder is not set up
      }
    }
    const rows = lights.map((l) => {
      const clip = ([a, b]) => [Math.max(a, start), Math.min(b ?? end, end)];
      const runs = (sim.runs[l.entity_id] || []).map(clip).filter(([a, b]) => b > a);
      let bars;
      if (states) {
        const on = [];
        const list = states[l.entity_id] || [];
        list.forEach((s, n) => {
          if (s.s !== "on") return;
          const [a, b] = clip([s.lu ?? s.lc, list[n + 1] ? list[n + 1].lu ?? list[n + 1].lc : null]);
          const last = on[on.length - 1];
          if (last && last[1] === a) last[1] = b;
          else if (b > a) on.push([a, b]);
        });
        bars = on.flatMap((interval) => this._splitBySimulator(interval, runs));
      } else {
        bars = runs.map(([a, b]) => ({ a, b, sim: true }));
      }
      return { name: l.name, bars, total: bars.reduce((sum, x) => sum + x.b - x.a, 0) };
    });
    this._history = { start, end, rows, complete: !!states || !lights.length, loaded: Date.now() };
  }

  // The state changes a few seconds before or after the simulator notes it: 30 s of tolerance
  _splitBySimulator([a, b], runs) {
    const res = [];
    let at = a;
    for (const [from, to] of runs) {
      const x = Math.max(at, from - 30), y = Math.min(b, to + 30);
      if (y <= x) continue;
      if (x > at) res.push({ a: at, b: x, sim: false });
      res.push({ a: x, b: y, sim: true });
      at = y;
    }
    if (at < b) res.push({ a: at, b, sim: false });
    return res;
  }

  _historyTab() {
    const h = this._history;
    if (!h) return `<section class="card"><p class="k">Loading…</p></section>`;
    if (h.error) return `<section class="card"><h2>Last 24 hours</h2><p>${esc(h.error)}</p></section>`;
    const span = h.end - h.start;
    const pos = (t) => `${(((t - h.start) / span) * 100).toFixed(3)}%`;
    const time = (t) => clockTime(t * 1000);
    const source = (x) => (x.sim ? "Simulator" : "Other");
    const range = (x) => `${x.a <= h.start ? "before " : ""}${time(x.a)}–${x.b >= h.end ? "now" : time(x.b)}`;
    const ticks = [];
    const tick = new Date(h.start * 1000);
    tick.setMinutes(0, 0, 0);
    while (tick.getTime() / 1000 < h.end) {
      const t = tick.getTime() / 1000;
      if (t > h.start && tick.getHours() % 3 === 0) ticks.push([t, tick.getHours()]);
      tick.setTime(tick.getTime() + 3600000);
    }
    const grid = ticks.map(([t]) => `<i style="left:${pos(t)}"></i>`).join("");
    const rows = h.rows.map((r) => `
      <div class="hname" title="${esc(r.name)}">${esc(r.name)}</div>
      <div class="track">${grid}${r.bars.map((x) => {
        const tip = `${range(x)} · ${durationText(x.b - x.a)}`;
        return `<span class="bar ${x.sim ? "sim" : "other"}" tabindex="0" role="img" style="left:${pos(x.a)};width:${(((x.b - x.a) / span) * 100).toFixed(3)}%" data-tip="${esc(tip)}" data-source="${source(x)}" data-name="${esc(r.name)}" aria-label="${esc(`${r.name}: ${tip}, ${source(x)}`)}"></span>`;
      }).join("")}</div>
      <div class="htotal">${r.total ? durationText(r.total) : `<span class="k">not on</span>`}</div>`).join("");
    const table = h.rows.flatMap((r) => r.bars.map((x) => `<tr><td>${esc(r.name)}</td><td class="nowrap">${range(x)}</td><td class="nowrap">${durationText(x.b - x.a)}</td><td>${source(x)}</td></tr>`)).join("");
    return `
      <section class="card">
        <h2>Last 24 hours</h2>
        <p class="subtitle">When each light was on, and for how long in total.</p>
        <div class="legend"><span><b class="sim"></b>Turned on by the simulator</span><span><b class="other"></b>On for another reason</span></div>
        ${h.rows.length ? `<div class="timeline">${rows}
          <div></div><div class="axis">${ticks.map(([t, hour]) => `<span class="${hour % 6 ? "minor" : ""}" style="left:${pos(t)}">${time(t)}</span>`).join("")}</div><div></div>
        </div>` : `<p class="k">No lights.</p>`}
        ${h.complete ? "" : `<div class="info">The history of Home Assistant is not available. Only lights turned on by the simulator are shown.</div>`}
        <button type="button" class="btn" data-action="history-table" aria-expanded="${!!this._historyTable}">${this._historyTable ? "Hide table" : "Show as table"}</button>
        ${this._historyTable ? `<div class="scroll"><table><thead><tr><th>Light</th><th>Time</th><th>Duration</th><th>Turned on by</th></tr></thead><tbody>${table || `<tr><td colspan="4" class="k">No light was on.</td></tr>`}</tbody></table></div>` : ""}
      </section>`;
  }

  _showTip(e) {
    const bar = e.target.closest?.(".bar");
    if (!bar) return;
    this._hideTip();
    const tip = document.createElement("div");
    tip.className = "tip";
    const strong = document.createElement("strong");
    strong.textContent = bar.dataset.tip;
    const line = document.createElement("div");
    line.textContent = `${bar.dataset.name} · ${bar.dataset.source}`;
    tip.append(strong, line);
    this.shadowRoot.append(tip);
    const box = bar.getBoundingClientRect(), size = tip.getBoundingClientRect();
    tip.style.left = `${Math.max(8, Math.min(window.innerWidth - size.width - 8, box.left + box.width / 2 - size.width / 2))}px`;
    tip.style.top = `${box.top - size.height - 8 < 8 ? box.bottom + 8 : box.top - size.height - 8}px`;
  }

  _hideTip() {
    this.shadowRoot.querySelectorAll(".tip").forEach((t) => t.remove());
  }

  _entitiesTab() {
    const rows = this._data.entities
      .map((e) => `<tr><td><code>${esc(e.entity_id)}</code></td><td>${esc(e.name)}</td><td class="k">${esc(readable(e.state))}</td></tr>`)
      .join("");
    return `<section class="card large">
      <h2>Entities created by Lights Simulator</h2>
      <div class="scroll"><table><thead><tr><th>Entity</th><th>Name</th><th>State</th></tr></thead><tbody>${rows}</tbody></table></div>
      <p class="k small">The settings (time windows, rhythm, sensors, actions) are stored in the integration and changed from this panel; they do not create additional entities.</p>
    </section>`;
  }

  _backupTab() {
    const list = this._data.backups
      .map((s) => `<tr>
        <td><strong>${esc(s.name)}</strong><span class="ent">${esc(shortDate(s.date))} · version ${esc(s.version || "?")} · ${s.lights} light(s)</span></td>
        <td class="actions">
          <button type="button" class="btn" data-action="backup-restore" data-value="${esc(s.id)}">Restore</button>
          <button type="button" class="btn" data-action="download" data-value="${esc(s.id)}">Download</button>
          <button type="button" class="btn danger" data-action="backup-delete" data-value="${esc(s.id)}" aria-label="Delete ${esc(s.name)}">Delete</button>
        </td></tr>`)
      .join("");
    return `
      <section class="card">
        <h2>Back up the configuration</h2>
        <p class="subtitle">Keeps a copy of all settings (time windows, profiles, rhythm, lights, sensors, actions) in Home Assistant. The last 10 are kept.</p>
        <div class="row"><label for="name-backup">Name (optional)</label><input id="name-backup" type="text" placeholder="E.g. winter settings" class="large"></div>
        <div class="buttons"><button type="button" class="btn primary" data-action="backup-create">Create a backup</button></div>
      </section>
      <section class="card">
        <h2>File</h2>
        <p class="subtitle">To keep the configuration outside Home Assistant or copy it to another installation.</p>
        <div class="buttons">
          <button type="button" class="btn" data-action="download" data-value="">Download the current configuration</button>
          <button type="button" class="btn" data-action="import">Import a file…</button>
          <input id="file" type="file" accept="application/json,.json" hidden>
        </div>
        <p class="k small">Before every restore or import, a “Before…” backup of the current configuration is created automatically.</p>
      </section>
      <section class="card large">
        <h2>Saved backups</h2>
        <div class="scroll"><table><tbody>${list || `<tr><td class="k">No backups yet.</td></tr>`}</tbody></table></div>
      </section>`;
  }

  // ------------------------------------------------------------ rendering

  _render() {
    if (!this.shadowRoot) return;
    let content;
    if (this._error && !this._data) content = `<section class="card"><h2>Lights Simulator</h2><p>${esc(this._error)}</p></section>`;
    else if (!this._data) content = `<section class="card"><p class="k">Loading…</p></section>`;
    else content = {
      status: () => this._statusTab(),
      history: () => this._historyTab(),
      windows: () => this._windowsTab(),
      lights: () => this._lights(),
      profiles: () => this._profilesTab(),
      rhythm: () => this._rhythmTab(),
      entities: () => this._entitiesTab(),
      backup: () => this._backupTab(),
    }[this._tab]();
    const version = this._data?.snapshot?.version || "";
    this.shadowRoot.innerHTML = `
      <style>${STYLE}</style>
      <div class="topbar">
        <div class="title">
          ${this._narrow ? `<button type="button" class="menu" aria-label="Menu" onclick="this.getRootNode().host.dispatchEvent(new Event('hass-toggle-menu',{bubbles:true,composed:true}))">☰</button>` : ""}
          <h1>Lights Simulator</h1><span class="k">${esc(version)}</span>
        </div>
        <nav aria-label="Tabs">${TABS.map(([v, l]) => `<button type="button" class="tab ${v === this._tab ? "on" : ""}" aria-current="${v === this._tab ? "page" : "false"}" data-action="tab" data-value="${v}">${l}</button>`).join("")}</nav>
      </div>
      ${this._message ? `<div class="message ${this._light || this._profile ? "above" : ""}" role="status">${esc(this._message)}</div>` : ""}
      <main class="${["history", "lights", "profiles", "entities"].includes(this._tab) ? "stack" : "grid"}">${content}</main>
      ${this._light ? this._lightDialog() : ""}
      ${this._profile ? this._profileDialog() : ""}`;
  }
}

const STYLE = `
  :host { display: block; min-height: 100vh; background: var(--primary-background-color, #f5f5f5); color: var(--primary-text-color, #212121); font-family: var(--paper-font-body1_-_font-family, Roboto, system-ui, sans-serif); --blue: var(--primary-color, #0277bd); }
  .topbar { background: var(--app-header-background-color, var(--card-background-color, #fff)); color: var(--app-header-text-color, inherit); border-bottom: 1px solid var(--divider-color, #e0e0e0); padding: 12px 16px 0; }
  .title { display: flex; align-items: baseline; gap: 12px; } h1 { margin: 0; font-size: 22px; font-weight: 500; }
  .menu { border: 0; background: none; font-size: 20px; color: inherit; min-width: 44px; min-height: 44px; cursor: pointer; }
  nav { display: flex; flex-wrap: wrap; gap: 2px; margin-top: 8px; }
  .tab { border: 0; background: none; padding: 12px 14px; font-family: inherit; font-size: 14px; font-weight: 500; color: var(--secondary-text-color, #616161); border-bottom: 2px solid transparent; cursor: pointer; min-height: 44px; }
  .tab.on { color: var(--blue); border-bottom-color: var(--blue); }
  main { max-width: 1180px; margin: 0 auto; padding: 20px 16px; box-sizing: border-box; }
  main.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 380px), 1fr)); gap: 20px; align-items: start; }
  main.stack { display: flex; flex-direction: column; gap: 16px; }
  .card { background: var(--card-background-color, #fff); border-radius: var(--ha-card-border-radius, 12px); border: 1px solid var(--divider-color, #e0e0e0); padding: 20px; }
  .card.large { padding: 12px; }
  h2 { margin: 0 0 8px; font-size: 18px; font-weight: 500; } h3 { margin: 16px 0 4px; font-size: 14px; font-weight: 500; }
  .subtitle, .k { color: var(--secondary-text-color, #616161); } .subtitle { margin: 0 0 8px; font-size: 13px; } .small { font-size: 13px; margin: 8px 0 4px; }
  .row { display: flex; justify-content: space-between; align-items: center; gap: 16px; padding: 8px 0; border-top: 1px solid var(--divider-color, #eee); font-size: 14px; min-height: 44px; box-sizing: border-box; }
  .row.start { justify-content: flex-start; } .clockTime { min-width: 44px; }
  .info { font-size: 13px; color: var(--secondary-text-color, #616161); padding: 4px 0 8px; }
  input[type=number], input[type=time], input[type=text], select { border: 1px solid var(--divider-color, #bdbdbd); border-radius: 6px; padding: 8px 10px; font: inherit; font-size: 14px; background: var(--card-background-color, #fff); color: inherit; min-height: 40px; box-sizing: border-box; }
  input[type=number] { width: 100px; text-align: right; } input[type=time] { width: 130px; } select { max-width: 280px; } input.large { width: 260px; }
  .seg { display: flex; border: 1px solid var(--divider-color, #bdbdbd); border-radius: 8px; overflow: hidden; margin: 8px 0; }
  .seg button { flex: 1; border: 0; background: transparent; padding: 8px; font-family: inherit; font-size: 13px; font-weight: 500; color: inherit; cursor: pointer; min-height: 44px; }
  .seg button.on { background: var(--blue); color: #fff; }
  .chips { display: flex; flex-wrap: wrap; gap: 8px; padding: 8px 0; }
  .chip { min-width: 52px; min-height: 44px; padding: 0 12px; border-radius: 22px; border: 1px solid var(--divider-color, #9e9e9e); background: transparent; color: inherit; font-family: inherit; font-size: 14px; font-weight: 500; cursor: pointer; }
  .chip.on { background: var(--blue); border-color: var(--blue); color: #fff; }
  .sw { width: 44px; height: 24px; border-radius: 12px; border: 0; background: #9e9e9e; position: relative; cursor: pointer; }
  .sw span { position: absolute; top: 3px; left: 3px; width: 18px; height: 18px; border-radius: 9px; background: #fff; transition: left .15s; }
  .sw.on { background: var(--blue); } .sw.on span { left: 23px; }
  .state { margin-bottom: 8px; } .pill { display: inline-block; padding: 6px 14px; border-radius: 16px; font-weight: 500; font-size: 14px; }
  .pill.gray { background: #eeeeee; color: #424242; } .pill.orange { background: #ffe0b2; color: #6d3a00; } .pill.blue { background: #e1f5fe; color: #01579b; }
  .sun { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; } .sunbox { border-radius: 10px; padding: 14px; }
  .sunrise { background: #fff8e1; color: #3e2a00; } .sunset { background: #ede7f6; color: #2a1a5e; } .sunbox .k { color: inherit; opacity: .85; font-size: 13px; } .big { font-size: 22px; font-weight: 500; }
  .scroll { overflow-x: auto; } table { border-collapse: collapse; width: 100%; font-size: 14px; }
  th { text-align: left; font-weight: 500; color: var(--secondary-text-color, #616161); font-size: 13px; padding: 10px 12px; border-bottom: 1px solid var(--divider-color, #e0e0e0); white-space: nowrap; }
  td { padding: 10px 12px; border-bottom: 1px solid var(--divider-color, #eee); vertical-align: middle; } td.actions { white-space: nowrap; text-align: right; }
  .ent { display: block; font-size: 12px; color: var(--secondary-text-color, #616161); font-weight: 400; }
  .tag { display: inline-block; padding: 4px 10px; border-radius: 12px; font-size: 12px; font-weight: 500; } .tag.yes { background: #e8f5e9; color: #1b5e20; } .tag.no { background: #eeeeee; color: #424242; }
  .btn { min-height: 40px; padding: 0 14px; border-radius: 8px; border: 1px solid var(--divider-color, #bdbdbd); background: transparent; color: var(--blue); font-family: inherit; font-size: 14px; font-weight: 500; cursor: pointer; margin: 2px; }
  .btn.primary { background: var(--blue); border-color: var(--blue); color: #fff; } .btn.danger { color: var(--error-color, #b71c1c); border-color: transparent; }
  .buttons { display: flex; flex-wrap: wrap; gap: 8px; padding-top: 8px; }
  .intro-lights { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; } .intro-lights p { margin: 0; max-width: 720px; font-size: 14px; }
  .sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
  code { font-family: ui-monospace, Menlo, monospace; font-size: 13px; }
  td.nowrap, .nowrap { white-space: nowrap; }
  .message { max-width: 1148px; margin: 12px auto 0; padding: 10px 16px; border-radius: 8px; background: #e1f5fe; color: #01579b; font-size: 14px; }
  .message.above { position: fixed; top: 0; left: 12px; right: 12px; z-index: 11; }
  .point { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; }
  .legend { display: flex; flex-wrap: wrap; gap: 6px 20px; font-size: 13px; margin: 4px 0 12px; } .legend span { display: flex; align-items: center; gap: 8px; } .legend b { width: 14px; height: 12px; border-radius: 3px; }
  .sim { background: #2a78d6; } .other { background: #eb6834; }
  .timeline { display: grid; grid-template-columns: minmax(80px, 180px) minmax(0, 1fr) auto; column-gap: 14px; align-items: center; font-size: 14px; margin-bottom: 12px; }
  .hname { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .htotal { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
  .track { position: relative; height: 36px; border-bottom: 1px solid var(--divider-color, #eee); } .track i { position: absolute; top: 0; bottom: 0; width: 1px; background: var(--divider-color, #eee); }
  .bar { position: absolute; top: 10px; height: 16px; min-width: 3px; border-radius: 4px; box-shadow: 0 0 0 1px var(--card-background-color, #fff); cursor: default; }
  .bar::before { content: ""; position: absolute; inset: -8px -3px; } .bar:hover, .bar:focus { filter: brightness(1.15); outline: 2px solid var(--primary-text-color, #212121); outline-offset: 1px; z-index: 1; }
  .axis { position: relative; height: 24px; font-size: 12px; color: var(--secondary-text-color, #616161); } .axis span { position: absolute; top: 6px; transform: translateX(-50%); }
  .tip { position: fixed; z-index: 12; pointer-events: none; padding: 8px 12px; border-radius: 8px; font-size: 13px; background: var(--card-background-color, #fff); color: var(--primary-text-color, #212121); border: 1px solid var(--divider-color, #e0e0e0); box-shadow: 0 2px 8px rgba(0,0,0,.25); }
  .tip div { color: var(--secondary-text-color, #616161); }
  @media (max-width: 700px) { .timeline { grid-template-columns: minmax(60px, 90px) minmax(0, 1fr) auto; column-gap: 8px; font-size: 13px; } .axis .minor { display: none; } }
  .overlay { position: fixed; inset: 0; background: rgba(0,0,0,.4); display: flex; justify-content: center; align-items: flex-start; overflow-y: auto; padding: 24px 12px; z-index: 10; }
  .dialog { width: min(640px, 100%); background: var(--card-background-color, #fff); border-radius: 16px; overflow: hidden; }
  .dhead { display: flex; justify-content: space-between; align-items: center; padding: 16px 24px; } .dhead h2 { margin: 0; }
  .close { border: 0; background: none; font-size: 18px; min-width: 44px; min-height: 44px; cursor: pointer; color: inherit; }
  .dsec { padding: 12px 24px 16px; border-top: 1px solid var(--divider-color, #eee); } .dsec.gray { background: var(--secondary-background-color, #fafafa); } .dsec h3 { margin-top: 4px; }
  .field { display: flex; flex-direction: column; gap: 4px; font-size: 13px; color: var(--secondary-text-color, #616161); margin-bottom: 12px; } .field select, .field input { max-width: none; width: 100%; color: var(--primary-text-color, #212121); }
  .opt { display: flex; gap: 12px; align-items: flex-start; width: 100%; text-align: left; padding: 10px 12px; margin-bottom: 8px; border-radius: 8px; border: 1px solid var(--divider-color, #e0e0e0); background: var(--card-background-color, #fff); color: inherit; font-family: inherit; font-size: 14px; cursor: pointer; }
  .opt.on { border-color: var(--blue); } .dot { flex: none; width: 18px; height: 18px; border-radius: 9px; border: 2px solid #757575; box-sizing: border-box; margin-top: 1px; } .opt.on .dot { border-color: var(--blue); background: var(--blue); }
  .dfoot { display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px; padding: 12px 24px; border-top: 1px solid var(--divider-color, #eee); }
  input[type=checkbox] { width: 20px; height: 20px; }
`;

customElements.define("lights-simulator-panel", LightsSimulatorPanel);
