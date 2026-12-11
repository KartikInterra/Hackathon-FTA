import { CommonModule } from '@angular/common';
import { ChangeDetectorRef, Component, DestroyRef, OnInit, inject } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { ButtonModule } from 'primeng/button';
import { InputTextModule } from 'primeng/inputtext';
import { TagModule } from 'primeng/tag';
import { finalize, forkJoin, interval, map, timer } from 'rxjs';
import {
  ApprovalDecisionEvent,
  ChromaLogEntry,
  DashboardPayload,
  EmailLog,
  Incident,
  JiraTicket,
  ManualResolveEvent,
  TerminalSnapshot,
  User,
} from '../../core/models/incident.model';
import { AgentService } from '../../core/services/agent.service';
import { AuthService } from '../../core/services/auth.service';
import { DashboardStateService } from '../../core/services/dashboard-state.service';
import { ActionCenterComponent } from '../command-center/components/action-center/action-center.component';
import { AgentBrainComponent } from '../command-center/components/agent-brain/agent-brain.component';

@Component({
  selector: 'app-developer-workspace',
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    ButtonModule,
    InputTextModule,
    TagModule,
    AgentBrainComponent,
    ActionCenterComponent,
  ],
  templateUrl: './developer-workspace.component.html',
})
export class DeveloperWorkspaceComponent implements OnInit {
  private readonly agentService = inject(AgentService);
  private readonly authService = inject(AuthService);
  private readonly dashboardState = inject(DashboardStateService);
  private readonly cdr = inject(ChangeDetectorRef);
  private readonly destroyRef = inject(DestroyRef);

  incidents: Incident[] = [];
  jiraTickets: JiraTicket[] = [];
  emails: EmailLog[] = [];
  chromaLogs: ChromaLogEntry[] = [];
  terminalSnapshot: TerminalSnapshot | null = null;
  selectedIncident: Incident | null = null;

  loading = false;
  acting = false;
  errorMessage: string | null = null;
  searchQuery = '';

  get currentUser(): User | null {
    return this.authService.currentUser();
  }

  get lastSyncedAt(): string | null {
    return this.dashboardState.lastSyncedAt();
  }

  get pendingApprovalCount(): number {
    return this.incidents.filter((inc) => inc.status === 'AWAITING_APPROVAL').length;
  }

  get filteredIncidents(): Incident[] {
    const q = this.searchQuery.trim().toLowerCase();
    if (!q) {
      return this.incidents;
    }
    return this.incidents.filter((inc) => {
      return (
        inc.service.toLowerCase().includes(q) ||
        inc.error_log.toLowerCase().includes(q) ||
        (inc.jira_ticket?.ticket_id ?? '').toLowerCase().includes(q) ||
        inc.status.toLowerCase().includes(q)
      );
    });
  }

  ngOnInit(): void {
    const preloaded = this.dashboardState.dashboard();
    if (preloaded) {
      this.applyDashboard(preloaded);
    } else {
      this.loadDeveloperWorkspace(true);
    }

    interval(4000)
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe(() => {
        if (!this.loading && !this.acting) {
          this.loadDeveloperWorkspace(false);
        }
      });
  }

  loadDeveloperWorkspace(showLoader = true): void {
    if (showLoader) {
      if (this.loading) {
        return;
      }
      this.loading = true;
      this.errorMessage = null;
    }

    const request$ = showLoader
      ? forkJoin({
          payload: this.agentService.getDashboard(),
          minDelay: timer(250),
        }).pipe(map(({ payload }) => payload))
      : this.agentService.getDashboard();

    request$
      .pipe(
        finalize(() => {
          if (showLoader) {
            this.loading = false;
            this.cdr.markForCheck();
          }
        })
      )
      .subscribe({
        next: (payload) => {
          this.dashboardState.setDashboard(payload);
          this.applyDashboard(payload);
        },
        error: () => {
          if (showLoader) {
            this.errorMessage =
              'Unable to connect to FastAPI backend at http://localhost:8000.';
          }
        },
      });
  }

  onSelectIncident(inc: Incident): void {
    this.selectedIncident = inc;
  }

  onApproveAction(event: ApprovalDecisionEvent): void {
    this.acting = true;
    this.errorMessage = null;

    this.agentService
      .approveAction(event.incidentId, event.approved, event.saveToKb)
      .pipe(finalize(() => (this.acting = false)))
      .subscribe({
        next: (updated) => {
          this.selectedIncident = updated;
          this.loadDeveloperWorkspace(false);
        },
        error: (err) => {
          this.errorMessage =
            err?.error?.detail || 'Failed to submit decision.';
        },
      });
  }

  onManualResolve(event: ManualResolveEvent): void {
    this.acting = true;
    this.errorMessage = null;

    this.agentService
      .manualResolve(event.incidentId, event.resolutionNotes)
      .pipe(finalize(() => (this.acting = false)))
      .subscribe({
        next: (updated) => {
          this.selectedIncident = updated;
          this.loadDeveloperWorkspace(false);
        },
        error: (err) => {
          this.errorMessage =
            err?.error?.detail || 'Failed to mark ticket manually resolved.';
        },
      });
  }

  onLogout(): void {
    this.authService.logout();
  }

  getRiskSeverity(risk: string | undefined): 'success' | 'warn' | 'danger' | 'info' {
    switch ((risk ?? '').toUpperCase()) {
      case 'LOW':
        return 'success';
      case 'MEDIUM':
        return 'warn';
      case 'HIGH':
        return 'danger';
      default:
        return 'info';
    }
  }

  getStatusSeverity(status: string | undefined): 'success' | 'warn' | 'danger' | 'secondary' {
    switch ((status ?? '').toUpperCase()) {
      case 'RESOLVED':
        return 'success';
      case 'AWAITING_APPROVAL':
        return 'warn';
      case 'REJECTED':
        return 'danger';
      default:
        return 'secondary';
    }
  }

  private applyDashboard(payload: DashboardPayload): void {
    this.incidents = payload.incidents;
    this.jiraTickets = payload.jira_tickets;
    this.emails = payload.emails;
    this.terminalSnapshot = payload.terminal_snapshot;
    this.chromaLogs = payload.chroma_logs;

    if (this.selectedIncident) {
      const updated = payload.incidents.find(
        (inc) => inc.id === this.selectedIncident?.id
      );
      this.selectedIncident = updated ?? payload.incidents[0] ?? null;
    } else {
      this.selectedIncident =
        payload.incidents.find((inc) => inc.status === 'AWAITING_APPROVAL') ??
        payload.incidents[0] ??
        null;
    }
    this.cdr.markForCheck();
  }
}
