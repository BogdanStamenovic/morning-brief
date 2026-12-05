import React from 'react';
import {C} from './theme';

const D2R = Math.PI / 180;
const CITIES: [number, number][] = [
	[44.8, 20.46], // Belgrade
	[51.5, -0.12],
	[40.7, -74.0],
	[48.85, 2.35],
	[52.5, 13.4],
	[35.7, 139.7],
	[55.75, 37.6],
	[1.35, 103.8],
	[-33.9, 151.2],
	[37.77, -122.4],
	[25.2, 55.3],
	[-23.5, -46.6],
	[30.0, 31.2],
	[19.4, -99.1],
];

/** Orthographic wireframe globe, rotating with `frame`. Pure SVG, so it is cheap. */
export const Globe: React.FC<{frame: number; r: number; opacity?: number; speed?: number}> = ({frame, r, opacity = 1, speed = 0.45}) => {
	const lam0 = (frame * speed - 20) * D2R;
	const phi0 = 22 * D2R;
	const proj = (lat: number, lon: number) => {
		const phi = lat * D2R;
		const lam = lon * D2R - lam0;
		const cosc = Math.sin(phi0) * Math.sin(phi) + Math.cos(phi0) * Math.cos(phi) * Math.cos(lam);
		const x = r * Math.cos(phi) * Math.sin(lam);
		const y = -r * (Math.cos(phi0) * Math.sin(phi) - Math.sin(phi0) * Math.cos(phi) * Math.cos(lam));
		return {x, y, v: cosc};
	};
	const paths: {d: string; front: boolean}[] = [];
	const line = (pts: {x: number; y: number; v: number}[]) => {
		let cur: string[] = [];
		let front = pts[0].v > 0;
		const flush = () => {
			if (cur.length > 1) paths.push({d: 'M' + cur.join('L'), front});
			cur = [];
		};
		for (const p of pts) {
			const f = p.v > 0;
			if (f !== front) {
				flush();
				front = f;
			}
			cur.push(`${p.x.toFixed(1)},${p.y.toFixed(1)}`);
		}
		flush();
	};
	for (let lon = -180; lon < 180; lon += 20) {
		const pts = [];
		for (let lat = -90; lat <= 90; lat += 6) pts.push(proj(lat, lon));
		line(pts);
	}
	for (let lat = -60; lat <= 60; lat += 20) {
		const pts = [];
		for (let lon = -180; lon <= 180; lon += 6) pts.push(proj(lat, lon));
		line(pts);
	}
	return (
		<svg width={r * 2 + 40} height={r * 2 + 40} viewBox={`${-r - 20} ${-r - 20} ${r * 2 + 40} ${r * 2 + 40}`} style={{opacity, overflow: 'visible'}}>
			<defs>
				<radialGradient id="gl" cx="35%" cy="30%" r="75%">
					<stop offset="0%" stopColor="#2a4a9a" stopOpacity={0.55} />
					<stop offset="70%" stopColor="#0d1838" stopOpacity={0.35} />
					<stop offset="100%" stopColor="#050913" stopOpacity={0.1} />
				</radialGradient>
			</defs>
			<circle r={r} fill="url(#gl)" stroke={C.blue} strokeOpacity={0.6} strokeWidth={2} />
			{paths.map((p, i) => (
				<path key={i} d={p.d} fill="none" stroke={p.front ? '#7fb6ff' : '#3a5a9a'} strokeOpacity={p.front ? 0.55 : 0.14} strokeWidth={p.front ? 1.6 : 1} />
			))}
			{CITIES.map(([la, lo], i) => {
				const p = proj(la, lo);
				if (p.v <= 0.05) return null;
				const pulse = 0.5 + 0.5 * Math.sin(frame * 0.2 + i);
				const main = i === 0;
				return (
					<g key={i} opacity={Math.min(1, p.v * 3)}>
						<circle cx={p.x} cy={p.y} r={(main ? 10 : 5) + pulse * (main ? 14 : 6)} fill={main ? C.red : C.blue} opacity={0.25 * (1 - pulse) + 0.1} />
						<circle cx={p.x} cy={p.y} r={main ? 6 : 3.5} fill={main ? '#ff5468' : '#cfe3ff'} />
					</g>
				);
			})}
		</svg>
	);
};
