/** The API as the web app sees it: types, one request function, and a few formatters. */

export type Role = "admin" | "safety_lead" | "ad" | "director" | "sound" | "actor";
export type CheckStatus = "approved" | "blocked";
export type Status = CheckStatus | "unchecked";

export type User = {
  id: string; email: string; display_name: string; role: Role;
  email_verified_at: string | null; disabled_at: string | null; created_at: string;
};
export type Me = { user: User; permissions: string[]; has_password: boolean };
export type Production = { id: string; name: string; owner_id: string | null; created_at: string };
export type Line = { speaker?: string; text?: string; pause_hint?: string | null };
export type SceneFacts = {
  header: string; description: string; stunt_type: string; location: string; shoot_date: string | null;
  forecast_wind_kmh: number | null; stunt_coordinator_assigned: boolean; medic_onset: boolean;
  crew_signoffs: number; equipment_confirmed: string[];
};
export type Scene = SceneFacts & {
  id: string; production_id: string; scene_number: string; characters: string[]; dialogue_script: Line[];
  risk_rating: string | null; latest_compliance_status: CheckStatus | null; latest_check_id: string | null;
  latest_violations: string[]; last_checked_at: string | null; check_outdated: boolean;
};
export type SafetyRule = {
  stunt_type: string; requires_stunt_coordinator: boolean; requires_medic_onset: boolean;
  max_wind_speed_kmh: number; min_crew_signoffs: number; required_equipment: string[];
};
export type Check = {
  id: string; scene_id: string; scene_number: string; status: CheckStatus; violations: string[];
  grafana_pushed: boolean; override_reason: string | null; overridden_by_name: string | null;
  requested_by_name: string | null; created_at: string;
};
export type RunAll = {
  total: number; approved: number; blocked: number; error: number;
  results: { scene_number: string; status: string }[];
};
export type Asset = {
  id: string; type: "storyboard_panel" | "mood_music" | "dialogue_read"; storage_uri: string;
  generated_by_agent: string; prompt_used: string | null; approved: boolean; created_at: string;
};
export type Job<T = Record<string, unknown>> = {
  id: string; type: string; status: "pending" | "running" | "complete" | "failed";
  params: Record<string, unknown> | null; result: T | null; error: string | null; created_at: string;
};
export type Clip = {
  id: string; scene_id: string; video_uri: string; captions_uri: string | null; score_audio_uri: string | null;
  vfx_concept_uris: string[]; created_at: string;
  transcript: { timestamp?: string; speaker?: string; text?: string }[] | null;
  safety_hazard_flags: { timestamp?: string; hazard?: string; severity?: string; recommended_action?: string }[] | null;
  sentiment_flags: { timestamp?: string; script_tone?: string; delivered_tone?: string }[] | null;
  caption_metadata: { summary?: string; camera_techniques?: string[]; lighting?: string; tags?: string[] } | null;
};
export type Rehearsal = {
  id: string; scene_id: string; actor_id: string; transcript: string | null; summary: string | null;
  started_at: string; ended_at: string | null;
};
export type CastMember = {
  id: string; character_name: string; actor_name: string; assigned_scene_ids: string[];
  dialogues_by_scene: Record<string, Line[]>;
};
export type GrafanaStats = {
  grafana_url: string | null; is_configured: boolean; total_pushed: number; failed_pushes: number;
  last_pushed_at: number | null;
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

function messageFrom(status: number, body: string): string {
  try {
    const { detail } = JSON.parse(body);
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      return detail.map((e: { loc: string[]; msg: string }) =>
        `${String(e.loc.at(-1)).replaceAll("_", " ")}: ${e.msg.replace(/^Value error, /, "")}`).join(". ");
    }
  } catch { /* a proxy error page, not our JSON */ }
  return status >= 500 ? "The server is not responding properly. Try again in a moment." : `The request failed (${status}).`;
}

export const BASE = "/backend";
/** The API refuses changes without this header, because other sites cannot send it. */
export const CSRF = { "X-Requested-With": "cineops" };

export async function send(path: string, method = "GET", body?: unknown): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(BASE + path, {
      method,
      headers: { ...CSRF, ...(body === undefined ? {} : { "Content-Type": "application/json" }) },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "Could not reach the server. Check your connection.");
  }
  if (!response.ok) throw new ApiError(response.status, messageFrom(response.status, await response.text()));
  return response;
}

export async function api<T = unknown>(path: string, method = "GET", body?: unknown): Promise<T> {
  const response = await send(path, method, body);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

/** fetch cannot report upload progress, and a take can be hundreds of megabytes. */
export function upload<T>(path: string, file: File, onProgress: (fraction: number) => void): Promise<T> {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    const form = new FormData();
    form.append("file", file);
    request.open("POST", BASE + path);
    request.setRequestHeader("X-Requested-With", CSRF["X-Requested-With"]);
    request.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
    request.onload = () => request.status < 300
      ? resolve(JSON.parse(request.responseText))
      : reject(new ApiError(request.status, messageFrom(request.status, request.responseText)));
    request.onerror = () => reject(new ApiError(0, "The upload was interrupted. Check your connection and try again."));
    request.send(form);
  });
}

export function query(params: Record<string, string | number | undefined | null>): string {
  const entries = Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "");
  return entries.length ? `?${new URLSearchParams(entries.map(([k, v]) => [k, String(v)]))}` : "";
}

export const media = (uri: string) => (uri.startsWith("/media/") ? BASE + uri : uri);
export const statusOf = (scene: Scene): Status => scene.latest_compliance_status ?? "unchecked";
export const plain = (name: string) => name.replaceAll("_", " ");

/** The same, to start a heading or a row. */
export const named = (name: string) => plain(name).replace(/^./, (c) => c.toUpperCase());

export const ROLES: Record<Role, string> = {
  admin: "Admin", safety_lead: "Safety lead", ad: "Assistant director", director: "Director", sound: "Sound", actor: "Actor",
};

/** Shoot dates have no time zone. Parsing one as UTC would show the day before in the Americas. */
export function shootDay(date: string | null): string {
  if (!date) return "No date";
  return new Date(`${date}T00:00`).toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short", year: "numeric" });
}
export const dateTime = (iso: string | number) =>
  new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
export function today(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
}
/** "1:05" or "0:01:05" to seconds. */
export const seconds = (timestamp = "") =>
  (timestamp.match(/\d+(\.\d+)?/g) ?? []).reduce((total, part) => total * 60 + Number(part), 0);
/** Only follow a path on this site after signing in. */
export const safeNext = (next: string | null) => (next && /^\/(?![/\\])/.test(next) ? next : "/dashboard");
