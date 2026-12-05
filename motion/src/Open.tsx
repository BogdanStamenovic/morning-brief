import React from 'react';
import {AbsoluteFill, interpolate, random, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {Globe} from './Globe';
import {C, INTER, OSWALD, clamp, enter, inExpo, outExpo} from './theme';

/** Layered text-shadow extrusion: the cheap way to give flat type a 3D slab. */
const extrude = (depth: number, color: string) => {
	const s: string[] = [];
	for (let i = 1; i <= depth; i++) s.push(`${i * 0.6}px ${i}px 0 ${color}`);
	s.push(`0 ${depth + 10}px 40px rgba(0,0,0,.6)`);
	return s.join(',');
};

export const StudioBg: React.FC<{frame: number; tint?: string}> = ({frame, tint = C.navy3}) => {
	const a = frame * 0.004;
	const x1 = 70 + 8 * Math.sin(a);
	const y1 = 20 + 6 * Math.cos(a * 1.3);
	const x2 = 12 + 6 * Math.cos(a * 0.8);
	return (
		<AbsoluteFill
			style={{
				background: `radial-gradient(1300px 760px at ${x1}% ${y1}%, ${tint} 0%, rgba(11,16,32,0) 70%), radial-gradient(1000px 640px at ${x2}% 92%, #3a0d18 0%, rgba(11,16,32,0) 70%), ${C.navy}`,
			}}
		>
			<AbsoluteFill
				style={{
					opacity: 0.22,
					backgroundImage: `linear-gradient(${C.line} 1px, transparent 1px), linear-gradient(90deg, ${C.line} 1px, transparent 1px)`,
					backgroundSize: '80px 80px',
					backgroundPosition: `${(frame * 0.4) % 80}px ${(frame * 0.25) % 80}px`,
				}}
			/>
			{/* slow light beam */}
			<div
				style={{
					position: 'absolute',
					top: -300,
					left: ((frame * 2.2) % 3400) - 900,
					width: 260,
					height: 1700,
					transform: 'rotate(24deg)',
					background: 'linear-gradient(90deg, rgba(120,170,255,0) 0%, rgba(120,170,255,.07) 50%, rgba(120,170,255,0) 100%)',
				}}
			/>
		</AbsoluteFill>
	);
};

export const Logo: React.FC<{frame: number; slam: number; scale?: number; shine?: boolean}> = ({frame, slam, scale = 1, shine = true}) => {
	const {fps} = useVideoConfig();
	const t = frame - (slam - 10);
	const s = spring({frame: t, fps, config: {damping: 11, stiffness: 170, mass: 0.7}});
	const z = interpolate(s, [0, 1], [5.5, 1]);
	const rx = interpolate(s, [0, 1], [70, 0]);
	const op = interpolate(t, [0, 5], [0, 1], clamp);
	const shinePos = interpolate(frame, [slam + 6, slam + 40], [-30, 130], clamp);
	const bar = enter(frame, slam + 2, 12);
	const word = (txt: string, color: string, ext: string, size: number) => (
		<div
			style={{
				fontFamily: OSWALD,
				fontWeight: 700,
				fontSize: size,
				lineHeight: 0.95,
				letterSpacing: 8,
				color,
				textShadow: extrude(14, ext),
				position: 'relative',
			}}
		>
			{txt}
			{shine && (
				<span
					style={{
						position: 'absolute',
						inset: 0,
						color: 'transparent',
						backgroundImage: `linear-gradient(105deg, rgba(255,255,255,0) ${shinePos - 12}%, rgba(255,255,255,.95) ${shinePos}%, rgba(255,255,255,0) ${shinePos + 12}%)`,
						WebkitBackgroundClip: 'text',
						textShadow: 'none',
						backgroundClip: 'text',
					}}
				>
					{txt}
				</span>
			)}
		</div>
	);
	return (
		<div style={{perspective: 1200, transform: `scale(${scale})`}}>
			<div
				style={{
					transform: `translateZ(0) scale(${z}) rotateX(${rx}deg)`,
					opacity: op,
					display: 'flex',
					flexDirection: 'column',
					alignItems: 'center',
				}}
			>
				{word('MORNING', C.white, '#9aa3b8', 200)}
				<div style={{display: 'flex', alignItems: 'center', gap: 26, marginTop: 6}}>
					<div style={{height: 14, width: 180 * bar, background: C.red}} />
					<div style={{background: C.red, padding: '0 34px', boxShadow: `0 16px 0 ${C.redDark}, 0 30px 50px rgba(0,0,0,.5)`, transform: `skewX(-8deg)`}}>
						<div style={{transform: 'skewX(8deg)'}}>{word('BRIEF', C.white, C.redDark, 170)}</div>
					</div>
					<div style={{height: 14, width: 180 * bar, background: C.red}} />
				</div>
			</div>
		</div>
	);
};

export const Flare: React.FC<{x: number; y: number; k: number}> = ({x, y, k}) => (
	<>
		<div
			style={{
				position: 'absolute',
				left: x - 1200 * k,
				top: y - 6,
				width: 2400 * k,
				height: 12,
				borderRadius: 6,
				background: 'linear-gradient(90deg, rgba(120,180,255,0), rgba(190,220,255,.9), rgba(120,180,255,0))',
				opacity: Math.min(1, k * 1.5),
				mixBlendMode: 'screen',
			}}
		/>
		<div
			style={{
				position: 'absolute',
				left: x - 260 * k,
				top: y - 260 * k,
				width: 520 * k,
				height: 520 * k,
				borderRadius: '50%',
				background: 'radial-gradient(circle, rgba(255,255,255,.95) 0%, rgba(150,200,255,.45) 18%, rgba(80,120,255,0) 60%)',
				mixBlendMode: 'screen',
			}}
		/>
	</>
);

export const LiveBug: React.FC<{frame: number}> = ({frame}) => {
	const on = Math.floor(frame / 15) % 2 === 0;
	return (
		<div style={{display: 'flex', alignItems: 'center', gap: 12, background: C.red, padding: '6px 18px', fontFamily: OSWALD, fontWeight: 700, fontSize: 30, letterSpacing: 4, color: '#fff'}}>
			<div style={{width: 16, height: 16, borderRadius: 8, background: '#fff', opacity: on ? 1 : 0.35}} />
			LIVE
		</div>
	);
};

export const Open: React.FC<{slam: number; frames: number; dateLine: string}> = ({slam, frames, dateLine}) => {
	const f = useCurrentFrame();
	// light sweeps before the slam
	const sweeps = [0, 1, 2, 3, 4].map((i) => {
		const start = 4 + i * 14;
		const p = interpolate(f, [start, start + 26], [0, 1], clamp);
		const ang = -28 + random(`a${i}`) * 20;
		const col = i % 2 ? 'rgba(215,38,61,.55)' : 'rgba(200,225,255,.5)';
		return (
			<div
				key={i}
				style={{
					position: 'absolute',
					left: interpolate(p, [0, 1], [-900, 2600]),
					top: -200,
					width: 140 + random(`w${i}`) * 220,
					height: 1500,
					transform: `rotate(${ang}deg)`,
					background: `linear-gradient(90deg, rgba(0,0,0,0), ${col}, rgba(0,0,0,0))`,
					opacity: p > 0 && p < 1 ? 1 : 0,
					mixBlendMode: 'screen',
				}}
			/>
		);
	});
	const globeIn = enter(f, 0, slam, outExpo);
	const flash = interpolate(f, [slam, slam + 2, slam + 12], [0, 1, 0], clamp);
	const shakeAmt = interpolate(f, [slam, slam + 10], [14, 0], clamp);
	const sx = (random(`sx${f}`) - 0.5) * shakeAmt;
	const sy = (random(`sy${f}`) - 0.5) * shakeAmt;
	const flareK = interpolate(f, [slam - 6, slam, slam + 30], [0, 1.1, 0.25], clamp);
	const dateIn = enter(f, slam + 14, 16);
	const liveIn = enter(f, slam + 22, 12);
	// whip out
	const out = interpolate(f, [frames - 12, frames], [0, 1], {...clamp, easing: inExpo});
	const streaks = [0, 1, 2, 3, 4, 5, 6, 7].map((i) => {
		const p = interpolate(f, [slam - 30 + i * 2, slam - 4 + i], [0, 1], clamp);
		const y = 260 + random(`y${i}`) * 560;
		return (
			<div
				key={`s${i}`}
				style={{
					position: 'absolute',
					top: y,
					left: interpolate(p, [0, 1], [i % 2 ? 2100 : -1700, i % 2 ? -1700 : 2100]),
					width: 1400,
					height: 4 + random(`h${i}`) * 10,
					background: i % 3 === 0 ? C.red : 'rgba(255,255,255,.85)',
					opacity: p > 0 && p < 1 ? 0.9 : 0,
					filter: 'blur(1px)',
				}}
			/>
		);
	});
	return (
		<AbsoluteFill style={{background: '#04070f', overflow: 'hidden'}}>
			<AbsoluteFill style={{transform: `translateX(${-out * 1920}px)`, filter: out > 0.02 ? `blur(${out * 20}px)` : undefined}}>
				<StudioBg frame={f} />
				<AbsoluteFill style={{alignItems: 'center', justifyContent: 'center', transform: `translate(${sx}px, ${sy}px)`}}>
					<div style={{position: 'absolute', transform: `scale(${0.55 + 0.6 * globeIn}) translateY(${f > slam ? -10 : 0}px)`, opacity: 0.25 + 0.6 * globeIn}}>
						<Globe frame={f} r={430} />
					</div>
					{sweeps}
					{streaks}
					<div style={{position: 'absolute', top: 290}}>
						<Logo frame={f} slam={slam} />
					</div>
					<div
						style={{
							position: 'absolute',
							top: 790,
							fontFamily: INTER,
							fontSize: 46,
							fontWeight: 600,
							color: C.fg,
							letterSpacing: 2,
							opacity: dateIn,
							clipPath: `inset(0 ${(1 - dateIn) * 50}% 0 ${(1 - dateIn) * 50}%)`,
						}}
					>
						{dateLine.toUpperCase()}
					</div>
					<Flare x={960} y={520} k={flareK} />
				</AbsoluteFill>
				<div style={{position: 'absolute', top: 54, left: 64, transform: `translateX(${(1 - liveIn) * -300}px)`, opacity: liveIn}}>
					<LiveBug frame={f} />
				</div>
				<AbsoluteFill style={{background: '#fff', opacity: flash}} />
			</AbsoluteFill>
			{/* the red wipe that hands over to the show */}
			<div style={{position: 'absolute', top: 0, bottom: 0, left: interpolate(out, [0, 0.6, 1], [2400, 0, -200]), width: 2600, background: C.red, transform: 'skewX(-14deg)'}} />
		</AbsoluteFill>
	);
};
