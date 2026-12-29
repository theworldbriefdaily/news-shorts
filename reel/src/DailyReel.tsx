import React, {useLayoutEffect, useMemo, useRef} from 'react';
import {AbsoluteFill, Audio, staticFile, useCurrentFrame, interpolate, Easing} from 'remotion';
import {ThreeCanvas} from '@remotion/three';
import {useLoader, useThree} from '@react-three/fiber';
import * as THREE from 'three';
import world from '../public/world.json';
import info from './mapinfo.json';

export const RW = 720, RH = 1280, FPS = 30;
const FOV = 32, BG = '#050a16';
const MAP = info as {lon0: number; lon1: number; my0: number; my1: number};
const mercY = (lat: number) => (180 / Math.PI) * Math.log(Math.tan(Math.PI / 4 + (Math.max(-80, Math.min(84, lat)) * Math.PI) / 360));
const P = (lon: number, lat: number): [number, number] => [lon, mercY(lat)];

const lin = (x: number, a: number, b: number, f = 0, t = 1) =>
  interpolate(x, [a, b], [f, t], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic)});
const clamp01 = (x: number) => Math.min(1, Math.max(0, x));
const easeOutBack = (x: number) => { const c1 = 1.5, c3 = c1 + 1; x = clamp01(x); return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2); };

const ACC: Record<string, string> = {
  WORLD: '#3ba7ff', POLITICS: '#ff5a5f', ECONOMY: '#2fd18b', SCIENCE: '#a78bfa', TECH: '#22d3ee', CLIMATE: '#f59e0b', HEALTH: '#34d399',
  SPORTS: '#fb923c', SPACE: '#818cf8', CULTURE: '#f472b6', DIPLOMACY: '#60a5fa', DISASTER: '#ef4444',
};
const accOf = (c: string) => ACC[c] || ACC.WORLD;

type Seg = {start: number; dur: number; narration: string; caption: string};
export type Props = {script: any; segs: Seg[]; kinds: string[]; total: number; track: any; dateLabel: string; audio: string};

/* ------------------------------------------------------------ geography helpers */
const inRing = (r: number[][], x: number, y: number) => {
  let c = false;
  for (let i = 0, j = r.length - 1; i < r.length; j = i++) {
    const [xi, yi] = r[i], [xj, yj] = r[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) c = !c;
  }
  return c;
};
const countryAt = (lon: number, lat: number): any | null => {
  for (const c of world as any[]) for (const p of c.polys) if (inRing(p[0], lon, lat) && !p.slice(1).some((h: number[][]) => inRing(h, lon, lat))) return c;
  return null;
};
/** how far to pull the camera back so the (main part of the) country fits the frame */
const fitDist = (c: any | null, lon: number, lat: number) => {
  if (!c) return 38;
  let best: number[][] | null = null, area = -1;
  for (const p of c.polys) {
    const r = p[0];
    const has = inRing(r, lon, lat);
    const xs = r.map((q: number[]) => q[0]), ys = r.map((q: number[]) => q[1]);
    const a = (Math.max(...xs) - Math.min(...xs)) * (Math.max(...ys) - Math.min(...ys)) * (has ? 1000 : 1);
    if (a > area) { area = a; best = r; }
  }
  if (!best) return 38;
  const xs = best.map((q) => q[0]), ys = best.map((q) => q[1]);
  const span = Math.max((Math.max(...xs) - Math.min(...xs)) * 1.5, (Math.max(...ys) - Math.min(...ys)) * 1.1);
  return Math.max(30, Math.min(115, 16 + span * 2.2));
};
const byCode = (code: string) => (world as any[]).find((c) => c.code === code);

/* ------------------------------------------------------------ plan: per segment camera + highlights */
type Plan = {keys: number[][]; hl: {c: any; t0: number; t1: number; color: string}[]};
function plan(p: Props): Plan {
  const keys: number[][] = [];
  const hl: Plan['hl'] = [];
  const stories = p.script.stories as any[];
  const idxOf: number[] = []; let k = 0;
  p.kinds.forEach((kind) => idxOf.push(kind === 'story' ? k++ : -1));
  const first = stories[0] || {lat: 20, lon: 40};
  let last = {lon: first.lon, lat: first.lat};
  const mid = (a: any, b: any) => [(a.lon + b.lon) / 2, (a.lat + b.lat) / 2];
  p.segs.forEach((s, i) => {
    const kind = p.kinds[i];
    const end = s.start + s.dur;
    if (kind === 'intro') {
      const cx = stories.reduce((a, x) => a + x.lon, 0) / Math.max(1, stories.length), cy = stories.reduce((a, x) => a + x.lat, 0) / Math.max(1, stories.length);
      const spread = Math.max(...stories.map((x) => Math.abs(x.lon - cx)), 10);
      keys.push([0, cx, cy, Math.min(120, 70 + spread * 0.8), 62, 0], [end, cx + 4, cy, Math.min(100, 60 + spread * 0.7), 60, 5]);
      last = {lon: cx + 4, lat: cy};
    } else if (kind === 'story') {
      const st = stories[idxOf[i]];
      const dd = Math.hypot(st.lon - last.lon, st.lat - last.lat);
      const prevEnd = p.segs[i - 1] ? p.segs[i - 1].start + p.segs[i - 1].dur : 0;
      const arrive = s.start + Math.min(1.3, s.dur * 0.3);
      if (dd > 12) { const m = mid(st, last); keys.push([(prevEnd + arrive) / 2, m[0], m[1], Math.min(130, 40 + dd * 1.6), 60, 0]); }
      const c = (st.highlight && st.highlight.map(byCode).filter(Boolean)) || [countryAt(st.lon, st.lat)].filter(Boolean);
      const fd = st.route ? 40 : fitDist(c[0] || null, st.lon, st.lat);
      keys.push([arrive, st.lon, st.lat, fd, 56, (idxOf[i] % 2 ? 5 : -5)]);
      keys.push([end - 0.05, st.lon + 0.3, st.lat + 0.1, fd * 0.88, 55, (idxOf[i] % 2 ? -3 : 3)]);
      last = {lon: st.lon + 0.3, lat: st.lat + 0.1};
      c.forEach((cc: any) => hl.push({c: cc, t0: s.start + 0.45, t1: end + 0.5, color: accOf(st.category)}));
    } else if (kind === 'outro') {
      keys.push([s.start + 0.6, last.lon, last.lat, 60, 60, 0], [end, last.lon - 8, last.lat, 125, 63, 4]);
    }
    // quiz keeps the last story's camera, slowly pulling back
    else if (keys.length) { const l = keys[keys.length - 1]; keys.push([end - 0.05, l[1], l[2], l[3] + 14, 58, l[5]]); }
  });
  keys.sort((a, b) => a[0] - b[0]);
  const out: number[][] = [];
  for (const kk of keys) if (!out.length || kk[0] > out[out.length - 1][0] + 0.01) out.push(kk);
  return {keys: out, hl};
}

function camAt(keys: number[][], t: number) {
  let v: number[];
  if (t <= keys[0][0]) v = keys[0].slice(1);
  else if (t >= keys[keys.length - 1][0]) v = keys[keys.length - 1].slice(1);
  else {
    let i = 0; while (i < keys.length - 2 && keys[i + 1][0] <= t) i++;
    const a = keys[i], b = keys[i + 1], h = b[0] - a[0], u = (t - a[0]) / h, u2 = u * u, u3 = u2 * u;
    const h00 = 2 * u3 - 3 * u2 + 1, h10 = u3 - 2 * u2 + u, h01 = -2 * u3 + 3 * u2, h11 = u3 - u2;
    v = [];
    for (let c = 1; c <= 5; c++) {
      const tan = (kk: number) => {
        if (kk <= 0 || kk >= keys.length - 1) return 0;
        const q = keys[kk - 1][c], r = keys[kk][c], s = keys[kk + 1][c];
        if (q === r || r === s) return 0;
        return (0.5 * (s - q)) / (keys[kk + 1][0] - keys[kk - 1][0]);
      };
      v.push(h00 * a[c] + h10 * h * tan(i) + h01 * b[c] + h11 * h * tan(i + 1));
    }
  }
  const [lon, lat, d0, el0, h0] = v;
  const dist = d0 * (1 + 0.012 * Math.sin(t * 0.7));
  const head = h0 + 1.5 * Math.sin(t * 0.5);
  const [tx, ty] = P(lon, lat);
  const target = new THREE.Vector3(tx, ty, 0);
  const e = (el0 * Math.PI) / 180, hh = (head * Math.PI) / 180;
  const fwd = new THREE.Vector3(Math.sin(hh), Math.cos(hh), 0);
  const pos = target.clone().addScaledVector(fwd, -dist * Math.cos(e));
  pos.z = dist * Math.sin(e);
  return {pos, target, dist};
}
const projCam = new THREE.PerspectiveCamera(FOV, RW / RH, 0.5, 700);
function proj(keys: number[][], t: number, lon: number, lat: number, z = 0) {
  const c = camAt(keys, t);
  projCam.up.set(0, 0, 1); projCam.position.copy(c.pos); projCam.lookAt(c.target);
  projCam.updateProjectionMatrix(); projCam.updateMatrixWorld();
  const [x, y] = P(lon, lat);
  const v = new THREE.Vector3(x, y, z).project(projCam);
  return {x: (v.x * 0.5 + 0.5) * RW, y: (-v.y * 0.5 + 0.5) * RH, ok: v.z < 1 && v.z > -1};
}

/* ------------------------------------------------------------ 3D */
const Rig: React.FC<{t: number; keys: number[][]}> = ({t, keys}) => {
  const {camera, scene} = useThree();
  const light = useRef<THREE.DirectionalLight>(null);
  useLayoutEffect(() => {
    const c = camAt(keys, t);
    const cam = camera as THREE.PerspectiveCamera;
    cam.up.set(0, 0, 1); cam.position.copy(c.pos); cam.lookAt(c.target); cam.updateProjectionMatrix(); cam.updateMatrixWorld();
    scene.background = new THREE.Color(BG);
    scene.fog = new THREE.Fog(BG, c.dist * 1.1, c.dist * 3.2);
    const l = light.current!;
    l.position.set(c.target.x - 16, c.target.y - 24, 40);
    l.target.position.set(c.target.x, c.target.y, 0); l.target.updateMatrixWorld();
  });
  return (<>
    <ambientLight intensity={1.0} color="#cfe0ff" />
    <hemisphereLight args={['#bcd4ff', '#10182c', 0.25]} />
    <directionalLight ref={light} intensity={1.2} color="#fff1dc" />
  </>);
};
const buildShape = (poly: number[][][]) => {
  const ring = (r: number[][]) => r.map(([lo, la]) => new THREE.Vector2(...P(lo, la)));
  const shape = new THREE.Shape(ring(poly[0]));
  for (let i = 1; i < poly.length; i++) shape.holes.push(new THREE.Path(ring(poly[i])));
  return shape;
};
const Country: React.FC<{c: any; t: number; t0: number; t1: number; color: string}> = ({c, t, t0, t1, color}) => {
  const geoms = useMemo(() => c.polys.map((p: number[][][]) => new THREE.ExtrudeGeometry(buildShape(p), {depth: 1, bevelEnabled: false, curveSegments: 1})), [c]);
  const outlines = useMemo(() => c.polys.map((p: number[][][]) => new THREE.BufferGeometry().setFromPoints(p[0].map(([lo, la]) => new THREE.Vector3(...P(lo, la), 1)))), [c]);
  const col = new THREE.Color(color);
  const capMat = useMemo(() => new THREE.MeshStandardMaterial({color: col.clone().lerp(new THREE.Color('#ffffff'), 0.1), roughness: 0.9, emissive: col, emissiveIntensity: 0.45}), [color]);
  const sideMat = useMemo(() => new THREE.MeshStandardMaterial({color: col.clone().multiplyScalar(0.55), roughness: 0.9, emissive: col.clone().multiplyScalar(0.55), emissiveIntensity: 0.35}), [color]);
  const lineMat = useMemo(() => new THREE.LineBasicMaterial({color: col.clone().lerp(new THREE.Color('#ffffff'), 0.7), transparent: true, opacity: 0.95}), [color]);
  const k = (t - t0) / 0.8, fall = 1 - clamp01((t - t1) / 0.5);
  const flash = k > 0 && k < 1 ? Math.sin(k * Math.PI) : 0;
  capMat.emissiveIntensity = 0.4 + flash * 0.9;
  const size = Math.max(...c.polys.map((p: number[][][]) => Math.max(...p[0].map((q) => q[0])) - Math.min(...p[0].map((q) => q[0]))));
  const H = Math.min(1.6, Math.max(0.35, size * 0.04));
  if (k <= 0 || fall <= 0) return null;
  return (
    <group scale={[1, 1, Math.max(0.0001, easeOutBack(k)) * H * fall]}>
      {geoms.map((g: THREE.BufferGeometry, i: number) => (
        <React.Fragment key={i}>
          <mesh geometry={g} material={[capMat, sideMat]} />
          <primitive object={new THREE.Line(outlines[i], lineMat)} />
        </React.Fragment>))}
    </group>
  );
};
const World: React.FC<{t: number; pl: Plan}> = ({t, pl}) => {
  const base = useLoader(THREE.TextureLoader, staticFile('map.jpg'));
  useMemo(() => { base.colorSpace = THREE.SRGBColorSpace; base.anisotropy = 16; base.generateMipmaps = true; base.minFilter = THREE.LinearMipmapLinearFilter; }, [base]);
  const w = MAP.lon1 - MAP.lon0, h = MAP.my1 - MAP.my0;
  return (<>
    <Rig t={t} keys={pl.keys} />
    <mesh position={[(MAP.lon0 + MAP.lon1) / 2, (MAP.my0 + MAP.my1) / 2, 0]}>
      <planeGeometry args={[w, h]} /><meshStandardMaterial map={base} color="#dfe8f4" roughness={1} metalness={0} />
    </mesh>
    {pl.hl.map((x, i) => <Country key={i} c={x.c} t={t} t0={x.t0} t1={x.t1} color={x.color} />)}
  </>);
};

/* ------------------------------------------------------------ overlays */
const F = {a: 'Anton', m: 'Mont', k: 'Marker'};
const Tag: React.FC<{keys: number[][]; t: number; lon: number; lat: number; text: string; at: number; out: number; bg?: string; color?: string; dy?: number}> =
  ({keys, t, lon, lat, text, at, out, bg = '#fff', color = '#06101f', dy = -30}) => {
    const c = proj(keys, t, lon, lat, 1.4);
    if (!c.ok || t < at || t > out + 0.4) return null;
    const o = lin(t, at, at + 0.35) * (1 - lin(t, out, out + 0.35));
    return <div style={{position: 'absolute', left: Math.min(RW - 20, Math.max(20, c.x)), top: c.y + dy + (1 - lin(t, at, at + 0.35)) * 14, transform: 'translate(-50%,-100%)', opacity: o,
      fontFamily: F.m, fontWeight: 800, fontSize: 24, letterSpacing: 1.5, color, background: bg, padding: '3px 14px', borderRadius: 6, whiteSpace: 'nowrap', boxShadow: '0 6px 16px rgba(0,0,0,.5)'}}>{text}</div>;
  };
const Dot: React.FC<{keys: number[][]; t: number; lon: number; lat: number; at: number; out: number; color: string}> = ({keys, t, lon, lat, at, out, color}) => {
  const c = proj(keys, t, lon, lat, 1.2);
  if (!c.ok || t < at || t > out + 0.3) return null;
  const o = 1 - lin(t, out, out + 0.3), k = ((t - at) % 1.3) / 1.3, s = lin(t, at, at + 0.3);
  return <>
    <div style={{position: 'absolute', left: c.x - 14 * s, top: c.y - 14 * s, width: 28 * s, height: 28 * s, borderRadius: '50%', background: color, border: '4px solid #fff', boxShadow: '0 0 18px ' + color, opacity: o}} />
    <div style={{position: 'absolute', left: c.x - 14 - k * 60, top: c.y - 14 - k * 60, width: 28 + k * 120, height: 28 + k * 120, borderRadius: '50%', border: `3px solid ${color}`, opacity: (1 - k) * 0.8 * o}} />
  </>;
};
const Route: React.FC<{keys: number[][]; t: number; pts: number[][]; t0: number; t1: number; color: string; out: number; dashed?: boolean}> = ({keys, t, pts, t0, t1, color, out, dashed}) => {
  const p = lin(t, t0, t1);
  if (p <= 0 || t > out + 0.4) return null;
  const n = 48, pp: string[] = [];
  for (let k = 0; k <= n * p; k++) {
    const f = (k / n) * (pts.length - 1), i = Math.min(pts.length - 2, Math.floor(f)), r = f - i;
    const c = proj(keys, t, pts[i][0] + (pts[i + 1][0] - pts[i][0]) * r, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * r, 1.2);
    pp.push(`${k ? 'L' : 'M'}${c.x.toFixed(1)} ${c.y.toFixed(1)}`);
  }
  return <svg width={RW} height={RH} style={{position: 'absolute', left: 0, top: 0, opacity: 1 - lin(t, out, out + 0.4)}}>
    <path d={pp.join(' ')} fill="none" stroke={color} strokeWidth={7} strokeLinecap="round" strokeDasharray={dashed ? '4 16' : undefined} style={{filter: `drop-shadow(0 0 8px ${color})`}} />
  </svg>;
};
const Card: React.FC<{y: number; accent: string; at: number; out: number; t: number; children: React.ReactNode}> = ({y, accent, at, out, t, children}) => {
  const p = lin(t, at, at + 0.5) * (1 - lin(t, out, out + 0.35));
  if (p <= 0) return null;
  return <div style={{position: 'absolute', left: 44, right: 44, top: y, opacity: p, transform: `translateY(${(1 - lin(t, at, at + 0.5)) * -26}px)`}}>
    <div style={{background: 'linear-gradient(160deg, rgba(8,16,36,.93), rgba(5,10,24,.88))', borderRadius: 18, borderLeft: `8px solid ${accent}`, padding: '14px 22px', boxShadow: '0 20px 50px rgba(0,0,0,.55)'}}>{children}</div>
  </div>;
};
const Pill: React.FC<{color: string; children: React.ReactNode}> = ({color, children}) => (
  <span style={{display: 'inline-block', background: color, color: '#06101f', fontFamily: F.m, fontWeight: 800, fontSize: 17, letterSpacing: 3, padding: '3px 12px', borderRadius: 20}}>{children}</span>);

const chunks = (text: string, a: number, b: number) => {
  const words = text.split(/\s+/).filter(Boolean);
  const groups: string[][] = []; let cur: string[] = [];
  words.forEach((w) => { cur.push(w); if (cur.length >= 5 || /[.?!।]$/.test(w)) { groups.push(cur); cur = []; } });
  if (cur.length) groups.push(cur);
  const lens = groups.map((g) => g.join(' ').length + 6), tot = lens.reduce((x, y) => x + y, 0);
  let t = a; const dur = b - a;
  return groups.map((g, i) => { const d = (lens[i] / tot) * dur; const o = {words: g, a: t, b: t + d}; t += d; return o; });
};
const Captions: React.FC<{t: number; text: string; a: number; b: number}> = ({t, text, a, b}) => {
  const list = useMemo(() => chunks(text, a, b), [text, a, b]);
  const c = list.find((x) => t >= x.a && t < x.b);
  if (!c) return null;
  const cur = Math.min(c.words.length - 1, Math.floor(((t - c.a) / (c.b - c.a)) * c.words.length));
  const half = c.words.length > 3 ? Math.ceil(c.words.length / 2) : c.words.length;
  const lines = [c.words.slice(0, half), c.words.slice(half)].filter((l) => l.length);
  let n = 0;
  return <div style={{position: 'absolute', left: 30, right: 30, bottom: 190, display: 'flex', justifyContent: 'center', opacity: lin(t, c.a, c.a + 0.1)}}>
    <div style={{background: 'rgba(4,9,20,.72)', borderRadius: 14, padding: '10px 22px', textAlign: 'center', fontFamily: F.m, fontWeight: 800, fontSize: 34, lineHeight: 1.3, textShadow: '0 2px 6px rgba(0,0,0,.8)'}}>
      {lines.map((l, li) => <div key={li}>{l.map((w) => { const i = n++; return <span key={i} style={{color: i === cur ? '#ffc53d' : '#fff', marginRight: 10}}>{w}</span>; })}</div>)}
    </div>
  </div>;
};

const Story: React.FC<{p: Props; pl: Plan; t: number; i: number; k: number; n: number}> = ({p, pl, t, i, k, n}) => {
  const s = p.segs[i], st = p.script.stories[k], acc = accOf(st.category);
  const a = s.start, b = s.start + s.dur;
  const extra = st.exam_fact ? ['EXAM FACT', st.exam_fact] : st.why ? ['KYUN ZAROORI HAI', st.why] : st.impact ? ['ASAR', st.impact] : null;
  return <>
    {st.route && <Route keys={pl.keys} t={t} pts={st.route.points.map((q: any) => [q.lon, q.lat])} t0={a + 1.0} t1={b - 0.8} color={acc} out={b} dashed={st.route.dashed} />}
    {st.route && st.route.points.map((q: any, j: number) => <React.Fragment key={j}>
      <Dot keys={pl.keys} t={t} lon={q.lon} lat={q.lat} at={a + 1.0 + j * (s.dur * 0.2)} out={b} color={acc} />
      <Tag keys={pl.keys} t={t} lon={q.lon} lat={q.lat} text={q.n.toUpperCase()} at={a + 1.1 + j * (s.dur * 0.2)} out={b} dy={-26 - (j % 2) * 34} />
    </React.Fragment>)}
    {!st.route && <>
      <Dot keys={pl.keys} t={t} lon={st.lon} lat={st.lat} at={a + 0.5} out={b} color={acc} />
      <Tag keys={pl.keys} t={t} lon={st.lon} lat={st.lat} text={String(st.location).split(',')[0].toUpperCase()} at={a + 0.7} out={b} bg={acc} color="#06101f" dy={-36} />
    </>}
    <Card y={150} accent={acc} at={a + 0.1} out={b - 0.1} t={t}>
      <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center'}}><Pill color={acc}>{st.category}</Pill><span style={{fontFamily: F.m, fontWeight: 800, fontSize: 18, color: '#9fb0d0', letterSpacing: 2}}>{k + 1}/{n}</span></div>
      <div style={{fontFamily: F.a, fontSize: 44, color: '#fff', letterSpacing: 1, lineHeight: 1.1, marginTop: 8, textTransform: 'uppercase'}}>{st.headline}</div>
    </Card>
    {st.key_fact && <Card y={400} accent="#ffc53d" at={a + 1.6} out={b - 0.1} t={t}>
      <div style={{display: 'flex', alignItems: 'baseline', gap: 14}}>
        <span style={{fontFamily: F.a, fontSize: 70, color: '#ffc53d', lineHeight: 1}}>{st.key_fact}</span>
        <span style={{fontFamily: F.m, fontWeight: 700, fontSize: 24, color: '#e8eefc'}}>{st.key_fact_label}</span>
      </div>
    </Card>}
    {extra && <Card y={820} accent={st.exam_fact ? '#ffc53d' : '#6fb4ff'} at={a + s.dur * 0.45} out={b - 0.1} t={t}>
      <div style={{fontFamily: F.m, fontWeight: 800, fontSize: 16, letterSpacing: 3, color: st.exam_fact ? '#ffc53d' : '#6fb4ff'}}>{extra[0]}</div>
      <div style={{fontFamily: F.m, fontWeight: 700, fontSize: 26, color: '#fff', marginTop: 3, lineHeight: 1.25}}>{extra[1]}</div>
    </Card>}
  </>;
};

const Intro: React.FC<{p: Props; t: number; s: Seg}> = ({p, t, s}) => {
  const o = 1 - lin(t, s.start + s.dur - 0.5, s.start + s.dur);
  return <div style={{position: 'absolute', left: 0, right: 0, top: 210, textAlign: 'center', opacity: o}}>
    <div style={{fontFamily: F.a, fontSize: 96, color: '#fff', lineHeight: 1.0, letterSpacing: 2, textShadow: '0 6px 24px rgba(0,0,0,.85)', opacity: lin(t, 0.2, 0.7), transform: `translateY(${(1 - lin(t, 0.2, 0.7)) * 30}px)`}}>{p.track.intro_l1}</div>
    <div style={{fontFamily: F.a, fontSize: 96, color: '#ffc53d', lineHeight: 1.0, letterSpacing: 2, textShadow: '0 6px 24px rgba(0,0,0,.85)', opacity: lin(t, 0.5, 1.0), transform: `translateY(${(1 - lin(t, 0.5, 1.0)) * 30}px)`}}>{p.track.intro_l2}</div>
    <div style={{display: 'inline-block', marginTop: 22, fontFamily: F.m, fontWeight: 800, fontSize: 24, letterSpacing: 3, color: '#fff', background: 'rgba(255,255,255,.14)', padding: '6px 20px', borderRadius: 24, opacity: lin(t, 0.9, 1.3)}}>{p.dateLabel}</div>
  </div>;
};
const Outro: React.FC<{p: Props; t: number; s: Seg}> = ({p, t, s}) => {
  const q = lin(t, s.start + 0.2, s.start + 0.8);
  return <div style={{position: 'absolute', left: 0, right: 0, top: 250, textAlign: 'center', opacity: q, transform: `translateY(${(1 - q) * 30}px)`}}>
    <div style={{fontFamily: F.a, fontSize: 104, color: '#ffc53d', letterSpacing: 2, textShadow: '0 6px 24px rgba(0,0,0,.85)'}}>{p.track.outro_l1}</div>
    <div style={{fontFamily: F.m, fontWeight: 700, fontSize: 28, color: '#fff', marginTop: 10, textShadow: '0 3px 12px rgba(0,0,0,.9)', padding: '0 50px'}}>{p.track.outro_l2}</div>
    <div style={{display: 'inline-block', marginTop: 26, fontFamily: F.m, fontWeight: 800, fontSize: 32, color: '#06101f', background: '#ffc53d', padding: '8px 28px', borderRadius: 30}}>{p.track.handle}</div>
    <div style={{fontFamily: F.m, fontWeight: 700, fontSize: 22, color: '#ffc53d', marginTop: 16}}>{p.track.outro_cta}</div>
  </div>;
};
const Quiz: React.FC<{p: Props; t: number; s: Seg; ans: boolean}> = ({p, t, s, ans}) => {
  const q = p.script.quiz, L = 'ABCD';
  const a = s.start, b = s.start + s.dur;
  const reveal = ans ? 1 : 0;
  return <div style={{position: 'absolute', left: 40, right: 40, top: 170, opacity: lin(t, a, a + 0.4) * (1 - lin(t, b - 0.3, b))}}>
    <div style={{background: 'linear-gradient(160deg, rgba(8,16,36,.94), rgba(5,10,24,.9))', borderRadius: 20, padding: '20px 24px', borderLeft: '8px solid #ffc53d', boxShadow: '0 20px 50px rgba(0,0,0,.6)'}}>
      <div style={{fontFamily: F.m, fontWeight: 800, fontSize: 18, letterSpacing: 4, color: '#ffc53d'}}>{ans ? 'SAHI JAWAB' : 'AAJ KA QUIZ'}</div>
      <div style={{fontFamily: F.m, fontWeight: 800, fontSize: 30, color: '#fff', marginTop: 8, lineHeight: 1.25}}>{q.question}</div>
      {q.options.map((o: string, i: number) => {
        const right = i === q.answer_index;
        const bg = reveal ? (right ? '#1f9d63' : 'rgba(255,255,255,.07)') : 'rgba(255,255,255,.12)';
        return <div key={i} style={{marginTop: 12, display: 'flex', alignItems: 'center', gap: 14, background: bg, borderRadius: 12, padding: '10px 16px', opacity: reveal && !right ? 0.45 : 1, transform: `translateX(${(1 - lin(t, a + 0.3 + i * 0.15, a + 0.7 + i * 0.15)) * 40}px)`}}>
          <span style={{fontFamily: F.a, fontSize: 30, color: '#ffc53d', width: 34}}>{L[i]}</span>
          <span style={{fontFamily: F.m, fontWeight: 700, fontSize: 26, color: '#fff'}}>{o}</span>
          {reveal && right ? <span style={{marginLeft: 'auto', fontSize: 30, color: '#fff'}}>✔</span> : null}
        </div>;
      })}
    </div>
  </div>;
};

export const DailyReel: React.FC<Props> = (p) => {
  const f = useCurrentFrame();
  const t = f / FPS;
  const pl = useMemo(() => plan(p), [p]);
  const idx = p.segs.findIndex((s) => t >= s.start - 0.05 && t < s.start + s.dur + 0.28);
  const kind = idx >= 0 ? p.kinds[idx] : '';
  let sk = 0; const storyIdx: number[] = p.kinds.map((x) => (x === 'story' ? sk++ : -1));
  const n = p.script.stories.length;
  return (
    <AbsoluteFill style={{background: BG}}>
      <style>{`@font-face{font-family:'Anton';src:url('${staticFile('Anton.ttf')}');}@font-face{font-family:'Mont';src:url('${staticFile('Montserrat.ttf')}');font-weight:100 900;}@font-face{font-family:'Marker';src:url('${staticFile('PermanentMarker.ttf')}');}`}</style>
      <ThreeCanvas width={RW} height={RH} camera={{fov: FOV, near: 0.5, far: 700, position: [0, 0, 50]}} gl={{antialias: true, toneMapping: 0 as any}}>
        <World t={t} pl={pl} />
      </ThreeCanvas>
      <AbsoluteFill style={{background: 'linear-gradient(180deg, rgba(5,10,22,0.6) 0%, rgba(5,10,22,0) 24%, rgba(5,10,22,0) 62%, rgba(5,10,22,0.78) 100%)'}} />
      <div style={{position: 'absolute', left: 0, right: 0, top: 48, textAlign: 'center', fontFamily: F.m, fontWeight: 800, fontSize: 22, letterSpacing: 5, color: '#fff', textShadow: '0 2px 8px rgba(0,0,0,.8)'}}>{String(p.track.brand).replace(/(\S+)$/, '')}<span style={{color: '#ffc53d'}}>{String(p.track.brand).split(' ').pop()}</span></div>
      {kind === 'intro' && <Intro p={p} t={t} s={p.segs[idx]} />}
      {kind === 'story' && <Story p={p} pl={pl} t={t} i={idx} k={storyIdx[idx]} n={n} />}
      {(kind === 'quiz_q' || kind === 'quiz_a') && <Quiz p={p} t={t} s={p.segs[idx]} ans={kind === 'quiz_a'} />}
      {kind === 'outro' && <Outro p={p} t={t} s={p.segs[idx]} />}
      {p.segs.map((s, i) => <Captions key={i} t={t} text={s.caption} a={s.start} b={s.start + s.dur} />)}
      <div style={{position: 'absolute', left: 0, right: 0, bottom: 96, textAlign: 'center', fontFamily: F.m, fontWeight: 700, fontSize: 18, color: '#cfd8ea', opacity: 0.85}}>
        {kind === 'story' ? 'Source: ' + String(p.script.stories[storyIdx[idx]].source_name).split(/\s[-–|:]\s/)[0].slice(0, 32) : ''}</div>
      <div style={{position: 'absolute', left: 36, right: 36, top: 100, display: 'flex', gap: 6}}>
        {p.segs.map((s, i) => <div key={i} style={{flex: 1, height: 4, borderRadius: 2, background: 'rgba(255,255,255,.22)', overflow: 'hidden'}}>
          <div style={{width: `${lin(t, s.start, s.start + s.dur) * 100}%`, height: '100%', background: '#ffc53d'}} /></div>)}
      </div>
      <Audio src={staticFile(p.audio)} />
    </AbsoluteFill>
  );
};
