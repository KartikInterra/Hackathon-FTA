import { Injectable, inject } from '@angular/core';
import { MessageService } from 'primeng/api';

@Injectable({
  providedIn: 'root',
})
export class NotificationService {
  private readonly messageService = inject(MessageService);
  private readonly recentMessages = new Map<string, number>();
  private readonly dedupeWindowMs = 1500;

  showSuccess(summary: string, detail: string, life = 4000): void {
    this.emit('success', summary, detail, life);
  }

  showError(summary: string, detail: string, life = 5000): void {
    this.emit('error', summary, detail, life);
  }

  showInfo(summary: string, detail: string, life = 4000): void {
    this.emit('info', summary, detail, life);
  }

  private emit(
    severity: 'success' | 'error' | 'info' | 'warn',
    summary: string,
    detail: string,
    life: number
  ): void {
    const key = `${severity}|${summary}|${detail}`;
    const now = Date.now();
    const last = this.recentMessages.get(key);
    if (last !== undefined && now - last < this.dedupeWindowMs) {
      return;
    }

    this.recentMessages.set(key, now);
    if (this.recentMessages.size > 50) {
      const oldestKey = this.recentMessages.keys().next().value;
      if (oldestKey) {
        this.recentMessages.delete(oldestKey);
      }
    }

    this.messageService.add({
      severity,
      summary,
      detail,
      life,
    });
  }
}
