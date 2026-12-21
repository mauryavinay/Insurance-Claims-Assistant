import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, map } from 'rxjs';

// TODO: point this to the agentic claims API endpoint.
export const CLAIM_API_URL = 'http://localhost:5000/api/claims/query';

export interface ClaimQueryRequest {
  claimId: string;
  query: string;
}

@Injectable({ providedIn: 'root' })
export class ClaimApiService {
  private readonly http = inject(HttpClient);

  ask(request: ClaimQueryRequest): Observable<string> {
    return this.http
      .post<{ reply?: string; response?: string } | string>(CLAIM_API_URL, request)
      .pipe(
        map((res) =>
          typeof res === 'string' ? res : (res.reply ?? res.response ?? JSON.stringify(res)),
        ),
      );
  }
}
