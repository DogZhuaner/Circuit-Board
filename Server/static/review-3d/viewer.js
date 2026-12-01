import * as THREE from './three-review.min.js';
import { OrbitControls, GLTFLoader } from './three-review.min.js';
import { terminalStrips } from './terminal-strips.js';
// The host replay supplies its existing edge map and rule lookup.
let activePairs, pairs, rules, keyOf;
const wrap = document.querySelector('#stage'),
  status = document.querySelector('#status');
const scene = new THREE.Scene(),
  bg = 0xdce2e1;
scene.background = new THREE.Color(bg);
const camera = new THREE.PerspectiveCamera(29, 1, 0.002, 22);
const renderer = new THREE.WebGLRenderer({
  stencil: true,
  antialias: true,
  powerPreference: 'high-performance',
});
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.shadowMap.enabled = true;
renderer.shadowMap.autoUpdate = false;
renderer.shadowMap.needsUpdate = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.outputColorSpace = THREE.SRGBColorSpace;
wrap.appendChild(renderer.domElement);
renderer.domElement.setAttribute('aria-label', '电路盘三维模型，可拖动旋转和滚轮缩放');
const orbit = new OrbitControls(camera, renderer.domElement);
orbit.minDistance = 0.045;
orbit.maxDistance = 14;
orbit.enableDamping = false;
orbit.maxPolarAngle = Math.PI;
orbit.rotateSpeed = 0.68;
orbit.zoomSpeed = 0.9;
const ambient = new THREE.HemisphereLight(0xffffff, 0xe1e5ea, 1.7);
scene.add(ambient);
const key = new THREE.DirectionalLight(0xfff5e9, 1.8);
key.position.set(-0.5, 1.6, -0.63);
key.castShadow = true;
Object.assign(key.shadow.camera, {
  left: -0.69,
  right: 0.69,
  top: 0.74,
  bottom: -0.72,
  near: 0.3,
  far: 3.4,
});
key.shadow.mapSize.set(
  Math.min(2048, renderer.capabilities.maxTextureSize),
  Math.min(2048, renderer.capabilities.maxTextureSize),
);
key.shadow.bias = -0.00008;
key.shadow.normalBias = 0.00026;
key.shadow.radius = 2.5;
key.shadow.intensity = 0.68;
scene.add(key);
const fill = new THREE.DirectionalLight(0xf0f6ff, 0.55);
fill.position.set(0.8, 1, 0.6);
scene.add(fill);
const floor = new THREE.Mesh(
  new THREE.PlaneGeometry(12, 12),
  new THREE.ShadowMaterial({ color: 0x273b3b, opacity: 0.155, depthWrite: false }),
);
floor.rotation.x = -Math.PI / 2;
floor.position.y = -0.0106;
floor.receiveShadow = true;
scene.add(floor);
let syncTags = () => {};
function draw() {
  syncTags();
  floor.visible = camera.position.y > floor.position.y;
  renderer.render(scene, camera);
}
orbit.addEventListener('change', draw);
let view = 'angle';
function framing() {
  const w = wrap.clientWidth,
    h = wrap.clientHeight;
  renderer.setSize(w, h);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
}
function preset(mode) {
  view = mode;
  for (const button of document.querySelectorAll('[data-view]'))
    button.setAttribute('aria-pressed', String(button.dataset.view === mode));
  const target = new THREE.Vector3(0, 0.018, 0);
  const direction =
    mode === 'plan'
      ? new THREE.Vector3(0, 1, 0.00001)
      : new THREE.Vector3(-0.27, 1.18, 0.86).normalize();
  orbit.target.copy(target);
  camera.position.copy(target).add(direction);
  camera.lookAt(target);
  camera.updateMatrixWorld();
  const inv = camera.matrixWorldInverse;
  const corners = [];
  for (const x of [-0.5, 0.5])
    for (const y of [-0.011, 0.105])
      for (const z of [-0.332, 0.332]) corners.push(new THREE.Vector3(x, y, z));
  const tan = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
  let distance = 0;
  for (const p of corners) {
    p.applyMatrix4(inv);
    const offset = p.z + 1;
    distance = Math.max(
      distance,
      offset + Math.max(Math.abs(p.x) / (tan * camera.aspect), Math.abs(p.y) / tan) * 1.08,
    );
  }
  camera.position.copy(target).addScaledVector(direction, distance);
  orbit.update();
  draw();
}
const selectable = [];
const raycaster = new THREE.Raycaster();
function focusLegend(event) {
  const rect = renderer.domElement.getBoundingClientRect();
  const pointer = new THREE.Vector2(
    ((event.clientX - rect.left) / rect.width) * 2 - 1,
    1 - ((event.clientY - rect.top) / rect.height) * 2,
  );
  raycaster.setFromCamera(pointer, camera);
  const hit = raycaster.intersectObjects(selectable, false)[0];
  if (!hit) return;
  let node = hit.object;
  while (node && !node.userData.legendFocus) node = node.parent;
  if (!node) return;
  const { center, width } = node.userData.legendFocus;
  const distance = Math.max(
    0.14,
    (width / (2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) * camera.aspect)) * 1.12,
  );
  view = null;
  orbit.target.fromArray(center);
  camera.position.copy(orbit.target).add(new THREE.Vector3(0, distance, 0.000002));
  orbit.update();
  draw();
}
const pointers = new Set();
let single = null;
renderer.domElement.addEventListener('pointerdown', (e) => {
  pointers.add(e.pointerId);
  single = pointers.size === 1 && e.button === 0 ? [e.clientX, e.clientY] : null;
});
renderer.domElement.addEventListener('pointermove', (e) => {
  if (single && Math.hypot(e.clientX - single[0], e.clientY - single[1]) > 5) single = null;
});
renderer.domElement.addEventListener('pointerup', (e) => {
  const tap =
    pointers.size === 1 && single && Math.hypot(e.clientX - single[0], e.clientY - single[1]) <= 5;
  pointers.delete(e.pointerId);
  single = null;
  if (tap) tapBoard(e);
});
renderer.domElement.addEventListener('pointercancel', (e) => {
  pointers.delete(e.pointerId);
  single = null;
});
const ro = new ResizeObserver(() => {
  framing();
  if (view) preset(view);
  else draw();
});
ro.observe(wrap);
orbit.addEventListener('start', () => {
  view = null;
  for (const b of document.querySelectorAll('[data-view]')) b.removeAttribute('aria-pressed');
});
for (const btn of document.querySelectorAll('button[data-view]'))
  btn.onclick = () => preset(btn.dataset.view);
export function setZoom(value) {
  camera.zoom = value;
  camera.updateProjectionMatrix();
  draw();
}
framing();
preset('angle');
const pinByName = new Map(),
  wireByPair = new Map();
const id = (s) => document.getElementById(s);
const speed = id('speed');
const good = 0x098956,
  bad = 0xd73a26;
function cableColor(key) {
  return rules === null ? 0x64748b : rules.has(key) ? good : bad;
}
let modelReady = false,
  currentEvent = null,
  elapsed = 0,
  raf = 0,
  clock = null,
  currentKey = null,
  lastShadow = -Infinity;
const pairTags = [id('tag-a'), id('tag-b')],
  rings = [];
function locatePins(gltf) {
  const data = gltf.parser.json;
  for (const [strip, slots] of Object.entries(terminalStrips)) {
    const index = data.nodes.findIndex((n) => n.name === strip);
    let group;
    gltf.scene.traverse((n) => {
      if (gltf.parser.associations.get(n)?.nodes === index) group = n;
    });
    if (!group) throw Error('Missing strip ' + strip);
    const [cx, , cz] = group.userData.legendFocus.center;
    for (const [column, name] of slots.entries()) {
      if (!name) continue;
      const x = cx + ((column - (slots.length - 1) / 2) * 10.4) / 1300;
      const ray = new THREE.Raycaster(new THREE.Vector3(x, 0.04, cz), new THREE.Vector3(0, -1, 0));
      const hit = ray.intersectObject(group, true)[0];
      if (!hit || Math.abs(hit.point.y - 10.95 / 1300) > 0.00004)
        throw Error('Invalid screw seat ' + name);
      pinByName.set(name, hit.point.clone());
    }
  }
}
const world = (x, h, z) => new THREE.Vector3((x - 660) / 1300, h / 1300, (z - 437) / 1300);
const ducts = [
  { name: 'Upper', x: 16, near: 5, far: 40 },
  { name: 'Middle', x: 57, near: 438, far: 475 },
  { name: 'Lower', x: 17, near: 831, far: 868 },
];
const wireRadius = 2.7 / 1300;
const wallPitch = 19;
const outlets = new Map();

// The GLB's comb walls have a 12-unit tooth and a 7-unit gap per pitch.
// Locate leads on the actual gap centres. Adjacent screws get separate gaps.
function assignOutlets() {
  const used = new Set([...pairs.values()].flat().map((name) => name.trim()));
  for (const name of used) {
    // Some early captures omit the NO/NC suffix on numbered push-button terminals.
    if (!pinByName.has(name) && /^SB[123]-[1234]$/.test(name)) {
      pinByName.set(name, pinByName.get(name + (['1', '2'].includes(name.at(-1)) ? '/NC' : '/NO')));
    }
    const pin = pinByName.get(name);
    if (!pin) continue;
    const x = pin.x * 1300 + 660,
      z = pin.z * 1300 + 437;
    let port;
    for (const duct of ducts) {
      const edge = z < duct.near ? duct.near : duct.far;
      if (!port || Math.abs(edge - z) < Math.abs(port.edge - z)) port = { name, x, z, duct, edge };
    }
    outlets.set(name, port);
  }
  const walls = new Map();
  for (const port of outlets.values()) {
    if (!walls.has(port.edge)) walls.set(port.edge, []);
    walls.get(port.edge).push(port);
  }
  for (const ports of walls.values()) {
    let previous = -1;
    for (const port of ports.sort((a, b) => a.x - b.x)) {
      const firstSlot = port.duct.x + 16.5;
      const slot = Math.max(previous + 1, Math.round((port.x - firstSlot) / wallPitch));
      port.slotX = firstSlot + slot * wallPitch;
      previous = slot;
    }
  }
}
// Centre lines use the photo/model grid. Height is measured from the mounting plate.
function leadPoints(port, height, laneZ) {
  const direction = Math.sign(port.edge - port.z);
  return [
    pinByName.get(port.name),
    world(port.x, 18, port.z + direction * 6),
    world(port.x, 21, port.z + direction * 18),
    world(port.slotX, height, port.edge - direction * 14),
    world(port.slotX, height, laneZ),
  ];
}
function roundedPath(points) {
  const path = new THREE.CurvePath();
  let from = points[0];
  for (let i = 1; i < points.length - 1; i++) {
    const p = points[i],
      incoming = points[i - 1].clone().sub(p),
      outgoing = points[i + 1].clone().sub(p);
    const radius = Math.min(8 / 1300, incoming.length() * 0.38, outgoing.length() * 0.38);
    const before = p.clone().addScaledVector(incoming.normalize(), radius);
    const after = p.clone().addScaledVector(outgoing.normalize(), radius);
    path.add(new THREE.LineCurve3(from, before));
    path.add(new THREE.QuadraticBezierCurve3(before, p, after));
    from = after;
  }
  path.add(new THREE.LineCurve3(from, points.at(-1)));
  return path;
}
// Each upper source has a reserved height where its routes share a duct.
// The two routes for PLC-I0.2 are alternate states of the same physical lead.
const channelHeight = {
  'QS1-1': 11,
  'QS1-3': 18,
  'PLC-I0.0': 11,
  'PLC-I0.1': 18,
  'PLC-I0.2': 24,
  'PLC-I0.3': 30,
};
function pathFor(pair) {
  const [first, last] = endPorts(pair);
  const height = channelHeight[first.name] ?? 12 + ((Math.round(first.x) + Math.round(last.x)) % 5) * 4;
  const leftCost = Math.abs(first.slotX - 32.5) + Math.abs(last.slotX - 32.5);
  const rightCost = Math.abs(first.slotX - 1286.5) + Math.abs(last.slotX - 1286.5);
  const left = leftCost <= rightCost,
    side = left ? 32.5 : 1286.5;
  function lane(port) {
    if (port.duct.name === 'Upper') return left ? 25 : 17;
    if (port.duct.name === 'Lower') return 850;
    return port.edge === port.duct.near ? 449.5 : 463.5;
  }
  function junction(port) {
    const z = lane(port);
    if (port.duct.name === 'Lower')
      return [
        [side + 1, z],
        [side + 1, 795],
        [side, 650],
      ];
    if (port.duct.name === 'Upper') return [[side, z]];
    const direction = left ? 1 : -1,
      seam = left ? 456.5 : 455.5;
    return [
      [side + direction * 68, z],
      [side + direction * 48, seam],
      [side, seam],
    ];
  }
  const a = leadPoints(first, height, lane(first)),
    b = leadPoints(last, height, lane(last));
  let corners = [];
  if (first.duct !== last.duct) corners = [...junction(first), ...junction(last).reverse()];
  const points = [...a, ...corners.map(([x, z]) => world(x, height, z)), ...b.reverse()];
  return roundedPath(points.filter((p, i) => !i || p.distanceToSquared(points[i - 1]) > 1e-12));
}
function endPorts(pair) {
  return pair.map((name) => outlets.get(name.trim())).sort((a, b) => a.z - b.z || a.x - b.x);
}
const motionDuration = 1000;
const tipGeometry = new THREE.SphereGeometry(wireRadius, 14, 10);
const smooth = (t) => {
  const x = THREE.MathUtils.clamp(t, 0, 1);
  return x * x * (3 - 2 * x);
};

// TubeGeometry's longitudinal UV runs along the cable, from the upper screw to the other screw.
// The same cut in the colour and shadow passes keeps the tip and its shadow together.
function limitToEnds(material, bounds) {
  material.onBeforeCompile = (shader) => {
    shader.uniforms.shownEnds = bounds;
    shader.vertexShader =
      'varying float wireU;\n' +
      shader.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n wireU=uv.x;');
    shader.fragmentShader =
      'varying float wireU;\nuniform vec2 shownEnds;\n' +
      shader.fragmentShader.replace(
        '#include <clipping_planes_fragment>',
        '#include <clipping_planes_fragment>\n if(wireU>shownEnds.x && wireU<shownEnds.y) discard;',
      );
  };
  material.customProgramCacheKey = () => 'visible-cable-ends-v1';
}

// Find each lead's own length. Both fronts reach their respective slots at the same time,
// even when the distance between the screw and the sidewall differs.
function leadFraction(path, port, reverse, segments, inside = 4 / 1300) {
  const edge = (port.edge - 437) / 1300,
    sign = Math.sign(port.edge - port.z);
  let previous = (pinByName.get(port.name).z - edge) * sign;
  for (let i = 1; i <= segments; i++) {
    const u = i / segments;
    const depth = (path.getPointAt(reverse ? 1 - u : u).z - edge) * sign;
    if (depth >= inside) return (i - 1 + (inside - previous) / (depth - previous)) / segments;
    previous = depth;
  }
  throw Error('Cable misses its duct opening: ' + port.name);
}
const insulation = new THREE.MeshStandardMaterial({ roughness: 0.49, metalness: 0.07 });
function createWire(pair, key) {
  const color = cableColor(key),
    path = pathFor(pair);
  const segments = Math.ceil((path.getLength() * 1300) / 3.3);
  const material = insulation.clone();
  material.color.setHex(color);
  const bounds = { value: new THREE.Vector2(0, 1) };
  const mesh = new THREE.Mesh(new THREE.TubeGeometry(path, segments, wireRadius, 10, false), material);
  mesh.name = pair.join(' ↔ ');
  mesh.visible = false;
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  markSurface(material);
  mesh.userData.pairKey = key;
  const tipMaterial = material.clone();
  mesh.customDepthMaterial = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking });
  limitToEnds(material, bounds);
  limitToEnds(mesh.customDepthMaterial, bounds);
  const tips = [0, 1].map(() => {
    const tip = new THREE.Mesh(tipGeometry, tipMaterial);
    tip.visible = false;
    tip.castShadow = true;
    tip.receiveShadow = true;
    mesh.add(tip);
    return tip;
  });
  const [first, last] = endPorts(pair);
  const leads = [leadFraction(path, first, false, segments), leadFraction(path, last, true, segments)];
  scene.add(mesh);
  const openEnds = [
    leadFraction(path, first, false, segments, 0),
    leadFraction(path, last, true, segments, 0),
  ];
  const surfaceSamples = openEnds.map((portion, end) => {
    const count = Math.max(1, Math.ceil((portion * path.getLength() * 1300) / 7));
    return Array.from({ length: count + 1 }, (_, i) => {
      const u = (portion * i) / count;
      return { u, point: path.getPointAt(end ? 1 - u : u) };
    });
  });
  return { mesh, path, bounds, tips, leads, openEnds, surfaceSamples, pair, progress: 0, color };
}
function setExtent(wire, progress) {
  if (progress === wire.progress) return;
  wire.progress = progress;
  wire.mesh.visible = progress > 0;
  const moving = progress > 0 && progress < 1;
  // Travel at a gentle pace across the visible leads, then join the remaining length inside the ducts.
  const lead = smooth(progress / 0.86),
    interior = smooth((progress - 0.86) / 0.14);
  const [a, b] = wire.leads,
    join = (a + 1 - b) / 2;
  const from = a * lead + (join - a) * interior;
  const to = 1 - b * lead - (1 - b - join) * interior;
  if (progress === 1) wire.bounds.value.set(1, 0);
  else wire.bounds.value.set(from, to);
  for (let i = 0; i < 2; i++) {
    const tip = wire.tips[i];
    tip.visible = moving;
    if (moving) {
      const u = i ? to : from;
      wire.path.getPointAt(u, tip.position);
      const exposed = (i ? 1 - u : u) * wire.path.getLength();
      tip.scale.setScalar(smooth(exposed / wireRadius));
    }
  }
}
function prepareWires(gltf) {
  gltf.scene.updateMatrixWorld(true);
  locatePins(gltf);
  assignOutlets();
  for (let i = 0; i < 2; i++) {
    const material = new THREE.MeshBasicMaterial({
      color: good,
      transparent: true,
      opacity: 0,
      depthWrite: false,
    });
    const ring = new THREE.Mesh(new THREE.TorusGeometry(0.007, 0.0015, 8, 32), material);
    ring.rotation.x = -Math.PI / 2;
    ring.visible = false;
    scene.add(ring);
    rings.push(ring);
  }
}
let inspectedKey = null,
  inspectionFrame = 0;
const inspection = {
  bounds: { value: new THREE.Vector2() },
  length: { value: 1 },
  reveal: { value: 1 },
};
// Render the cable itself through the duct stencil. Only its visibility is dashed.
const traceMaterial = insulation.clone();
Object.assign(traceMaterial, {
  transparent: true,
  depthWrite: false,
  depthTest: false,
  stencilWrite: true,
  stencilWriteMask: 0,
  stencilFunc: THREE.EqualStencilFunc,
  stencilRef: 1,
});
traceMaterial.onBeforeCompile = (shader) => {
  Object.assign(shader.uniforms, {
    routeBounds: inspection.bounds,
    lengthOfWire: inspection.length,
    reveal: inspection.reveal,
  });
  shader.vertexShader =
    'varying float routeU;\n' +
    shader.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n routeU=uv.x;');
  shader.fragmentShader =
    `
  varying float routeU;
  uniform vec2 routeBounds;
  uniform float lengthOfWire, reveal;
 ` +
    shader.fragmentShader.replace(
      '#include <color_fragment>',
      `
  #include <color_fragment>
  if(routeU<routeBounds.x || routeU>routeBounds.y) discard;
  float span=max(routeBounds.y-routeBounds.x,0.0001);
  float fromSlot=2.*min(routeU-routeBounds.x,routeBounds.y-routeU)/span;
  float visibility=1.-smoothstep(reveal*1.16-0.15,reveal*1.16,fromSlot);
  float count=max(1.,floor(span*lengthOfWire/0.015+0.5));
  float period=span*lengthOfWire/count;
  float distanceFromCentre=abs(fract((routeU-routeBounds.x)/span*count+0.5)-0.5)*period;
  float facing=clamp(dot(normalize(vNormal),normalize(vViewPosition)),0.,1.);
  float tip=${wireRadius.toFixed(8)}*facing;
  float distanceToEnd=distanceFromCentre-period*0.21-tip;
  float edge=max(fwidth(distanceToEnd)*0.5,0.00001);
  diffuseColor.a*=visibility*(1.-smoothstep(-edge,edge,distanceToEnd));
 `,
    );
};
const trace = new THREE.Mesh(new THREE.BufferGeometry(), traceMaterial);
trace.visible = false;
trace.renderOrder = 10;
scene.add(trace);
// A small collar meets the exposed lead at each real slot. The cover and nearby parts occlude it normally.
const collarGeometry = new THREE.TorusGeometry(0.0054, 0.0013, 10, 32);
const collarMaterial = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.47 });
const collars = Array.from({ length: 2 }, () => {
  const mesh = new THREE.Mesh(collarGeometry, collarMaterial);
  mesh.rotation.x = -Math.PI / 2;
  mesh.visible = false;
  scene.add(mesh);
  return mesh;
});
function revealInspection() {
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) {
    inspection.reveal.value = 1;
    return;
  }
  const start = performance.now();
  inspection.reveal.value = 0.09;
  function advance(now) {
    const t = THREE.MathUtils.clamp((now - start) / 480, 0, 1);
    inspection.reveal.value = 0.09 + 0.91 * (1 - (1 - t) * (1 - t));
    draw();
    inspectionFrame = t < 1 ? requestAnimationFrame(advance) : 0;
  }
  inspectionFrame = requestAnimationFrame(advance);
}

// Each opaque surface writes its classification at the nearest visible depth.
// The inspection layer thus shows through ducts, but never through equipment in front of them.
function markSurface(material, isDuct = false) {
  material.stencilWrite = true;
  material.stencilRef = isDuct ? 1 : 0;
  material.stencilFunc = THREE.AlwaysStencilFunc;
  material.stencilZPass = THREE.ReplaceStencilOp;
}
function updatePinLabels() {
  const pair = inspectedKey ? wireByPair.get(inspectedKey).pair : currentEvent?.terminals;
  pairTags.forEach((tag, i) => {
    tag.hidden = !pair || !pinByName.has(pair[i].trim());
    tag.classList.toggle('inspected', Boolean(inspectedKey));
    if (!pair) return;
    tag.textContent = pair[i];
    tag.classList.toggle('mistake', rules !== null && !rules.has(keyOf(pair)));
    tag.classList.toggle('unknown', rules === null);
  });
}
function selectWire(key) {
  inspectedKey = key;
  const wire = wireByPair.get(key);
  cancelAnimationFrame(inspectionFrame);
  inspectionFrame = 0;
  for (const part of [trace, ...collars]) part.visible = Boolean(wire);
  if (wire) {
    trace.geometry = wire.mesh.geometry;
    trace.material.color.copy(wire.mesh.material.color);
    collarMaterial.color.copy(trace.material.color).lerp(new THREE.Color(0xffffff), 0.15);
    id('inspect-status').style.setProperty('--wire-color', '#' + trace.material.color.getHexString());
    inspection.bounds.value.set(wire.openEnds[0], 1 - wire.openEnds[1]);
    inspection.length.value = wire.path.getLength();
    wire.openEnds.forEach((end, i) => {
      const u = end - 0.003 / inspection.length.value;
      wire.path.getPointAt(i ? 1 - u : u, collars[i].position);
      collars[i].position.y += wireRadius * 0.9;
    });
    revealInspection();
  }
  id('inspect-status').hidden = !wire;
  id('inspect-pair').textContent = wire ? wire.pair.join(' ↔ ') : '';
  updatePinLabels();
}
id('clear-trace').onclick = () => {
  selectWire(null);
  draw();
};
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape' && inspectedKey) {
    selectWire(null);
    draw();
  }
});

const solidRay = new THREE.Raycaster(),
  towards = new THREE.Vector3();
function exposedAt(wire, u) {
  const bounds = wire.bounds.value;
  return (u <= wire.openEnds[0] || u >= 1 - wire.openEnds[1]) && (u <= bounds.x || u >= bounds.y);
}
function clearSight(point) {
  const distance = towards.copy(point).sub(camera.position).length();
  solidRay.set(camera.position, towards.normalize());
  solidRay.far = distance - wireRadius * 1.15;
  return !solidRay.intersectObjects(selectable, false).length;
}
function wireAtPointer(event, hover = false) {
  if (!modelReady) return null;
  const rect = renderer.domElement.getBoundingClientRect();
  const px = event.clientX - rect.left,
    py = event.clientY - rect.top;
  const active = [...activePairs.keys()].map((k) => wireByPair.get(k)).filter((w) => w?.mesh.visible);
  // Direct surface hits take priority over touch padding, particularly on parallel leads.
  const pick = new THREE.Raycaster();
  pick.setFromCamera(new THREE.Vector2((px / rect.width) * 2 - 1, 1 - (py / rect.height) * 2), camera);
  for (const hit of hover
    ? []
    : pick.intersectObjects(
        active.map((w) => w.mesh),
        false,
      )) {
    const wire = wireByPair.get(hit.object.userData.pairKey);
    if (exposedAt(wire, hit.uv.x) && clearSight(hit.point)) return hit.object.userData.pairKey;
  }
  const threshold = event.pointerType === 'touch' ? 12 : 6;
  const hits = [];
  for (const wire of active) {
    let best = null;
    for (let end = 0; end < 2; end++) {
      // Clip picking to the portion that is actually visible during the growth animation.
      const length = Math.min(wire.openEnds[end], end ? 1 - wire.bounds.value.y : wire.bounds.value.x);
      if (length <= 0) continue;
      const samples = wire.surfaceSamples[end];
      let a = samples[0].point,
        sa = a.clone().project(camera);
      for (let i = 1; i < samples.length && samples[i - 1].u < length; i++) {
        const b =
          samples[i].u <= length ? samples[i].point : wire.path.getPointAt(end ? 1 - length : length);
        const sb = b.clone().project(camera);
        if (sa.z >= -1 && sa.z <= 1 && sb.z >= -1 && sb.z <= 1) {
          const ax = ((sa.x + 1) * rect.width) / 2,
            ay = ((1 - sa.y) * rect.height) / 2;
          const dx = ((sb.x - sa.x) * rect.width) / 2,
            dy = ((sa.y - sb.y) * rect.height) / 2;
          const t = THREE.MathUtils.clamp(
            ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy || 1),
            0,
            1,
          );
          const distance = Math.hypot(ax + t * dx - px, ay + t * dy - py);
          if (distance <= threshold && (!best || distance < best.distance)) {
            const point = a.clone().lerp(b, t);
            best = {
              key: wire.mesh.userData.pairKey,
              distance,
              depth: camera.position.distanceTo(point),
              point,
            };
          }
        }
        a = b;
        sa = sb;
      }
    }
    if (best) hits.push(best);
  }
  hits.sort((a, b) => a.distance - b.distance || a.depth - b.depth);
  return hits.find((hit) => clearSight(hit.point))?.key ?? null;
}
let hoverFrame = 0,
  hoverEvent = null;
const surface = renderer.domElement;
surface.addEventListener('pointermove', (e) => {
  if (e.pointerType !== 'mouse' || e.buttons || pointers.size) return;
  hoverEvent = e;
  if (!hoverFrame)
    hoverFrame = requestAnimationFrame(() => {
      hoverFrame = 0;
      surface.style.cursor = hoverEvent && wireAtPointer(hoverEvent, true) ? 'pointer' : '';
    });
});
function clearHover() {
  hoverEvent = null;
  surface.style.cursor = '';
}
surface.addEventListener('pointerleave', clearHover);
surface.addEventListener('pointerdown', clearHover);
function tapBoard(event) {
  const key = wireAtPointer(event);
  if (key) {
    selectWire(key === inspectedKey ? null : key);
    draw();
    return;
  }
  if (inspectedKey) {
    selectWire(null);
    draw();
  }
  focusLegend(event);
}

function tags() {
  if (!modelReady || (!currentEvent && !inspectedKey)) return;
  const names = inspectedKey ? wireByPair.get(inspectedKey).pair : currentEvent.terminals;
  const viewport = { w: wrap.clientWidth, h: wrap.clientHeight };
  let previous = null;
  names.forEach((name, i) => {
    const port = outlets.get(name.trim()),
      pin = pinByName.get(name.trim());
    if (!port || !pin) return;
    const p = pin.clone().project(camera),
      away = pin.clone();
    away.z -= Math.sign(port.edge - port.z) * 0.025;
    away.project(camera);
    const direction = new THREE.Vector2(
      (away.x - p.x) * viewport.w,
      (p.y - away.y) * viewport.h,
    ).normalize();
    const tag = pairTags[i],
      w = tag.offsetWidth || 84,
      h = tag.offsetHeight || 23;
    const px = ((1 + p.x) * viewport.w) / 2,
      py = ((1 - p.y) * viewport.h) / 2;
    const distance =
      11 +
      Math.min(
        w / 2 / Math.max(0.001, Math.abs(direction.x)),
        h / 2 / Math.max(0.001, Math.abs(direction.y)),
      );
    let x = THREE.MathUtils.clamp(px + direction.x * distance - w / 2, 4, viewport.w - w - 4);
    let y = THREE.MathUtils.clamp(py + direction.y * distance - h / 2, 4, viewport.h - h - 4);
    if (
      previous &&
      x < previous.x + previous.w + 3 &&
      x + w + 3 > previous.x &&
      y < previous.y + previous.h + 3 &&
      y + h + 3 > previous.y
    ) {
      y = previous.y > h + 6 ? previous.y - h - 4 : previous.y + previous.h + 4;
    }
    tag.style.transform = 'translate(' + Math.round(x) + 'px,' + Math.round(y) + 'px)';
    tag.style.visibility =
      Math.abs(p.x) < 1 && Math.abs(p.y) < 1 && p.z < 1 && p.z > -1 && camera.position.y > 0
        ? 'visible'
        : 'hidden';
    previous = { x, y, w, h };
  });
}
export function pauseAnimation() {
  cancelAnimationFrame(raf);
  raf = 0;
  clock = null;
}
export function resumeAnimation() {
  if (!raf && currentEvent && elapsed < motionDuration) raf = requestAnimationFrame(tick);
}
function updateEffects() {
  const event = currentEvent,
    wire = wireByPair.get(currentKey);
  if (!wire) return;
  const phase = Math.min(1, elapsed / motionDuration);
  const travel = THREE.MathUtils.clamp((elapsed - 55) / (motionDuration - 75), 0, 1);
  setExtent(wire, event.operation === 'remove' ? 1 - travel : travel);
  const halo = smooth(phase / 0.12) * (1 - smooth((phase - 0.5) / 0.5));
  for (const ring of rings) {
    ring.visible = halo > 0.001;
    ring.material.opacity = 0.88 * halo;
    ring.scale.setScalar(1 + 0.36 * smooth(phase / 0.7));
  }
  // Refresh shadows as the short exposed leads change, including the settled frame.
  if (phase === 1 || elapsed - lastShadow >= 65) {
    renderer.shadowMap.needsUpdate = true;
    lastShadow = elapsed;
  }
}
function ensureWire(key) {
  if (wireByPair.has(key)) return;
  const pair = pairs.get(key);
  if (pair?.every((name) => outlets.has(name.trim()))) wireByPair.set(key, createWire(pair, key));
}
export function showStep(event, animate) {
  pauseAnimation();
  currentEvent = event;
  for (const key of activePairs.keys()) ensureWire(key);
  clearHover();
  currentKey = event ? keyOf(event.terminals) : null;
  if (event) ensureWire(currentKey);
  if (inspectedKey && !activePairs.has(inspectedKey)) selectWire(null);
  else updatePinLabels();
  for (const [key, wire] of wireByPair) {
    if (key !== currentKey) setExtent(wire, activePairs.has(key) ? 1 : 0);
  }
  lastShadow = -Infinity;
  renderer.shadowMap.needsUpdate = true;
  elapsed = animate && event ? 0 : motionDuration;
  rings.forEach((r) => {
    r.visible = false;
  });
  for (let i = 0; i < 2; i++) {
    if (!event || !wireByPair.has(currentKey)) continue;
    const name = event.terminals[i].trim();
    rings[i].position.copy(pinByName.get(name));
    rings[i].position.y += 0.0034;
    rings[i].material.color.setHex(cableColor(currentKey));
  }
  const missing = new Set();
  for (const key of activePairs.keys())
    if (!wireByPair.has(key))
      for (const name of pairs.get(key)) if (!outlets.has(name.trim())) missing.add(name);
  if (event) for (const name of event.terminals) if (!outlets.has(name.trim())) missing.add(name);
  id('mapping-note').textContent = missing.size ? '未映射端子：' + [...missing].join('、') : '';
  updateEffects();
  draw();
  resumeAnimation();
}
function tick(now) {
  raf = 0;
  if (clock !== null) elapsed = Math.min(motionDuration, elapsed + (now-clock)*Number(speed.value));
  clock = now;
  updateEffects();
  draw();
  resumeAnimation();
}

syncTags = tags;
export async function loadPanel(state) {
  activePairs = state.edges;
  rules = state.answers;
  keyOf = state.pairKey;
  pairs = new Map([...state.wires].map(([key, wire]) => [key, [wire.start, wire.end]]));
  const gltf = await new GLTFLoader().loadAsync(new URL('./panel.glb', import.meta.url).href);
  const af = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  gltf.scene.traverse((node) => {
    if (!node.isMesh) return;
    selectable.push(node);
    node.castShadow = true;
    node.receiveShadow = true;
    for (const material of Array.isArray(node.material) ? node.material : [node.material]) {
      markSurface(material, material.name === 'duct' || material.name === 'rib');
      if (material.map) material.map.anisotropy = af;
    }
  });
  scene.add(gltf.scene);
  prepareWires(gltf);
  preset('angle');
  modelReady = true;
  status.hidden = true;
  wrap.dataset.ready = 'true';
}
