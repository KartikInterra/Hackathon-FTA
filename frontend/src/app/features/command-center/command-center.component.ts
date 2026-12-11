import { CommonModule } from '@angular/common';
import { ChangeDetectorRef, Component, DestroyRef, OnInit, inject } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { ButtonModule } from 'primeng/button';
import { SelectModule } from 'primeng/select';
import { TagModule } from 'primeng/tag';
import { finalize, forkJoin, interval, map, timer } from 'rxjs';
import {
  ApprovalDecisionEvent,
  ChromaLogEntry,
  DashboardPayload,
  Incident,
  JiraTicket,
  ManualResolveEvent,
  Metrics,
  ReassignTicketEvent,
  ScenarioType,
  TerminalIngestRequest,
  TerminalSnapshot,
  User,
} from '../../core/models/incident.model';
import { AgentService } from '../../core/services/agent.service';
import { AuthService } from '../../core/services/auth.service';
import { DashboardStateService } from '../../core/services/dashboard-state.service';
import { NotificationService } from '../../core/services/notification.service';
import { CollapsiblePanelComponent } from '../../shared/components/collapsible-panel/collapsible-panel.component';
import { ActionCenterComponent } from './components/action-center/action-center.component';
import { AgentBrainComponent } from './components/agent-brain/agent-brain.component';
import { IncidentSimulatorComponent } from './components/incident-simulator/incident-simulator.component';
import { KpiHeaderComponent } from './components/kpi-header/kpi-header.component';

@Component({
  selector: 'app-command-center',
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    ButtonModule,
    SelectModule,
    TagModule,
    CollapsiblePanelComponent,
    KpiHeaderComponent,
    IncidentSimulatorComponent,
    AgentBrainComponent,
    ActionCenterComponent,
  ],
  templateUrl: './command-center.component.html',
  styleUrl: './command-center.component.css',
})
export class CommandCenterComponent implements OnInit {
  private readonly agentService = inject(AgentService);
  private readonly authService = inject(AuthService);
  private readonly dashboardState = inject(DashboardStateService);
  private readonly notifications = inject(NotificationService);
  private readonly cdr = inject(ChangeDetectorRef);
  private readonly destroyRef = inject(DestroyRef);

  metrics: Metrics | null = null;
  incidents: Incident[] = [];
  jiraTickets: JiraTicket[] = [];
  selectedIncident: Incident | null = null;
  terminalSnapshot: TerminalSnapshot | null = null;
  chromaLogs: ChromaLogEntry[] = [];
  employees: User[] = [];
  ticketAssignSelection: Record<string, number | null> = {};

  loadingDashboard = false;
  simulating = false;
  approving = false;
  errorMessage: string | null = null;

  get currentUser(): User | null {
    return this.authService.currentUser();
  }

  get lastSyncedAt(): string | null {
    return this.dashboardState.lastSyncedAt();
  }

  ngOnInit(): void {
    const preloaded = this.dashboardState.dashboard();
    if (preloaded) {
      this.applyDashboard(preloaded);
    } else {
      this.loadDashboard(true);
    }

    interval(5000)
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe(() => {
        if (!this.loadingDashboard && !this.simulating && !this.approving) {
          this.loadDashboard(false);
        }
      });
  }

  loadDashboard(showLoader = true): void {
    if (showLoader) {
      if (this.loadingDashboard) {
        return;
      }
      this.loadingDashboard = true;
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
            this.loadingDashboard = false;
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
              'Unable to connect to the FastAPI backend at http://localhost:8000. Ensure uvicorn is running.';
          }
        },
      });
  }

  onTriggerSimulation(scenario: ScenarioType): void {
    this.simulating = true;
    this.errorMessage = null;

    this.agentService
      .simulateFailure(scenario)
      .pipe(finalize(() => (this.simulating = false)))
      .subscribe({
        next: (incident) => {
          this.incidents = [incident, ...this.incidents];
          this.selectedIncident = incident;
          const outcome = incident.jira_ticket
            ? `Jira ${incident.jira_ticket.ticket_id} raised for assignment.`
            : 'Auto-resolved immediately by the agent.';
          this.notifications.showSuccess(
            `Error Simulated (${incident.diagnosis.risk_level} Risk)`,
            `${incident.service}: ${outcome}`
          );
          this.loadDashboard(false);
        },
        error: (err) => {
          const msg =
            err?.error?.detail ||
            `Failed to simulate ${scenario}. Check backend server logs for details.`;
          this.errorMessage = msg;
          this.notifications.showError('Simulation Failed', msg);
        },
      });
  }

  onIngestTerminal(req: TerminalIngestRequest): void {
    this.simulating = true;
    this.errorMessage = null;

    this.agentService
      .ingestTerminalLog(req.service, req.log_line, req.level)
      .pipe(finalize(() => (this.simulating = false)))
      .subscribe({
        next: (incident) => {
          this.incidents = [incident, ...this.incidents];
          this.selectedIncident = incident;
          const outcome = incident.jira_ticket
            ? `Jira ${incident.jira_ticket.ticket_id} raised.`
            : 'Auto-resolved by agent.';
          this.notifications.showSuccess(
            `Terminal Error Tracked (${incident.diagnosis.risk_level} Risk)`,
            `${incident.service}: ${outcome}`
          );
          this.loadDashboard(false);
        },
        error: (err) => {
          const msg = err?.error?.detail || 'Failed to ingest terminal error log.';
          this.errorMessage = msg;
          this.notifications.showError('Terminal Ingest Failed', msg);
        },
      });
  }

  onSelectIncident(incident: Incident): void {
    this.selectedIncident = incident;
  }

  onSelectJiraTicket(ticket: JiraTicket): void {
    const match = this.incidents.find(
      (inc) => inc.jira_ticket?.ticket_id === ticket.ticket_id
    );
    if (match) {
      this.selectedIncident = match;
    }
  }

  onInlineAssignTicket(ticket: JiraTicket, event: Event): void {
    event.stopPropagation();
    const employeeId = this.ticketAssignSelection[ticket.ticket_id];
    if (!employeeId) {
      return;
    }
    this.onAssignTicket({ ticketId: ticket.ticket_id, employeeId });
  }

  onApproveAction(event: ApprovalDecisionEvent): void {
    this.approving = true;
    this.errorMessage = null;

    this.agentService
      .approveAction(event.incidentId, event.approved, event.saveToKb)
      .pipe(finalize(() => (this.approving = false)))
      .subscribe({
        next: (updatedIncident) => {
          this.replaceIncident(updatedIncident);
          this.notifications.showSuccess(
            event.approved ? 'Resolution Approved' : 'Marked for Manual Fix',
            updatedIncident.action_result
          );
          this.loadDashboard(false);
        },
        error: () => {
          this.errorMessage = 'Failed to submit approval decision to backend.';
          this.notifications.showError(
            'Action Failed',
            this.errorMessage
          );
        },
      });
  }

  onManualResolve(event: ManualResolveEvent): void {
    this.approving = true;
    this.errorMessage = null;

    this.agentService
      .manualResolve(event.incidentId, event.resolutionNotes)
      .pipe(finalize(() => (this.approving = false)))
      .subscribe({
        next: (updatedIncident) => {
          this.replaceIncident(updatedIncident);
          this.notifications.showSuccess(
            'Incident Resolved',
            updatedIncident.action_result
          );
          this.loadDashboard(false);
        },
        error: () => {
          this.errorMessage = 'Failed to mark incident as manually resolved.';
          this.notifications.showError('Resolve Failed', this.errorMessage);
        },
      });
  }

  onAssignTicket(event: ReassignTicketEvent): void {
    this.approving = true;
    this.errorMessage = null;

    this.agentService
      .assignJiraTicket(event.ticketId, event.employeeId)
      .pipe(finalize(() => (this.approving = false)))
      .subscribe({
        next: (updatedIncident) => {
          this.replaceIncident(updatedIncident);
          this.selectedIncident = updatedIncident;
          this.ticketAssignSelection[event.ticketId] = event.employeeId;
          this.notifications.showSuccess(
            `Jira ${event.ticketId} Assigned`,
            `Assigned to ${updatedIncident.assigned_developer} and email notification sent.`
          );
          this.loadDashboard(false);
        },
        error: () => {
          this.errorMessage = 'Failed to assign Jira ticket to developer.';
          this.notifications.showError('Assignment Failed', this.errorMessage);
        },
      });
  }

  onLogout(): void {
    this.authService.logout();
  }

  private applyDashboard(payload: DashboardPayload): void {
    this.metrics = payload.metrics;
    this.incidents = payload.incidents;
    this.jiraTickets = payload.jira_tickets;
    this.terminalSnapshot = payload.terminal_snapshot;
    this.chromaLogs = payload.chroma_logs;
    this.employees = payload.employees;

    for (const ticket of payload.jira_tickets) {
      if (this.ticketAssignSelection[ticket.ticket_id] === undefined) {
        this.ticketAssignSelection[ticket.ticket_id] =
          ticket.assignee_id ?? (payload.employees[0]?.id ?? null);
      }
    }

    if (this.selectedIncident) {
      const updated = payload.incidents.find(
        (inc) => inc.id === this.selectedIncident?.id
      );
      this.selectedIncident = updated ?? payload.incidents[0] ?? null;
    } else {
      this.selectedIncident = payload.incidents[0] ?? null;
    }
    this.cdr.markForCheck();
  }

  private replaceIncident(updatedIncident: Incident): void {
    this.incidents = this.incidents.map((inc) =>
      inc.id === updatedIncident.id ? updatedIncident : inc
    );
    if (this.selectedIncident?.id === updatedIncident.id) {
      this.selectedIncident = updatedIncident;
    }
  }
}
