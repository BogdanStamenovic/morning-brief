import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {StudioBg} from './Open';
import {C, OSWALD, clamp, enter, inExpo, outExpo} from './theme';

export const BUMPER_LEAD = 8;

/** Segment title wipe. Starts BUMPER_LEAD frames early, over the tail of the previous
 * shot, and ends fully covered in red; the next shot wipes the red away. */
export const Bumper: React.FC<{title: string; frames: number; featured: boolean; index: number; accent?: string | null}> = ({title, frames, featured, index, accent: deskAccent}) => {
	const f = useCurrentFrame() - BUMPER_LEAD;
	const total = frames;
	const inP = interpolate(f, [-BUMPER_LEAD, 0], [0, 1], {...clamp, easing: outExpo});
	const navyP = interpolate(f, [-2, 8], [0, 1], {...clamp, easing: outExpo});
	const outP = interpolate(f, [total - 10, total], [0, 1], {...clamp, easing: inExpo});
	const titleIn = enter(f, 6, 14);
	const track = interpolate(titleIn, [0, 1], [60, 10]);
	const lineP = enter(f, 10, 18);
	const accent = deskAccent || (featured ? C.gold : C.red);
	const flashOn = featured && Math.floor(f / 5) % 2 === 0 && f < 30;
	return (
		<AbsoluteFill style={{overflow: 'hidden'}}>
			{/* red leading panel (gone once the navy has covered the frame) */}
			{navyP < 0.999 && <div style={{position: 'absolute', top: -50, bottom: -50, left: interpolate(inP, [0, 1], [2400, -300]), width: 2600, background: C.red, transform: 'skewX(-14deg)'}} />}
			{/* navy follows */}
			<div style={{position: 'absolute', inset: 0, left: interpolate(navyP, [0, 1], [2100, 0]), overflow: 'hidden'}}>
				<div style={{position: 'absolute', left: interpolate(navyP, [0, 1], [-2100, 0]), top: 0, width: 1920, height: 1080}}>
					<StudioBg frame={f + index * 100} tint={featured ? '#4a1420' : C.navy3} />
					<AbsoluteFill style={{alignItems: 'center', justifyContent: 'center'}}>
						{featured && (
							<div
								style={{
									fontFamily: OSWALD,
									fontWeight: 700,
									fontSize: 44,
									letterSpacing: 14,
									color: '#1a1000',
									background: flashOn ? '#fff' : C.gold,
									padding: '6px 30px',
									marginBottom: 26,
									transform: `scale(${0.6 + 0.4 * enter(f, 2, 10)})`,
									opacity: enter(f, 2, 6),
								}}
							>
								FEATURED REPORT
							</div>
						)}
						<div style={{width: 1500 * lineP, height: 6, background: accent, marginBottom: 26}} />
						<div
							style={{
								fontFamily: OSWALD,
								fontWeight: 700,
								fontSize: 150,
								lineHeight: 1,
								color: C.white,
								letterSpacing: track,
								opacity: titleIn,
								transform: `scale(${interpolate(titleIn, [0, 1], [1.25, 1])})`,
								textShadow: '0 12px 40px rgba(0,0,0,.6)',
								whiteSpace: 'nowrap',
							}}
						>
							{title}
						</div>
						<div style={{width: 1500 * lineP, height: 6, background: accent, marginTop: 30}} />
						<div style={{marginTop: 26, fontFamily: OSWALD, fontSize: 34, letterSpacing: 10, color: C.muted, opacity: enter(f, 16, 10)}}>MORNING BRIEF</div>
					</AbsoluteFill>
				</div>
			</div>
			{/* out: red covers everything; the next shot wipes it away */}
			<div style={{position: 'absolute', top: -50, bottom: -50, left: interpolate(outP, [0, 1], [2400, -350]), width: 2700, background: C.red, transform: 'skewX(-14deg)'}} />
		</AbsoluteFill>
	);
};

/** The red panel leaving at the start of a segment's first shot. */
export const RedExit: React.FC<{frame: number}> = ({frame}) => {
	const p = interpolate(frame, [0, 10], [0, 1], {...clamp, easing: outExpo});
	if (p >= 1) return null;
	return <div style={{position: 'absolute', top: -50, bottom: -50, left: interpolate(p, [0, 1], [-350, -3200]), width: 2700, background: C.red, transform: 'skewX(-14deg)', zIndex: 50}} />;
};
