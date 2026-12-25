import { JsonPipe } from '@angular/common';
import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import {
  ClaimApiService,
  ClaimProgress,
  RagQuery,
  RagResponse,
  RecommendationData,
} from './claim-api.service';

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
  private progressTimer: number | undefined;

  protected claimId = '';
  protected query = '';
  protected readonly loading = signal(false);
  protected readonly messages = signal<ChatMessage[]>(new Array<ChatMessage>());
  protected readonly claimData = signal<Record<string, unknown> | null>(null);
  protected readonly ragQueries = signal<RagQuery[]>(new Array<RagQuery>());
  protected readonly ragResponses = signal<RagResponse[]>(new Array<RagResponse>());
  protected readonly analysisData = signal<Record<string, unknown> | null>(null);
  protected readonly recommendationData = signal<RecommendationData | null>(null);
  protected readonly timings = signal<Record<string, number> | null>(null);
  protected readonly modelProviders = signal<string[]>(new Array<string>());
  protected readonly progressSteps = signal<ClaimProgress[]>(new Array<ClaimProgress>());
  protected readonly activeTab = signal<'user' | 'support'>('user');

  protected setActiveTab(tab: 'user' | 'support'): void {
    this.activeTab.set(tab);
  }

  protected send(): void {
    const claimId = this.claimId.trim();
    const query = this.query.trim();
    if (!claimId || !query || this.loading()) {
      return;
    }

    this.messages.update((m) => [...m, { role: 'user', text: query, claimId }]);
    this.query = '';
    this.loading.set(true);
    this.progressSteps.set(new Array<ClaimProgress>());
    this.claimData.set(null);
    this.ragQueries.set(new Array<RagQuery>());
    this.ragResponses.set(new Array<RagResponse>());
    this.analysisData.set(null);
    this.recommendationData.set(null);
    this.timings.set(null);
    this.modelProviders.set(new Array<string>());

    void this.api
      .stream(
        { claimId, query },
        (progress) => this.updateProgress(progress),
        (data) => {
          this.claimData.set(data.claimData ?? null);
          this.ragQueries.set(data.ragQueries ?? new Array<RagQuery>());
          this.ragResponses.set(data.ragResponses ?? new Array<RagResponse>());
          this.analysisData.set(data.analysisData ?? null);
          this.recommendationData.set(data.recommendationData ?? null);
          this.timings.set(data.timings ?? null);
          this.modelProviders.set(data.modelProviders ?? new Array<string>());
          this.messages.update((m) => [...m, { role: 'assistant', text: data.reply }]);
          this.stopProgressTimer();
          this.loading.set(false);
        },
      )
      .catch((error: unknown) => {
        const message =
          error instanceof Error
            ? error.message
            : 'Unable to reach the claim assistant. Please try again.';
        this.messages.update((m) => [...m, { role: 'error', text: message }]);
        this.stopProgressTimer();
        this.loading.set(false);
      });
  }

  private updateProgress(progress: ClaimProgress): void {
    const existingIndex = this.progressSteps().findIndex((item) => item.step === progress.step);

    if (progress.status === 'started') {
      this.stopProgressTimer();
      const newProgress: ClaimProgress = { ...progress, elapsedSeconds: 1 };
      if (existingIndex >= 0) {
        this.progressSteps.update((items) =>
          items.map((item, index) => (index === existingIndex ? newProgress : item)),
        );
      } else {
        this.progressSteps.update((items) => [...items, newProgress]);
      }

      this.progressTimer = window.setInterval(() => {
        this.progressSteps.update((items) =>
          items.map((item) =>
            item.step === progress.step
              ? { ...item, elapsedSeconds: item.elapsedSeconds + 1 }
              : item,
          ),
        );
      }, 1000);
    } else {
      this.stopProgressTimer();
      if (existingIndex >= 0) {
        this.progressSteps.update((items) =>
          items.map((item, index) =>
            index === existingIndex
              ? { ...item, ...progress, elapsedSeconds: item.elapsedSeconds }
              : item,
          ),
        );
      } else {
        this.progressSteps.update((items) => [...items, progress]);
      }
    }
  }

  private stopProgressTimer(): void {
    if (this.progressTimer !== undefined) {
      window.clearInterval(this.progressTimer);
      this.progressTimer = undefined;
    }
  }
}
