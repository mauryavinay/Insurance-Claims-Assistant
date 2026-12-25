import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, TimeoutError, catchError, throwError, timeout } from 'rxjs';

export const CLAIM_API_URL = 'http://localhost:5000/api/claims/query';
export const CLAIM_STREAM_URL = 'http://localhost:5000/api/claims/query/stream';

export interface ClaimQueryRequest {
  claimId: string;
  query: string;
}

export interface RagQuery {
  topic: string;
  collection: string;
  query: string;
}

export interface RagResponse {
  topic: string;
  collection: string;
  query: string;
  payload: {
    query: string;
    policy_id: string;
    result_count: number;
    environment: string;
  };
  statusCode: number | null;
  response: unknown;
  error: string | null;
}

export interface RecommendationData {
  decision: 'APPROVED' | 'REJECTED' | 'ON_HOLD' | string;
  summary: string;
  confidence: 'high' | 'medium' | 'low' | string;
  decisionPoints: string[];
  onHoldRecommendations: string[];
  missingEvidence: string[];
  recommendedNextAction: string;
}

export interface ClaimProgress {
  step: string;
  status: 'started' | 'completed';
  label: string;
  elapsedSeconds: number;
  [key: string]: unknown;
}

export interface ClaimQueryResponse {
  reply: string;
  claimData: Record<string, unknown>;
  ragQueries: RagQuery[];
  ragResponses: RagResponse[];
  analysisData: Record<string, unknown>;
  recommendationData: RecommendationData;
  timings?: Record<string, number>;
  modelProviders?: string[];
}

@Injectable({ providedIn: 'root' })
export class ClaimApiService {
  private readonly http = inject(HttpClient);

  ask(request: ClaimQueryRequest): Observable<ClaimQueryResponse> {
    return this.http
      .post<ClaimQueryResponse>(CLAIM_API_URL, request)
      .pipe(
        timeout(600_000),
        catchError((error: unknown) => {
          if (error instanceof TimeoutError) {
            return throwError(() => new Error('The claim assistant is still processing the RAG requests. Please wait and try again.'));
          }
          if (error instanceof HttpErrorResponse) {
            const detail = (error.error as { detail?: string } | null)?.detail;
            return throwError(() => new Error(detail || `Claim API request failed (${error.status}).`));
          }
          return throwError(() => new Error('Claim API request failed.'));
        }),
      );
  }

  async stream(
    request: ClaimQueryRequest,
    onProgress: (progress: ClaimProgress) => void,
    onComplete: (response: ClaimQueryResponse) => void,
  ): Promise<void> {
    const controller = new AbortController();
    const timeoutId = window.setTimeout(() => controller.abort(), 600_000);

    try {
      const response = await fetch(CLAIM_STREAM_URL, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
        body: JSON.stringify(request),
        signal: controller.signal,
      });

      if (!response.ok || !response.body) {
        throw new Error(`Claim API request failed (${response.status}).`);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        let boundary = buffer.indexOf('\n\n');
        while (boundary >= 0) {
          const block = buffer.slice(0, boundary).trim();
          buffer = buffer.slice(boundary + 2);

          let eventName = 'progress';
          let jsonText = '';
          for (const line of block.split('\n')) {
            if (line.startsWith('event: ')) eventName = line.slice(7).trim();
            if (line.startsWith('data: ')) jsonText = line.slice(6);
          }

          if (!jsonText) {
            boundary = buffer.indexOf('\n\n');
            continue;
          }

          const data = JSON.parse(jsonText);
          if (eventName === 'complete') {
            onComplete(data as ClaimQueryResponse);
            return;
          }
          if (eventName === 'error') {
            throw new Error(String(data.detail || 'The claim assistant could not process the request.'));
          }

          onProgress({
            ...(data as Record<string, unknown>),
            elapsedSeconds: 0,
          } as ClaimProgress);

          boundary = buffer.indexOf('\n\n');
        }
      }
    } catch (error) {
      if (controller.signal.aborted) {
        throw new Error('The claim assistant is still processing. Please wait and try again.');
      }
      throw error;
    } finally {
      window.clearTimeout(timeoutId);
    }
  }
}
