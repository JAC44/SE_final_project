import { PHASE_LABELS, type Phase } from "../../api/types";

export function PhaseBadge({ phase }: { phase: Phase | null }) {
  if (!phase) return null;
  return <span data-testid="phase-badge">{PHASE_LABELS[phase]}</span>;
}
