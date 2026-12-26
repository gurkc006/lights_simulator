// Lights Simulator — compact Lovelace card (type: custom:lights-simulator-card).

const LS_MODES = [["Off", "Off"], ["Auto", "Auto"], ["Forced", "Forced"]];
const lsEsc = (v) =>
  String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

class LightsSimulatorCard extends HTMLElement {
  setConfig(config) {
    this._config = { prefix: "lights_simulator", title: "Lights Simulator", ...config };
    if (!this.shadowRoot) {
      this.attachShadow({ mode: "open" });
      this.shadowRoot.addEventListener("click", (e) => this._onClick(e));
    }
  }

  static getStubConfig() {
    return {};
  }

  getCardSize() {
    return 5;
  }

  set hass(hass) {
    this._hass = hass;
    const p = this._config.prefix;
    const ids = ["select", "sensor.status", "sensor.start", "sensor.lights_on", "sensor.last_action",
      "sensor.sunrise", "sensor.sunset", "binary_sensor.running"];
    const signature = ids.map((i) => this._state(i)?.last_updated).join("|");
    if (signature !== this._signature) {
      this._signature = signature;
      this._render();
    }
  }

  _id(name) {
    const p = this._config.prefix;
    if (name === "select") return `select.${p}_mode`;
    const [domain, key] = name.split(".");
    return `${domain}.${p}_${key}`;
  }

  _state(name) {
    return this._hass?.states[this._id(name)];
  }

  _text(name, fallback = "—") {
    const e = this._state(name);
    return e && !["unknown", "unavailable"].includes(e.state) ? e.state : fallback;
  }

  // "07:34 · tomorrow 07:36" → "tomorrow 07:36": the card only shows the next one
  _next(name) {
    const t = this._text(name);
    const i = t.indexOf(" · ");
    return i >= 0 ? t.slice(i + 3) : t;
  }

  // Switch-off time in Home Assistant's time zone (not the browser's)
  _clockTime(iso) {
    try {
      return new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: this._hass.config?.time_zone });
    } catch (e) {
      return "";
    }
  }

  // One row per light turned on by the simulator, with its switch-off time
  _lights() {
    const lights = this._state("sensor.lights_on")?.attributes?.lights || [];
    if (!lights.length) return `<div class="row"><span class="k">Lights on</span><span>None</span></div>`;
    return `<div class="lights"><span class="k">Lights on</span>${lights.map((l) =>
      `<div class="light"><span>${lsEsc(l.name)}</span><span class="end">until ${lsEsc(this._clockTime(l.end))} <span class="k">· ${lsEsc(l.remaining)} min</span></span></div>`).join("")}</div>`;
  }

  _onClick(e) {
    const target = e.target.closest("[data-action]");
    if (!target) return;
    if (target.dataset.action === "mode") {
      this._hass.callService("select", "select_option", { entity_id: this._id("select"), option: target.dataset.value });
    } else if (target.dataset.action === "settings") {
      history.pushState(null, "", "/lights-simulator");
      window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
    }
  }

  _render() {
    if (!this.shadowRoot || !this._hass) return;
    const mode = this._state("select");
    if (!mode) {
      this.shadowRoot.innerHTML = `<ha-card><div style="padding:16px">Lights Simulator entities not found (prefix “${lsEsc(this._config.prefix)}”).</div></ha-card>`;
      return;
    }
    const active = this._text("binary_sensor.running") === "on";
    this.shadowRoot.innerHTML = `
      <style>
        ha-card { padding: 16px; display: flex; flex-direction: column; gap: 12px; }
        .head { display: flex; align-items: center; gap: 12px; }
        .icon { width: 44px; height: 44px; border-radius: 22px; display: flex; align-items: center; justify-content: center; background: ${active ? "#ffe0b2" : "#e1f5fe"}; color: ${active ? "#6d3a00" : "#01579b"}; }
        h2 { margin: 0; font-size: 16px; font-weight: 500; } .k { color: var(--secondary-text-color); font-size: 13px; }
        .seg { display: flex; border: 1px solid var(--divider-color, #bdbdbd); border-radius: 8px; overflow: hidden; }
        .seg button { flex: 1; border: 0; background: transparent; color: var(--primary-text-color); min-height: 44px; font-family: inherit; font-size: 13px; font-weight: 500; cursor: pointer; }
        .seg button.on { background: var(--primary-color, #0277bd); color: #fff; }
        .row { display: flex; justify-content: space-between; gap: 12px; padding: 8px 0; border-top: 1px solid var(--divider-color, #eee); font-size: 14px; }
        .row span:last-child { text-align: right; }
        .lights { padding: 8px 0; border-top: 1px solid var(--divider-color, #eee); font-size: 14px; }
        .light { display: flex; justify-content: space-between; gap: 12px; padding: 6px 0 0 12px; }
        .light .end { font-variant-numeric: tabular-nums; white-space: nowrap; }
        .link { align-self: flex-end; min-height: 44px; padding: 0 14px; border-radius: 8px; border: 1px solid var(--divider-color, #bdbdbd); background: transparent; color: var(--primary-color); font-family: inherit; font-size: 14px; font-weight: 500; cursor: pointer; }
      </style>
      <ha-card>
        <div class="head">
          <div class="icon"><ha-icon icon="mdi:home-lightbulb"></ha-icon></div>
          <div><h2>${lsEsc(this._config.title)}</h2><div class="k">${lsEsc(this._text("sensor.status"))}</div></div>
        </div>
        <div class="seg" role="group" aria-label="Mode">${LS_MODES.map(([v, l]) =>
          `<button type="button" class="${mode.state === v ? "on" : ""}" aria-pressed="${mode.state === v}" data-action="mode" data-value="${lsEsc(v)}">${l}</button>`).join("")}</div>
        <div>
          <div class="row"><span class="k">Start</span><span>${lsEsc(this._text("sensor.start"))}</span></div>
          <div class="row"><span class="k">Sun</span><span>sunrise ${lsEsc(this._next("sensor.sunrise"))} · sunset ${lsEsc(this._next("sensor.sunset"))}</span></div>
          ${this._lights()}
          <div class="row"><span class="k">Last action</span><span>${lsEsc(this._text("sensor.last_action"))}</span></div>
        </div>
        <button type="button" class="link" data-action="settings">Open settings</button>
      </ha-card>`;
  }
}

// The script loads as soon as the page opens, often before Home Assistant
// installs its own element registry: a definition made too early would be
// lost. So wait until the app is defined before registering the card.
const lsDefine = () => {
  const registry = window.customElements;
  if (registry.get("lights-simulator-card")) return;
  registry.define("lights-simulator-card", LightsSimulatorCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "lights-simulator-card",
    name: "Lights Simulator",
    description: "Mode, status, start time and lit lights of the presence simulator.",
  });
};
if (window.customElements.get("home-assistant")) {
  lsDefine();
} else {
  window.customElements.whenDefined("home-assistant").then(lsDefine);
}
