import React from 'react';
import {CalculateMetadataFunction, Composition} from 'remotion';
import {Brief} from './Brief';
import type {Plan} from './types';

const empty: Plan = {
	fps: 25,
	width: 1920,
	height: 1080,
	totalFrames: 250,
	date_line: 'Saturday, December 5, 2026',
	bug_date: 'SAT 05 DEC',
	clock_start_s: 8 * 3600 + 30 * 60,
	ticker: ['Morning Brief'],
	feature_title: null,
	timeline: [{kind: 'open', from: 0, frames: 250, slam: 90}],
	speech: [],
	sounds: {},
	sfx: [],
	bed: null,
};

const calc: CalculateMetadataFunction<Plan> = ({props}) => ({
	durationInFrames: Math.max(1, props.totalFrames),
	fps: props.fps,
	width: props.width,
	height: props.height,
});

export const RemotionRoot: React.FC = () => (
	<Composition
		id="Brief"
		component={Brief as unknown as React.FC<Record<string, unknown>>}
		defaultProps={empty as unknown as Record<string, unknown>}
		calculateMetadata={calc as unknown as CalculateMetadataFunction<Record<string, unknown>>}
		durationInFrames={250}
		fps={25}
		width={1920}
		height={1080}
	/>
);
