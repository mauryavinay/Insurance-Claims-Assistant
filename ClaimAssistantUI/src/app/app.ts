import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ClaimApiService } from './claim-api.service';

interface ChatMessage {
  role: 'user' | 'assistant' | 'error';
  text: string;
  claimId?: string;
}

@Component({
  selector: 'app-root',
  imports: [FormsModule],
  templateUrl: './app.html',
  styleUrl: './app.scss',
})
export class App {
  private readonly api = inject(ClaimApiService);

  protected claimId = '';
  protected query = '';
  protected readonly loading = signal(false);
  protected readonly messages = signal<ChatMessage[]>([]);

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
      next: (reply) => {
        this.messages.update((m) => [...m, { role: 'assistant', text: reply }]);
        this.loading.set(false);
      },
      error: () => {
        this.messages.update((m) => [
          ...m,
          { role: 'error', text: 'Unable to reach the claim assistant. Please try again.' },
        ]);
        this.loading.set(false);
      },
    });
  }
}
