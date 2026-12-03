/* Viewer control regression test. Uses a minimal DOM/Plotly double, not WebGL. */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const html = fs.readFileSync(path.join(root, 'web/index.html'), 'utf8');
const script = fs.readFileSync(path.join(root, 'web/js/app.js'), 'utf8');

class Element {
  constructor() { this.children = []; this.style = {}; this.events = {}; this.value = ''; }
  append(...items) { this.children.push(...items); }
  addEventListener(event, handler) { this.events[event] = handler; }
  on(event, handler) { this.events[event] = handler; }
}

async function main() {
  for (const removed of ['home', 'top', 'east']) {
    assert(!html.includes(`id="${removed}"`));
    assert(!script.includes(`getElementById('${removed}')`));
  }
  assert(html.includes('<svg id="north-arrow"'));
  assert(!/[\u00c3\u00e2\ufffd]/u.test(html), 'Template contains corrupted text');
  const nodes = new Map([...html.matchAll(/id="([^"]+)"/g)].map(match => [match[1], new Element()]));
  const missing = [];
  const errors = [];
  const calls = [];
  const scene = {
    terrain: { x: [-1, 1], y: [-1, 1], z: [[10, 20], [20, 30]], method: 'Test terrain' },
    layers: [{ name: 'Sites', count: 1, geometry: 'point', style: {color: '#193f30'},
      features: [{name: 'Site A', properties: {label: 'Example'}, geometry: [[0, 0, 20]]}] }],
    theme: 'light', crs: 'EPSG:32735', vertical_exaggeration: 1
  };
  nodes.get('scene-data').textContent = JSON.stringify(scene);
  const document = {
    getElementById(id) { if (!nodes.has(id)) missing.push(id); return nodes.get(id); },
    createElement() { return new Element(); },
    createTextNode(value) { return value; }
  };
  const Plotly = {
    newPlot(plot, traces, layout, options) {
      plot.data = traces; plot.layout = layout;
      assert(options.modeBarButtonsToRemove.includes('resetCameraDefault3d'));
      return Promise.resolve();
    },
    restyle(...args) { calls.push(['restyle', ...args]); },
    relayout(...args) { calls.push(['relayout', ...args]); },
    downloadImage(...args) { calls.push(['downloadImage', ...args]); }
  };
  vm.runInNewContext(script, {document, Plotly, console: {error(error) { errors.push(error); }}});
  await Promise.resolve();
  assert.deepEqual(errors, []);
  assert.deepEqual(missing, []);
  assert.equal(nodes.get('metrics').children.length, 4);
  const plot = nodes.get('viewer');
  assert.match(nodes.get('north-arrow').style.transform, /^rotate\([\d.]+deg\)$/);
  plot.layout.scene.camera.eye = {x: 1, y: 0, z: 1};
  plot.events.plotly_relayout();
  assert.equal(nodes.get('north-arrow').style.transform, 'rotate(90deg)');
  assert.equal(nodes.get('north').style.transform, undefined, 'Keep the N label upright');
  nodes.get('terrain-toggle').onchange({target: {checked: false}});
  assert.equal(calls.at(-1)[0], 'restyle');
  nodes.get('height').value = '2';
  nodes.get('height').onchange();
  assert.equal(nodes.get('height-value').textContent, '2×');
  nodes.get('search').value = 'Site';
  nodes.get('find').onclick();
  assert.equal(nodes.get('details').children[0].textContent, 'Site A');
  nodes.get('capture').onclick();
  assert.equal(calls.at(-1)[0], 'downloadImage');
  assert.deepEqual(missing, []);
  console.log('PASS: removed camera controls, SVG compass, viewer initialization, search, height, terrain and PNG controls.');
}
main().catch(error => { console.error(error); process.exitCode = 1; });
