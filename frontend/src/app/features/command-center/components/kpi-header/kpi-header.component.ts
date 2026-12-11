import { CommonModule } from '@angular/common';
import { Component, EventEmitter, Input, Output } from '@angular/core';
import { ButtonModule } from 'primeng/button';
import { TagModule } from 'primeng/tag';
import {
  Metrics,
  TerminalSnapshot,
  User,
} from '../../../../core/models/incident.model';
import { BrandLogoComponent } from '../../../../shared/components/brand-logo/brand-logo.component';

@Component({
  selector: 'app-kpi-header',
  standalone: true,
  imports: [CommonModule, TagModule, ButtonModule, BrandLogoComponent],
  templateUrl: './kpi-header.component.html',
  styleUrl: './kpi-header.component.css',
})
export class KpiHeaderComponent {
  @Input() metrics: Metrics | null = null;
  @Input() terminalSnapshot: TerminalSnapshot | null = null;
  @Input() chromaCount = 0;
  @Input() currentUser: User | null = null;
  @Input() lastSyncedAt: string | null = null;
  @Input() loading = false;

  @Output() refresh = new EventEmitter<void>();
  @Output() logout = new EventEmitter<void>();

  get isCritical(): boolean {
    const s = (this.metrics?.status ?? '').toUpperCase();
    return s.includes('CRITICAL') || s.includes('ELEVATED');
  }

  get statusSeverity(): 'success' | 'warn' | 'danger' {
    const s = (this.metrics?.status ?? '').toUpperCase();
    if (s.includes('CRITICAL')) {
      return 'danger';
    }
    if (s.includes('ELEVATED')) {
      return 'warn';
    }
    return 'success';
  }

  get isManager(): boolean {
    return this.currentUser?.role === 'MANAGER';
  }

  formatInr(value: number | undefined): string {
    return new Intl.NumberFormat('en-IN', {
      style: 'currency',
      currency: 'INR',
      maximumFractionDigits: 0,
    }).format(value ?? 0);
  }
}
