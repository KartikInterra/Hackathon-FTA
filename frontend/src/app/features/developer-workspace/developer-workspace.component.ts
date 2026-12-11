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
import { NotificationService } from '../../core/services/notification.service';
import { BrandLogoComponent } from '../../shared/components/brand-logo/brand-logo.component';
import { CollapsiblePanelComponent } from '../../shared/components/collapsible-panel/collapsible-panel.component';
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
    BrandLogoComponent,
    CollapsiblePanelComponent,
    AgentBrainComponent,
    ActionCenterComponent,
  ],
  templateUrl: './developer-workspace.component.html',
})
export class DeveloperWorkspaceComponent implements OnInit {
  private readonly agentService = inject(AgentService);
  private readonly authService = inject(AuthService);
  private readonly dashboardState = inject(DashboardStateService);
  private readonly notifications = inject(NotificationService);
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

  // Maps ticket_id -> jira_ticket.updated_at acknowledged by the developer
  private acknowledgedTickets: Record<string, string> = {};

  get currentUser(): User | null {
    return this.authService.currentUser();
  }

  get lastSyncedAt(): string | null {
    return this.dashboardState.lastSyncedAt();
  }

  get pendingApprovalCount(): number {
    return this.incidents.filter((inc) => inc.status === 'AWAITING_APPROVAL').length;
  }

  get newAssignedCount(): number {
    return this.incidents.filter((inc) => this.isNewAssignedTicket(inc)).length;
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
    this.acknowledgedTickets = this.loadAcknowledgedMap();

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

  isNewAssignedTicket(inc: Incident): boolean {
    const ticket = inc.jira_ticket;
    if (!ticket) {
      return false;
    }
    const isActiveAssigned =
      ticket.status.toUpperCase().includes('ASSIGNED') ||
      inc.status === 'AWAITING_APPROVAL';
    if (!isActiveAssigned) {
      return false;
    }
    return this.acknowledgedTickets[ticket.ticket_id] !== ticket.updated_at;
  }

  acknowledgeTicket(inc: Incident): void {
    const ticket = inc.jira_ticket;
    if (!ticket) {
      return;
    }
    if (this.acknowledgedTickets[ticket.ticket_id] !== ticket.updated_at) {
      this.acknowledgedTickets = {
        ...this.acknowledgedTickets,
        [ticket.ticket_id]: ticket.updated_at,
      };
      this.saveAcknowledgedMap();
    }
  }

  onSelectIncident(inc: Incident): void {
    this.selectedIncident = inc;
    this.acknowledgeTicket(inc);
  }

  onApproveAction(event: ApprovalDecisionEvent): void {
    this.acting = true;
    this.errorMessage = null;

    if (this.selectedIncident?.id === event.incidentId) {
      this.acknowledgeTicket(this.selectedIncident);
    }

    this.agentService
      .approveAction(event.incidentId, event.approved, event.saveToKb)
      .pipe(finalize(() => (this.acting = false)))
      .subscribe({
        next: (updated) => {
          this.selectedIncident = updated;
          this.acknowledgeTicket(updated);
          this.notifications.showSuccess(
            event.approved ? 'Resolution Approved' : 'Manual Fix Selected',
            updated.action_result
          );
          this.loadDeveloperWorkspace(false);
        },
        error: (err) => {
          this.errorMessage =
            err?.error?.detail || 'Failed to submit decision.';
          this.notifications.showError('Action Failed', this.errorMessage ?? '');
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
          this.acknowledgeTicket(updated);
          this.notifications.showSuccess(
            'Jira Closed Manually',
            updated.action_result
          );
          this.loadDeveloperWorkspace(false);
        },
        error: (err) => {
          this.errorMessage =
            err?.error?.detail || 'Failed to mark ticket manually resolved.';
          this.notifications.showError('Resolve Failed', this.errorMessage ?? '');
        },
      });
  }

  onLogout(): void {
    this.authService.logout();
  }

  getTicketCardClasses(inc: Incident): string {
    const base = 'w-full rounded-xl border p-3 text-left transition-all';
    if (this.isNewAssignedTicket(inc)) {
      return `${base} border-rose-400/55 bg-rose-950/20 shadow-[0_0_16px_rgba(244,63,94,0.16)] ring-1 ring-rose-400/35 hover:border-rose-400/80`;
    }
    if (this.selectedIncident?.id === inc.id) {
      return `${base} border-sky-400/65 bg-sky-950/30 ring-1 ring-sky-400/35`;
    }
    return `${base} border-indigo-300/15 bg-slate-950/60 hover:border-indigo-300/35`;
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

  private getAckStorageKey(): string {
    return `fta_ack_tickets_${this.currentUser?.id ?? 'anon'}`;
  }

  private loadAcknowledgedMap(): Record<string, string> {
    try {
      const raw = localStorage.getItem(this.getAckStorageKey());
      return raw ? (JSON.parse(raw) as Record<string, string>) : {};
    } catch {
      return {};
    }
  }

  private saveAcknowledgedMap(): void {
    try {
      localStorage.setItem(
        this.getAckStorageKey(),
        JSON.stringify(this.acknowledgedTickets)
      );
    } catch {
      // Ignore storage quota errors
    }
  }
}
