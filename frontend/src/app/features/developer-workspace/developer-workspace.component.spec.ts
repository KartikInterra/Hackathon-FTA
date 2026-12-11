import { TestBed } from '@angular/core/testing';
import { provideAnimationsAsync } from '@angular/platform-browser/animations/async';
import { of } from 'rxjs';
import { DashboardPayload, Incident } from '../../core/models/incident.model';
import { AgentService } from '../../core/services/agent.service';
import { AuthService } from '../../core/services/auth.service';
import { DashboardStateService } from '../../core/services/dashboard-state.service';
import { NotificationService } from '../../core/services/notification.service';
import { DeveloperWorkspaceComponent } from './developer-workspace.component';

describe('DeveloperWorkspaceComponent (New Jira Highlighting)', () => {
  const newTicketIncident: Incident = {
    id: 'inc-new',
    timestamp: '10:15:00',
    service: 'orders-postgres-db',
    error_log: 'DBQueryTimeoutException',
    matched_sop: 'SOP-104',
    diagnosis: {
      root_cause: 'Connection slots full',
      risk_level: 'MEDIUM',
      blast_radius: '150 users/min',
      recommended_tool: 'reset_db_pool',
      action_summary: 'Reset DB pool',
    },
    status: 'AWAITING_APPROVAL',
    action_result: 'Assigned to Bob',
    github_pr: null,
    email_notification: 'Email sent',
    jira_ticket: {
      ticket_id: 'FTA-201',
      incident_id: 'inc-new',
      title: '[MEDIUM] orders-postgres-db',
      description: 'Connection slots full',
      severity: 'MEDIUM',
      priority: 'High',
      status: 'ASSIGNED (AWAITING DEVELOPER)',
      assignee_id: 2,
      assignee_name: 'Bob Dev',
      assignee_email: 'bob@fta.dev',
      sop_reference: 'SOP-104',
      url: 'https://jira.local/FTA-201',
      created_at: '2026-12-11T10:15:00',
      updated_at: '2026-12-11T10:16:00',
    },
    assigned_developer: 'Bob Dev',
    terminal_snapshot: null,
  };

  const resolvedTicketIncident: Incident = {
    ...newTicketIncident,
    id: 'inc-old',
    status: 'RESOLVED',
    jira_ticket: {
      ...newTicketIncident.jira_ticket!,
      ticket_id: 'FTA-200',
      status: 'DONE (AGENT RESOLVED)',
    },
  };

  beforeEach(async () => {
    localStorage.clear();

    const payload: DashboardPayload = {
      metrics: {
        status: 'ELEVATED ALERT',
        resolved_count: 1,
        mttr_saved_mins: 35,
        revenue_protected_inr: 50000,
      },
      incidents: [newTicketIncident, resolvedTicketIncident],
      jira_tickets: [newTicketIncident.jira_ticket!, resolvedTicketIncident.jira_ticket!],
      emails: [],
      employees: [],
      terminal_snapshot: null,
      chroma_logs: [],
    };

    const agentSpy = jasmine.createSpyObj<AgentService>('AgentService', [
      'getDashboard',
      'approveAction',
      'manualResolve',
    ]);
    agentSpy.getDashboard.and.returnValue(of(payload));

    const authStub = {
      currentUser: () => ({
        id: 2,
        full_name: 'Bob Dev',
        email: 'bob@fta.dev',
        role: 'EMPLOYEE' as const,
        specialty: 'Developer',
        created_at: '2026-12-11T10:00:00',
      }),
      logout: jasmine.createSpy('logout'),
    };

    const notifySpy = jasmine.createSpyObj<NotificationService>('NotificationService', [
      'showSuccess',
      'showError',
      'showInfo',
    ]);

    await TestBed.configureTestingModule({
      imports: [DeveloperWorkspaceComponent],
      providers: [
        provideAnimationsAsync(),
        DashboardStateService,
        { provide: AgentService, useValue: agentSpy },
        { provide: AuthService, useValue: authStub },
        { provide: NotificationService, useValue: notifySpy },
      ],
    }).compileComponents();

    TestBed.inject(DashboardStateService).setDashboard(payload);
  });

  afterEach(() => {
    localStorage.clear();
  });

  it('highlights newly assigned tickets with soft red border/badge and clears highlight once acknowledged', () => {
    const fixture = TestBed.createComponent(DeveloperWorkspaceComponent);
    const comp = fixture.componentInstance;
    fixture.detectChanges();

    expect(comp.isNewAssignedTicket(newTicketIncident)).toBeTrue();
    expect(comp.isNewAssignedTicket(resolvedTicketIncident)).toBeFalse();
    expect(comp.newAssignedCount).toBe(1);

    const el = fixture.nativeElement as HTMLElement;
    expect(el.textContent).toContain('Failure to Action Agent');
    expect(el.textContent).toContain('FTA-201');
    expect(el.textContent).toContain('New');
    const highlightedBtn = el.querySelector('button.border-rose-400\\/55') as HTMLButtonElement | null;
    expect(highlightedBtn).not.toBeNull();

    // Clicking/acknowledging the ticket removes the new highlight
    highlightedBtn!.click();
    fixture.detectChanges();

    expect(comp.isNewAssignedTicket(newTicketIncident)).toBeFalse();
    expect(comp.newAssignedCount).toBe(0);
    expect(el.querySelector('button.border-rose-400\\/55')).toBeNull();
  });
});
