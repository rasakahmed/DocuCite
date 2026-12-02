export interface LivenessResponse {
  status: "ok";
  service: string;
  environment: string;
  version: string;
}

export interface ReadinessResponse {
  status: "ready";
  service: string;
  database: "connected";
  pgvector_version: string;
}

export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    details?: unknown;
  };
}
