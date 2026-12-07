import React, {useEffect, useMemo, useState} from 'react';
import {AbsoluteFill, Audio, Sequence, continueRender, delayRender, interpolate, staticFile, useCurrentFrame} from 'remotion';
import {BUMPER_LEAD, Bumper} from './Bumper';
import {Open} from './Open';
import {Shot} from './Shot';
import {C, INTER, OSWALD, clamp, enter} from './theme';
import type {Plan, ShotItem} from './types';

const TICKER_SPEED = 5; // px per frame (125 px/s)
const SEP = 70;

const useFonts = (ticker: string[]) => {
	const [handle] = useState(() => delayRender('fonts'));
	const [widths, setWidths] = useState<number[] | null>(null);
	useEffect(() => {
		const faces = [
			new FontFace('Inter', `url(${staticFile('fonts/Inter.ttf')})`, {weight: '100 900'}),
			new FontFace('Oswald', `url(${staticFile('fonts/Oswald.ttf')})`, {weight: '200 700'}),
		];
		Promise.all(faces.map((f) => f.load()))
			.then((loaded) => {
				loaded.forEach((f) => (document.fonts as unknown as Set<FontFace>).add(f));
				const cv = document.createElement('canvas').getContext('2d')!;
				cv.font = '600 34px Inter';
				setWidths(ticker.map((t) => Math.ceil(cv.measureText(t).width) + SEP));
				continueRender(handle);
			})
			.catch((e) => {
				// Fonts are cosmetic: render with fallbacks rather than fail the show.
				console.error('font load failed', e);
				setWidths(ticker.map((t) => t.length * 19 + SEP));
				continueRender(handle);
			});
	}, [handle, ticker]);
	return widths;
};

const fmtClock = (s: number) => {
	const t = ((s % 86400) + 86400) % 86400;
	const p = (n: number) => String(n).padStart(2, '0');
	return `${p(Math.floor(t / 3600))}:${p(Math.floor((t % 3600) / 60))}:${p(t % 60)}`;
};

const Chrome: React.FC<{plan: Plan; widths: number[]; start: number; hideAt: number}> = ({plan, widths, start, hideAt}) => {
	const F = useCurrentFrame() + start;
	const f = F - start;
	const inP = enter(f, 4, 14);
	const tickIn = enter(f, 10, 16);
	const out = interpolate(F, [hideAt, hideAt + 12], [1, 0], clamp);
	if (out <= 0) return null;
	// A negative clock_start_s means "recorded": a ticking clock would show the wrong
	// time whenever the brief is replayed, so show when it was produced instead.
	const recorded = plan.clock_start_s < 0;
	const clock = recorded ? `RECORDED ${fmtClock(-plan.clock_start_s - 1).slice(0, 5)}` : fmtClock(plan.clock_start_s + Math.floor(F / plan.fps));
	const sheen = interpolate(F % 300, [0, 30], [-30, 130], clamp);
	const cycle = widths.reduce((a, b) => a + b, 0) || 1;
	let tx = 1700 - f * TICKER_SPEED;
	if (tx < -cycle) tx = -cycle + ((tx + cycle) % cycle);
	const live = Math.floor(F / 15) % 2 === 0;
	const items = [...plan.ticker, ...plan.ticker, ...plan.ticker];
	return (
		<AbsoluteFill style={{opacity: out, zIndex: 100}}>
			{/* bug */}
			<div style={{position: 'absolute', top: 44, left: 60, height: 64, display: 'flex', alignItems: 'stretch', transform: `translateX(${(1 - inP) * -700}px)`}}>
				<div style={{position: 'relative', overflow: 'hidden', background: C.red, fontFamily: OSWALD, fontWeight: 700, fontSize: 36, letterSpacing: 3, padding: '8px 22px', color: '#fff'}}>
					MORNING BRIEF
					<div style={{position: 'absolute', inset: 0, background: `linear-gradient(100deg, rgba(255,255,255,0) ${sheen - 12}%, rgba(255,255,255,.55) ${sheen}%, rgba(255,255,255,0) ${sheen + 12}%)`}} />
				</div>
				<div style={{background: 'rgba(11,16,32,.88)', fontFamily: OSWALD, fontSize: 32, letterSpacing: 2, padding: '10px 22px', color: '#cfd6e6'}}>{plan.bug_date}</div>
				<div style={{background: 'rgba(245,247,250,.95)', fontFamily: OSWALD, fontSize: 32, letterSpacing: 2, padding: '10px 20px', color: C.navy, display: 'flex', alignItems: 'center', gap: 12, fontVariantNumeric: 'tabular-nums'}}>
					{!recorded && <div style={{width: 12, height: 12, borderRadius: 6, background: C.red, opacity: live ? 1 : 0.3}} />}
					{clock}
					<span style={{fontSize: 20, color: '#4a5570', letterSpacing: 2}}>BELGRADE</span>
				</div>
			</div>
			{/* ticker */}
			<div style={{position: 'absolute', left: 0, right: 0, bottom: 0, height: 64, background: '#0a0f1d', borderTop: `4px solid ${C.red}`, transform: `translateY(${(1 - tickIn) * 80}px)`, overflow: 'hidden'}}>
				<div style={{position: 'absolute', left: 210, top: 0, bottom: 0, display: 'flex', alignItems: 'center', whiteSpace: 'nowrap', transform: `translateX(${tx}px)`, fontFamily: INTER, fontWeight: 600, fontSize: 34, color: '#fff'}}>
					{items.map((t, i) => (
						<div key={i} style={{width: widths[i % widths.length], display: 'flex', alignItems: 'center', flex: 'none'}}>
							<span>{t}</span>
							<span style={{display: 'inline-block', width: 14, height: 14, background: C.red, transform: 'rotate(45deg)', marginLeft: (SEP - 14) / 2}} />
						</div>
					))}
				</div>
				<div style={{position: 'absolute', left: 0, top: 0, bottom: 0, width: 210, background: C.red, fontFamily: OSWALD, fontWeight: 700, fontSize: 32, letterSpacing: 3, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#fff', boxShadow: '12px 0 20px rgba(0,0,0,.5)'}}>LATEST</div>
			</div>
		</AbsoluteFill>
	);
};

const bedCurve = (plan: Plan): number[] => {
	const b = plan.bed!;
	const n = b.to - b.from;
	const g = new Array<number>(n).fill(b.high);
	const PRE = 6;
	const POST = 14;
	for (const [a0, b0] of plan.speech) {
		for (let F = a0 - PRE; F < b0 + POST; F++) {
			const i = F - b.from;
			if (i < 0 || i >= n) continue;
			let v = b.low;
			if (F < a0) v = b.low + ((b.high - b.low) * (a0 - F)) / PRE;
			else if (F >= b0) v = b.low + ((b.high - b.low) * (F - b0)) / POST;
			g[i] = Math.min(g[i], v);
		}
	}
	for (let i = 0; i < n; i++) {
		const F = i + b.from;
		let k = Math.min(1, i / 50);
		if (F >= b.fade_out_from) k *= Math.max(0, 1 - (F - b.fade_out_from) / 50);
		g[i] = Math.round(g[i] * k * 100) / 100;
	}
	return g;
};

export const Brief: React.FC<Plan> = (plan) => {
	const widths = useFonts(plan.ticker);
	const curve = useMemo(() => (plan.bed ? bedCurve(plan) : []), [plan]);
	const open = plan.timeline.find((x) => x.kind === 'open');
	const openFrames = open ? open.frames : 0;
	const last = plan.timeline[plan.timeline.length - 1] as ShotItem;
	const hideAt = last && last.kind === 'shot' ? last.from + (last.outro_hit ?? last.frames - 75) - 14 : plan.totalFrames;
	return (
		<AbsoluteFill style={{background: C.navy}}>
			{plan.timeline.map((it, i) => {
				if (it.kind === 'open')
					return (
						<Sequence key={i} from={it.from} durationInFrames={it.frames} name="open">
							<Open slam={it.slam} frames={it.frames} dateLine={plan.date_line} />
						</Sequence>
					);
				if (it.kind === 'bumper')
					return (
						<Sequence key={i} from={it.from - BUMPER_LEAD} durationInFrames={it.frames + BUMPER_LEAD} name={`bumper ${it.seg}`} style={{zIndex: 20}}>
							<Bumper title={it.title} frames={it.frames} featured={it.featured} index={it.index} accent={it.accent} />
						</Sequence>
					);
				return (
					<Sequence key={i} from={it.from} durationInFrames={it.frames} name={it.id}>
						<Shot item={it} dateLine={plan.date_line} featureTitle={plan.feature_title} />
						<Audio src={staticFile(it.audio)} />
					</Sequence>
				);
			})}
			{widths && (
				<Sequence from={openFrames} name="chrome" style={{zIndex: 100}}>
					<Chrome plan={plan} widths={widths} start={openFrames} hideAt={hideAt} />
				</Sequence>
			)}
			{plan.sfx.map((s, i) => {
				const snd = plan.sounds[s.sound];
				if (!snd) return null;
				return (
					<Sequence key={`sfx${i}`} from={s.from} durationInFrames={Math.max(1, Math.min(snd.frames, plan.totalFrames - s.from))} layout="none" name={`sfx ${s.sound}`}>
						<Audio src={staticFile(snd.src)} volume={s.volume} />
					</Sequence>
				);
			})}
			{plan.bed && plan.sounds[plan.bed.sound] && (
				<Sequence from={plan.bed.from} durationInFrames={plan.bed.to - plan.bed.from} layout="none" name="bed">
					<Audio
						src={staticFile(plan.sounds[plan.bed.sound].src)}
						loop
						loopVolumeCurveBehavior="extend"
						trimBefore={plan.bed.loop_start > 0 ? plan.bed.loop_start : undefined}
						trimAfter={plan.bed.loop_end < plan.sounds[plan.bed.sound].frames ? plan.bed.loop_end : undefined}
						volume={(f: number) => curve[Math.min(curve.length - 1, Math.max(0, f))] ?? 0}
					/>
				</Sequence>
			)}
		</AbsoluteFill>
	);
};
