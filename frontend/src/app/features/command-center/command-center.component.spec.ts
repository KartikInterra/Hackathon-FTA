import { TestBed } from '@angular/core/testing';
import { provideAnimationsAsync } from '@angular/platform-browser/animations/async';
import { of, throwError } from 'rxjs';
import { DashboardPayload, Incident } from '../../core/models/incident.model';
import { AgentService } from '../../core/services/agent.service';
import { AuthService } from '../../core/services/auth.service';
import { DashboardStateService } from '../../core/services/dashboard-state.service';
import { NotificationService } from '../../core/services/notification.service';
import { CommandCenterComponent } from './command-center.component';

describe('CommandCenterComponent (Manager Dashboard)', () => {
  let agentSpy: jasmine.SpyObj<AgentService>;
  let notifySpy: jasmine.SpyObj<NotificationService>;

  const sampleDashboard: DashboardPayload = {
    metrics: {
      status: 'HEALTHY',
      resolved_count: 1,
      mttr_saved_mins: 20,
      revenue_protected_inr: 15000,
    },
    incidents: [],
    jira_tickets: [],
    emails: [],
    employees: [],
    terminal_snapshot: {
      timestamp: '10:00:00',
      cpu_percent: 25,
      memory_percent: 50,
      disk_percent: 40,
      error_rate_percent: 0,
      active_alerts: 0,
      terminal_log_count: 0,
      host_os: 'nt',
    },
    chroma_logs: [],
  };

  beforeEach(async () => {
    agentSpy = jasmine.createSpyObj<AgentService>('AgentService', [
      'getDashboard',
      'simulateFailure',
      'ingestTerminalLog',
      'approveAction',
      'manualResolve',
      'assignJiraTicket',
    ]);
    agentSpy.getDashboard.and.returnValue(of(sampleDashboard));

    notifySpy = jasmine.createSpyObj<NotificationService>('NotificationService', [
      'showSuccess',
      'showError',
      'showInfo',
    ]);

    const authStub = {
      currentUser: () => ({
        id: 1,
        full_name: 'Alice Manager',
        email: 'alice@fta.dev',
        role: 'MANAGER' as const,
        specialty: 'Engineering Manager',
        created_at: '2026-12-11T10:00:00',
      }),
      logout: jasmine.createSpy('logout'),
    };

    await TestBed.configureTestingModule({
      imports: [CommandCenterComponent],
      providers: [
        provideAnimationsAsync(),
        DashboardStateService,
        { provide: AgentService, useValue: agentSpy },
        { provide: AuthService, useValue: authStub },
        { provide: NotificationService, useValue: notifySpy },
      ],
    }).compileComponents();
  });

  it('renders branding, uses items-start layout without forced h-full gaps, and shows toast on simulation success and failure', () => {
    const dashboardState = TestBed.inject(DashboardStateService);
    dashboardState.setDashboard(sampleDashboard);

    const fixture = TestBed.createComponent(CommandCenterComponent);
    const comp = fixture.componentInstance;
    fixture.detectChanges();

    const html = fixture.nativeElement as HTMLElement;
    expect(html.textContent).toContain('Failure to Action Agent');
    const mainGrid = html.querySelector('main');
    expect(mainGrid?.className).toContain('items-start');

    // Simulate success -> shows success toast
    const simulatedIncident: Incident = {
      id: 'inc-101',
      timestamp: '10:05:00',
      service: 'payment-worker',
      error_log: 'HTTP 504',
      matched_sop: 'SOP-103',
      diagnosis: {
        root_cause: 'Pool exhausted',
        risk_level: 'MEDIUM',
        blast_radius: '120 users/min',
        recommended_tool: 'restart_service',
        action_summary: 'Restart worker',
      },
      status: 'AWAITING_ASSIGNMENT',
      action_result: 'Jira FTA-101 raised',
      github_pr: null,
      email_notification: 'Email sent',
      jira_ticket: {
        ticket_id: 'FTA-101',
        incident_id: 'inc-101',
        title: '[MEDIUM] payment-worker',
        description: 'Pool exhausted',
        severity: 'MEDIUM',
        priority: 'High',
        status: 'UNASSIGNED (PENDING MANAGER)',
        assignee_id: null,
        assignee_name: 'Unassigned',
        assignee_email: '',
        sop_reference: 'SOP-103',
        url: 'https://jira.local/FTA-101',
        created_at: '2026-12-11T10:05:00',
        updated_at: '2026-12-11T10:05:00',
      },
      assigned_developer: null,
      terminal_snapshot: null,
    };
    agentSpy.simulateFailure.and.returnValue(of(simulatedIncident));
    agentSpy.getDashboard.and.returnValue(
      of({ ...sampleDashboard, incidents: [simulatedIncident] })
    );

    comp.onTriggerSimulation('PAYMENT_TIMEOUT');
    expect(notifySpy.showSuccess).toHaveBeenCalledWith(
      'Error Simulated (MEDIUM Risk)',
      'payment-worker: Jira FTA-101 raised for assignment.'
    );
    expect(comp.incidents.length).toBe(1);

    // Simulate failure -> shows error toast
    agentSpy.simulateFailure.and.returnValue(
      throwError(() => ({ error: { detail: 'Simulation backend error' } }))
    );
    comp.onTriggerSimulation('CHECKOUT_CODE_BUG');
    expect(notifySpy.showError).toHaveBeenCalledWith(
      'Simulation Failed',
      'Simulation backend error'
    );
  });
});
