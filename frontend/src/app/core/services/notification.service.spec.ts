import { TestBed } from '@angular/core/testing';
import { MessageService } from 'primeng/api';
import { NotificationService } from './notification.service';

describe('NotificationService', () => {
  let service: NotificationService;
  let messageServiceSpy: jasmine.SpyObj<MessageService>;

  beforeEach(() => {
    messageServiceSpy = jasmine.createSpyObj<MessageService>('MessageService', ['add']);
    TestBed.configureTestingModule({
      providers: [
        NotificationService,
        { provide: MessageService, useValue: messageServiceSpy },
      ],
    });
    service = TestBed.inject(NotificationService);
  });

  it('adds success toast with auto-dismiss life and avoids duplicates', () => {
    service.showSuccess('Error Simulated', 'Jira FTA-101 raised');
    service.showSuccess('Error Simulated', 'Jira FTA-101 raised'); // duplicate within window

    expect(messageServiceSpy.add).toHaveBeenCalledTimes(1);
    expect(messageServiceSpy.add).toHaveBeenCalledWith(
      jasmine.objectContaining({
        severity: 'success',
        summary: 'Error Simulated',
        detail: 'Jira FTA-101 raised',
        life: 4000,
      })
    );
  });

  it('adds error toast and allows distinct messages', () => {
    service.showError('Simulation Failed', 'Backend unreachable');
    service.showSuccess('Recovered', 'Connection restored');

    expect(messageServiceSpy.add).toHaveBeenCalledTimes(2);
    expect(messageServiceSpy.add.calls.argsFor(0)[0]).toEqual(
      jasmine.objectContaining({ severity: 'error', summary: 'Simulation Failed' })
    );
  });
});
