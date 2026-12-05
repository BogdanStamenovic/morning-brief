import {Easing, interpolate} from 'remotion';

export const C = {
	navy: '#0b1020',
	navy2: '#121a30',
	navy3: '#1b2a55',
	line: '#1e2740',
	fg: '#f2f4f8',
	muted: '#8a93a8',
	red: '#d7263d',
	redDark: '#8e1222',
	blue: '#4ea1ff',
	up: '#2fbf71',
	down: '#e5484d',
	gold: '#f5b642',
	white: '#f5f7fa',
};

export const OSWALD = 'Oswald, Inter, sans-serif';
export const INTER = 'Inter, sans-serif';

export const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;
export const outExpo = Easing.out(Easing.exp);
export const inExpo = Easing.in(Easing.exp);
export const outBack = Easing.out(Easing.back(1.6));
export const inOut = Easing.inOut(Easing.cubic);

/** 0..1 progress of an entrance that starts at `start` and lasts `dur` frames. */
export const enter = (f: number, start: number, dur: number, ease = outExpo) =>
	interpolate(f, [start, start + dur], [0, 1], {...clamp, easing: ease});

/** 1..0 progress of an exit that ends at `end`. */
export const exit = (f: number, end: number, dur: number, ease = inExpo) =>
	interpolate(f, [end - dur, end], [1, 0], {...clamp, easing: ease});

/** A "motion blur feel" for a fast move: blur in px proportional to speed. Cheap because
 * it is only non-zero for the handful of frames the element is actually moving. */
export const speedBlur = (v: number) => (Math.abs(v) < 0.5 ? undefined : `blur(${Math.min(14, Math.abs(v) * 0.08).toFixed(1)}px)`);

export const fmtPrice = (v: number | null | undefined) => {
	if (v === null || v === undefined || Number.isNaN(v)) return '?';
	const d = v < 10 ? 4 : v < 1000 ? 2 : 0;
	return v.toLocaleString('en-US', {minimumFractionDigits: d, maximumFractionDigits: d});
};

export const fmtPct = (v: number | null | undefined, d = 2) =>
	v === null || v === undefined ? '-' : `${v >= 0 ? '+' : ''}${v.toFixed(d)}%`;
