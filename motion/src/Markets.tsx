import React from 'react';
import {AbsoluteFill, interpolate} from 'remotion';
import {C, INTER, OSWALD, clamp, enter, fmtPct, fmtPrice, inOut, outExpo} from './theme';
import type {Quote} from './types';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const fmtDay = (t: number) => {
	const d = new Date(t * 1000);
	return `${MONTHS[d.getUTCMonth()]} ${d.getUTCDate()}`;
};

/** A one-month line chart that draws itself on, with the last value counting up. */
export const Chart: React.FC<{q: Quote; f: number; dur: number}> = ({q, f, dur}) => {
	const s = q.series;
	if (s.length < 2) return null;
	const up = s[s.length - 1] >= s[0];
	const col = up ? C.up : C.down;
	const X0 = 140;
	const X1 = 1780;
	const Y0 = 330;
	const Y1 = 830;
	let lo = Math.min(...s);
	let hi = Math.max(...s);
	const pad = (hi - lo) * 0.12 || 1;
	lo -= pad;
	hi += pad;
	const px = (i: number) => X0 + ((X1 - X0) * i) / (s.length - 1);
	const py = (v: number) => Y1 - ((v - lo) / (hi - lo)) * (Y1 - Y0);
	const draw = interpolate(f, [12, 12 + Math.min(70, dur * 0.4)], [0, 1], {...clamp, easing: inOut});
	// position along the series (fractional index) the pen has reached
	const pos = draw * (s.length - 1);
	const k = Math.floor(pos);
	const frac = pos - k;
	const pts: [number, number][] = [];
	for (let i = 0; i <= k; i++) pts.push([px(i), py(s[i])]);
	if (k < s.length - 1) pts.push([px(k + frac), py(s[k] + (s[k + 1] - s[k]) * frac)]);
	const d = 'M' + pts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join('L');
	const area = d + `L${pts[pts.length - 1][0].toFixed(1)},${Y1}L${X0},${Y1}Z`;
	const tip = pts[pts.length - 1];
	const curVal = k < s.length - 1 ? s[k] + (s[k + 1] - s[k]) * frac : s[s.length - 1];
	const pulse = 0.5 + 0.5 * Math.sin(f * 0.3);
	const head = enter(f, 0, 16);
	const chIn = enter(f, 12 + 70, 12);
	const ticks = [0, 0.25, 0.5, 0.75, 1].map((t) => lo + (hi - lo) * t);
	const xl = [0, Math.floor((s.length - 1) / 3), Math.floor((2 * (s.length - 1)) / 3), s.length - 1];
	return (
		<AbsoluteFill>
			<div style={{position: 'absolute', left: 140, top: 130, opacity: head, transform: `translateY(${(1 - head) * 30}px)`}}>
				<div style={{fontFamily: OSWALD, fontWeight: 700, fontSize: 84, color: C.fg, lineHeight: 1}}>{q.label}</div>
				<div style={{fontFamily: INTER, fontSize: 40, color: C.muted, marginTop: 12, fontVariantNumeric: 'tabular-nums'}}>
					<span style={{color: C.fg, fontWeight: 700}}>{fmtPrice(curVal)}</span> {q.currency} · 1 month
				</div>
			</div>
			{q.change_pct !== null && (
				<div style={{position: 'absolute', right: 140, top: 130, textAlign: 'right', opacity: chIn, transform: `scale(${0.8 + 0.2 * chIn})`, transformOrigin: 'right top'}}>
					<div style={{fontFamily: OSWALD, fontWeight: 700, fontSize: 92, color: q.change_pct >= 0 ? C.up : C.down, lineHeight: 1}}>
						{q.change_pct >= 0 ? '▲' : '▼'} {fmtPct(q.change_pct, 1)}
					</div>
					<div style={{fontFamily: INTER, fontSize: 28, color: C.muted, marginTop: 8}}>since {q.change_since} close</div>
				</div>
			)}
			<svg width={1920} height={1080} style={{position: 'absolute', inset: 0}}>
				<defs>
					<linearGradient id="af" x1="0" x2="0" y1="0" y2="1">
						<stop offset="0%" stopColor={col} stopOpacity={0.35} />
						<stop offset="100%" stopColor={col} stopOpacity={0} />
					</linearGradient>
				</defs>
				{ticks.map((t, i) => (
					<g key={i} opacity={enter(f, 4 + i * 2, 10)}>
						<line x1={X0} x2={X1} y1={py(t)} y2={py(t)} stroke={C.line} strokeWidth={2} />
						<text x={X1 + 14} y={py(t) + 9} fill={C.muted} fontSize={24} fontFamily="Inter">
							{fmtPrice(t)}
						</text>
					</g>
				))}
				{xl.map((i) => (
					<text key={i} x={px(i)} y={Y1 + 44} fill={C.muted} fontSize={24} fontFamily="Inter" textAnchor="middle" opacity={enter(f, 6, 10)}>
						{q.times[i] ? fmtDay(q.times[i]) : ''}
					</text>
				))}
				<path d={area} fill="url(#af)" />
				<path d={d} fill="none" stroke={col} strokeWidth={6} strokeLinejoin="round" strokeLinecap="round" style={{filter: `drop-shadow(0 0 10px ${col})`}} />
				{draw > 0 && (
					<>
						<circle cx={tip[0]} cy={tip[1]} r={14 + 16 * pulse} fill={col} opacity={0.25} />
						<circle cx={tip[0]} cy={tip[1]} r={11} fill={col} stroke="#fff" strokeWidth={3} />
					</>
				)}
			</svg>
			<div style={{position: 'absolute', left: 140, bottom: 200, fontFamily: INTER, fontSize: 22, color: C.muted}}>Source: Yahoo Finance · as of {(q.as_of || '').replace('T', ' ')} UTC</div>
		</AbsoluteFill>
	);
};

const Spark: React.FC<{s: number[]; col: string; p: number}> = ({s, col, p}) => {
	if (s.length < 2) return <div style={{width: 220}} />;
	const lo = Math.min(...s);
	const hi = Math.max(...s);
	const n = Math.max(2, Math.ceil(s.length * p));
	const d = s
		.slice(0, n)
		.map((v, i) => `${i ? 'L' : 'M'}${((i / (s.length - 1)) * 220).toFixed(1)},${(50 - ((v - lo) / (hi - lo || 1)) * 46).toFixed(1)}`)
		.join('');
	return (
		<svg width={220} height={54}>
			<path d={d} fill="none" stroke={col} strokeWidth={3} />
		</svg>
	);
};

/** Market board: rows slide in staggered; values count up; change colour by direction. */
export const Board: React.FC<{quotes: Quote[]; since: string; f: number}> = ({quotes, since, f}) => (
	<AbsoluteFill>
		<div style={{position: 'absolute', left: 120, right: 120, top: 110}}>
			<div style={{display: 'flex', alignItems: 'center', gap: 18, opacity: enter(f, 0, 12)}}>
				<div style={{width: 60, height: 8, background: C.red}} />
				<div style={{fontFamily: OSWALD, fontWeight: 600, letterSpacing: 6, color: C.red, fontSize: 34}}>MARKETS</div>
			</div>
			<div style={{marginTop: 14}}>
				{quotes.map((q, i) => {
					const p = enter(f, 6 + i * 4, 16);
					const cnt = interpolate(f, [8 + i * 4, 40 + i * 4], [0, 1], {...clamp, easing: outExpo});
					const ch = q.change_pct;
					const col = (ch ?? 0) >= 0 ? C.up : C.down;
					const last = q.last ?? 0;
					const base = q.series.length ? q.series[0] : last;
					return (
						<div
							key={q.symbol}
							style={{
								display: 'flex',
								alignItems: 'center',
								height: 64,
								borderBottom: `2px solid ${C.line}`,
								opacity: p,
								transform: `translateX(${(1 - p) * 300}px)`,
								background: i % 2 ? 'rgba(18,26,48,.35)' : 'transparent',
								padding: '0 18px',
							}}
						>
							<div style={{fontFamily: INTER, fontWeight: 600, fontSize: 38, color: C.fg, width: 430}}>{q.label}</div>
							<Spark s={q.series} col={(q.series[q.series.length - 1] ?? 0) >= (q.series[0] ?? 0) ? C.up : C.down} p={cnt} />
							<div style={{fontFamily: INTER, fontSize: 40, color: C.fg, flex: 1, textAlign: 'right', fontVariantNumeric: 'tabular-nums'}}>
								{fmtPrice(base + (last - base) * cnt)} <span style={{color: C.muted, fontSize: 30}}>{q.currency}</span>
							</div>
							<div style={{fontFamily: INTER, fontWeight: 700, fontSize: 40, color: col, width: 260, textAlign: 'right', fontVariantNumeric: 'tabular-nums'}}>
								{ch === null ? '-' : `${ch >= 0 ? '▲' : '▼'} ${fmtPct(ch * cnt)}`}
							</div>
						</div>
					);
				})}
			</div>
			<div style={{fontFamily: INTER, fontSize: 24, color: C.muted, marginTop: 18, opacity: enter(f, 50, 14)}}>
				Change since the {since} close for each instrument; crypto trades around the clock. Source: Yahoo Finance.
			</div>
		</div>
	</AbsoluteFill>
);
