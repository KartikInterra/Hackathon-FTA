import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import {
  ApprovalRequest,
  ChromaLogEntry,
  DashboardPayload,
  EmailLog,
  Incident,
  JiraTicket,
  Metrics,
  ScenarioType,
  SimulateRequest,
  TerminalIngestRequest,
  TerminalMetricsResponse,
  User,
} from '../models/incident.model';

@Injectable({
  providedIn: 'root',
})
export class AgentService {
  private readonly http = inject(HttpClient);
  private readonly apiUrl = 'http://localhost:8000/api';

  getDashboard(): Observable<DashboardPayload> {
    return this.http.get<DashboardPayload>(`${this.apiUrl}/dashboard`);
  }

  getMetrics(): Observable<Metrics> {
    return this.http.get<Metrics>(`${this.apiUrl}/metrics`);
  }

  getIncidents(): Observable<Incident[]> {
    return this.http.get<Incident[]>(`${this.apiUrl}/incidents`);
  }

  getJiraTickets(): Observable<JiraTicket[]> {
    return this.http.get<JiraTicket[]>(`${this.apiUrl}/jira-tickets`);
  }

  getEmailLogs(): Observable<EmailLog[]> {
    return this.http.get<EmailLog[]>(`${this.apiUrl}/emails`);
  }

  getEmployees(): Observable<User[]> {
    return this.http.get<User[]>(`${this.apiUrl}/users/employees`);
  }

  getTerminalMetrics(): Observable<TerminalMetricsResponse> {
    return this.http.get<TerminalMetricsResponse>(`${this.apiUrl}/terminal/metrics`);
  }

  getChromaLogs(): Observable<ChromaLogEntry[]> {
    return this.http.get<ChromaLogEntry[]>(`${this.apiUrl}/chroma/logs`);
  }

  simulateFailure(scenario: ScenarioType): Observable<Incident> {
    const payload: SimulateRequest = { scenario };
    return this.http.post<Incident>(`${this.apiUrl}/simulate-failure`, payload);
  }

  ingestTerminalLog(
    service: string,
    logLine: string,
    level = 'ERROR'
  ): Observable<Incident> {
    const payload: TerminalIngestRequest = {
      service,
      log_line: logLine,
      level,
    };
    return this.http.post<Incident>(`${this.apiUrl}/terminal/ingest`, payload);
  }

  approveAction(
    incidentId: string,
    approved: boolean,
    saveToKb = true
  ): Observable<Incident> {
    const payload: ApprovalRequest = {
      approved,
      save_to_kb: saveToKb,
    };
    return this.http.post<Incident>(
      `${this.apiUrl}/approve-action/${incidentId}`,
      payload
    );
  }

  manualResolve(incidentId: string, resolutionNotes: string): Observable<Incident> {
    return this.http.post<Incident>(
      `${this.apiUrl}/manual-resolve/${incidentId}`,
      { resolution_notes: resolutionNotes }
    );
  }

  assignJiraTicket(ticketId: string, employeeId: number): Observable<Incident> {
    return this.http.post<Incident>(
      `${this.apiUrl}/jira-tickets/${ticketId}/assign`,
      { employee_id: employeeId }
    );
  }
}
