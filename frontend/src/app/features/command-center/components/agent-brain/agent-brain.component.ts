import { CommonModule } from '@angular/common';
import { Component, Input } from '@angular/core';
import { ProgressSpinnerModule } from 'primeng/progressspinner';
import { TagModule } from 'primeng/tag';
import {
  ChromaLogEntry,
  Incident,
} from '../../../../core/models/incident.model';
import { CollapsiblePanelComponent } from '../../../../shared/components/collapsible-panel/collapsible-panel.component';

@Component({
  selector: 'app-agent-brain',
  standalone: true,
  imports: [CommonModule, TagModule, ProgressSpinnerModule, CollapsiblePanelComponent],
  templateUrl: './agent-brain.component.html',
  styleUrl: './agent-brain.component.css',
})
export class AgentBrainComponent {
  @Input() incident: Incident | null = null;
  @Input() chromaLogs: ChromaLogEntry[] = [];
  @Input() simulating = false;

  showChromaHistory = false;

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

  getToolIcon(tool: string | undefined): string {
    switch (tool) {
      case 'clear_cache':
        return 'pi pi-eraser';
      case 'restart_service':
        return 'pi pi-refresh';
      case 'reset_db_pool':
        return 'pi pi-database';
      case 'create_github_pr':
        return 'pi pi-github';
      default:
        return 'pi pi-wrench';
    }
  }
}
