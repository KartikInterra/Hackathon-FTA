import { CommonModule } from '@angular/common';
import { Component, EventEmitter, Input, Output } from '@angular/core';

export type PanelTone =
  | 'blue'
  | 'lavender'
  | 'teal'
  | 'green'
  | 'neutral'
  | 'peach';

interface ToneClasses {
  container: string;
  header: string;
  icon: string;
  badge: string;
}

const TONE_MAP: Record<PanelTone, ToneClasses> = {
  blue: {
    container: 'border-sky-300/20 bg-sky-950/20 shadow-lg shadow-sky-950/20',
    header: 'border-sky-300/15 bg-sky-400/[0.06]',
    icon: 'text-sky-300',
    badge: 'bg-sky-400/15 text-sky-200 ring-sky-400/25',
  },
  lavender: {
    container: 'border-indigo-300/20 bg-indigo-950/20 shadow-lg shadow-indigo-950/20',
    header: 'border-indigo-300/15 bg-indigo-400/[0.06]',
    icon: 'text-indigo-300',
    badge: 'bg-indigo-400/15 text-indigo-200 ring-indigo-400/25',
  },
  teal: {
    container: 'border-teal-300/20 bg-teal-950/20 shadow-lg shadow-teal-950/20',
    header: 'border-teal-300/15 bg-teal-400/[0.06]',
    icon: 'text-teal-300',
    badge: 'bg-teal-400/15 text-teal-200 ring-teal-400/25',
  },
  green: {
    container: 'border-emerald-300/20 bg-emerald-950/15 shadow-lg shadow-emerald-950/20',
    header: 'border-emerald-300/15 bg-emerald-400/[0.06]',
    icon: 'text-emerald-300',
    badge: 'bg-emerald-400/15 text-emerald-200 ring-emerald-400/25',
  },
  neutral: {
    container: 'border-stone-300/20 bg-stone-900/45 shadow-lg shadow-black/25',
    header: 'border-stone-300/15 bg-stone-400/[0.06]',
    icon: 'text-stone-300',
    badge: 'bg-stone-400/15 text-stone-200 ring-stone-400/25',
  },
  peach: {
    container: 'border-amber-300/20 bg-amber-950/15 shadow-lg shadow-amber-950/20',
    header: 'border-amber-300/15 bg-amber-400/[0.06]',
    icon: 'text-amber-300',
    badge: 'bg-amber-400/15 text-amber-200 ring-amber-400/25',
  },
};

@Component({
  selector: 'app-collapsible-panel',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './collapsible-panel.component.html',
  styleUrl: './collapsible-panel.component.css',
})
export class CollapsiblePanelComponent {
  @Input() title = '';
  @Input() icon = 'pi pi-th-large';
  @Input() badgeText = '';
  @Input() tone: PanelTone = 'neutral';
  @Input() collapsed = false;
  @Output() collapsedChange = new EventEmitter<boolean>();

  get toneStyles(): ToneClasses {
    return TONE_MAP[this.tone] ?? TONE_MAP.neutral;
  }

  toggle(): void {
    this.collapsed = !this.collapsed;
    this.collapsedChange.emit(this.collapsed);
  }
}
