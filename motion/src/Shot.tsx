import React from 'react';
import {AbsoluteFill, Freeze, Img, OffthreadVideo, Sequence, interpolate, staticFile, useCurrentFrame} from 'remotion';
import {RedExit} from './Bumper';
import {Chart, Board} from './Markets';
import {Flare, Logo, StudioBg} from './Open';
import {C, INTER, OSWALD, clamp, enter, exit, fmtPrice, inExpo, outBack, outExpo, speedBlur} from './theme';
import type {ShotItem, Turn} from './types';

const L3_IN = 8;

const Kicker: React.FC<{text: string; f: number; color?: string}> = ({text, f, color = C.red}) => {
	const p = enter(f, 2, 14);
	return (
		<div style={{display: 'flex', alignItems: 'center', gap: 18, opacity: p}}>
			<div style={{width: 60 * p, height: 8, background: color}} />
			<div style={{fontFamily: OSWALD, fontWeight: 600, letterSpacing: 6, color, fontSize: 34, textTransform: 'uppercase', transform: `translateX(${(1 - p) * -40}px)`}}>{text}</div>
		</div>
	);
};

// ------------------------------------------------------------------ photo

const Photo: React.FC<{src: string; blur: string; f: number; dur: number; dir: number}> = ({src, blur, f, dur, dir}) => {
	const t = Math.min(1, f / Math.max(1, dur));
	const fgScale = 1.0 + 0.07 * t;
	const fgX = dir * (-30 + 60 * t);
	const bgScale = 1.25 + 0.05 * t;
	const bgX = dir * (40 - 80 * t) * 0.5;
	const inP = enter(f, 0, 14);
	return (
		<AbsoluteFill style={{background: '#000', overflow: 'hidden'}}>
			<Img src={staticFile(blur)} style={{position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover', transform: `scale(${bgScale}) translateX(${bgX}px)`}} />
			<AbsoluteFill style={{alignItems: 'center', justifyContent: 'center'}}>
				<Img
					src={staticFile(src)}
					style={{
						maxWidth: '100%',
						maxHeight: '100%',
						width: '100%',
						height: '100%',
						objectFit: 'contain',
						transform: `translateX(${fgX}px) scale(${fgScale * interpolate(inP, [0, 1], [1.06, 1])})`,
						filter: 'drop-shadow(0 30px 60px rgba(0,0,0,.6))',
					}}
				/>
			</AbsoluteFill>
			<AbsoluteFill style={{background: 'linear-gradient(to bottom, rgba(0,0,0,.45) 0%, rgba(0,0,0,0) 22%, rgba(0,0,0,0) 55%, rgba(0,0,0,.8) 100%)'}} />
		</AbsoluteFill>
	);
};

// ------------------------------------------------------------------ text visuals

const Card: React.FC<{heading: string; bullets: string[]; kicker: string; f: number}> = ({heading, bullets, kicker, f}) => {
	const h = enter(f, 4, 18);
	return (
		<AbsoluteFill>
			<div style={{position: 'absolute', left: 120, right: 120, top: 150}}>
				<Kicker text={kicker} f={f} />
				<div style={{overflow: 'hidden', margin: '14px 0 40px'}}>
					<div style={{fontFamily: OSWALD, fontWeight: 600, fontSize: 76, lineHeight: 1.08, color: C.fg, transform: `translateY(${(1 - h) * 110}%)`}}>{heading}</div>
				</div>
				{bullets.map((b, i) => {
					const p = enter(f, 14 + i * 9, 16);
					const sq = enter(f, 14 + i * 9, 10, outBack);
					return (
						<div key={i} style={{display: 'flex', alignItems: 'flex-start', gap: 30, margin: '0 0 26px', opacity: p, transform: `translateX(${(1 - p) * 80}px)`}}>
							<div style={{width: 22, height: 22, background: C.red, marginTop: 20, flex: 'none', transform: `scale(${sq}) rotate(${(1 - sq) * 90}deg)`}} />
							<div style={{fontFamily: INTER, fontSize: 46, lineHeight: 1.25, color: C.fg}}>{b}</div>
						</div>
					);
				})}
			</div>
		</AbsoluteFill>
	);
};

const Agents: React.FC<{rows: {name: string; line: string}[]; f: number}> = ({rows, f}) => (
	<AbsoluteFill>
		<div style={{position: 'absolute', left: 120, right: 120, top: 140}}>
			<Kicker text="Overnight · your agents" f={f} />
			<div style={{display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '20px 36px', marginTop: 24}}>
				{rows.map((r, i) => {
					const p = enter(f, 8 + i * 6, 16);
					const bar = enter(f, 8 + i * 6, 10);
					return (
						<div key={i} style={{position: 'relative', background: 'rgba(18,26,48,.88)', padding: '14px 24px 14px 34px', opacity: p, transform: `translateY(${(1 - p) * 40}px) scale(${0.96 + 0.04 * p})`, boxShadow: '0 12px 30px rgba(0,0,0,.35)'}}>
							<div style={{position: 'absolute', left: 0, top: 0, width: 8, height: `${bar * 100}%`, background: C.blue}} />
							<div style={{fontFamily: OSWALD, fontSize: 38, fontWeight: 600, color: C.blue}}>{r.name}</div>
							<div style={{fontFamily: INTER, fontSize: 29, lineHeight: 1.25, marginTop: 4, color: C.fg}}>{r.line}</div>
						</div>
					);
				})}
			</div>
		</div>
	</AbsoluteFill>
);

const Listing: React.FC<{v: Extract<ShotItem['visual'], {type: 'listing'}>; f: number}> = ({v, f}) => {
	const img = enter(f, 2, 18);
	const cnt = interpolate(f, [10, 45], [0, 1], {...clamp, easing: outExpo});
	const price = v.price !== null ? fmtPrice(v.price * cnt) : v.price_text;
	const ok = v.state === 'in_stock';
	const badge = enter(f, 40, 10, outBack);
	return (
		<AbsoluteFill>
			<div style={{position: 'absolute', left: 120, right: 120, top: 150}}>
				<Kicker text="Track · best finds" f={f} color={C.gold} />
				<div style={{display: 'flex', gap: 60, alignItems: 'center', marginTop: 30}}>
					{v.img && (
						<div style={{width: 640, height: 520, flex: 'none', background: '#fff', border: `6px solid ${C.navy2}`, transform: `translateX(${(1 - img) * -200}px)`, opacity: img, boxShadow: '0 30px 60px rgba(0,0,0,.5)', overflow: 'hidden'}}>
							<Img src={staticFile(v.img)} style={{width: '100%', height: '100%', objectFit: 'contain', transform: `scale(${1 + 0.04 * Math.min(1, f / 200)})`}} />
						</div>
					)}
					<div>
						<div style={{fontFamily: OSWALD, fontSize: 120, fontWeight: 700, color: C.gold, fontVariantNumeric: 'tabular-nums'}}>
							{price} <span style={{fontSize: 60}}>{v.currency}</span>
						</div>
						<div style={{fontFamily: INTER, fontSize: 44, lineHeight: 1.25, margin: '10px 0 24px', color: C.fg, opacity: enter(f, 16, 14)}}>{v.title}</div>
						<div style={{display: 'flex', gap: 14, transform: `scale(${badge})`, transformOrigin: 'left center'}}>
							<span style={{fontFamily: OSWALD, fontSize: 34, letterSpacing: 2, padding: '8px 22px', textTransform: 'uppercase', background: ok ? C.up : C.gold, color: ok ? '#00170a' : '#1a1200'}}>
								{ok ? 'stock verified' : `stock ${v.state}`}
							</span>
							<span style={{fontFamily: OSWALD, fontSize: 34, letterSpacing: 2, padding: '8px 22px', textTransform: 'uppercase', background: C.navy2, color: C.muted}}>{v.source}</span>
						</div>
					</div>
				</div>
			</div>
		</AbsoluteFill>
	);
};

const TitleCard: React.FC<{title: string; dateLine: string; f: number}> = ({title, dateLine, f}) => {
	const p = enter(f, 4, 20);
	return (
		<AbsoluteFill>
			<div style={{position: 'absolute', left: 120, right: 120, top: 300}}>
				<Kicker text="Morning Brief" f={f} />
				<div style={{overflow: 'hidden', marginTop: 18}}>
					<div style={{fontFamily: OSWALD, fontWeight: 700, fontSize: 150, lineHeight: 1.0, textTransform: 'uppercase', color: C.white, transform: `translateY(${(1 - p) * 100}%)`}}>{title}</div>
				</div>
				<div style={{height: 8, width: 520 * enter(f, 14, 20), background: C.red, marginTop: 26}} />
				<div style={{fontFamily: INTER, fontSize: 44, color: C.muted, marginTop: 26, opacity: enter(f, 18, 14)}}>{dateLine}</div>
			</div>
		</AbsoluteFill>
	);
};

// ------------------------------------------------------------------ quotes

const splitLines = (text: string, max = 34): string[] => {
	const words = text.split(/\s+/).filter(Boolean);
	const lines: string[] = [];
	let cur = '';
	for (const w of words) {
		if ((cur + ' ' + w).trim().length > max && cur) {
			lines.push(cur);
			cur = w;
		} else cur = (cur + ' ' + w).trim();
	}
	if (cur) lines.push(cur);
	return lines;
};

/** Spread items over the speech window in proportion to their length: the voice reads
 * at a near-constant rate, so this tracks it closely enough for line reveals. */
const timeByLength = (items: string[], start: number, end: number) => {
	const total = items.reduce((a, s) => a + s.length + 4, 0) || 1;
	let acc = start;
	return items.map((s) => {
		const t0 = acc;
		acc += ((s.length + 4) / total) * (end - start);
		return [t0, acc] as [number, number];
	});
};

const AiLabel: React.FC = () => (
	<div style={{position: 'absolute', right: 70, top: 130, fontFamily: INTER, fontSize: 24, fontWeight: 600, color: '#fff', background: 'rgba(0,0,0,.55)', border: `2px solid ${C.gold}`, padding: '6px 16px', letterSpacing: 1, zIndex: 40}}>
		Quote read by AI voice
	</div>
);

const Quote: React.FC<{item: ShotItem; f: number}> = ({item, f}) => {
	const lines = splitLines(item.text);
	const times = timeByLength(lines, item.speech[0], item.speech[1]);
	const photo = item.visual.type === 'photo' ? item.visual.photo : null;
	const marks = enter(f, 0, 14, outBack);
	const size = lines.length > 7 ? 50 : 60;
	return (
		<AbsoluteFill>
			<StudioBg frame={f + item.from} tint="#22305e" />
			{photo && (
				<div style={{position: 'absolute', left: 90, top: 170, width: 560, height: 700, overflow: 'hidden', border: `6px solid ${C.navy2}`, boxShadow: '0 30px 60px rgba(0,0,0,.6)', opacity: enter(f, 2, 16), transform: `translateX(${(1 - enter(f, 2, 16)) * -120}px)`}}>
					<Img src={staticFile(photo.src)} style={{width: '100%', height: '100%', objectFit: 'cover', transform: `scale(${1.05 + 0.05 * Math.min(1, f / item.frames)})`}} />
				</div>
			)}
			<div style={{position: 'absolute', left: photo ? 730 : 200, right: 140, top: 160}}>
				<div style={{fontFamily: OSWALD, fontSize: 260, lineHeight: 0.6, color: C.red, transform: `scale(${marks})`, transformOrigin: 'left top', height: 120}}>“</div>
				{lines.map((l, i) => {
					const p = interpolate(f, [times[i][0] - 4, times[i][0] + 8], [0, 1], {...clamp, easing: outExpo});
					const active = f >= times[i][0] && f < times[i][1];
					return (
						<div key={i} style={{fontFamily: INTER, fontWeight: 600, fontSize: size, lineHeight: 1.28, color: active ? C.white : '#c9d1e3', opacity: 0.12 + 0.88 * p, transform: `translateY(${(1 - p) * 24}px)`}}>
							{l}
						</div>
					);
				})}
				<div style={{marginTop: 34, display: 'flex', alignItems: 'center', gap: 18, opacity: enter(f, 10, 14)}}>
					<div style={{width: 70, height: 6, background: C.red}} />
					<div style={{fontFamily: OSWALD, fontSize: 40, letterSpacing: 2, color: C.gold, textTransform: 'uppercase'}}>{item.quote_of}</div>
				</div>
			</div>
			<AiLabel />
		</AbsoluteFill>
	);
};

const currentTurn = (turns: Turn[], f: number) => {
	const i = turns.findIndex((t) => f >= t.from && f < t.to);
	if (i >= 0) return turns[i];
	return f < (turns[0]?.from ?? 0) ? turns[0] : turns[turns.length - 1];
};

const sides = (turns: Turn[]) => {
	const seen: Turn[] = [];
	for (const t of turns) if (!seen.some((s) => s.tag === t.tag)) seen.push(t);
	return seen.slice(0, 2);
};

const clip = (s: string, n = 230) => (s.length > n ? s.slice(0, n - 3) + '…' : s);

const roleTag = (t: Turn) => (t.guest ? 'Guest' : t.role === 'coanchor' ? 'Co-anchor' : 'Anchor');

/** Host and guest, split screen. The guest side carries the photo (if the shot has
 * one), a name plate and the AI-voice label; the speaking side is lit. */
const Interview: React.FC<{item: ShotItem; f: number}> = ({item, f}) => {
	const cur = currentTurn(item.turns, f);
	const photo = item.visual.type === 'photo' ? item.visual.photo : null;
	return (
		<AbsoluteFill>
			<StudioBg frame={f + item.from} />
			<div style={{position: 'absolute', left: 70, right: 70, top: 140, bottom: 110, display: 'flex', gap: 34}}>
				{sides(item.turns).map((sd, i) => {
					const on = cur && cur.tag === sd.tag;
					const p = enter(f, i * 6, 16);
					const mine = item.turns.filter((t) => t.tag === sd.tag);
					const text = on ? cur.text : mine.filter((t) => t.from <= f).slice(-1)[0]?.text || mine[0]?.text || '';
					const showPhoto = sd.guest && photo;
					return (
						<div key={sd.tag} style={{flex: 1, position: 'relative', background: 'rgba(18,26,48,.92)', border: `4px solid ${on ? (sd.guest ? C.gold : C.red) : C.line}`, overflow: 'hidden', opacity: p, transform: `translateY(${(1 - p) * 60}px)`, boxShadow: on ? '0 0 60px rgba(215,38,61,.3)' : undefined}}>
							{showPhoto && <Img src={staticFile(photo.src)} style={{position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover', opacity: on ? 0.55 : 0.3, transform: `scale(${1.05 + 0.05 * Math.min(1, f / item.frames)})`}} />}
							{showPhoto && <div style={{position: 'absolute', inset: 0, background: 'linear-gradient(to bottom, rgba(11,16,32,.2), rgba(11,16,32,.95) 70%)'}} />}
							<div style={{position: 'absolute', left: 40, right: 40, bottom: 40}}>
								<div style={{fontFamily: INTER, fontSize: 38, lineHeight: 1.3, color: on ? C.white : '#7d869c', marginBottom: 26}}>{clip(text)}</div>
								<div style={{display: 'inline-flex', alignItems: 'stretch'}}>
									<div style={{background: sd.guest ? C.gold : C.red, color: sd.guest ? '#1a1000' : '#fff', fontFamily: OSWALD, fontWeight: 700, fontSize: 24, letterSpacing: 3, padding: '8px 14px', textTransform: 'uppercase'}}>{roleTag(sd)}</div>
									{sd.name.toLowerCase() !== roleTag(sd).toLowerCase() && <div style={{background: 'rgba(245,247,250,.96)', color: C.navy, fontFamily: OSWALD, fontWeight: 700, fontSize: 34, padding: '4px 18px', textTransform: 'uppercase'}}>{sd.name}</div>}
								</div>
							</div>
							{on && <div style={{position: 'absolute', right: 28, top: 28, width: 18, height: 18, borderRadius: 9, background: C.red, opacity: Math.floor(f / 8) % 2 ? 1 : 0.4}} />}
							{sd.guest && <div style={{position: 'absolute', left: 30, top: 26, fontFamily: INTER, fontSize: 22, fontWeight: 600, color: '#fff', background: 'rgba(0,0,0,.6)', border: `2px solid ${C.gold}`, padding: '4px 12px'}}>Quote read by AI voice</div>}
						</div>
					);
				})}
			</div>
		</AbsoluteFill>
	);
};

/** Two hosts talking over the shot's own visual: two name plates where the lower third
 * would be, the speaking one lit and showing a caption of the current turn. */
const DualPlates: React.FC<{item: ShotItem; f: number}> = ({item, f}) => {
	const cur = currentTurn(item.turns, f);
	const out = exit(f, item.frames - 4, 10);
	if (f < L3_IN) return null;
	return (
		<div style={{position: 'absolute', left: 60, right: 60, bottom: 96, display: 'flex', alignItems: 'flex-end', gap: 20, transform: `translateX(${(1 - out) * -1900}px)`}}>
			{sides(item.turns).map((sd, i) => {
				const on = cur && cur.tag === sd.tag;
				const p = enter(f, L3_IN + i * 5, 12);
				return (
					<div key={sd.tag} style={{flex: on ? 2.4 : 1, minWidth: 0, clipPath: `inset(0 ${(1 - p) * 100}% 0 0)`, background: on ? 'rgba(245,247,250,.97)' : 'rgba(18,26,48,.9)', borderLeft: `10px solid ${on ? C.red : C.line}`, padding: '12px 24px', boxShadow: '0 20px 40px rgba(0,0,0,.35)'}}>
						<div style={{fontFamily: OSWALD, fontWeight: 700, fontSize: 40, textTransform: 'uppercase', color: on ? C.navy : C.muted, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis'}}>
							{sd.name}
							{sd.name.toLowerCase() !== roleTag(sd).toLowerCase() && <span style={{fontSize: 22, letterSpacing: 3, marginLeft: 14, color: on ? C.red : C.muted}}>{roleTag(sd).toUpperCase()}</span>}
						</div>
						{on && <div style={{fontFamily: INTER, fontSize: 26, color: '#2a3350', marginTop: 4, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis'}}>{cur.text}</div>}
					</div>
				);
			})}
		</div>
	);
};

// ------------------------------------------------------------------ overlays

const isLight = (hex?: string | null) => {
	if (!hex || !/^#[0-9a-f]{6}$/i.test(hex)) return false;
	const n = parseInt(hex.slice(1), 16);
	return 0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255) > 150;
};

export const LowerThird: React.FC<{tag: string; title: string; sub: string; f: number; dur: number; featured: boolean; accent?: string | null}> = ({tag, title, sub, f, dur, featured, accent}) => {
	const outEnd = dur - 4;
	const tagIn = enter(f, L3_IN, 9);
	const tagV = (enter(f, L3_IN, 9) - enter(f - 1, L3_IN, 9)) * 500;
	const barIn = enter(f, L3_IN + 4, 12);
	const tIn = enter(f, L3_IN + 9, 12);
	const sIn = enter(f, L3_IN + 13, 12);
	const out = exit(f, outEnd, 10);
	const outV = (exit(f, outEnd, 10) - exit(f - 1, outEnd, 10)) * 2200;
	if (f < L3_IN || f > outEnd) return null;
	return (
		<div style={{position: 'absolute', left: 60, right: 60, bottom: 96, transform: `translateX(${(1 - out) * -1900}px)`, filter: speedBlur(outV)}}>
			<div style={{display: 'flex', alignItems: 'stretch'}}>
				<div
					style={{
						display: 'inline-block',
						background: accent || (featured ? C.gold : C.red),
						color: featured || isLight(accent) ? '#1a1000' : '#fff',
						fontFamily: OSWALD,
						fontWeight: 600,
						fontSize: 30,
						letterSpacing: 4,
						padding: '6px 20px',
						textTransform: 'uppercase',
						transform: `translateX(${(1 - tagIn) * -500}px)`,
						filter: speedBlur(tagV),
					}}
				>
					{featured ? `Featured · ${tag}` : tag}
				</div>
			</div>
			<div style={{position: 'relative', maxWidth: 1500, minWidth: 900, width: 'fit-content', clipPath: `inset(0 ${(1 - barIn) * 100}% 0 0)`}}>
				<div style={{background: 'rgba(245,247,250,.97)', padding: '14px 28px 16px', borderLeft: `10px solid ${accent || (featured ? C.gold : C.red)}`, boxShadow: '0 20px 40px rgba(0,0,0,.35)'}}>
					<div style={{overflow: 'hidden'}}>
						<div style={{fontFamily: OSWALD, fontWeight: 700, fontSize: 52, lineHeight: 1.1, textTransform: 'uppercase', color: C.navy, transform: `translateY(${(1 - tIn) * 100}%)`}}>{title}</div>
					</div>
					<div style={{fontFamily: INTER, fontSize: 30, color: '#2a3350', marginTop: 4, opacity: sIn, transform: `translateX(${(1 - sIn) * 30}px)`}}>{sub}</div>
				</div>
				{/* sheen across the bar right after it lands */}
				<div style={{position: 'absolute', inset: 0, background: `linear-gradient(100deg, rgba(255,255,255,0) ${interpolate(f, [L3_IN + 14, L3_IN + 34], [-20, 120], clamp) - 10}%, rgba(255,255,255,.7) ${interpolate(f, [L3_IN + 14, L3_IN + 34], [-20, 120], clamp)}%, rgba(255,255,255,0) ${interpolate(f, [L3_IN + 14, L3_IN + 34], [-20, 120], clamp) + 10}%)`, mixBlendMode: 'overlay'}} />
			</div>
		</div>
	);
};

const Credit: React.FC<{text: string; f: number; label?: string}> = ({text, f, label = 'Photo'}) => {
	const p = enter(f, 20, 12);
	return (
		<div style={{position: 'absolute', right: 60, top: 130, fontFamily: INTER, fontSize: 22, color: '#e8ecf4', background: 'rgba(0,0,0,.5)', padding: '4px 12px', opacity: p, transform: `translateX(${(1 - p) * 40}px)`, borderRight: `4px solid ${C.red}`}}>
			{label}: {text}
		</div>
	);
};

const FeaturedStrap: React.FC<{title: string | null; f: number}> = ({title, f}) => {
	const pulse = 0.6 + 0.4 * Math.sin(f * 0.25);
	return (
		<div style={{position: 'absolute', right: 60, top: 44, height: 64, display: 'flex', alignItems: 'stretch', fontFamily: OSWALD, zIndex: 30}}>
			<div style={{background: C.gold, color: '#1a1000', fontWeight: 700, fontSize: 30, letterSpacing: 5, padding: '12px 20px', display: 'flex', alignItems: 'center', gap: 12}}>
				<div style={{width: 14, height: 14, borderRadius: 7, background: C.red, opacity: pulse}} />
				FEATURED
			</div>
			{title && <div style={{background: 'rgba(11,16,32,.85)', color: C.fg, fontSize: 28, letterSpacing: 2, padding: '14px 20px', maxWidth: 620, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis'}}>{title.toUpperCase()}</div>}
		</div>
	);
};

// ------------------------------------------------------------------ outro

const Outro: React.FC<{item: ShotItem; f: number; dateLine: string}> = ({item, f, dateLine}) => {
	const hit = item.outro_hit ?? item.frames - 75;
	const textOut = exit(f, hit - 2, 12);
	const fadeBlack = interpolate(f, [item.frames - 18, item.frames], [0, 1], clamp);
	const flareK = interpolate(f, [hit - 6, hit, hit + 30], [0, 1, 0.2], clamp);
	return (
		<AbsoluteFill>
			<StudioBg frame={f + item.from} />
			<div style={{opacity: textOut, transform: `scale(${1 + (1 - textOut) * 0.2})`}}>
				<TitleCard title={item.seg_title} dateLine={item.lower_third.sub || dateLine} f={f} />
			</div>
			{f >= hit - 12 && (
				<AbsoluteFill style={{alignItems: 'center', justifyContent: 'center'}}>
					<Logo frame={f} slam={hit} scale={0.8} />
					<div style={{position: 'absolute', top: 760, fontFamily: INTER, fontSize: 40, color: C.fg, letterSpacing: 3, opacity: enter(f, hit + 10, 14)}}>SEE YOU TOMORROW · {dateLine.toUpperCase()}</div>
					<Flare x={960} y={500} k={flareK} />
				</AbsoluteFill>
			)}
			<AbsoluteFill style={{background: '#000', opacity: fadeBlack}} />
		</AbsoluteFill>
	);
};

// ------------------------------------------------------------------ clip

// A video file from the box: its first frame, dimmed, under the anchor's intro, then the
// whole clip with its own sound. The last frame holds through the shot's tail.
const Clip: React.FC<{v: Extract<ShotItem['visual'], {type: 'clip'}>; f: number}> = ({v, f}) => {
	const src = staticFile(v.src);
	const dim = interpolate(f, [v.from - 12, v.from], [0.55, 0], clamp);
	const fit: React.CSSProperties = {width: '100%', height: '100%', objectFit: 'contain'};
	return (
		<AbsoluteFill style={{background: '#000'}}>
			{f < v.from && (
				<Freeze frame={0}>
					<OffthreadVideo src={src} muted style={fit} />
				</Freeze>
			)}
			<Sequence from={v.from} durationInFrames={v.frames} layout="none">
				<OffthreadVideo src={src} muted={!v.audio} style={fit} />
			</Sequence>
			{f >= v.from + v.frames && (
				<Freeze frame={Math.max(0, v.frames - 1)}>
					<OffthreadVideo src={src} muted style={fit} />
				</Freeze>
			)}
			<AbsoluteFill style={{background: `rgba(0,0,0,${dim})`}} />
		</AbsoluteFill>
	);
};

// ------------------------------------------------------------------ shot

export const Shot: React.FC<{item: ShotItem; dateLine: string; featureTitle: string | null}> = ({item, dateLine, featureTitle}) => {
	const f = useCurrentFrame();
	const v = item.visual;
	if (item.last) return <Outro item={item} f={f} dateLine={dateLine} />;
	const dialogue = item.turns.length > 0;
	const interview = dialogue && item.turns.some((t) => t.guest);
	const quote = !dialogue && !!item.quote_of;
	let body: React.ReactNode;
	let studio = true;
	if (interview) body = <Interview item={item} f={f} />;
	else if (quote) body = <Quote item={item} f={f} />;
	else if (v.type === 'photo') {
		studio = false;
		body = <Photo src={v.photo.src} blur={v.photo.blur} f={f} dur={item.frames} dir={item.shot_index % 2 ? -1 : 1} />;
	} else if (v.type === 'chart') body = v.quote ? <Chart q={v.quote} f={f} dur={item.frames} /> : null;
	else if (v.type === 'board') body = <Board quotes={v.quotes} since={v.since} f={f} />;
	else if (v.type === 'agents') body = <Agents rows={v.rows} f={f} />;
	else if (v.type === 'listing') body = <Listing v={v} f={f} />;
	else if (v.type === 'card') body = <Card heading={v.heading} bullets={v.bullets} kicker={item.seg_title} f={f} />;
	else if (v.type === 'clip') {
		studio = false;
		body = <Clip v={v} f={f} />;
	} else body = <TitleCard title={item.seg_title} dateLine={dateLine} f={f} />;
	const showL3 = v.type !== 'title' && !quote && !dialogue && (item.lower_third.title || item.lower_third.sub);
	// a quick light sweep on every cut, so cuts read as produced transitions
	const sweep = interpolate(f, [0, 9], [-600, 2400], {...clamp, easing: inExpo});
	return (
		<AbsoluteFill style={{overflow: 'hidden'}}>
			{studio && !quote && <StudioBg frame={f + item.from} tint={item.featured ? '#3a1730' : C.navy3} />}
			{body}
			{showL3 && <LowerThird tag={item.seg_title} title={item.lower_third.title} sub={item.lower_third.sub} f={f} dur={v.type === 'clip' ? v.from : item.frames} featured={item.featured} accent={item.accent} />}
			{dialogue && !interview && <DualPlates item={item} f={f} />}
			{item.credit && v.type === 'photo' && !quote && !interview && <Credit text={item.credit} f={f} />}
			{v.type === 'clip' && f >= v.from && f < v.from + v.frames && <Credit text={item.credit || v.name} f={f - v.from} label="Video" />}
			{item.featured && <FeaturedStrap title={featureTitle} f={f} />}
			{f < 10 && item.shot_index > 0 && <div style={{position: 'absolute', top: -100, left: sweep, width: 200, height: 1400, transform: 'rotate(18deg)', background: 'linear-gradient(90deg, rgba(255,255,255,0), rgba(255,255,255,.35), rgba(255,255,255,0))'}} />}
			{item.shot_index === 0 && <RedExit frame={f} />}
		</AbsoluteFill>
	);
};

