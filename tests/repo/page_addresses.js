// Runs the script of a mask page without a browser and opens it at every address it can have.
// node page_addresses.js masks.html : prints how many were tried and which ones did not show a list.
"use strict";
const fs = require("fs"), vm = require("vm");
const page = fs.readFileSync(process.argv[2], "utf8"), scripts = [...page.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]);
const script = scripts.find(s => s.includes("const MAPS =")).replace("const MAPS =", "var MAPS =");

class Element {
  constructor() { Object.assign(this, {children: [], dataset: {}, heard: {}, href: "", value: "", textContent: "", hidden: false}); }
  append(...kids) { this.children.push(...kids); }
  replaceChildren(...kids) { this.children = kids; this.textContent = ""; }
  addEventListener(name, f) { this.heard[name] = f; }
  getContext() { return {fillRect() {}}; }
  setAttribute() {} focus() {} scrollIntoView() {} closest() { return null; } querySelector() { return null; } querySelectorAll() { return []; }
  get text() { return this.textContent + this.children.map(k => k instanceof Element ? k.text : String(k)).join(""); }
}

/* Load the page at an address; what it returns can then go to others, as when the address is changed in an open page. */
function load(hash) {
  const ids = {}, heard = {}, location = {hash}, byId = id => ids[id] || (ids[id] = new Element());
  const document = {getElementById: byId, createElement: () => new Element(), querySelectorAll: () => [], documentElement: new Element(), activeElement: null, title: ""};
  const world = vm.createContext({document, location, history: {replaceState() {}}, navigator: {}, atob, setTimeout, getComputedStyle: () => ({getPropertyValue: () => ""}), addEventListener: (name, f) => { heard[name] = f; }});
  vm.runInContext(script, world);
  return {world, byId, go(to) { location.hash = to; heard.hashchange(); }};
}

const bad = [], seen = new Set();
let tried = 0;
function check(p, game, address) {
  tried++;
  const rows = p.byId("list").children.filter(k => k.heard.toggle), title = p.world.MAPS.find(m => m.game === game).title;
  if (p.byId("project").text !== "Masks for " + title) bad.push(address + " : heading " + p.byId("project").text);
  if (!p.byId("download").href.endsWith("/pin2dmd/" + game + "-pin2dmd.zip") || !p.byId("download").text.endsWith(title)) bad.push(address + " : download " + p.byId("download").href);
  if (!rows.length || !p.byId("lead").text || !p.byId("masks").children.length) bad.push(address + " : nothing shown");
  return rows;
}
function attempt(address, f) { try { f(); } catch (e) { bad.push(address + " : " + e); } }

const p = load("");
for (const {game, versions} of p.world.MAPS) {
  for (const tool of ["serum", "pin2dmd"]) for (const version of [null, ...versions]) {
    const address = "#" + [game, tool].concat(version == null ? [] : [encodeURIComponent(version)]).join("/");
    attempt(address, () => {
      p.go(address);
      const rows = check(p, game, address);
      if (version === versions[versions.length - 1]) for (const row of rows) { row.open = true; row.heard.toggle(); if (row.children.length !== 2) bad.push(address + " : a row stays empty"); }
    });
  }
  const last = `#${game}/pin2dmd/${versions[0]}`;
  attempt(last + " (opened there)", () => check(load(last), game, last + " (opened there)"));
}
const first = p.world.MAPS[0].game;
for (const [address, game] of [["#", first], ["#no-such-game", first], ["#" + first + "/serum/100%", first], ["#%", first], ["#" + first + "/serum/no-such-version", first], ["#" + first + "%2Fpin2dmd", first]])
  attempt(address, () => check(load(address), game, address));
console.log(JSON.stringify({tried, bad}));
