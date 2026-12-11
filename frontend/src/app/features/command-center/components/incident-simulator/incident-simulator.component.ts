import { CommonModule } from '@angular/common';
import { Component, EventEmitter, Input, Output } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ButtonModule } from 'primeng/button';
import { IconFieldModule } from 'primeng/iconfield';
import { InputIconModule } from 'primeng/inputicon';
import { InputTextModule } from 'primeng/inputtext';
import { SelectModule } from 'primeng/select';
import { TagModule } from 'primeng/tag';
import {
  Incident,
  ScenarioOption,
  ScenarioType,
  TerminalIngestRequest,
} from '../../../../core/models/incident.model';
import { CollapsiblePanelComponent } from '../../../../shared/components/collapsible-panel/collapsible-panel.component';

@Component({
  selector: 'app-incident-simulator',
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    SelectModule,
    ButtonModule,
    InputTextModule,
    IconFieldModule,
    InputIconModule,
    TagModule,
    CollapsiblePanelComponent,
  ],
  templateUrl: './incident-simulator.component.html',
  styleUrl: './incident-simulator.component.css',
})
export class IncidentSimulatorComponent {
  @Input() incidents: Incident[] = [];
  @Input() selectedIncident: Incident | null = null;
  @Input() simulating = false;

  @Output() triggerSimulation = new EventEmitter<ScenarioType>();
  @Output() ingestTerminal = new EventEmitter<TerminalIngestRequest>();
  @Output() selectIncident = new EventEmitter<Incident>();

  readonly scenarios: ScenarioOption[] = [
    {
      label: 'LOW: API Cache Overflow (Redis 95%)',
      value: 'CACHE_OVERFLOW',
      service: 'api-gateway-cache',
      riskHint: 'LOW',
      description: 'Auto-resolved by Agent via clear_cache (No Jira needed)',
    },
    {
      label: 'LOW: Worker Process Hang (HTTP 502)',
      value: 'SERVER_HANG',
      service: 'catalog-worker',
      riskHint: 'LOW',
      description: 'Auto-resolved by Agent via restart_service',
    },
    {
      label: 'MEDIUM: Payment Gateway 504 Timeout',
      value: 'PAYMENT_TIMEOUT',
      service: 'payment-worker',
      riskHint: 'MEDIUM',
      description: 'SOP Check -> Jira Raised -> Manager Assigns Dev -> Email Alert',
    },
    {
      label: 'MEDIUM: Database Connection Timeout',
      value: 'DATABASE_TIMEOUT',
      service: 'orders-postgres-db',
      riskHint: 'MEDIUM',
      description: 'SOP Check -> Jira Raised -> Manager Assigns Dev -> Email Alert',
    },
    {
      label: 'HIGH: Checkout NullPointerException',
      value: 'CHECKOUT_CODE_BUG',
      service: 'checkout-service',
      riskHint: 'HIGH',
      description: 'SOP Check -> Jira + PR -> Manager Assigns Dev -> Email Alert',
    },
  ];

  selectedScenario: ScenarioType = 'CACHE_OVERFLOW';
  terminalService = 'orders-postgres-db';
  terminalLogLine = '';
  searchQuery = '';

  get activeScenarioMeta(): ScenarioOption | undefined {
    return this.scenarios.find((s) => s.value === this.selectedScenario);
  }

  get filteredIncidents(): Incident[] {
    const q = this.searchQuery.trim().toLowerCase();
    if (!q) {
      return this.incidents;
    }

    return this.incidents.filter((inc) => {
      return (
        inc.id.toLowerCase().includes(q) ||
        inc.service.toLowerCase().includes(q) ||
        inc.error_log.toLowerCase().includes(q) ||
        inc.status.toLowerCase().includes(q) ||
        (inc.jira_ticket?.ticket_id ?? '').toLowerCase().includes(q) ||
        (inc.assigned_developer ?? '').toLowerCase().includes(q) ||
        (inc.diagnosis?.risk_level ?? '').toLowerCase().includes(q)
      );
    });
  }

  onSimulate(): void {
    if (!this.selectedScenario || this.simulating) {
      return;
    }
    this.triggerSimulation.emit(this.selectedScenario);
  }

  onIngestTerminal(): void {
    if (!this.terminalLogLine.trim() || this.simulating) {
      return;
    }
    this.ingestTerminal.emit({
      service: this.terminalService.trim() || 'terminal-service',
      log_line: this.terminalLogLine.trim(),
      level: 'ERROR',
    });
    this.terminalLogLine = '';
  }

  useTerminalPreset(service: string, log: string): void {
    this.terminalService = service;
    this.terminalLogLine = log;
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
      case 'AWAITING_ASSIGNMENT':
      case 'AWAITING_APPROVAL':
        return 'warn';
      case 'REJECTED':
        return 'danger';
      default:
        return 'secondary';
    }
  }

  formatStatus(status: string | undefined): string {
    const upper = (status ?? '').toUpperCase();
    if (upper === 'REJECTED') {
      return 'MANUAL FIX';
    }
    return upper.replace(/_/g, ' ');
  }
}
