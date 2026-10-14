import type { components } from "./schema";
type S = components["schemas"];
// FastAPI response serialization includes default-valued fields.
export type Repository = Required<S["RepositoryOverview"]>;
export type Commit = S["Commit"];
export type Catalog = S["TestCatalog"];
export type History = S["InvestigationSummary"];
export type Suspect = Required<S["Suspect"]>;
export type Investigation = Omit<S["Investigation"], "suspects"> & {
  suspects: Suspect[];
};
export type Run = Required<S["CoverageRun"]>;
export type Experiment = Omit<Required<S["Experiment"]>, "candidate"> & {
  candidate: Suspect;
};
export type Report = Omit<S["VerificationReport"], "experiment" | "runs"> & {
  experiment: Experiment;
  runs: Run[];
};
export type Graph = S["EvidenceGraph"];
export type GraphNode = S["EvidenceNode"];
export type GraphEdge = S["EvidenceEdge"];
export type InvestigationInput = S["InvestigationRequest"];
