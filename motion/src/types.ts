export type Quote = {
	symbol: string;
	label: string;
	last: number | null;
	change_pct: number | null;
	month_pct: number | null;
	change_since: string | null;
	currency: string;
	as_of: string | null;
	series: number[];
	times: number[];
};

export type Visual =
	| {type: 'title'}
	| {type: 'photo'; photo: {src: string; blur: string}}
	| {type: 'chart'; quote: Quote | null}
	| {type: 'board'; quotes: Quote[]; since: string}
	| {type: 'agents'; rows: {name: string; line: string}[]}
	| {type: 'listing'; price: number | null; price_text: string; currency: string; title: string; state: string; source: string; img: string | null}
	| {type: 'card'; heading: string; bullets: string[]}
	| {type: 'clip'; src: string; from: number; frames: number; audio: boolean; name: string};

export type ShotItem = {
	kind: 'shot';
	id: string;
	from: number;
	frames: number;
	seg: string;
	seg_title: string;
	seg_index: number;
	shot_index: number;
	featured: boolean;
	accent?: string | null;
	last: boolean;
	audio: string;
	speech: [number, number];
	visual: Visual;
	lower_third: {title: string; sub: string};
	credit: string | null;
	outro_hit?: number;
	text: string;
	turns: Turn[];
	speaker: string;
	quote_of: string | null;
};

/** A dialogue turn, already cleaned of tags and nonverbals; from/to are shot-relative
 * frames, apportioned by word count. */
export type Turn = {tag: string; role: string; guest: boolean; name: string; text: string; from: number; to: number};

export type OpenItem = {kind: 'open'; from: number; frames: number; slam: number};
export type BumperItem = {kind: 'bumper'; from: number; frames: number; title: string; seg: string; featured: boolean; index: number; accent?: string | null};
export type Item = ShotItem | OpenItem | BumperItem;

export type Sound = {src: string; frames: number; marks: Record<string, number>};

export type Plan = {
	fps: number;
	width: number;
	height: number;
	totalFrames: number;
	date_line: string;
	bug_date: string;
	clock_start_s: number;
	ticker: string[];
	feature_title: string | null;
	timeline: Item[];
	speech: [number, number][];
	sounds: Record<string, Sound>;
	sfx: {sound: string; from: number; volume: number}[];
	bed: null | {sound: string; from: number; to: number; loop_start: number; loop_end: number; high: number; low: number; fade_out_from: number};
};
