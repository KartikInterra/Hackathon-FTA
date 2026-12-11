import { CommonModule } from '@angular/common';
import { Component, Input } from '@angular/core';

@Component({
  selector: 'app-brand-logo',
  standalone: true,
  imports: [CommonModule],
  template: `
    <div class="flex items-center gap-3" [class.justify-center]="centered">
      <div
        class="flex shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-teal-400/20 via-sky-500/20 to-emerald-400/20 ring-1 ring-teal-400/35 shadow-sm"
        [ngClass]="compact ? 'h-9 w-9' : 'h-11 w-11'"
      >
        <svg
          [attr.width]="compact ? 20 : 24"
          [attr.height]="compact ? 20 : 24"
          viewBox="0 0 24 24"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          aria-hidden="true"
        >
          <path
            d="M12 2.5L4.5 5.75V11.5C4.5 16.35 7.7 20.8 12 22C16.3 20.8 19.5 16.35 19.5 11.5V5.75L12 2.5Z"
            stroke="#5eead4"
            stroke-width="1.7"
            stroke-linejoin="round"
            fill="rgba(45, 212, 191, 0.12)"
          />
          <path
            d="M12.9 7.25L8.9 12.6H12L11.1 16.75L15.1 11.4H12L12.9 7.25Z"
            fill="#6ee7b7"
            stroke="#a7f3d0"
            stroke-width="0.6"
            stroke-linejoin="round"
          />
        </svg>
      </div>

      <div class="min-w-0">
        <div class="flex flex-wrap items-center gap-2">
          <span
            class="font-bold tracking-tight text-slate-100"
            [ngClass]="compact ? 'text-base' : 'text-lg sm:text-xl'"
          >
            Failure to Action Agent
          </span>
          @if (badgeText) {
            <span class="inline-flex items-center gap-1.5 rounded-full bg-teal-400/10 px-2.5 py-0.5 text-[11px] font-medium text-teal-200 ring-1 ring-teal-400/25">
              <span
                class="h-1.5 w-1.5 rounded-full"
                [ngClass]="isCritical ? 'animate-ping bg-rose-400' : 'bg-emerald-400'"
              ></span>
              {{ badgeText }}
            </span>
          }
        </div>
        @if (subtitle) {
          <p class="mt-0.5 truncate text-xs text-slate-400">
            {{ subtitle }}
          </p>
        }
      </div>
    </div>
  `,
})
export class BrandLogoComponent {
  @Input() subtitle = '';
  @Input() badgeText = '';
  @Input() isCritical = false;
  @Input() compact = false;
  @Input() centered = false;
}
