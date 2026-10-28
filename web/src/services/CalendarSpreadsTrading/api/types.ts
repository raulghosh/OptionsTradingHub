import type { components } from "./schema";

type Schemas = components["schemas"];

export type Today = Schemas["TodayResponse"];
export type Regime = Schemas["Regime"];
export type TermCurve = Schemas["TermCurve"];
export type TradingDay = Schemas["TradingDay"];
export type LastRun = Schemas["LastRun"];
export type Freshness = Schemas["Freshness"];
export type Credentials = Schemas["Credentials"];
export type PositionRow = Schemas["PositionRow"];
export type Mark = Schemas["Mark"];
export type CandidatesSummary = Schemas["CandidatesSummary"];
export type CandidateRow = Schemas["CandidateRow"];
export type Action = Mark["action"];
export type Playbook = Regime["playbook"];
