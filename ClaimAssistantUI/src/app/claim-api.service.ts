import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, catchError, map, throwError, timeout } from 'rxjs';

export const CLAIM_API_URL = 'http://localhost:5000/api/claims/query';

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
    result_count: number;
    environment: string;
  };
  statusCode: number | null;
  response: unknown;
  error: string | null;
}

export interface ClaimQueryResponse {
  reply: string;
  claimData: Record<string, unknown>;
  ragQueries: RagQuery[];
  ragResponses: RagResponse[];
}

@Injectable({ providedIn: 'root' })
export class ClaimApiService {
  private readonly http = inject(HttpClient);

  ask(request: ClaimQueryRequest): Observable<ClaimQueryResponse> {
    return this.http
      .post<ClaimQueryResponse>(CLAIM_API_URL, request)
      .pipe(
        timeout(180_000),
        catchError((error: unknown) => {
          if (error instanceof HttpErrorResponse) {
            const detail = (error.error as { detail?: string } | null)?.detail;
            return throwError(() => new Error(detail || `Claim API request failed (${error.status}).`));
          }
          return throwError(() => new Error('Claim API request failed or timed out.'));
        }),
      );
  }
}
