import { JsonPipe } from '@angular/common';
import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ClaimApiService, RagQuery, RagResponse } from './claim-api.service';

interface ChatMessage {
  role: 'user' | 'assistant' | 'error';
  text: string;
  claimId?: string;
}

@Component({
  selector: 'app-root',
  imports: [FormsModule, JsonPipe],
  templateUrl: './app.html',
  styleUrl: './app.scss',
})
export class App {
  private readonly api = inject(ClaimApiService);

  protected claimId = '';
  protected query = '';
  protected readonly loading = signal(false);
  protected readonly messages = signal<ChatMessage[]>(new Array<ChatMessage>());
  protected readonly claimData = signal<Record<string, unknown> | null>(null);
  protected readonly ragQueries = signal<RagQuery[]>(new Array<RagQuery>());
  protected readonly ragResponses = signal<RagResponse[]>(new Array<RagResponse>());

  protected send(): void {
    const claimId = this.claimId.trim();
    const query = this.query.trim();
    if (!claimId || !query || this.loading()) {
      return;
    }

    this.messages.update((m) => [...m, { role: 'user', text: query, claimId }]);
    this.query = '';
    this.loading.set(true);

    this.api.ask({ claimId, query }).subscribe({
      next: (data) => {
        this.claimData.set(data.claimData ?? null);
        this.ragQueries.set(data.ragQueries ?? new Array<RagQuery>());
        this.ragResponses.set(data.ragResponses ?? new Array<RagResponse>());
        this.messages.update((m) => [...m, { role: 'assistant', text: data.reply }]);
        this.loading.set(false);
      },
      error: (error: unknown) => {
        const message =
          error instanceof Error
            ? error.message
            : 'Unable to reach the claim assistant. Please try again.';
        this.messages.update((m) => [...m, { role: 'error', text: message }]);
        this.loading.set(false);
      },
    });
  }
}
