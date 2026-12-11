import { CommonModule } from '@angular/common';
import {
  Component,
  EventEmitter,
  Input,
  OnChanges,
  Output,
  SimpleChanges,
} from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ButtonModule } from 'primeng/button';
import { CheckboxModule } from 'primeng/checkbox';
import { InputTextModule } from 'primeng/inputtext';
import { SelectModule } from 'primeng/select';
import { TagModule } from 'primeng/tag';
import {
  ApprovalDecisionEvent,
  Incident,
  ManualResolveEvent,
  ReassignTicketEvent,
  User,
} from '../../../../core/models/incident.model';
import { CollapsiblePanelComponent } from '../../../../shared/components/collapsible-panel/collapsible-panel.component';

@Component({
  selector: 'app-action-center',
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    ButtonModule,
    CheckboxModule,
    InputTextModule,
    SelectModule,
    TagModule,
    CollapsiblePanelComponent,
  ],
  templateUrl: './action-center.component.html',
  styleUrl: './action-center.component.css',
})
export class ActionCenterComponent implements OnChanges {
  @Input() incident: Incident | null = null;
  @Input() currentUser: User | null = null;
  @Input() employees: User[] = [];
  @Input() approving = false;

  @Output() approveAction = new EventEmitter<ApprovalDecisionEvent>();
  @Output() manualResolve = new EventEmitter<ManualResolveEvent>();
  @Output() assignTicket = new EventEmitter<ReassignTicketEvent>();

  saveToKb = true;
  manualNotes = 'Fixed root cause manually and verified service health.';
  selectedAssigneeId: number | null = null;

  ngOnChanges(changes: SimpleChanges): void {
    if (changes['incident']) {
      this.selectedAssigneeId =
        this.incident?.jira_ticket?.assignee_id ??
        (this.employees.length > 0 ? this.employees[0].id : null);
    }
    if (changes['employees'] && !this.selectedAssigneeId && this.employees.length > 0) {
      this.selectedAssigneeId = this.employees[0].id;
    }
  }

  get isManager(): boolean {
    return this.currentUser?.role === 'MANAGER';
  }

  get isAwaitingAssignment(): boolean {
    return (this.incident?.status ?? '').toUpperCase() === 'AWAITING_ASSIGNMENT';
  }

  get isAwaitingApproval(): boolean {
    return (this.incident?.status ?? '').toUpperCase() === 'AWAITING_APPROVAL';
  }

  get isResolved(): boolean {
    return (this.incident?.status ?? '').toUpperCase() === 'RESOLVED';
  }

  get isRejected(): boolean {
    return (this.incident?.status ?? '').toUpperCase() === 'REJECTED';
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

  extractPrUrl(prText: string | null | undefined): string | null {
    if (!prText) {
      return null;
    }
    const match = prText.match(/https?:\/\/\S+/);
    return match ? match[0] : null;
  }

  submitDecision(approved: boolean): void {
    if (!this.incident || this.approving) {
      return;
    }
    this.approveAction.emit({
      incidentId: this.incident.id,
      approved,
      saveToKb: this.saveToKb,
    });
  }

  submitManualResolve(): void {
    if (!this.incident || this.approving) {
      return;
    }
    this.manualResolve.emit({
      incidentId: this.incident.id,
      resolutionNotes:
        this.manualNotes.trim() || 'Resolved manually by assigned developer.',
    });
  }

  submitAssign(): void {
    if (!this.incident?.jira_ticket || !this.selectedAssigneeId || this.approving) {
      return;
    }
    this.assignTicket.emit({
      ticketId: this.incident.jira_ticket.ticket_id,
      employeeId: this.selectedAssigneeId,
    });
  }
}
