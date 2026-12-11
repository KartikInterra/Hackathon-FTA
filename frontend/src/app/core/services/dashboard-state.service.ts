import { Injectable, signal } from '@angular/core';
import { DashboardPayload } from '../models/incident.model';

@Injectable({
  providedIn: 'root',
})
export class DashboardStateService {
  readonly dashboard = signal<DashboardPayload | null>(null);
  readonly lastSyncedAt = signal<string | null>(null);

  setDashboard(payload: DashboardPayload): void {
    this.dashboard.set(payload);
    this.lastSyncedAt.set(
      new Date().toLocaleTimeString('en-GB', { hour12: false })
    );
  }

  clear(): void {
    this.dashboard.set(null);
    this.lastSyncedAt.set(null);
  }
}
