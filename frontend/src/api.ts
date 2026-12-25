import type { AskResponse, LLMProviderChoice, ReadyResponse } from "./types";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";

export class ApiError extends Error {
  status: number;
  service?: string;

  constructor(message: string, status: number, service?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.service = service;
  }
}

export async function fetchReadiness(): Promise<ReadyResponse> {
  const response = await fetch(`${API_BASE}/ready`, {
    method: "GET",
    headers: { Accept: "application/json" },
  });
  const data = (await response.json()) as ReadyResponse;
  return data;
}

export async function askSwiftMind(params: {
  question: string;
  provider: LLMProviderChoice;
  history: { role: "user" | "assistant"; content: string }[];
}): Promise<AskResponse> {
  const body: Record<string, unknown> = {
    question: params.question,
    top_k: 5,
    history: params.history.slice(-6),
  };
  if (params.provider !== "default") {
    body.provider = params.provider;
  }

  const response = await fetch(`${API_BASE}/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  if (!response.ok) {
    let message = `Request failed (HTTP ${response.status})`;
    let service: string | undefined;
    try {
      const payload = (await response.json()) as {
        detail?: string;
        service?: string;
        error?: string;
      };
      if (payload.detail) {
        message = payload.detail;
      }
      service = payload.service;
    } catch {
      // Keep generic HTTP message
    }
    throw new ApiError(message, response.status, service);
  }

  return (await response.json()) as AskResponse;
}
