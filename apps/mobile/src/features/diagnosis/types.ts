// Types for the diagnosis stream feature. The API sends snake_case; these mirror
// the backend GET /diagnosis/{id} state response and the SSE turn events.

export type DiagnosisStatus = 'active' | 'complete' | 'closed';

export type CostRange = { low: number; high: number };

export type AlsoPossible = { cause: string; why: string };
export type Part = { name: string; approx_cost_pence: number | null };

// Normalised client result shape. Costs are kept as nested ranges (matching the
// SSE "result" payload); the flat GET-state columns are mapped into this on load.
export type DiagnosisResult = {
  origin: string;
  likely_cause: string;
  confidence_pct: number;
  explanation_md: string;
  safety_critical: boolean;
  difficulty: string;
  currency: string;
  recommended_next_step: string;
  also_possible: AlsoPossible[];
  parts: Part[];
  diy_cost_pence: CostRange | null;
  garage_cost_pence: CostRange;
};

export type DiagnosisMessage = {
  role: 'user' | 'assistant';
  phase: string | null;
  intent: string | null;
  origin: string | null;
  content: string;
  created_at: string;
};

// ─── Wire shapes ──────────────────────────────────────────────────────────────

// SSE "result" event payload: DiagnosisResult.model_dump(mode="json") + origin.
export type StreamResultPayload = {
  origin: string;
  likely_cause: string;
  confidence_pct: number;
  explanation_md: string;
  safety_critical: boolean;
  difficulty: string;
  currency: string;
  recommended_next_step: string;
  also_possible: AlsoPossible[];
  parts: Part[];
  diy_cost_pence: CostRange | null;
  garage_cost_pence: CostRange;
};

// GET /diagnosis/{id} result: flat pence columns from diagnosis_results.
export type StateResultPayload = {
  origin: string;
  likely_cause: string;
  confidence_pct: number;
  explanation_md: string;
  safety_critical: boolean;
  difficulty: string;
  currency: string;
  recommended_next_step: string;
  also_possible: AlsoPossible[];
  parts: Part[];
  diy_cost_low_pence: number | null;
  diy_cost_high_pence: number | null;
  garage_cost_low_pence: number;
  garage_cost_high_pence: number;
};

export type DiagnosisStateResponse = {
  id: string;
  status: DiagnosisStatus;
  car_id: string | null;
  car_make: string | null;
  car_model: string | null;
  car_year: number | null;
  messages: DiagnosisMessage[];
  result: StateResultPayload | null;
};

export function normaliseStreamResult(payload: StreamResultPayload): DiagnosisResult {
  return { ...payload };
}

export function normaliseStateResult(payload: StateResultPayload | null): DiagnosisResult | null {
  if (payload === null) return null;
  const {
    diy_cost_low_pence,
    diy_cost_high_pence,
    garage_cost_low_pence,
    garage_cost_high_pence,
    ...rest
  } = payload;
  const diy =
    diy_cost_low_pence === null || diy_cost_high_pence === null
      ? null
      : { low: diy_cost_low_pence, high: diy_cost_high_pence };
  return {
    ...rest,
    diy_cost_pence: diy,
    garage_cost_pence: { low: garage_cost_low_pence, high: garage_cost_high_pence },
  };
}

// Persisted assistant gathering messages store the raw model JSON as `content`
// (e.g. {"phase":"gathering","intent":"ask","message":"…"}). For display we want
// just the message text, matching what the live stream path already stores.
export function extractGatheringText(content: string): string {
  let parsed: unknown;
  try {
    parsed = JSON.parse(content);
  } catch {
    return content; // not JSON — already display text
  }
  if (parsed && typeof parsed === 'object' && 'message' in parsed) {
    const message = (parsed as { message: unknown }).message;
    if (typeof message === 'string') return message;
  }
  return content;
}

export function normaliseHistoryMessages(messages: DiagnosisMessage[]): DiagnosisMessage[] {
  return messages.map((message) =>
    message.role === 'assistant' && message.phase === 'gathering'
      ? { ...message, content: extractGatheringText(message.content) }
      : message,
  );
}
