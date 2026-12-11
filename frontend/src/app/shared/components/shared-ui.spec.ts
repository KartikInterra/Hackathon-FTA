import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { BrandLogoComponent } from './brand-logo/brand-logo.component';
import { CollapsiblePanelComponent } from './collapsible-panel/collapsible-panel.component';

@Component({
  standalone: true,
  imports: [CollapsiblePanelComponent],
  template: `
    <app-collapsible-panel
      title="Agent Brain"
      icon="pi pi-microchip-ai"
      badgeText="3 logs"
      tone="teal"
    >
      <p class="inner-content">Body content</p>
    </app-collapsible-panel>
  `,
})
class HostPanelComponent {}

describe('Shared UI Components', () => {
  it('BrandLogoComponent displays Failure to Action Agent and SVG logo', async () => {
    await TestBed.configureTestingModule({
      imports: [BrandLogoComponent],
    }).compileComponents();

    const fixture = TestBed.createComponent(BrandLogoComponent);
    fixture.componentInstance.subtitle = 'Manager Command Center';
    fixture.detectChanges();

    const el = fixture.nativeElement as HTMLElement;
    expect(el.textContent).toContain('Failure to Action Agent');
    expect(el.textContent).toContain('Manager Command Center');
    expect(el.querySelector('svg')).not.toBeNull();
  });

  it('CollapsiblePanelComponent toggles collapsed state while keeping title visible', async () => {
    await TestBed.configureTestingModule({
      imports: [HostPanelComponent],
    }).compileComponents();

    const fixture = TestBed.createComponent(HostPanelComponent);
    fixture.detectChanges();

    const el = fixture.nativeElement as HTMLElement;
    const toggleBtn = el.querySelector('button[aria-expanded]') as HTMLButtonElement;
    const wrapper = el.querySelector('.panel-collapse-wrapper') as HTMLElement;
    const section = el.querySelector('section') as HTMLElement;

    expect(section.className).toContain('border-teal-300/20');
    expect(toggleBtn.getAttribute('aria-expanded')).toBe('true');
    expect(wrapper.classList.contains('is-collapsed')).toBeFalse();

    toggleBtn.click();
    fixture.detectChanges();

    expect(toggleBtn.getAttribute('aria-expanded')).toBe('false');
    expect(wrapper.classList.contains('is-collapsed')).toBeTrue();
    expect(el.textContent).toContain('Agent Brain');
    expect(el.textContent).toContain('3 logs');
  });
});
